"""Sessions: a signed, short-lived token in an HttpOnly, SameSite=Strict cookie.

Requests that change anything must also carry the header `X-LedgerWatch-Client: console`. A cross-site form or
image cannot set custom headers, so together with SameSite this closes off cross-site request forgery.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, Response, status

from .governance import PERSONAS, Persona, Role, Scope
from .settings import Settings

COOKIE = "lw_session"
CLIENT_HEADER = "X-LedgerWatch-Client"
ALGORITHM = "HS256"


def issue(response: Response, persona: Persona, settings: Settings) -> dt.datetime:
    expires = dt.datetime.now(dt.UTC) + dt.timedelta(hours=settings.session_hours)
    token = jwt.encode({"sub": persona.id, "role": persona.role.value, "exp": expires}, settings.secret_key, ALGORITHM)
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="strict",
        max_age=settings.session_hours * 3600,
        path="/",
    )
    return expires


def clear(response: Response, settings: Settings) -> None:
    response.delete_cookie(COOKIE, path="/", secure=settings.secure_cookies, httponly=True, samesite="strict")


def current_scope(request: Request) -> Scope:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue.")
    try:
        claims = jwt.decode(token, request.app.state.settings.secret_key, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your session has ended. Sign in again.") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue.") from exc
    persona = PERSONAS.get(claims.get("sub", ""))
    if persona is None or persona.role.value != claims.get("role"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue.")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and request.headers.get(CLIENT_HEADER) != "console":
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing {CLIENT_HEADER} header.")
    return Scope(persona)


def require_compliance(scope: Annotated[Scope, Depends(current_scope)]) -> Scope:
    if scope.role is not Role.COMPLIANCE:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only compliance officers can do this.")
    return scope
