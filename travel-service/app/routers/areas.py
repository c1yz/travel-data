from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query

from ..database import fetch_all
from ..utils import count_total, offset_limit

router = APIRouter(prefix="/api/v1", tags=["areas"])


@router.get("/areas")
def list_areas(
    keyword: Annotated[
        str | None,
        Query(description="地区名称或全称关键字，例如：上海、杭州。"),
    ] = None,
    level: Annotated[
        int,
        Query(ge=1, le=3, description="地区层级：1=省级，2=地市级（默认），3=区县级。"),
    ] = 2,
    parent_id: Annotated[
        int | None,
        Query(alias="parentId", description="上级地区 ID，例如查某市下辖区县时传市级 areaId。"),
    ] = None,
    page_no: Annotated[int, Query(alias="pageNo", description="页码，从 1 开始。")] = 1,
    page_size: Annotated[
        int,
        Query(alias="pageSize", description="每页数量，默认 20，服务端最大限制 100。"),
    ] = 20,
):
    offset, limit = offset_limit(page_no, page_size)
    conditions = ["status_code = 'active'", "level = %s"]
    params: list[Any] = [level]
    if keyword:
        conditions.append("(area_name LIKE %s OR area_full_name LIKE %s)")
        like = f"%{keyword}%"
        params.extend([like, like])
    if parent_id is not None:
        conditions.append("parent_id = %s")
        params.append(parent_id)
    where_clause = " AND ".join(conditions)
    rows = fetch_all(
        f"""
        SELECT id, area_code, area_name, area_full_name, level, parent_id
        FROM areas
        WHERE {where_clause}
        ORDER BY id ASC
        LIMIT %s OFFSET %s
        """,
        tuple(params + [limit, offset]),
    )
    total = count_total(
        f"""
        SELECT COUNT(*) AS total
        FROM areas
        WHERE {where_clause}
        """,
        tuple(params),
    )
    return {
        "list": [
            {
                "areaId": row["id"],
                "areaCode": row["area_code"],
                "areaName": row["area_name"],
                "areaFullName": row["area_full_name"],
                "level": row["level"],
                "parentId": row["parent_id"],
            }
            for row in rows
        ],
        "pageNo": page_no,
        "pageSize": page_size,
        "total": total,
    }
