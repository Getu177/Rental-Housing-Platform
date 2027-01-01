"""大学 API — 列出/搜索大学，供前端搜索栏使用"""
from typing import Optional

from fastapi import APIRouter, Query, Depends
from sqlalchemy import select, func, or_, exists
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session
from app.models.university import University

router = APIRouter()


def university_alias_matches(db: AsyncSession, query: str):
    """生产库的别名是数组，SQLite 测试库使用 JSON 数组。"""
    if db.get_bind().dialect.name == "sqlite":
        aliases = func.json_each(University.aliases).table_valued("value")
        return exists(select(1).select_from(aliases).where(aliases.c.value == query.strip().lower()))
    return University.aliases.any(func.lower(query.strip()))


@router.get("")
async def list_universities(
    q: Optional[str] = Query(None, description="搜索关键词（名称/缩写/别名）"),
    country: Optional[str] = Query(None, description="国家代码过滤（SG/GB/...）"),
    limit: int = Query(10, ge=1, le=50),
    university_id: int | None = Query(None, gt=0, description="精确定位学校，不受热门列表影响"),
    db: AsyncSession = Depends(get_db_session),
):
    """获取大学列表 — 支持搜索和过滤。

    前端搜索栏键入大学名 → 自动补全 → 选中后按坐标近距搜房。
    """
    stmt = select(
        University.id, University.name, University.name_cn,
        University.abbreviation, University.city, University.country,
        University.latitude, University.longitude,
        University.aliases,
    ).where(University.is_active.is_(True))

    if university_id is not None:
        stmt = stmt.where(University.id == university_id)

    if country:
        stmt = stmt.where(University.country == country.upper())

    if q and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                University.name.ilike(term),
                University.name_cn.ilike(term),
                University.abbreviation.ilike(term),
                # 别名数组 ANY 匹配
                university_alias_matches(db, q),
            )
        )

    stmt = stmt.order_by(
        University.is_hot.desc(),  # 热门大学排前面
        University.name.asc(),
    ).limit(limit)

    rows = await db.execute(stmt)

    return [
        {
            "id": r.id,
            "name": r.name,
            "name_cn": r.name_cn,
            "abbreviation": r.abbreviation,
            "city": r.city,
            "country": r.country,
            "latitude": float(r.latitude) if r.latitude is not None else None,
            "longitude": float(r.longitude) if r.longitude is not None else None,
        }
        for r in rows.all()
    ]
