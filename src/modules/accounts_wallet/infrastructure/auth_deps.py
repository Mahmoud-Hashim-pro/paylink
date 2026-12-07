"""FastAPI JWT/RBAC security dependencies and immutable audit log helper."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.core.exceptions import AuthenticationError, AuthorizationError
from src.core.logging_config import correlation_id_ctx, scrub_sensitive_data
from src.core.security import decode_jwt_token
from src.infrastructure.database import get_db
from src.infrastructure.models import AuditLogModel, UserModel


def get_correlation_id(request: Request | None = None) -> str:
    if request is not None and hasattr(request.state, "correlation_id"):
        return str(request.state.correlation_id)
    return correlation_id_ctx.get() or str(uuid.uuid4())


def write_audit_log(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    actor_role: str,
    action_type: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    reason: str = "",
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
    correlation_id: str = "",
) -> AuditLogModel:
    """Persist an immutable scrubbed audit log row (FR-25 / ST-18 / ST-39)."""
    row = AuditLogModel(
        id=uuid.uuid4(),
        actor_id=actor_id,
        actor_role=actor_role,
        action_type=action_type,
        entity_type=entity_type,
        entity_id=entity_id,
        reason=reason,
        before_state=scrub_sensitive_data(before_state) if before_state is not None else None,
        after_state=scrub_sensitive_data(after_state) if after_state is not None else None,
        correlation_id=correlation_id or correlation_id_ctx.get() or str(uuid.uuid4()),
    )
    db.add(row)
    return row


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> UserModel:
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthenticationError("MISSING_TOKEN", "Authorization Bearer token is required.")

    raw_token = authorization.removeprefix("Bearer ").strip()
    settings = get_settings()
    claims = decode_jwt_token(raw_token, settings.jwt_secret_key, expected_type="access")
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except ValueError as exc:
        raise AuthenticationError("INVALID_TOKEN", "Invalid subject UUID in token.") from exc

    user = db.get(UserModel, user_id)
    if user is None:
        raise AuthenticationError("USER_NOT_FOUND", "Authenticated account no longer exists.")
    return user


def require_roles(*allowed_roles: str) -> Callable[..., UserModel]:
    """Strict RBAC guard that logs denied access attempts to immutable audit_logs."""
    allowed = frozenset(allowed_roles)

    def _dependency(
        request: Request,
        current_user: UserModel = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> UserModel:
        if current_user.role not in allowed:
            write_audit_log(
                db,
                actor_id=current_user.id,
                actor_role=current_user.role,
                action_type="SECURITY_RBAC_DENIED",
                entity_type="endpoint",
                entity_id=None,
                reason=f"Role '{current_user.role}' denied access to {request.method} {request.url.path}",
                correlation_id=get_correlation_id(request),
            )
            db.commit()
            raise AuthorizationError(
                "FORBIDDEN",
                f"Role '{current_user.role}' is not authorized to perform this action.",
            )
        return current_user

    return _dependency
