"""清疏复查查回接口：查回、提交（含回复中断模拟）、接续确认、凭据登记与场景重置。

同一路由同时挂载在 ``/api/review-recovery`` 与 ``/api/drainage/review`` 两个前缀下，
前者是专用工作台的稳定契约，后者贴合排水设施模块的归属路径。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.review import review_service

router = APIRouter(tags=["清疏复查查回"])


class RecoverPayload(BaseModel):
    credential: str | None = None
    case_id: int | None = None
    transfer_no: str | None = None
    case_no: str | None = None
    receipt_no: str | None = None
    idempotency_key: str | None = None
    point_code: str | None = None
    facility_code: str | None = None
    side: str | None = None


class EvidencePhoto(BaseModel):
    file_name: str = ""
    photo_hash: str = ""
    taken_at: str = ""
    kind: str = "合格照片"
    qualified: bool = True
    team: str | None = None
    remark: str | None = None
    evidence_no: str | None = None


class SubmitPayload(BaseModel):
    case_id: int | None = None
    transfer_no: str | None = None
    case_no: str | None = None
    point_code: str | None = None
    route: str | None = None
    facility_code: str | None = None
    facility_name: str | None = None
    side: str | None = None
    location: str | None = None
    aliases: list[str] = Field(default_factory=list)
    team: str = "未署名班组"
    inspector: str | None = None
    idempotency_key: str | None = None
    photo_taken_at: str | None = None
    network_restored_at: str | None = None
    note: str | None = None
    interrupt_reply: bool = False
    # 为 True 时服务端提交落库后直接返回中断错误，模拟真实断连（数据已提交）。
    transport_fault: bool = False
    evidence: list[EvidencePhoto] = Field(default_factory=list)


class TransferPayload(BaseModel):
    title: str
    route: str | None = None
    facility_code: str | None = None
    facility_name: str | None = None
    side: str | None = None
    point_code: str
    location: str | None = None
    lng: str | None = None
    lat: str | None = None
    aliases: list[str] = Field(default_factory=list)
    source: str = "日常巡查转办"
    patrol_no: str | None = None


class ContinuePayload(BaseModel):
    operator: str | None = None
    note: str | None = None


class EvidencePayload(BaseModel):
    evidence_no: str | None = None
    team: str | None = None
    kind: str = "现场凭据"
    file_name: str | None = None
    photo_hash: str | None = None
    point_code: str | None = None
    location: str | None = None
    lng: str | None = None
    lat: str | None = None
    taken_at: str | None = None
    qualified: bool = True
    facility_identified: bool = False
    facility_code: str | None = None
    case_id: int | None = None
    transfer_no: str | None = None
    receipt_no: str | None = None
    remark: str | None = None


@router.get("/cases")
def list_cases(keyword: str | None = None, status: str | None = None,
               point_code: str | None = None) -> dict[str, Any]:
    items = review_service.list_cases(keyword=keyword, status=status, point_code=point_code)
    return {"items": items, "total": len(items)}


@router.get("/cases/{case_id}")
def get_case(case_id: int) -> dict[str, Any]:
    detail = review_service.case_detail(case_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"清疏复查办理 {case_id} 不存在")
    return detail


@router.get("/evidence")
def list_evidence(keyword: str | None = None, status: str | None = None,
                  facility_identified: bool | None = None,
                  case_id: int | None = None) -> dict[str, Any]:
    items = review_service.list_evidence(
        keyword=keyword,
        status=status,
        facility_identified=facility_identified,
        case_id=case_id,
    )
    return {"items": items, "total": len(items)}


@router.get("/patrol-todos")
def patrol_todos() -> dict[str, Any]:
    return {"items": review_service.list_patrol_todos(), "total": len(review_service.list_patrol_todos())}


@router.post("/recover")
def recover(payload: RecoverPayload) -> dict[str, Any]:
    return review_service.recover(payload.model_dump(exclude_none=True))


@router.post("/submit")
def submit(payload: SubmitPayload) -> dict[str, Any]:
    result = review_service.submit_review(payload.model_dump())
    if result.get("ok") and payload.transport_fault and result.get("reply_interrupted"):
        # 事务已提交：这里把回复本身打断，客户端重试走 /recover 即可查回原单。
        raise HTTPException(
            status_code=504,
            detail="检查回执回复中断：复查提交已实际送达，服务端已受理，请查回原转办号",
        )
    return result


@router.post("/transfers")
def create_transfer(payload: TransferPayload) -> dict[str, Any]:
    return review_service.create_transfer(payload.model_dump())


@router.post("/cases/{case_id}/continue")
def continue_case(case_id: int, payload: ContinuePayload) -> dict[str, Any]:
    return review_service.continue_confirm(
        case_id, operator=payload.operator, note=payload.note
    )


@router.post("/evidence")
def register_evidence(payload: EvidencePayload) -> dict[str, Any]:
    return review_service.register_evidence(payload.model_dump(exclude_none=True))


@router.post("/reset-demo")
def reset_demo() -> dict[str, Any]:
    return review_service.reset_demo()
