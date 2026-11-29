"""入库检测依据：把同一灌装批次的灌装、标签与质检报告收拢成一整组证据。

质量检测与成品仓储原本各自散查同一灌装批次的标签与报告，后续加检查点时
难以核对两边依据的是哪一组记录。这里把入库的检测依据收拢到一处，提供统一
核对入口：

- collect_fill_evidence：一次取齐同一灌装批次的一整组证据（当前灌装、
  当次已确认标签、实际放行的已确认报告），整组同进同出，不出现报告已更新
  而明细还取上一组的混合结果；
- record_inbound_evidence：登记入库成功时留存当次证据快照，并把实际放行的
  报告、当前灌装与当次校验的标签挂回仓储记录（原判定回执）；
- inbound_evidence_for：事后从仓储记录回查同一组证据，复核判定依据。
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Any

from app.store import store


@dataclass
class FillEvidence:
    """同一灌装批次的一整组检测依据：一次读取，组内一致，不混组。"""

    fill_id: int
    filling: dict[str, Any] | None
    labels: list[dict[str, Any]] = field(default_factory=list)
    reports: list[dict[str, Any]] = field(default_factory=list)

    @staticmethod
    def _latest_confirmed(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
        confirmed = [row for row in rows if row.get("status") == "已确认"]
        if not confirmed:
            return None
        return max(confirmed, key=lambda row: int(row.get("id", 0)))

    @property
    def confirmed_label(self) -> dict[str, Any] | None:
        """当次校验的已确认标签（同一批次多份时取最新一份）。"""
        return self._latest_confirmed(self.labels)

    @property
    def confirmed_report(self) -> dict[str, Any] | None:
        """实际放行的已确认检测报告（同一批次多份时取最新一份）。"""
        return self._latest_confirmed(self.reports)

    def snapshot(self) -> dict[str, Any]:
        """整组证据的快照副本：留存后不受后续更正影响，可原样复核。"""
        label = self.confirmed_label
        report = self.confirmed_report
        return {
            "关联灌装批次": self.fill_id,
            "灌装批次": dict(self.filling) if self.filling else None,
            "当次校验标签": dict(label) if label else None,
            "实际放行报告": dict(report) if report else None,
        }


def collect_fill_evidence(fill_id: int) -> FillEvidence:
    """统一核对入口：一次取齐同一灌装批次的整组检测依据。"""
    return FillEvidence(
        fill_id=fill_id,
        filling=store.find("filling_line", fill_id),
        labels=store.find_by_field("label_design", "关联灌装批次", str(fill_id)),
        reports=store.find_by_field("quality_lab", "关联灌装批次", str(fill_id)),
    )


_inbound_evidence: dict[int, dict[str, Any]] = {}
_evidence_seq = itertools.count(1)


def record_inbound_evidence(entry: dict[str, Any]) -> dict[str, Any]:
    """入库确认时留存当次查验的整组证据，并挂回仓储记录（原判定回执）。

    仓储记录上关联：实际放行的报告、当前灌装批次与当次校验的标签；
    后续更正标签或报告都不影响本次已留存的证据组。
    """
    fill_id = int(entry.get("关联灌装批次"))
    evidence = collect_fill_evidence(fill_id)
    label = evidence.confirmed_label
    report = evidence.confirmed_report
    record = {
        "依据编号": f"EVID-{next(_evidence_seq):04d}",
        "仓储记录id": entry.get("id"),
        "关联灌装批次": fill_id,
        "放行检测报告": report.get("id") if report else None,
        "当次校验标签": label.get("id") if label else None,
        "证据快照": evidence.snapshot(),
    }
    _inbound_evidence[int(entry["id"])] = record
    # 原判定回执上关联当次证据，仓库可直接从回执核对相关检测结果
    entry["检测依据"] = record["依据编号"]
    entry["放行检测报告"] = record["放行检测报告"]
    entry["当次校验标签"] = record["当次校验标签"]
    return record


def inbound_evidence_for(warehouse_id: int) -> dict[str, Any] | None:
    """从仓储记录回查当次入库查验的同一组证据。"""
    return _inbound_evidence.get(int(warehouse_id))
