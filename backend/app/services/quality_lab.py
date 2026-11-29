"""质量检测领域服务：对灌装批次进行质量检测，关联灌装批次和标签均需已确认。检测通过后才允许入库。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.inbound_evidence import collect_fill_evidence


class QualityLabService(BaseModuleService):
    MODULE = "quality_lab"
    ENTITY = "检测报告"
    OPERATION_TERM = "签发报告"
    LIST_FIELDS = ["检测项目", "标准限值", "实测数值", "判定结论", "关联灌装批次", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["检测项目", "标准限值", "实测数值", "关联灌装批次"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"签发报告": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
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

            # 检查标签是否已有对应的审核记录
            if not evidence.labels:
                return False, f"灌装批次 {fid} 尚未提交标签审核，请先完成标签设计"
        return True, ""

    def validate_action(self, entry: dict[str, Any], action: str) -> tuple[bool, str]:
        if action == "签发报告":
            fill_id = entry.get("关联灌装批次")
            if fill_id is not None:
                try:
                    fid = int(fill_id)
                except (ValueError, TypeError):
                    return False, f"关联灌装批次 ID 无效：{fill_id}"
                # 统一核对入口：签发报告依然要求有已确认标签
                evidence = collect_fill_evidence(fid)
                filling = evidence.filling
                if filling is None or filling.get("status") != "已确认":
                    return False, f"关联灌装批次 {fid} 未确认，请先确认灌装批次后再签发报告"

                # 检查标签是否已审核通过
                if evidence.confirmed_label is None:
                    return False, f"灌装批次 {fid} 的标签尚未审核通过，请先完成标签审核后再签发检测报告"
        return True, ""
