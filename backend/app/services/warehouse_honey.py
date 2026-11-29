"""成品仓储领域服务：只有质量检测通过的灌装批次才能入库。

入库的检测依据已收拢到 app.services.inbound_evidence：登记入库时按同一灌装
批次的一整组证据（当前灌装、当次校验标签、实际放行报告）判定并留存，事后
可从仓储记录回查同一组证据复核。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.inbound_evidence import (
    collect_fill_evidence,
    inbound_evidence_for,
    record_inbound_evidence,
)


class WarehouseHoneyService(BaseModuleService):
    MODULE = "warehouse_honey"
    ENTITY = "仓储记录"
    OPERATION_TERM = "登记入库"
    LIST_FIELDS = ["入库温度", "入库湿度", "存放区域", "保质期限", "关联灌装批次", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["入库温度", "入库湿度", "存放区域", "关联灌装批次"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记入库": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        fill_id = values.get("关联灌装批次")
        if fill_id is not None:
            try:
                fid = int(fill_id)
            except (ValueError, TypeError):
                return False, f"关联灌装批次 ID 无效：{fill_id}"
            # 统一核对入口：一次取齐该灌装批次的整组检测依据
            evidence = collect_fill_evidence(fid)
            filling = evidence.filling
            if filling is None or filling.get("status") == "已撤回":
                return False, f"关联灌装批次 {fid} 不存在或已被撤回"
        return True, ""

    def validate_action(self, entry: dict[str, Any], action: str) -> tuple[bool, str]:
        if action == "登记入库":
            fill_id = entry.get("关联灌装批次")
            if fill_id is not None:
                try:
                    fid = int(fill_id)
                except (ValueError, TypeError):
                    return False, f"关联灌装批次 ID 无效：{fill_id}"
                # 统一核对入口：入库依然依照该灌装批次允许入库的检测报告
                evidence = collect_fill_evidence(fid)
                filling = evidence.filling
                if filling is None or filling.get("status") != "已确认":
                    return False, f"关联灌装批次 {fid} 未确认，请先确认灌装批次后再入库"

                # 质量检测必须通过
                if not evidence.reports:
                    return False, f"灌装批次 {fid} 尚未完成质量检测，请先签发检测报告"
                if evidence.confirmed_report is None:
                    return False, f"灌装批次 {fid} 的质量检测报告尚未通过，只有检测通过后才可以入库"
        return True, ""

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is not None and action == "登记入库":
            # 确认入库：留存当次查验的整组证据，关联实际放行的报告、
            # 当前灌装批次与当次校验的标签（挂在原判定回执上）
            record_inbound_evidence(entry)
        return entry, message

    def inbound_evidence(self, entry_id: int) -> dict[str, Any] | None:
        """统一核对入口：从仓储记录回查当次入库查验的同一组证据。"""
        return inbound_evidence_for(entry_id)
