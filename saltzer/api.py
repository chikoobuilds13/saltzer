import secrets
from pathlib import Path
from typing import Literal, Annotated
from fastapi import FastAPI, Depends, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .store import Conflict

Ref = Annotated[str, StringConstraints(pattern=r'^[A-Z0-9-]{1,32}$')]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5,
                                         max_length=400, pattern=r'^[ -~]+$')]


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    idem: Annotated[str, StringConstraints(pattern=r'^[a-zA-Z0-9_.-]{1,80}$')]
    ref: Ref
    revision: int = Field(ge=0, le=9223372036854775806)
    reason: Reason
    action: Literal["hold", "release", "refund", "deploy"]


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]


def create(register, agent, reviewer, supervisor=None):
    reviewers = (reviewer,) if supervisor is None else (reviewer, supervisor)
    if supervisor is not None and (supervisor in (agent, reviewer) or len(supervisor)<32 or not supervisor.isascii()):
        raise ValueError("Use a separate supervisor secret")
    if agent == reviewer or any(len(k) < 32 or not k.isascii() for k in (agent, reviewer)):
        raise ValueError("Use distinct random credentials with at least 32 ASCII characters.")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1","localhost"])

    def guard(*keys):
        def check(request: Request):
            raw = request.headers.get("authorization","").encode()
            if not any(secrets.compare_digest(raw, ("Bearer " + k).encode()) for k in keys):
                raise HTTPException(403, "Access denied")
        return [Depends(check)]

    @app.middleware("http")
    async def protect(request, call_next):
        response = await call_next(request)
        response.headers.update({
            "Cache-Control":"no-store", "Referrer-Policy":"no-referrer",
            "X-Content-Type-Options":"nosniff",
            "Content-Security-Policy":"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        })
        return response

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail":str(exc)}, status_code=409)

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail":"Unknown record or request."}, status_code=404)

    def role(request):
        if supervisor and secrets.compare_digest(request.headers["authorization"].encode(), ("Bearer "+supervisor).encode()):
            return "supervisor"
        return "reviewer"

    @app.get("/records/{ref}", dependencies=guard(agent, *reviewers))
    @app.get("/loads/{ref}", dependencies=guard(agent, *reviewers))
    def load(ref: str):
        return register.shipment(ref)

    @app.post("/requests", dependencies=guard(agent))
    def propose(body: Proposal):
        return register.propose(**body.model_dump())

    @app.get("/requests", dependencies=guard(*reviewers))
    def inbox(request: Request):
        return register.inbox() | {"role": role(request)}

    @app.get("/requests/{rid}", dependencies=guard(agent, *reviewers))
    def status(rid: str):
        return register.request(rid)

    @app.post("/requests/{rid}/decision", dependencies=guard(*reviewers))
    def decide(rid: str, body: Decision, request: Request):
        try:
            return register.decide(rid, body.decision, role(request))
        except PermissionError as exc:
            raise HTTPException(403, str(exc)) from exc

    @app.get("/")
    def index():
        return FileResponse(Path(__file__).with_name("index.html"))

    @app.get("/ui/{asset}")
    def assets(asset: Literal["desk.js", "style.css"]):
        return FileResponse(Path(__file__).with_name(asset))
    return app
