"""入库检测依据核对入口：按仓储记录回查当次入库查验的同一组证据。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.services import service_for

router = APIRouter(prefix="/api/warehouse_honey", tags=["入库检测依据"])


@router.get("/{entry_id}/evidence", response_model=dict)
def get_inbound_evidence(entry_id: int) -> dict[str, Any]:
    """统一核对入口：回查一次入库当时查验的整组证据（实际放行报告、当前灌装、当次校验标签）。"""
    service = service_for("warehouse_honey")
    if service.get_entry(entry_id) is None:
        raise HTTPException(status_code=404, detail=f"仓储记录 {entry_id} 不存在或已归档")
    evidence = service.inbound_evidence(entry_id)
    if evidence is None:
        raise HTTPException(status_code=404, detail=f"仓储记录 {entry_id} 暂无入库检测依据，可能尚未登记入库")
    return evidence
