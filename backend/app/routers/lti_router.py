"""LTI 1.3 endpoints (app/lti.py).

GET|POST /lti/login    OIDC login initiation, called by the platform
POST     /lti/launch   the platform posts the signed id_token here; signs the learner in
GET      /lti/jwks     this tool's public keys
GET      /lti/config   the URLs to enter when registering the tool on a platform
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from .. import lti
from ..auth import create_access_token, set_auth_cookie
from ..db import get_db
from ..ratelimit import limiter
from ..settings import settings

router = APIRouter(prefix="/lti", tags=["lti"])
log = logging.getLogger(__name__)

STATE_COOKIE = "alt_lti_state"


def _tool_url(request: Request) -> str:
    return (settings.LTI_TOOL_URL or str(request.base_url)).rstrip("/")


def _frontend_url() -> str:
    return (settings.LTI_FRONTEND_URL or settings.allowed_origins_list[0]).rstrip("/")


async def _params(request: Request) -> dict[str, str]:
    """Login parameters come as a query string (GET) or a form (POST)."""
    data = dict(request.query_params)
    if request.method == "POST":
        form = await request.form()
        data.update({k: v for k, v in form.items() if isinstance(v, str)})
    return data


@router.api_route("/login", methods=["GET", "POST"])
@limiter.limit("60/minute")
async def login(request: Request, db: Session = Depends(get_db)):
    p = await _params(request)
    for required in ("iss", "login_hint", "target_link_uri"):
        if not p.get(required):
            raise HTTPException(status_code=400, detail=f"Missing {required}")
    try:
        platform = lti.find_platform(db, p["iss"], p.get("client_id"))
    except lti.LtiError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    dep = p.get("lti_deployment_id")
    if dep and dep not in platform.deployment_ids:
        raise HTTPException(status_code=400, detail="This deployment of the tool is not registered")
    launch = lti.begin_login(db, platform)
    db.commit()
    url = lti.auth_request_url(platform, launch, f"{_tool_url(request)}/lti/launch", p["login_hint"],
                               p.get("lti_message_hint"))
    resp = RedirectResponse(url, status_code=302)
    # SameSite=None: the platform posts the launch back cross-site. Browsers treat
    # localhost as secure, so Secure works in development too.
    resp.set_cookie(STATE_COOKIE, launch.state, max_age=lti.STATE_TTL_S, httponly=True, secure=True,
                    samesite="none", path="/lti")
    return resp


@router.post("/launch")
@limiter.limit("60/minute")
async def launch(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    id_token, state = form.get("id_token"), form.get("state")
    if not isinstance(id_token, str) or not isinstance(state, str) or not id_token or not state:
        raise HTTPException(status_code=400, detail="Missing id_token or state")
    try:
        verified = lti.verify_launch(db, state=state, id_token=id_token,
                                     cookie_state=request.cookies.get(STATE_COOKIE))
    except lti.LtiError as e:
        db.commit()  # keep the state spent
        log.info("lti launch refused", extra={"reason": str(e)})
        raise HTTPException(status_code=401, detail=str(e)) from e
    user = lti.link_user(db, verified)
    db.commit()
    log.info("lti launch", extra={"platform_id": verified.platform.id, "role": user.role})
    resp = RedirectResponse(f"{_frontend_url()}/", status_code=303)
    set_auth_cookie(resp, create_access_token({"sub": user.id}))
    resp.delete_cookie(STATE_COOKIE, path="/lti", secure=True, httponly=True, samesite="none")
    return resp


@router.get("/jwks")
def jwks():
    return lti.tool_jwks()


@router.get("/config")
def config(request: Request):
    base = _tool_url(request)
    return {
        "login_url": f"{base}/lti/login",
        "redirect_uri": f"{base}/lti/launch",
        "target_link_uri": f"{base}/lti/launch",
        "jwks_url": f"{base}/lti/jwks",
        "message_types": [lti.MESSAGE_TYPE],
    }
