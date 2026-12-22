"""Sign in as a demo persona, see who you are, sign out."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from .. import auth
from ..governance import PERSONAS, Persona

router = APIRouter(prefix="/api", tags=["session"])


class PersonaOut(BaseModel):
    id: str
    name: str
    title: str
    role: str
    region: str | None
    sees_personal_data: bool
    can_decide_escalations: bool

    @classmethod
    def of(cls, p: Persona) -> PersonaOut:
        compliance = p.role.value == "compliance"
        return cls(
            id=p.id,
            name=p.name,
            title=p.title,
            role=p.role.value,
            region=p.region,
            sees_personal_data=compliance,
            can_decide_escalations=compliance,
        )


class SignIn(BaseModel):
    persona_id: str


class SessionOut(BaseModel):
    persona: PersonaOut | None = Field(description="Null when no one is signed in")
    expires_at: dt.datetime | None = None


@router.get("/personas", response_model=list[PersonaOut], summary="Demo personas you can sign in as")
def personas() -> list[PersonaOut]:
    return [PersonaOut.of(p) for p in PERSONAS.values()]


@router.post("/session", response_model=SessionOut, summary="Sign in")
def sign_in(body: SignIn, request: Request, response: Response) -> SessionOut:
    persona = PERSONAS.get(body.persona_id)
    if persona is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such person.")
    expires = auth.issue(response, persona, request.app.state.settings)
    return SessionOut(persona=PersonaOut.of(persona), expires_at=expires)


@router.get("/session", response_model=SessionOut, summary="Who is signed in, if anyone")
def who(request: Request) -> SessionOut:
    # Answers "no one" with 200: asking whether you are signed in is not an error.
    try:
        scope = auth.current_scope(request)
    except HTTPException:
        return SessionOut(persona=None)
    return SessionOut(persona=PersonaOut.of(scope.persona))


@router.delete("/session", status_code=204, summary="Sign out")
def sign_out(request: Request, response: Response) -> Response:
    auth.clear(response, request.app.state.settings)
    response.status_code = 204
    return response
