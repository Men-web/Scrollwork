"""辅助上传：/uploads/images（对话内嵌图片，D39；与 /files 区分）。"""
from pathlib import Path

from fastapi import APIRouter, File, UploadFile

from app.api.files import _upload_dir
from app.core.config import settings
from app.core.errors import bad_request
from app.models import new_id

router = APIRouter(prefix="/uploads", tags=["辅助"])


SAFE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif", ".heic", ".heif"}


@router.post("/images")
async def upload_image(image: UploadFile = File(...)):
    data = await image.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise bad_request(f"图片超过 {settings.MAX_UPLOAD_MB}MB 限制（当前 {len(data) / 1024 / 1024:.1f}MB）")
    # 文件名只用安全 ASCII：避免中文/特殊字符文件名在反代层触发 400
    ext = Path(image.filename or "img").suffix.lower()
    if ext not in SAFE_EXTS:
        ext = ".jpg"
    name = f"img_{new_id()}{ext}"
    (_upload_dir() / name).write_bytes(data)
    return {"url": f"{settings.API_PREFIX}/files/image/{name}"}
