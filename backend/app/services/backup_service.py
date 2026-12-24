"""备份归档（V2 阶段6，D30/D45/D46）。

口径：
- 手动触发，不做定时自动备份（D46；D30 的"定期"已被 D46 收窄为手动）。
- 服务器本地目录存快照文件（跟随部署迁移 D77），保留最近 N 份滚动覆盖（默认 10）。
- 快照 = 全业务表数据（会话/消息、记忆投喂状态、日记/收藏/账本、提示词/人设配置，
  即 Base.metadata 下全部表），打成 ZIP（manifest.json + data.json），可读回、可迁移。
- 恢复前自动先备份当前库（安全绳），避免误恢复丢历史；恢复按外键依赖顺序清库再导入。
- 与"投喂给记忆系统"是两件独立的事（D45），这里只动本地 SQLite 快照，不碰 prism。
"""
from __future__ import annotations

import json
import re
import shutil
import zipfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path, PurePosixPath

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError, bad_request
from app.db import Base, engine

# 快照 id 只允许安全字符，防路径穿越
_ID_RE = re.compile(r"^[A-Za-z0-9_\-]+$")
MANIFEST = "manifest.json"
DATA = "data.json"
FORMAT_VERSION = 1


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _dir() -> Path:
    d = settings.backup_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def _jsonable(value):
    """Decimal 等 → 可序列化标量（金额定点字符串，避免浮点误差）。"""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", "replace")
    return value


def _row_to_dict(row) -> dict:
    return {k: _jsonable(v) for k, v in dict(row).items()}


def _ordered_tables():
    """按外键依赖排序：父表在前（建表即此序），恢复时正向插入、反向删除。"""
    from app import models  # noqa: F401  确保全部表注册到 metadata

    return list(Base.metadata.sorted_tables)


def _safe_id(file_id: str) -> str:
    if not file_id or not _ID_RE.match(file_id):
        raise bad_request("备份 id 不合法")
    return file_id


def _zip_path(file_id: str) -> Path:
    return _dir() / f"backup_{_safe_id(file_id)}.zip"


def _read_archive(file_id: str) -> tuple[dict, dict[str, list[dict]]]:
    path = _zip_path(file_id)
    if not path.exists():
        raise ApiError(404, "NOT_FOUND", "备份不存在", {"id": file_id})
    try:
        with zipfile.ZipFile(path, "r") as zf:
            manifest = json.loads(zf.read(MANIFEST).decode("utf-8"))
            data = json.loads(zf.read(DATA).decode("utf-8"))
    except (zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise ApiError(500, "BACKUP_CORRUPT", "备份文件损坏或格式不符", {"id": file_id, "error": str(exc)})
    return manifest, data


# ---------- 写：创建快照 ----------
def create_backup(db: Session, *, note: str = "") -> dict:
    """导出全部业务表 → 打 ZIP → 滚动保留。返回本次备份元信息。"""
    tables = _ordered_tables()
    now = _now_iso()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_id = f"{stamp}_{datetime.now().microsecond:06d}"

    payload: dict[str, list[dict]] = {}
    counts: dict[str, int] = {}
    for table in tables:
        rows = [_row_to_dict(r) for r in db.execute(select(table)).mappings().all()]
        payload[table.name] = rows
        counts[table.name] = len(rows)

    manifest = {
        "format_version": FORMAT_VERSION,
        "app_version": settings.APP_VERSION,
        "created_at": now,
        "note": note,
        "table_counts": counts,
        "total_rows": sum(counts.values()),
    }

    # 图片附件一并打包（uploads/ 下全部文件，ZIP 内保持 uploads/<相对路径>）
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_paths = sorted(p for p in upload_dir.rglob("*") if p.is_file()) if upload_dir.is_dir() else []
    manifest["upload_files"] = len(upload_paths)
    manifest["upload_bytes"] = sum(p.stat().st_size for p in upload_paths)

    path = _zip_path(file_id)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
        zf.writestr(DATA, json.dumps(payload, ensure_ascii=False))
        for fp in upload_paths:
            zf.write(fp, arcname=f"uploads/{fp.relative_to(upload_dir).as_posix()}")

    _prune()
    return {
        "id": file_id,
        "file_name": path.name,
        "created_at": now,
        "note": note,
        "table_counts": counts,
        "total_rows": manifest["total_rows"],
        "upload_files": manifest["upload_files"],
        "size": path.stat().st_size,
    }


def _prune() -> None:
    """保留最近 N 份，超出删最旧（按文件名时间序）。"""
    zips = sorted(_dir().glob("backup_*.zip"))
    keep = max(1, settings.BACKUP_KEEP)
    for old in zips[:-keep]:
        old.unlink(missing_ok=True)


# ---------- 读：列表 / 详情 / 下载路径 ----------
def _meta_from_zip(path: Path) -> dict | None:
    try:
        with zipfile.ZipFile(path, "r") as zf:
            m = json.loads(zf.read(MANIFEST).decode("utf-8"))
    except (zipfile.BadZipFile, KeyError, ValueError):
        return None
    return {
        "id": path.stem[len("backup_"):],
        "file_name": path.name,
        "created_at": m.get("created_at"),
        "note": m.get("note", ""),
        "app_version": m.get("app_version"),
        "format_version": m.get("format_version"),
        "table_counts": m.get("table_counts", {}),
        "total_rows": m.get("total_rows", 0),
        "size": path.stat().st_size,
    }


def list_backups() -> dict:
    items = []
    for path in sorted(_dir().glob("backup_*.zip"), reverse=True):
        meta = _meta_from_zip(path)
        if meta:
            items.append(meta)
    return {
        "dir": str(settings.backup_dir),
        "keep": settings.BACKUP_KEEP,
        "count": len(items),
        "items": items,
    }


def backup_detail(file_id: str) -> dict:
    manifest, data = _read_archive(file_id)
    return {
        "id": file_id,
        "manifest": manifest,
        "preview": {t: len(rows) for t, rows in data.items()},
        "sample": data.get("sessions", [])[:5],  # 会话只读预览，证明可读回
    }


def download_path(file_id: str) -> Path:
    path = _zip_path(file_id)
    if not path.exists():
        raise ApiError(404, "NOT_FOUND", "备份不存在", {"id": file_id})
    return path


def delete_backup(file_id: str) -> dict:
    path = _zip_path(file_id)
    if not path.exists():
        raise ApiError(404, "NOT_FOUND", "备份不存在", {"id": file_id})
    path.unlink()
    return {"deleted": True, "id": file_id}


# ---------- 恢复 ----------
def restore_backup(db: Session, file_id: str) -> dict:
    """从快照恢复：先留安全绳快照，再清库按依赖序导入，并还原 uploads 图片。"""
    manifest, data = _read_archive(file_id)
    if manifest.get("format_version") != FORMAT_VERSION:
        raise bad_request("备份格式版本不兼容")

    safety = create_backup(db, note=f"恢复 {file_id} 前的自动快照")

    tables = _ordered_tables()
    names = {t.name for t in tables}
    unknown = set(data) - names
    if unknown:
        raise bad_request(f"备份含未知表：{', '.join(sorted(unknown))}")

    restored: dict[str, int] = {}
    restored_uploads = 0
    written_files: list[Path] = []
    upload_root = Path(settings.UPLOAD_DIR).resolve()
    try:
        # 反向删（子表先删），避免外键约束
        for table in reversed(tables):
            db.execute(delete(table))
            restored[table.name] = 0
        # 正向插（父表先插）
        for table in tables:
            rows = data.get(table.name, [])
            for row in rows:
                db.execute(table.insert(), row)
            restored[table.name] = len(rows)

        # 还原图片附件：覆盖同名文件、补齐缺失文件，不删除 uploads 中已有的其他文件
        upload_root.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(_zip_path(file_id), "r") as zf:
            for info in zf.infolist():
                if info.is_dir() or not info.filename.startswith("uploads/"):
                    continue
                rel = PurePosixPath(info.filename[len("uploads/"):])
                if not rel.parts or rel.is_absolute() or any(p in ("..", ".") for p in rel.parts):
                    continue
                target = (upload_root / Path(*rel.parts)).resolve()
                if upload_root not in target.parents:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists():
                    written_files.append(target)
                with zf.open(info) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                restored_uploads += 1

        db.commit()
    except Exception as exc:
        db.rollback()
        for fp in written_files:
            fp.unlink(missing_ok=True)
        raise ApiError(500, "RESTORE_FAILED", "恢复失败，已回滚", {"error": str(exc)})

    return {
        "restored": True,
        "from": file_id,
        "safety_backup": safety["id"],
        "table_counts": restored,
        "total_rows": sum(restored.values()),
        "restored_uploads": restored_uploads,
    }


def status() -> dict:
    return {
        "dir": str(settings.backup_dir),
        "keep": settings.BACKUP_KEEP,
        "trigger": "manual",  # D46：手动触发，不做定时
        "format": f"zip/{FORMAT_VERSION}",
    }
