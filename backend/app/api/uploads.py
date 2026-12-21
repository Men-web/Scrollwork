"""辅助上传：/uploads/images（对话内嵌图片，D39；与 /files 区分）。"""
from pathlib import Path

from fastapi import APIRouter, File, UploadFile

from app.api.files import _upload_dir
from app.core.config import settings
from app.core.errors import bad_request
from app.models import new_id

router = APIRouter(prefix="/uploads", tags=["辅助"])


@router.post("/images")
async def upload_image(image: UploadFile = File(...)):
    data = await image.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise bad_request(f"图片超过 {settings.MAX_UPLOAD_MB}MB 限制")
    name = f"img_{new_id()}_{Path(image.filename or 'img').name}"
    (_upload_dir() / name).write_bytes(data)
    return {"url": f"{settings.API_PREFIX}/files/image/{name}"}
