"""收藏 /favorites + /favorite-tags（阶段3，D97/D121 多对多标签）。"""
import json

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import bad_request, conflict, not_found
from app.core.fuzzy import fuzzy_match
from app.db import get_db
from app.models import Favorite, FavoriteTag, FavoriteTagLink
from app.schemas.common import Paginated

router = APIRouter(tags=["收藏"])

KINDS = {"image", "link", "text", "file_view"}
ARCHIVE_TAG_NAME = "归档"


class FavoriteIn(BaseModel):
    kind: str
    content: str = ""  # image 多图时可为空，用 images
    images: list[str] = Field(default_factory=list)
    title: str | None = None
    tag_ids: list[str] = Field(default_factory=list)


class FavoritePatch(BaseModel):
    content: str | None = None
    images: list[str] | None = None
    title: str | None = None
    tag_ids: list[str] | None = None  # 整体替换


class TagIn(BaseModel):
    name: str = Field(min_length=1)


class TagOut(BaseModel):
    id: str
    name: str
    model_config = {"from_attributes": True}


class FavoriteOut(BaseModel):
    id: str
    kind: str
    content: str
    images: list[str] = Field(default_factory=list)
    title: str | None = None
    created_at: str
    tag_ids: list[str] = Field(default_factory=list)
    tags: list[TagOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


def _links_for(db: Session, fid: str) -> list[str]:
    return list(db.scalars(select(FavoriteTagLink.tag_id).where(FavoriteTagLink.favorite_id == fid)).all())


def _images_of(f: Favorite) -> list[str]:
    if f.images:
        try:
            parsed = json.loads(f.images)
            if isinstance(parsed, list):
                return [str(x) for x in parsed]
        except (ValueError, TypeError):
            pass
    # 旧版单图：content 就是图片 URL
    return [f.content] if f.kind == "image" and f.content else []


def _images_to_json(images: list[str]) -> str | None:
    return json.dumps(images, ensure_ascii=False) if images else None


def _out(db: Session, f: Favorite) -> FavoriteOut:
    tag_ids = _links_for(db, f.id)
    tags = []
    if tag_ids:
        tags = list(db.scalars(select(FavoriteTag).where(FavoriteTag.id.in_(tag_ids))).all())
    return FavoriteOut(
        id=f.id, kind=f.kind, content=f.content, images=_images_of(f), title=f.title,
        created_at=f.created_at, tag_ids=tag_ids,
        tags=[TagOut.model_validate(t) for t in tags],
    )


def _check_tags(db: Session, tag_ids: list[str]) -> None:
    if not tag_ids:
        return
    found = set(db.scalars(select(FavoriteTag.id).where(FavoriteTag.id.in_(tag_ids))).all())
    missing = set(tag_ids) - found
    if missing:
        raise bad_request("标签不存在", {"tag_ids": sorted(missing)})


def _replace_links(db: Session, fid: str, tag_ids: list[str]) -> None:
    db.query(FavoriteTagLink).filter(FavoriteTagLink.favorite_id == fid).delete()
    for tid in set(tag_ids):
        db.add(FavoriteTagLink(favorite_id=fid, tag_id=tid))


# ---------- tags ----------
def _ensure_archive_tag(db: Session) -> FavoriteTag:
    """固定「归档」标签：首次访问时自动创建，一直存在且不允许删除/改名。"""
    t = db.scalar(
        select(FavoriteTag).where(
            FavoriteTag.user_id == settings.DEFAULT_USER_ID,
            FavoriteTag.name == ARCHIVE_TAG_NAME,
        )
    )
    if not t:
        t = FavoriteTag(user_id=settings.DEFAULT_USER_ID, name=ARCHIVE_TAG_NAME)
        db.add(t)
        db.commit()
        db.refresh(t)
    return t


@router.get("/favorite-tags", response_model=list[TagOut])
def list_tags(db: Session = Depends(get_db)):
    _ensure_archive_tag(db)
    return list(db.scalars(select(FavoriteTag).where(FavoriteTag.user_id == settings.DEFAULT_USER_ID).order_by(FavoriteTag.name)).all())


@router.post("/favorite-tags", response_model=TagOut, status_code=201)
def create_tag(body: TagIn, db: Session = Depends(get_db)):
    exists = db.scalar(select(FavoriteTag).where(FavoriteTag.user_id == settings.DEFAULT_USER_ID, FavoriteTag.name == body.name))
    if exists:
        raise conflict("标签已存在", {"name": body.name})
    t = FavoriteTag(user_id=settings.DEFAULT_USER_ID, name=body.name)
    db.add(t)
    db.commit()
    db.refresh(t)
    return TagOut.model_validate(t)


@router.patch("/favorite-tags/{tid}", response_model=TagOut)
def patch_tag(tid: str, body: TagIn, db: Session = Depends(get_db)):
    t = db.get(FavoriteTag, tid)
    if not t or t.user_id != settings.DEFAULT_USER_ID:
        raise not_found("标签", tid)
    if t.name == ARCHIVE_TAG_NAME:
        raise bad_request("固定标签不能改名")
    dup = db.scalar(select(FavoriteTag).where(FavoriteTag.user_id == settings.DEFAULT_USER_ID, FavoriteTag.name == body.name, FavoriteTag.id != tid))
    if dup:
        raise conflict("标签已存在", {"name": body.name})
    t.name = body.name
    db.commit()
    db.refresh(t)
    return TagOut.model_validate(t)


@router.delete("/favorite-tags/{tid}", status_code=204)
def delete_tag(tid: str, db: Session = Depends(get_db)):
    t = db.get(FavoriteTag, tid)
    if not t or t.user_id != settings.DEFAULT_USER_ID:
        raise not_found("标签", tid)
    if t.name == ARCHIVE_TAG_NAME:
        raise bad_request("固定标签不能删除")
    db.query(FavoriteTagLink).filter(FavoriteTagLink.tag_id == tid).delete()
    db.delete(t)
    db.commit()


# ---------- favorites ----------
@router.get("/favorites", response_model=Paginated[FavoriteOut])
def list_favorites(
    tag_id: str | None = None,
    kind: str | None = None,
    archived: bool | None = None,
    q: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    kw = (q or '').strip()
    stmt = select(Favorite).where(Favorite.user_id == settings.DEFAULT_USER_ID)
    if kind:
        stmt = stmt.where(Favorite.kind == kind)
    if archived is not None:
        archived_ids = select(FavoriteTagLink.favorite_id).where(
            FavoriteTagLink.tag_id == _ensure_archive_tag(db).id
        )
        stmt = stmt.where(Favorite.id.in_(archived_ids) if archived else Favorite.id.notin_(archived_ids))
    if tag_id:
        stmt = stmt.where(Favorite.id.in_(select(FavoriteTagLink.favorite_id).where(FavoriteTagLink.tag_id == tag_id)))
    order = stmt.order_by(Favorite.created_at.desc())
    if kw:
        # 图片收藏的 content 是图片地址，不当文字搜索；仍可按标题命中
        rows = [f for f in db.scalars(order).all()
                if fuzzy_match((f.title or '') if f.kind == 'image' else ((f.title or '') + '\n' + (f.content or '')), kw)]
        total = len(rows)
        rows = rows[offset:offset + limit]
    else:
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(order.limit(limit).offset(offset)).all()
    return Paginated(items=[_out(db, f) for f in rows], total=total, limit=limit, offset=offset)


@router.post("/favorites", response_model=FavoriteOut, status_code=201)
def create_favorite(body: FavoriteIn, db: Session = Depends(get_db)):
    if body.kind not in KINDS:
        raise bad_request("kind 非法", {"kind": body.kind})
    _check_tags(db, body.tag_ids)
    content = body.content
    images_json = _images_to_json(body.images)
    if body.kind == "image" and body.images:
        content = content or body.images[0]  # 兼容旧版：content 仍是首图
    f = Favorite(user_id=settings.DEFAULT_USER_ID, kind=body.kind, content=content,
                 images=images_json, title=body.title)
    db.add(f)
    db.flush()
    _replace_links(db, f.id, body.tag_ids)
    db.commit()
    db.refresh(f)
    return _out(db, f)


@router.get("/favorites/{fid}", response_model=FavoriteOut)
def get_favorite(fid: str, db: Session = Depends(get_db)):
    f = db.get(Favorite, fid)
    if not f or f.user_id != settings.DEFAULT_USER_ID:
        raise not_found("收藏", fid)
    return _out(db, f)


@router.patch("/favorites/{fid}", response_model=FavoriteOut)
def patch_favorite(fid: str, body: FavoritePatch, db: Session = Depends(get_db)):
    f = db.get(Favorite, fid)
    if not f or f.user_id != settings.DEFAULT_USER_ID:
        raise not_found("收藏", fid)
    if body.tag_ids is not None:
        _check_tags(db, body.tag_ids)
        _replace_links(db, fid, body.tag_ids)
    if body.title is not None:
        f.title = body.title
    if body.content is not None:
        f.content = body.content
    if body.images is not None:
        f.images = _images_to_json(body.images)
        if f.kind == "image" and body.images:
            f.content = body.images[0]  # 兼容旧版首图
    db.commit()
    db.refresh(f)
    return _out(db, f)


@router.delete("/favorites/{fid}", status_code=204)
def delete_favorite(fid: str, db: Session = Depends(get_db)):
    f = db.get(Favorite, fid)
    if not f or f.user_id != settings.DEFAULT_USER_ID:
        raise not_found("收藏", fid)
    db.query(FavoriteTagLink).filter(FavoriteTagLink.favorite_id == fid).delete()
    db.delete(f)
    db.commit()
