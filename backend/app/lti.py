"""LTI 1.3 launches, so the tutor can run inside Canvas, Moodle or any other LTI 1.3 platform.

An admin registers each platform (``python -m app.cli lti-add-platform``): its issuer, the
client id it gave this tool, the deployment ids allowed to launch it, its OIDC auth URL and
its JWKS URL. A launch is then the standard OIDC third-party-initiated login:

1. The platform calls ``/lti/login`` (iss, login_hint, ...). We create a one-time ``state``
   and ``nonce`` (``LtiLaunch``, valid for 10 minutes), set the state in a cookie, and
   redirect the browser to the platform's auth URL.
2. The platform posts a signed ``id_token`` and the ``state`` to ``/lti/launch``. We check
   the state (unused, unexpired, same browser), verify the token's RS256 signature with the
   platform's published key, its issuer, audience, expiry and nonce, and the LTI claims
   (version 1.3.0, a resource-link launch, a registered deployment).
3. The platform user (issuer + ``sub``) is linked to a local account, created on first
   launch. Platform emails are never used to match existing accounts, so an LMS can't
   sign in as someone who registered here directly. Instructor-type LMS roles map to
   ``instructor``, everything else to ``student``; LTI never grants researcher or admin.

The learner then lands in the tutor signed in, and the usual consent screen applies:
launching from an LMS is not consent to the study.
"""

import hashlib
import hmac
import json
import secrets
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import crud, models
from .auth import hash_password
from .settings import settings

STATE_TTL_S = 600
LEEWAY_S = 60
JWKS_TTL_S = 600
JWKS_REFETCH_MIN_S = 30  # an unknown kid refetches the keys, at most this often
JWKS_MAX_BYTES = 1_000_000

CLAIM = "https://purl.imsglobal.org/spec/lti/claim/"
MESSAGE_TYPE = "LtiResourceLinkRequest"
VERSION = "1.3.0"
# LIS role URIs (institution and context) that make a launcher an instructor here.
INSTRUCTOR_ROLES = {
    "http://purl.imsglobal.org/vocab/lis/v2/membership#Instructor",
    "http://purl.imsglobal.org/vocab/lis/v2/membership#ContentDeveloper",
    "http://purl.imsglobal.org/vocab/lis/v2/membership/Instructor#TeachingAssistant",
    "http://purl.imsglobal.org/vocab/lis/v2/membership#Administrator",
    "http://purl.imsglobal.org/vocab/lis/v2/institution/person#Instructor",
    "http://purl.imsglobal.org/vocab/lis/v2/institution/person#Faculty",
    "http://purl.imsglobal.org/vocab/lis/v2/institution/person#Administrator",
}
LTI_EMAIL_DOMAIN = "lti.invalid"  # local accounts made by a launch; never deliverable

_now = time.time  # tests move the clock


class LtiError(Exception):
    """A login or launch we refuse. The message is safe to show."""


# --- platforms -----------------------------------------------------------------------------


def add_platform(db: Session, *, name: str, issuer: str, client_id: str, deployment_ids: list[str],
                 auth_login_url: str, jwks_url: str) -> models.LtiPlatform:
    for url in (auth_login_url, jwks_url):
        if not url.startswith(("https://", "http://localhost")):
            raise ValueError(f"{url} must be https")
    if not deployment_ids:
        raise ValueError("at least one deployment id is required")
    p = models.LtiPlatform(name=name, issuer=issuer, client_id=client_id, deployment_ids=list(deployment_ids),
                           auth_login_url=auth_login_url, jwks_url=jwks_url)
    db.add(p)
    db.flush()
    return p


def find_platform(db: Session, issuer: str, client_id: str | None = None) -> models.LtiPlatform:
    q = select(models.LtiPlatform).where(models.LtiPlatform.issuer == issuer)
    if client_id:
        q = q.where(models.LtiPlatform.client_id == client_id)
    found = db.execute(q).scalars().all()
    if not found:
        raise LtiError("This platform is not registered with the tutor")
    if len(found) > 1:
        raise LtiError("Several registrations match this platform; it must send client_id")
    return found[0]


# --- step 1: login initiation ----------------------------------------------------------------


def begin_login(db: Session, platform: models.LtiPlatform) -> models.LtiLaunch:
    launch = models.LtiLaunch(state=secrets.token_urlsafe(32), nonce=secrets.token_urlsafe(32),
                              platform_id=platform.id, expires_ms=int((_now() + STATE_TTL_S) * 1000), used=False)
    db.add(launch)
    db.flush()
    return launch


def auth_request_url(platform: models.LtiPlatform, launch: models.LtiLaunch, redirect_uri: str, login_hint: str,
                     message_hint: str | None) -> str:
    params = {
        "scope": "openid",
        "response_type": "id_token",
        "response_mode": "form_post",
        "prompt": "none",
        "client_id": platform.client_id,
        "redirect_uri": redirect_uri,
        "login_hint": login_hint,
        "state": launch.state,
        "nonce": launch.nonce,
    }
    if message_hint:
        params["lti_message_hint"] = message_hint
    sep = "&" if "?" in platform.auth_login_url else "?"
    return f"{platform.auth_login_url}{sep}{urlencode(params)}"


# --- platform keys ------------------------------------------------------------------------------


def fetch_jwks(url: str) -> dict:
    """GET a JWKS document. Tests replace this."""
    if not url.startswith(("https://", "http://localhost")):
        raise LtiError("The platform's key URL must be https")
    req = urllib.request.Request(url, headers={"Accept": "application/json"})  # noqa: S310 - scheme checked
    with urllib.request.urlopen(req, timeout=5) as resp:  # noqa: S310 - registered https URL
        body = resp.read(JWKS_MAX_BYTES + 1)
    if len(body) > JWKS_MAX_BYTES:
        raise LtiError("The platform's key set is too large")
    return json.loads(body)


_jwks_cache: dict[str, tuple[float, jwt.PyJWKSet]] = {}


def _key_set(url: str, refresh: bool = False) -> jwt.PyJWKSet:
    cached = _jwks_cache.get(url)
    now = _now()
    stale = cached is None or now - cached[0] > JWKS_TTL_S
    if refresh and cached is not None and now - cached[0] < JWKS_REFETCH_MIN_S:
        return cached[1]
    if stale or refresh:
        try:
            keys = jwt.PyJWKSet.from_dict(fetch_jwks(url))
        except LtiError:
            raise
        except Exception as e:
            if cached is not None:
                return cached[1]  # keep using the last good keys if the platform is briefly down
            raise LtiError("Could not fetch the platform's signing keys") from e
        _jwks_cache[url] = (now, keys)
        return keys
    assert cached is not None
    return cached[1]


def signing_key(platform: models.LtiPlatform, kid: str | None) -> Any:
    for refresh in (False, True):
        keys = _key_set(platform.jwks_url, refresh=refresh)
        matches = [k for k in keys.keys if (kid is None or k.key_id == kid) and k.key_type == "RSA"]
        if len(matches) == 1 or (matches and kid is not None):
            return matches[0].key
    raise LtiError("The launch was signed with a key the platform doesn't publish")


# --- step 2: launch ---------------------------------------------------------------------------


@dataclass
class Launch:
    platform: models.LtiPlatform
    claims: dict


def verify_launch(db: Session, *, state: str, id_token: str, cookie_state: str | None) -> Launch:
    launch = db.get(models.LtiLaunch, state) if state else None
    if launch is None or launch.used:
        raise LtiError("This launch link has expired or was already used; launch the tool again")
    # Spend the state before checking anything else, so a replay fails whatever happens next.
    launch.used = True
    db.flush()
    if launch.expires_ms < _now() * 1000:
        raise LtiError("This launch link has expired; launch the tool again")
    if settings.LTI_STATE_COOKIE and not (cookie_state and hmac.compare_digest(cookie_state, state)):
        raise LtiError("This launch started in a different browser; launch the tool again")
    platform = db.get(models.LtiPlatform, launch.platform_id)
    assert platform is not None

    try:
        header = jwt.get_unverified_header(id_token)
    except jwt.InvalidTokenError as e:
        raise LtiError("The launch token is malformed") from e
    if header.get("alg") != "RS256":
        raise LtiError("The launch token must be signed with RS256")
    key = signing_key(platform, header.get("kid"))
    try:
        claims = jwt.decode(
            id_token, key, algorithms=["RS256"], audience=platform.client_id, issuer=platform.issuer,
            leeway=LEEWAY_S, options={"require": ["exp", "iat", "iss", "aud", "sub", "nonce"]},
        )
    except jwt.InvalidTokenError as e:
        raise LtiError(f"The launch token is not valid: {e}") from e

    aud = claims["aud"]
    if isinstance(aud, list) and len(aud) > 1 and claims.get("azp") != platform.client_id:
        raise LtiError("The launch token is meant for another tool")
    if not hmac.compare_digest(str(claims["nonce"]), launch.nonce):
        raise LtiError("The launch token doesn't match this login")
    if claims.get(CLAIM + "version") != VERSION:
        raise LtiError("Only LTI 1.3 launches are supported")
    if claims.get(CLAIM + "message_type") != MESSAGE_TYPE:
        raise LtiError("Only resource-link launches are supported")
    if claims.get(CLAIM + "deployment_id") not in platform.deployment_ids:
        raise LtiError("This deployment of the tool is not registered")
    link = claims.get(CLAIM + "resource_link")
    if not isinstance(link, dict) or not link.get("id"):
        raise LtiError("The launch has no resource link")
    if not str(claims["sub"]).strip():
        raise LtiError("Anonymous launches are not supported")
    return Launch(platform=platform, claims=claims)


# --- step 3: accounts ---------------------------------------------------------------------------


def role_for(roles: object) -> str:
    """``instructor`` for instructor-type LMS roles, else ``student``."""
    if isinstance(roles, list) and any(r in INSTRUCTOR_ROLES for r in roles if isinstance(r, str)):
        return "instructor"
    return "student"


def _display_name(claims: dict) -> str:
    for key in ("name", "given_name"):
        v = claims.get(key)
        if isinstance(v, str) and v.strip():
            return v.strip()[:100]
    return "Learner"


def link_user(db: Session, launch: Launch) -> models.User:
    """The local account for this platform user, created on first launch."""
    platform, claims = launch.platform, launch.claims
    sub = str(claims["sub"])
    identity = db.execute(select(models.LtiIdentity).where(
        models.LtiIdentity.platform_id == platform.id, models.LtiIdentity.sub == sub)).scalar_one_or_none()
    if identity is not None:
        user = db.get(models.User, identity.user_id)
        assert user is not None
    else:
        digest = hashlib.sha256(f"{platform.issuer}\n{platform.client_id}\n{sub}".encode()).hexdigest()[:32]
        # No usable password: these accounts sign in only through their LMS.
        user = crud.create_user(db, f"lti-{digest}@{LTI_EMAIL_DOMAIN}", _display_name(claims),
                                hash_password(secrets.token_urlsafe(32)))
        db.flush()
        db.add(models.LtiIdentity(platform_id=platform.id, sub=sub, user_id=user.id))
        db.flush()
    # The LMS decides between student and instructor; roles granted here (researcher, admin) stay.
    if user.role in ("student", "instructor"):
        user.role = role_for(claims.get(CLAIM + "roles"))
    db.flush()
    return user


# --- the tool's own key -----------------------------------------------------------------------


def generate_key(path: Path) -> None:
    if path.exists():
        raise FileExistsError(f"{path} exists; delete it first to rotate the key")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=0o600)
    path.write_bytes(pem)


def tool_jwks() -> dict:
    """This tool's public key set (empty until LTI_PRIVATE_KEY_PATH is set)."""
    path = settings.LTI_PRIVATE_KEY_PATH
    if path is None or not Path(path).exists():
        return {"keys": []}
    key = serialization.load_pem_private_key(Path(path).read_bytes(), password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError("LTI_PRIVATE_KEY_PATH must hold an RSA key")
    jwk = RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    thumb = json.dumps({k: jwk[k] for k in ("e", "kty", "n")}, separators=(",", ":"), sort_keys=True)
    jwk.update({"kid": hashlib.sha256(thumb.encode()).hexdigest()[:16], "alg": "RS256", "use": "sig"})
    return {"keys": [jwk]}
