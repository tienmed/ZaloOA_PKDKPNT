"""ZNS sending, HIS API integration, Excel/CSV batch import, template download, and logs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, verify_his_api_key
from app.database import get_db
from app.models import User, ZNSLog
from app.schemas import TemplateType, ZNSImportResponse, ZNSLogsResponse, ZNSSendRequest, ZNSSendResponse
from app.services.zns_service import (
    generate_template_xlsx,
    import_zns_batch,
    send_zns_message,
    serialize_zns_log,
)

router = APIRouter(tags=["ZNS"])


@router.post("/api/his/zns/send", response_model=ZNSSendResponse)
def his_send_zns(
    body: ZNSSendRequest,
    caller: str = Depends(verify_his_api_key),
    db: Session = Depends(get_db),
) -> ZNSSendResponse:
    try:
        res = send_zns_message(
            db=db,
            phone=body.phone,
            template_type=body.template_type,
            template_data=body.template_data,
            idempotency_key=body.idempotency_key,
            created_by=caller,
        )
        return ZNSSendResponse(**res)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/api/zns/send", response_model=ZNSSendResponse)
def dashboard_send_zns(
    body: ZNSSendRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ZNSSendResponse:
    try:
        res = send_zns_message(
            db=db,
            phone=body.phone,
            template_type=body.template_type,
            template_data=body.template_data,
            idempotency_key=body.idempotency_key,
            created_by=user.username,
        )
        return ZNSSendResponse(**res)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/api/zns/import", response_model=ZNSImportResponse)
async def import_zns_file(
    file: UploadFile = File(...),
    template_type: TemplateType = Form(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ZNSImportResponse:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File tải lên rỗng")
    try:
        result = import_zns_batch(
            db=db,
            filename=file.filename or "upload.xlsx",
            file_bytes=content,
            template_type=template_type,
            created_by=user.username,
        )
        return ZNSImportResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/api/zns/template-xlsx")
def download_template_xlsx(
    template_type: TemplateType = Query(default="appointment"),
    user: User = Depends(get_current_user),
) -> Response:
    _ = user
    xlsx_bytes = generate_template_xlsx(template_type)
    filename = f"zns_template_{template_type}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/zns/logs", response_model=ZNSLogsResponse)
def list_zns_logs(
    status_filter: str = Query(default="", alias="status"),
    template_type: str = Query(default=""),
    q: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ZNSLogsResponse:
    _ = user
    stmt = select(ZNSLog)
    count_stmt = select(func.count(ZNSLog.id))

    if status_filter.strip():
        stmt = stmt.where(ZNSLog.status == status_filter.strip())
        count_stmt = count_stmt.where(ZNSLog.status == status_filter.strip())
    if template_type.strip():
        stmt = stmt.where(ZNSLog.template_type == template_type.strip())
        count_stmt = count_stmt.where(ZNSLog.template_type == template_type.strip())
    if q.strip():
        like = f"%{q.strip()}%"
        cond = or_(
            ZNSLog.phone.ilike(like),
            ZNSLog.idempotency_key.ilike(like),
            ZNSLog.message_id.ilike(like),
            ZNSLog.template_data_json.ilike(like),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(stmt.order_by(ZNSLog.id.desc()).limit(limit)).all()
    return ZNSLogsResponse(items=[serialize_zns_log(r) for r in rows], total=total)
