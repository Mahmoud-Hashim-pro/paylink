"""FastAPI Router for Biller Catalog CRUD & Public SEO JSON-LD Discovery (/catalog, /sitemap.xml, /robots.txt)."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field, field_validator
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
    code: str = Field(..., examples=["GASCO"])
    name: str = Field(..., examples=["GasCo Natural Gas"])
    category: str = Field(..., examples=["GAS"])
    protocol_type: str = Field(default="REST_JSON", examples=["REST_JSON"])
    endpoint_url: str = Field(..., examples=["http://mock-billers:8001/gasco"])
    active_api_version: str = Field(default="v1", examples=["v1"])
    service_code: str = Field(..., examples=["GASCO_BILL"])
    service_display_name: str = Field(..., examples=["Monthly Gas Meter Bill"])
    required_input_fields: dict[str, Any] = Field(
        ...,
        examples=[{"meter_number": {"type": "string", "pattern": "^[0-9]{10}$"}}],
    )
    min_amount: Decimal = Field(default=Decimal("5.00"), examples=["5.00"])
    max_amount: Decimal = Field(default=Decimal("10000.00"), examples=["10000.00"])

    @field_validator("min_amount", "max_amount", mode="before")
    @classmethod
    def _validate_amt(cls, v: Any) -> Decimal:
        return parse_strict_egp_input(v)


class UpdateBillerRequest(BaseModel):
    is_active: bool | None = Field(default=None, examples=[True])
    active_api_version: str | None = Field(default=None, examples=["v2"])
    endpoint_url: str | None = Field(default=None, examples=["http://mock-billers:8001/electroco"])
    name: str | None = Field(default=None, examples=["ElectroCo Electricity"])


@router.get(
    "/catalog",
    summary="Public SEO JSON-LD Utility Biller Catalog (with ETag Caching)",
    responses={
        200: {
            "description": "Valid `schema.org/PaymentService` JSON-LD payload listing active billers.",
            "content": {
                "application/json": {
                    "example": {
                        "@context": "https://schema.org",
                        "@type": "PaymentService",
                        "name": "PayLink Egypt Utility Bill-Payment Catalog",
                        "currenciesAccepted": "EGP",
                        "billers": [
                            {
                                "code": "ELECTROCO",
                                "name": "ElectroCo Electricity",
                                "category": "ELECTRICITY",
                                "protocol_type": "REST_JSON",
                                "active_api_version": "v1",
                                "is_active": True,
                            }
                        ],
                    }
                }
            },
        },
        304: {"description": "Not Modified — client `If-None-Match` ETag matches current catalog."},
    },
)
def get_public_seo_catalog(
    request: Request,
    if_none_match: str | None = Header(default=None, alias="If-None-Match"),
    db: Session = Depends(get_db),
) -> Response:
    """Returns PayLink's public `schema.org/PaymentService` JSON-LD discovery catalog with `ETag`
    and `Cache-Control: public, max-age=300` headers (US-39).

    **Read-only (`GET`):** Powers the public biller cards on the Landing Page. No login needed.
    """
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


@router.get(
    "/sitemap.xml",
    summary="Public XML Sitemap for Search Crawlers",
    responses={
        200: {
            "description": "Standard XML sitemap listing public discovery routes.",
            "content": {
                "application/xml": {
                    "example": '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>http://localhost:8000/catalog</loc></url></urlset>'
                }
            },
        }
    },
)
def get_sitemap(request: Request) -> Response:
    """Generates a standard XML sitemap exposing only public discovery URLs (`/catalog`, `/docs`,
    `/health`). **Read-only (`GET`).**"""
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


@router.get(
    "/robots.txt",
    summary="Crawler Policy (Blocks Private /api/v1/* Routes)",
    responses={
        200: {
            "description": "Plain-text crawler policy allowing /catalog & /docs while disallowing /api/v1/.",
            "content": {
                "text/plain": {
                    "example": "User-agent: *\nAllow: /catalog\nAllow: /docs\nDisallow: /api/v1/\nSitemap: http://localhost:8000/sitemap.xml\n"
                }
            },
        }
    },
)
def get_robots(request: Request) -> PlainTextResponse:
    """Instructs search engines to index `/catalog` and `/docs` while disallowing all private
    `/api/v1/` transactional routes. **Read-only (`GET`).**"""
    base_url = str(request.base_url).rstrip("/") or get_settings().public_base_url
    body = (
        "User-agent: *\n"
        "Allow: /catalog\n"
        "Allow: /docs\n"
        "Disallow: /api/v1/\n"
        f"Sitemap: {base_url}/sitemap.xml\n"
    )
    return PlainTextResponse(content=body)


@router.get(
    "/api/v1/billers",
    summary="List Active Utility Billers & Input Validation Schemas",
    responses={
        200: {
            "description": "Active utility billers with customer input validation schemas and EGP limits.",
            "content": {
                "application/json": {
                    "example": {
                        "count": 4,
                        "billers": [
                            {
                                "code": "ELECTROCO",
                                "name": "ElectroCo Electricity",
                                "category": "ELECTRICITY",
                                "protocol_type": "REST_JSON",
                                "active_api_version": "v1",
                                "is_active": True,
                            }
                        ],
                    }
                }
            },
        }
    },
)
def list_billers(
    _actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Returns all currently active billers along with their required customer input regex schemas
    and min/max EGP bounds for authenticated users. **Read-only (`GET`).**"""
    billers = _service.list_active_billers(db)
    return JSONResponse(
        content={"count": len(billers), "billers": billers},
        headers={"Cache-Control": "private, max-age=60"},
    )


@router.get(
    "/api/v1/admin/billers",
    summary="Admin: List All Billers (Active & Disabled)",
    responses={
        200: {
            "description": "Full biller registry including disabled billers and active protocol versions.",
            "content": {
                "application/json": {
                    "example": {
                        "count": 4,
                        "billers": [
                            {
                                "code": "ELECTROCO",
                                "name": "ElectroCo Electricity",
                                "category": "ELECTRICITY",
                                "active_api_version": "v2",
                                "is_active": True,
                            }
                        ],
                    }
                }
            },
        }
    },
)
def admin_list_all_billers(
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Lists every configured utility biller including disabled ones and their active API version
    (`v1` or `v2`). **Required role:** `ADMIN`. **Read-only (`GET`).**"""
    billers = list(
        db.scalars(
            select(BillerModel).options(joinedload(BillerModel.services)).order_by(BillerModel.code)
        ).unique()
    )
    return {"count": len(billers), "billers": [_service._serialize_biller(b) for b in billers]}


@router.post(
    "/api/v1/admin/billers",
    status_code=201,
    summary="Admin: Onboard a New Utility Biller at Runtime (HC #8)",
    responses={
        201: {
            "description": "Biller onboarded at runtime with zero code changes or restart.",
            "content": {
                "application/json": {
                    "example": {
                        "code": "GASCO",
                        "name": "GasCo Natural Gas",
                        "category": "GAS",
                        "protocol_type": "REST_JSON",
                        "active_api_version": "v1",
                        "is_active": True,
                    }
                }
            },
        }
    },
)
def create_biller(
    body: CreateBillerRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Adds a brand-new utility biller, service definition, and default fee rule without
    restarting the server (FR-6 / Hard Case #8).

    **Required role:** `ADMIN`. **Live site impact:** Immediately appears in `/catalog` and the
    Customer Bill Payment Studio.
    """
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


@router.patch(
    "/api/v1/admin/billers/{code}",
    summary="Admin: Toggle Biller Active Status or Switch ElectroCo v1 <-> v2",
    responses={
        200: {
            "description": "Updated biller configuration with audit trail recorded.",
            "content": {
                "application/json": {
                    "example": {
                        "code": "ELECTROCO",
                        "name": "ElectroCo Electricity",
                        "active_api_version": "v2",
                        "is_active": True,
                    }
                }
            },
        }
    },
)
def update_biller(
    code: str,
    body: UpdateBillerRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Updates a biller's `is_active` flag, display `name`, `endpoint_url`, or `active_api_version`
    (e.g., flip `ELECTROCO` between `v1` and HMAC-signed piaster `v2`) and logs the before/after
    diff to `audit_logs`.

    **Required role:** `ADMIN`. **Live site impact:** Takes effect on the very next bill inquiry or
    payment in the web portal.
    """
    return _service.update_biller(
        db,
        biller_code=code,
        updates=body.model_dump(exclude_unset=True),
        actor=actor,
        correlation_id=get_correlation_id(request),
    )
