import os
import secrets
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

SESSION_SECONDS = 8 * 3600
TRY_SECONDS = 15 * 60
MAX_WRONG_TRIES = 10
OPEN_PATHS = {"/login", "/health"}

now = time.monotonic
sessions = {}  # token -> (name, end time); a restart logs everyone out
wrong_tries = {}  # address -> times of recent wrong logins


def staff_logins() -> dict:
    """Read STAFF_LOGINS="asha:password1,ravi:password2". Without it, make one login with a random password."""
    pairs = [p.strip().partition(":") for p in os.getenv("STAFF_LOGINS", "").split(",")]
    logins = {name: password for name, _, password in pairs if name and password}
    if not logins:
        logins = {"staff": secrets.token_urlsafe(9)}
        print(f"Dashboard login for this run: staff / {logins['staff']} (set STAFF_LOGINS to choose your own)", flush=True)
    return logins


LOGINS = staff_logins()
router = APIRouter()


class Login(BaseModel):
    name: str
    password: str


def session_token(request: Request):
    """Return the token of the valid session that sent this request, or None."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    _, end = sessions.get(token, (None, 0))
    return token if scheme.lower() == "bearer" and now() < end else None


async def require_login(request: Request, call_next):
    """Refuse every request without a session, before any upload is read. New pages are covered too."""
    if request.url.path not in OPEN_PATHS and not session_token(request):
        return JSONResponse({"detail": "Log in first"}, 401)
    return await call_next(request)


@router.post("/login")
async def login(body: Login, request: Request):
    for address, times in list(wrong_tries.items()):
        wrong_tries[address] = [t for t in times if now() - t < TRY_SECONDS]
        if not wrong_tries[address]:
            del wrong_tries[address]
    address = request.client.host if request.client else ""
    if len(wrong_tries.get(address, [])) >= MAX_WRONG_TRIES:
        raise HTTPException(429, "Too many wrong tries. Wait 15 minutes.")

    expected = LOGINS.get(body.name, "")
    if not (secrets.compare_digest(body.password.encode(errors="replace"), expected.encode()) and expected):
        wrong_tries.setdefault(address, []).append(now())
        raise HTTPException(401, "Wrong name or password")

    for token, (_, end) in list(sessions.items()):
        if now() >= end:
            del sessions[token]
    token = secrets.token_urlsafe(32)
    sessions[token] = (body.name, now() + SESSION_SECONDS)
    return {"token": token, "name": body.name}


@router.post("/logout")
async def logout(request: Request):
    sessions.pop(session_token(request), None)
    return {"status": "ok"}
