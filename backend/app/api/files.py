"""文件 /files（阶段4，D67/D71/D72v2/D124）。点名读取在 sessions.chat 里，不在此。"""
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import bad_request, not_found
from app.db import get_db
from app.models import File as FileModel
from app.schemas.common import Paginated

router = APIRouter(prefix="/files", tags=["文件"])


class FileOut(BaseModel):
    id: str
    name: str
    url: str
    size: int
    mime_type: str
    created_at: str
    model_config = {"from_attributes": True}


def _upload_dir() -> Path:
    d = Path(settings.UPLOAD_DIR)
    if not d.is_absolute():
        d = Path(__file__).resolve().parents[1] / d
    d.mkdir(parents=True, exist_ok=True)
    return d


@router.post("", response_model=FileOut, status_code=201)
async def upload_file(file: UploadFile = File(...), db: Session = Depends(get_db)):
    if not file.filename:
        raise bad_request("文件名不能为空")
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read()
    if len(data) > max_bytes:
        raise bad_request(f"文件超过 {settings.MAX_UPLOAD_MB}MB 限制")
    # 用 uuid 做物理名防覆盖/穿越；原始名只做展示
    from app.models import new_id
    fid = new_id()
    safe_name = Path(file.filename).name
    disk_name = f"{fid}_{safe_name}"
    path = _upload_dir() / disk_name
    path.write_bytes(data)
    row = FileModel(
        id=fid, user_id=settings.DEFAULT_USER_ID,
        name=safe_name, storage_path=str(path),
        url=f"{settings.API_PREFIX}/files/{fid}/download",
        size=len(data), mime_type=file.content_type or "application/octet-stream",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return FileOut.model_validate(row)


@router.get("", response_model=Paginated[FileOut])
def list_files(limit: int = 20, offset: int = 0, db: Session = Depends(get_db)):
    q = select(FileModel).where(FileModel.user_id == settings.DEFAULT_USER_ID)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(FileModel.created_at.desc()).limit(limit).offset(offset)).all()
    return Paginated(items=[FileOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/image/{name}")
def get_image(name: str):
    """对话内嵌图片 / 收藏图片的静态访问。只取白名单文件名，防穿越。"""
    if not name.startswith("img_"):
        raise not_found("图片", name)
    p = _upload_dir() / Path(name).name
    if not p.exists():
        raise not_found("图片", name)
    # 图片物理名均带唯一 id 或内容哈希，可安全让浏览器长期缓存，切回页面不再重复下载
    return FileResponse(str(p), headers={"Cache-Control": "private, max-age=604800, immutable"})


class FilePatch(BaseModel):
    name: str


@router.patch("/{fid}", response_model=FileOut)
def rename_file(fid: str, body: FilePatch, db: Session = Depends(get_db)):
    """只改展示名；物理文件名/url 不变，下载时以新名提供。"""
    row = db.get(FileModel, fid)
    if not row or row.user_id != settings.DEFAULT_USER_ID:
        raise not_found("文件", fid)
    name = body.name.strip()
    if not name:
        raise bad_request("文件名不能为空")
    row.name = Path(name).name  # 去路径，防穿越
    db.commit()
    db.refresh(row)
    return FileOut.model_validate(row)


@router.get("/{fid}", response_model=FileOut)
def get_file(fid: str, db: Session = Depends(get_db)):
    row = db.get(FileModel, fid)
    if not row or row.user_id != settings.DEFAULT_USER_ID:
        raise not_found("文件", fid)
    return FileOut.model_validate(row)


@router.get("/{fid}/download")
def download_file(fid: str, db: Session = Depends(get_db)):
    row = db.get(FileModel, fid)
    if not row or row.user_id != settings.DEFAULT_USER_ID:
        raise not_found("文件", fid)
    p = Path(row.storage_path)
    if not p.exists():
        raise not_found("文件实体", fid)
    return FileResponse(str(p), filename=row.name, media_type=row.mime_type)


@router.delete("/{fid}", status_code=204)
def delete_file(fid: str, db: Session = Depends(get_db)):
    row = db.get(FileModel, fid)
    if not row or row.user_id != settings.DEFAULT_USER_ID:
        raise not_found("文件", fid)
    p = Path(row.storage_path)
    db.delete(row)
    db.commit()
    if p.exists():
        p.unlink(missing_ok=True)
