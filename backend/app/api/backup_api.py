"""备份归档接口（V2 阶段6，D30/D45/D46）：手动触发 + 本地快照 + 滚动保留 + 读回/恢复。"""
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.db import get_db
from app.services import backup_service

router = APIRouter(prefix="/backup", tags=["备份归档"])


@router.get("/status")
def backup_status():
    """配置自述：目录 / 保留份数 / 触发方式（前端展示）。"""
    return backup_service.status()


@router.post("/run")
def backup_run(db: Session = Depends(get_db)):
    """手动触发一次备份：全业务表 → ZIP 快照 → 滚动保留。"""
    return backup_service.create_backup(db)


@router.get("/list")
def backup_list():
    """备份列表（按创建时间倒序，含各表行数摘要）。"""
    return backup_service.list_backups()


@router.get("/{file_id}")
def backup_get(file_id: str):
    """读回单份备份详情：manifest + 会话预览（不改动任何数据）。"""
    return backup_service.backup_detail(file_id)


@router.get("/{file_id}/download")
def backup_download(file_id: str):
    """下载快照 ZIP（迁移用）。"""
    path = backup_service.download_path(file_id)
    return FileResponse(path, filename=path.name, media_type="application/zip")


@router.delete("/{file_id}")
def backup_delete(file_id: str):
    """删除单份备份。"""
    if not backup_service._zip_path(file_id).exists():
        raise not_found("备份", file_id)
    return backup_service.delete_backup(file_id)


class RestoreIn(BaseModel):
    confirm: bool = False  # 显式确认，防误触覆盖当前库


@router.post("/{file_id}/restore")
def backup_restore(file_id: str, body: RestoreIn, db: Session = Depends(get_db)):
    """从快照恢复到当前库（覆盖式；恢复前自动留安全绳快照）。"""
    if not body.confirm:
        from app.core.errors import bad_request
        raise bad_request("恢复会覆盖当前数据，请显式确认 confirm=true")
    if not backup_service._zip_path(file_id).exists():
        raise not_found("备份", file_id)
    return backup_service.restore_backup(db, file_id)
