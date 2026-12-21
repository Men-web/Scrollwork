"""数据导入（仅日记）：Echo 备份 ZIP / 可话「我的动态」文件夹或 ZIP。

只读取结构并导入日记正文；不导入收藏、账本等其他表。
- Echo：ZIP 内 SQLite 的 diary_entries（跳过 deleted=1），图片缺失只导文字
- 可话：按时间行切分动态，[图片：xxx] 替换为 Markdown 内嵌图，图片落 uploads
重复导入用确定性 ID 去重（跳过已存在）。
"""
from __future__ import annotations

import hashlib
import io
import os
import re
import sqlite3
import tempfile
import uuid
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.files import _upload_dir
from app.core.config import settings
from app.core.errors import bad_request
from app.db import get_db
from app.models import Record

router = APIRouter(prefix="/import", tags=["导入"])

MAX_TOTAL = 200 * 1024 * 1024  # 解压/上传总量上限
IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif")

TS_RE = re.compile(r"^\s*(\d{4})年(\d{1,2})月(\d{1,2})日\s+(\d{1,2}):(\d{2}):(\d{2})\s*$")
IMG_MARK_RE = re.compile(
    r"\[[^\[\]\n]{0,16}?[：:]\s*([^\[\]\n]+?\.(?:jpe?g|png|webp|gif))\]", re.I
)
DAY_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def _det_id(key: str) -> str:
    return uuid.uuid5(uuid.NAMESPACE_URL, key).hex


def _norm_dt(s: str | None, day: str) -> str:
    s = (s or "").strip()
    if not s:
        return f"{day}T00:00:00"
    s = s.replace(" ", "T")
    if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", s):
        return s[:19]
    return f"{day}T00:00:00"


async def _collect_upload(files: list[UploadFile]) -> list[tuple[str, bytes]]:
    """统一把 ZIP 或文件夹多文件收成 [(basename, bytes)]。"""
    if not files:
        raise bad_request("请选择要导入的文件")
    out: list[tuple[str, bytes]] = []
    total = 0

    if len(files) == 1 and (files[0].filename or "").lower().endswith(".zip"):
        data = await files[0].read()
        if len(data) > MAX_TOTAL:
            raise bad_request("文件超过 200MB 限制")
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise bad_request("ZIP 文件无法解析")
        with zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
            if len(infos) > 5000:
                raise bad_request("压缩包内文件过多")
            for info in infos:
                base = Path(info.filename.replace("\\", "/")).name
                if not base or base.startswith("."):
                    continue
                if info.file_size > MAX_TOTAL:
                    raise bad_request("压缩包内单个文件过大")
                total += info.file_size
                if total > MAX_TOTAL:
                    raise bad_request("压缩包内容超过 200MB 限制")
                out.append((base, zf.read(info)))
        return out

    for f in files:
        base = Path((f.filename or "file").replace("\\", "/")).name
        data = await f.read()
        total += len(data)
        if total > MAX_TOTAL:
            raise bad_request("上传内容超过 200MB 限制")
        out.append((base, data))
    return out


# ---------------- Echo ----------------

def _parse_echo(blobs: list[tuple[str, bytes]]):
    raw = next((b for n, b in blobs if n.lower().endswith(".sqlite")), None)
    if raw is None:
        raise bad_request("ZIP 里没有找到 .sqlite 数据库")

    fd, tmp_path = tempfile.mkstemp(suffix=".sqlite")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        uri = "file:" + Path(tmp_path).as_posix() + "?mode=ro"
        con = sqlite3.connect(uri, uri=True)
        try:
            cur = con.cursor()
            cols = {r[1] for r in cur.execute("PRAGMA table_info(diary_entries)")}
            if not {"day", "text"} <= cols:
                raise bad_request("Echo 数据库缺少 diary_entries 表或字段不符")
            total = cur.execute("SELECT COUNT(*) FROM diary_entries").fetchone()[0]
            has_del = "deleted" in cols
            has_created = "created_at" in cols
            has_updated = "updated_at" in cols
            sel = ["id", "day", "text"]
            sel.append("deleted" if has_del else "0")
            sel.append("created_at" if has_created else "''")
            sel.append("updated_at" if has_updated else "''")
            rows = cur.execute(f"SELECT {', '.join(sel)} FROM diary_entries").fetchall()
        finally:
            con.close()
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass

    entries = []
    skipped_deleted = skipped_invalid = 0
    for raw_id, day, text, deleted, created_at, updated_at in rows:
        if has_del and int(deleted or 0) != 0:
            skipped_deleted += 1
            continue
        day = str(day or "").strip()
        text = str(text or "").strip()
        if not DAY_RE.match(day) or not text:
            skipped_invalid += 1
            continue
        entries.append({
            "id": _det_id(f"echo:diary:{raw_id}"),
            "day": day,
            "content": text,
            "created_at": _norm_dt(created_at, day),
            "updated_at": _norm_dt(updated_at, day),
            "raw_body": text,
        })
    return {
        "total": total,
        "entries": entries,
        "skipped_deleted": skipped_deleted,
        "skipped_empty": 0,
        "skipped_invalid": skipped_invalid,
    }


# ---------------- 可话 ----------------

def _parse_kuhua(blobs: list[tuple[str, bytes]]):
    txts = [(n, b) for n, b in blobs if n.lower().endswith(".txt") and not n.startswith("._")]
    if not txts:
        raise bad_request("没有找到可话导出的 .txt 文件")
    txts.sort(key=lambda x: x[0])

    entries = []
    skipped_empty = skipped_invalid = 0
    key_seen: dict[str, int] = {}

    for _name, data in txts:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = data.decode("gbk")
            except UnicodeDecodeError:
                skipped_invalid += 1
                continue
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

        cur = None
        buf: list[str] = []

        def flush():
            nonlocal skipped_empty, skipped_invalid
            if cur is None:
                return
            body = "\n".join(buf).strip()
            if not body:
                skipped_empty += 1
                return
            y, mo, d, hh, mm, ss = cur
            day = f"{y:04d}-{mo:02d}-{d:02d}"
            stamp = f"{day}T{hh:02d}:{mm:02d}:{ss:02d}"
            base_key = f"kuhua:{stamp}:{hashlib.sha1(body.encode('utf-8')).hexdigest()[:12]}"
            n = key_seen.get(base_key, 0)
            key_seen[base_key] = n + 1
            key = base_key if n == 0 else f"{base_key}#{n}"
            entries.append({
                "id": _det_id(key),
                "day": day,
                "content": body,
                "created_at": stamp,
                "updated_at": stamp,
                "raw_body": body,
            })

        for line in lines:
            m = TS_RE.match(line)
            if m:
                flush()
                y, mo, d, hh, mm, ss = (int(x) for x in m.groups())
                cur = (y, mo, d, hh, mm, ss)
                buf = []
            elif cur is not None:
                buf.append(line)
        flush()

    if not entries and not skipped_empty and not skipped_invalid:
        raise bad_request("没有识别到可话动态结构（缺少时间行）")

    images: dict[str, bytes] = {}
    images_ci: dict[str, tuple[str, bytes]] = {}
    for n, b in blobs:
        if Path(n).suffix.lower() in IMG_EXTS and not n.startswith("._"):
            images[n] = b
            images_ci.setdefault(n.lower(), (n, b))

    return {
        "total": len(entries) + skipped_empty + skipped_invalid,
        "entries": entries,
        "images": images,
        "images_ci": images_ci,
        "skipped_deleted": 0,
        "skipped_empty": skipped_empty,
        "skipped_invalid": skipped_invalid,
    }


def _render_kuhua(body: str, images, images_ci, write: bool):
    stats = {"markers": 0, "matched": 0, "missing": 0}
    saved: list[str] = []

    def repl(m):
        stats["markers"] += 1
        name = m.group(1).strip()
        data = images.get(name)
        if data is None:
            hit = images_ci.get(name.lower())
            if hit:
                name, data = hit
        if data is None:
            stats["missing"] += 1
            return ""
        stats["matched"] += 1
        digest = hashlib.sha1(data).hexdigest()[:16]
        ext = Path(name).suffix.lower() or ".jpg"
        if ext == ".jpeg":
            ext = ".jpg"
        fname = f"img_imp_{digest}{ext}"
        url = f"{settings.API_PREFIX}/files/image/{fname}"
        if write:
            p = _upload_dir() / fname
            if not p.exists():
                p.write_bytes(data)
                saved.append(fname)
        return f"![]({url})"

    new = IMG_MARK_RE.sub(repl, body)
    new = re.sub(r"\n{3,}", "\n\n", new).strip()
    return new, stats, saved


def _existing_ids(db: Session, ids: list[str]) -> set[str]:
    found: set[str] = set()
    for i in range(0, len(ids), 400):
        chunk = ids[i:i + 400]
        found.update(db.scalars(select(Record.id).where(Record.id.in_(chunk))).all())
    return found


@router.post("/run")
async def run_import(
    source: str = Form(...),
    dry_run: bool = Form(True),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    source = source.strip().lower()
    if source not in ("echo", "kuhua"):
        raise bad_request("不支持的导入来源")

    blobs = await _collect_upload(files)
    warnings: list[str] = []

    if source == "echo":
        parsed = _parse_echo(blobs)
        entries = parsed["entries"]
        images = images_ci = {}
        warnings.append("Echo 备份不含图片文件，只导入日记文字")
        warnings.append("只导入日记，收藏、账本等其他表已忽略")
        images_available = 0
    else:
        parsed = _parse_kuhua(blobs)
        entries = parsed["entries"]
        images = parsed["images"]
        images_ci = parsed["images_ci"]
        images_available = len(images)

    ids = [e["id"] for e in entries]
    existing = _existing_ids(db, ids)
    new_entries = [e for e in entries if e["id"] not in existing]
    for e in entries:
        e["is_new"] = e["id"] not in existing

    dates = [e["day"] for e in entries]
    marker_stats = {"markers": 0, "matched": 0, "missing": 0}
    images_saved: list[str] = []
    imported = 0

    if dry_run:
        if source == "kuhua":
            for e in entries:
                _, st, _ = _render_kuhua(e["raw_body"], images, images_ci, write=False)
                for k in marker_stats:
                    marker_stats[k] += st[k]
    else:
        for e in new_entries:
            content = e["raw_body"]
            if source == "kuhua":
                content, st, saved = _render_kuhua(e["raw_body"], images, images_ci, write=True)
                for k in marker_stats:
                    marker_stats[k] += st[k]
                images_saved.extend(saved)
            db.add(Record(
                id=e["id"],
                user_id=settings.DEFAULT_USER_ID,
                title=None,
                content=content,
                day=e["day"],
                created_at=e["created_at"],
                updated_at=e["updated_at"],
            ))
            imported += 1
        db.commit()

    if source == "kuhua" and dry_run:
        if marker_stats["missing"]:
            warnings.append(f"有 {marker_stats['missing']} 处图片引用找不到文件，将直接去掉")
        if images_available == 0:
            warnings.append("没有找到图片文件，只导入文字")

    return {
        "source": source,
        "dry_run": dry_run,
        "total": parsed["total"],
        "valid": len(entries),
        "skipped_deleted": parsed["skipped_deleted"],
        "skipped_empty": parsed["skipped_empty"],
        "skipped_invalid": parsed["skipped_invalid"],
        "existing": len(existing),
        "to_import": len(new_entries),
        "imported": 0 if dry_run else imported,
        "date_from": min(dates) if dates else None,
        "date_to": max(dates) if dates else None,
        "images_available": images_available,
        "image_markers": marker_stats["markers"],
        "images_matched": marker_stats["matched"],
        "images_missing": marker_stats["missing"],
        "images_saved": 0 if dry_run else len(set(images_saved)),
        "warnings": warnings,
    }
