"""FastAPI Router for Biller Catalog CRUD & Public SEO JSON-LD Discovery (/catalog, /sitemap.xml, /robots.txt)."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from src.core.config import get_settings
from src.core.decimal_utils import parse_strict_egp_input
from src.core.security import compute_sha256_hex
from src.infrastructure.database import get_db
from src.infrastructure.models import BillerModel, UserModel
from src.modules.accounts_wallet.infrastructure.auth_deps import (
    get_correlation_id,
    get_current_user,
    require_roles,
)
from src.modules.biller_catalog.application.catalog_service import BillerCatalogService

router = APIRouter(tags=["Biller Catalog & SEO Discovery"])
_service = BillerCatalogService()


class CreateBillerRequest(BaseModel):
    code: str
    name: str
    category: str
    protocol_type: str = "REST_JSON"
    endpoint_url: str
    active_api_version: str = "v1"
    service_code: str
    service_display_name: str
    required_input_fields: dict[str, Any]
    min_amount: Decimal = Decimal("5.00")
    max_amount: Decimal = Decimal("10000.00")

    @field_validator("min_amount", "max_amount", mode="before")
    @classmethod
    def _validate_amt(cls, v: Any) -> Decimal:
        return parse_strict_egp_input(v)


class UpdateBillerRequest(BaseModel):
    is_active: bool | None = None
    active_api_version: str | None = None
    endpoint_url: str | None = None
    name: str | None = None


@router.get("/catalog")
def get_public_seo_catalog(
    request: Request,
    if_none_match: str | None = Header(default=None, alias="If-None-Match"),
    db: Session = Depends(get_db),
) -> Response:
    base_url = str(request.base_url).rstrip("/") or get_settings().public_base_url
    payload = _service.build_seo_jsonld_catalog(db, base_url=base_url)
    serialized = json.dumps(payload, sort_keys=True).encode("utf-8")
    etag = f'"{compute_sha256_hex(serialized)[:16]}"'
    headers = {
        "ETag": etag,
        "Cache-Control": "public, max-age=300",
        "Link": f'<{base_url}/catalog>; rel="canonical"',
    }
    if if_none_match and if_none_match.strip() == etag:
        return Response(status_code=304, headers=headers)
    return JSONResponse(content=payload, headers=headers)


@router.get("/sitemap.xml")
def get_sitemap(request: Request) -> Response:
    base_url = str(request.base_url).rstrip("/") or get_settings().public_base_url
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"<url><loc>{base_url}/catalog</loc><changefreq>daily</changefreq></url>"
        f"<url><loc>{base_url}/docs</loc><changefreq>weekly</changefreq></url>"
        f"<url><loc>{base_url}/health</loc><changefreq>always</changefreq></url>"
        "</urlset>"
    )
    return Response(
        content=xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"}
    )


@router.get("/robots.txt")
def get_robots(request: Request) -> PlainTextResponse:
    base_url = str(request.base_url).rstrip("/") or get_settings().public_base_url
    body = (
        "User-agent: *\n"
        "Allow: /catalog\n"
        "Allow: /docs\n"
        "Disallow: /api/v1/\n"
        f"Sitemap: {base_url}/sitemap.xml\n"
    )
    return PlainTextResponse(content=body)


@router.get("/api/v1/billers")
def list_billers(
    _actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JSONResponse:
    billers = _service.list_active_billers(db)
    return JSONResponse(
        content={"count": len(billers), "billers": billers},
        headers={"Cache-Control": "private, max-age=60"},
    )


@router.get("/api/v1/admin/billers")
def admin_list_all_billers(
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    billers = list(
        db.scalars(
            select(BillerModel).options(joinedload(BillerModel.services)).order_by(BillerModel.code)
        ).unique()
    )
    return {"count": len(billers), "billers": [_service._serialize_biller(b) for b in billers]}


@router.post("/api/v1/admin/billers", status_code=201)
def create_biller(
    body: CreateBillerRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.create_biller(
        db,
        code=body.code,
        name=body.name,
        category=body.category,
        protocol_type=body.protocol_type,
        endpoint_url=body.endpoint_url,
        active_api_version=body.active_api_version,
        service_code=body.service_code,
        service_display_name=body.service_display_name,
        required_input_fields=body.required_input_fields,
        min_amount=body.min_amount,
        max_amount=body.max_amount,
        actor=actor,
        correlation_id=get_correlation_id(request),
    )


@router.patch("/api/v1/admin/billers/{code}")
def update_biller(
    code: str,
    body: UpdateBillerRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.update_biller(
        db,
        biller_code=code,
        updates=body.model_dump(exclude_unset=True),
        actor=actor,
        correlation_id=get_correlation_id(request),
    )
