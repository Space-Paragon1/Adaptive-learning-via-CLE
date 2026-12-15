"""LTI 1.3 launches (app/lti.py), against a fake platform with its own RSA key."""

import time
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from app import lti, models
from app.main import app
from app.settings import settings

ISS = "https://lms.example.edu"
CLIENT_ID = "tool-client-1"
DEPLOYMENT = "dep-1"
C = lti.CLAIM
LEARNER = ["http://purl.imsglobal.org/vocab/lis/v2/membership#Learner"]
INSTRUCTOR = ["http://purl.imsglobal.org/vocab/lis/v2/membership#Instructor"]


class FakePlatform:
    def __init__(self):
        self.keys: dict[str, rsa.RSAPrivateKey] = {}
        self.fetches = 0
        self.add_key("k1")

    def add_key(self, kid: str) -> None:
        self.keys[kid] = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def jwks(self) -> dict:
        self.fetches += 1
        out = []
        for kid, key in self.keys.items():
            jwk = RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
            jwk.update({"kid": kid, "alg": "RS256", "use": "sig"})
            out.append(jwk)
        return {"keys": out}

    def id_token(self, nonce: str, *, kid: str = "k1", key=None, alg: str = "RS256", **overrides) -> str:
        now = int(time.time())
        claims = {
            "iss": ISS, "aud": CLIENT_ID, "sub": "lms-user-42", "iat": now, "exp": now + 300, "nonce": nonce,
            "name": "Ada Lovelace", "email": "ada@example.com",
            C + "version": "1.3.0", C + "message_type": "LtiResourceLinkRequest",
            C + "deployment_id": DEPLOYMENT, C + "resource_link": {"id": "link-1"}, C + "roles": LEARNER,
            C + "target_link_uri": "https://tool.example/lti/launch",
        }
        for k, v in overrides.items():
            if v is None:
                claims.pop(k, None)
            else:
                claims[k] = v
        signing = key if key is not None else self.keys[kid]
        return jwt.encode(claims, signing, algorithm=alg, headers={"kid": kid})


@pytest.fixture()
def platform(test_db, monkeypatch):
    fake = FakePlatform()
    monkeypatch.setattr(lti, "fetch_jwks", lambda url: fake.jwks())
    monkeypatch.setattr(lti, "_jwks_cache", {})
    lti.add_platform(test_db, name="Test LMS", issuer=ISS, client_id=CLIENT_ID, deployment_ids=[DEPLOYMENT],
                     auth_login_url=f"{ISS}/auth", jwks_url=f"{ISS}/jwks")
    test_db.commit()
    return fake


@pytest.fixture()
def lms(make_client):
    """A browser with no account, over https so the Secure state cookie round-trips."""
    make_client(None)  # installs the test database
    with TestClient(app, base_url="https://testserver", follow_redirects=False) as c:
        yield c


def start(client, **extra) -> dict:
    params = {"iss": ISS, "login_hint": "hint-1", "target_link_uri": "https://tool.example/lti/launch",
              "client_id": CLIENT_ID, "lti_deployment_id": DEPLOYMENT, "lti_message_hint": "m-1", **extra}
    r = client.post("/lti/login", data=params)
    assert r.status_code == 302, r.text
    url = urlparse(r.headers["location"])
    assert f"{url.scheme}://{url.netloc}{url.path}" == f"{ISS}/auth"
    return {k: v[0] for k, v in parse_qs(url.query).items()}


def launch(client, platform, **token_overrides):
    auth = start(client)
    token = platform.id_token(auth["nonce"], **token_overrides)
    return client.post("/lti/launch", data={"id_token": token, "state": auth["state"]})


def test_login_redirects_to_the_platform_with_a_one_time_state_and_nonce(lms, platform, test_db):
    auth = start(lms)
    assert auth["scope"] == "openid" and auth["response_type"] == "id_token"
    assert auth["response_mode"] == "form_post" and auth["prompt"] == "none"
    assert auth["client_id"] == CLIENT_ID and auth["login_hint"] == "hint-1" and auth["lti_message_hint"] == "m-1"
    assert auth["redirect_uri"] == "https://testserver/lti/launch"
    assert lms.cookies.get("alt_lti_state") == auth["state"]
    row = test_db.get(models.LtiLaunch, auth["state"])
    assert row.nonce == auth["nonce"] and not row.used
    # GET works too (some platforms initiate that way), and each login gets fresh values.
    r = lms.get("/lti/login", params={"iss": ISS, "login_hint": "h", "target_link_uri": "x"})
    assert r.status_code == 302 and auth["state"] not in r.headers["location"]


def test_login_refuses_unknown_platforms_and_deployments(lms, platform):
    base = {"login_hint": "h", "target_link_uri": "x"}
    assert lms.post("/lti/login", data={**base, "iss": "https://other.example"}).status_code == 400
    r = lms.post("/lti/login", data={**base, "iss": ISS, "lti_deployment_id": "not-registered"})
    assert r.status_code == 400
    assert lms.post("/lti/login", data={"iss": ISS, "target_link_uri": "x"}).status_code == 400


def test_a_launch_signs_the_learner_in_and_reuses_the_account_next_time(lms, platform, test_db):
    r = launch(lms, platform)
    assert r.status_code == 303, r.text
    assert r.headers["location"] == f"{settings.allowed_origins_list[0]}/"
    me = lms.get("/auth/me").json()
    assert me["display_name"] == "Ada Lovelace" and me["role"] == "student"
    # The account is keyed by (platform, sub); the LMS email is not stored or trusted.
    assert me["email"].endswith("@lti.invalid") and "ada" not in me["email"]

    lms.cookies.clear()
    assert launch(lms, platform).status_code == 303
    assert lms.get("/auth/me").json()["id"] == me["id"]
    assert test_db.query(models.LtiIdentity).count() == 1
    assert test_db.query(models.User).count() == 1


def test_lms_email_never_links_to_an_existing_local_account(lms, platform, test_db, make_client):
    local = make_client("student")
    local_email = local.user.email
    r = launch(lms, platform, email=local_email)
    assert r.status_code == 303
    assert lms.get("/auth/me").json()["id"] != local.user.id


def test_roles_come_from_the_lms_but_never_above_instructor(lms, platform, test_db):
    assert launch(lms, platform, **{C + "roles": INSTRUCTOR}).status_code == 303
    me = lms.get("/auth/me").json()
    assert me["role"] == "instructor"
    # The LMS can move a learner between student and instructor...
    assert launch(lms, platform, **{C + "roles": LEARNER}).status_code == 303
    assert lms.get("/auth/me").json()["role"] == "student"
    # ...but a role granted here (researcher, admin) is kept.
    user = test_db.get(models.User, me["id"])
    user.role = "researcher"
    test_db.commit()
    assert launch(lms, platform, **{C + "roles": LEARNER}).status_code == 303
    test_db.refresh(user)
    assert user.role == "researcher"


def test_role_mapping():
    assert lti.role_for(INSTRUCTOR) == "instructor"
    assert lti.role_for(["http://purl.imsglobal.org/vocab/lis/v2/membership/Instructor#TeachingAssistant"]) \
        == "instructor"
    assert lti.role_for(LEARNER) == "student"
    assert lti.role_for(None) == "student"
    assert lti.role_for("Instructor") == "student"  # not a list of role URIs


def test_a_state_can_be_used_only_once(lms, platform):
    auth = start(lms)
    token = platform.id_token(auth["nonce"])
    assert lms.post("/lti/launch", data={"id_token": token, "state": auth["state"]}).status_code == 303
    r = lms.post("/lti/launch", data={"id_token": token, "state": auth["state"]})
    assert r.status_code == 401 and "already used" in r.json()["detail"]


def test_a_failed_launch_still_spends_the_state(lms, platform):
    auth = start(lms)
    bad = platform.id_token("wrong-nonce")
    assert lms.post("/lti/launch", data={"id_token": bad, "state": auth["state"]}).status_code == 401
    good = platform.id_token(auth["nonce"])
    assert lms.post("/lti/launch", data={"id_token": good, "state": auth["state"]}).status_code == 401


def test_the_state_expires(lms, platform, monkeypatch):
    auth = start(lms)
    later = time.time() + lti.STATE_TTL_S + 1
    monkeypatch.setattr(lti, "_now", lambda: later)
    r = lms.post("/lti/launch", data={"id_token": platform.id_token(auth["nonce"]), "state": auth["state"]})
    assert r.status_code == 401 and "expired" in r.json()["detail"]


def test_the_launch_must_come_back_to_the_browser_that_started_it(lms, platform, make_client):
    auth = start(lms)
    token = platform.id_token(auth["nonce"])
    with TestClient(app, base_url="https://testserver", follow_redirects=False) as other:
        r = other.post("/lti/launch", data={"id_token": token, "state": auth["state"]})
    assert r.status_code == 401 and "different browser" in r.json()["detail"]


@pytest.mark.parametrize("overrides, reason", [
    ({"aud": "another-tool"}, "not valid"),
    ({"aud": [CLIENT_ID, "another-tool"], "azp": "another-tool"}, "another tool"),
    ({"iss": "https://evil.example"}, "not valid"),
    ({"exp": int(time.time()) - 3600, "iat": int(time.time()) - 4000}, "not valid"),
    ({"sub": None}, "not valid"),
    ({C + "version": "1.1"}, "LTI 1.3"),
    ({C + "message_type": "LtiDeepLinkingRequest"}, "resource-link"),
    ({C + "deployment_id": "dep-unknown"}, "deployment"),
    ({C + "resource_link": None}, "resource link"),
])
def test_launch_claims_are_checked(lms, platform, overrides, reason):
    r = launch(lms, platform, **overrides)
    assert r.status_code == 401, r.text
    assert reason in r.json()["detail"]
    assert lms.get("/auth/me").status_code == 401


def test_multiple_audiences_are_fine_when_azp_names_this_tool(lms, platform):
    assert launch(lms, platform, aud=[CLIENT_ID, "x"], azp=CLIENT_ID).status_code == 303


def test_the_signature_must_be_the_platforms(lms, platform):
    impostor = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    r = launch(lms, platform, key=impostor)
    assert r.status_code == 401 and "not valid" in r.json()["detail"]


def test_only_rs256_is_accepted(lms, platform):
    auth = start(lms)
    hs = jwt.encode({"iss": ISS, "aud": CLIENT_ID, "sub": "x", "nonce": auth["nonce"]}, "k" * 32,
                    algorithm="HS256", headers={"kid": "k1"})
    r = lms.post("/lti/launch", data={"id_token": hs, "state": auth["state"]})
    assert r.status_code == 401 and "RS256" in r.json()["detail"]


def test_a_rotated_platform_key_is_fetched_once(lms, platform, monkeypatch):
    assert launch(lms, platform).status_code == 303
    fetches = platform.fetches
    platform.add_key("k2")
    lti._jwks_cache.clear()  # pretend the refetch window has passed
    assert launch(lms, platform, kid="k2").status_code == 303
    assert platform.fetches == fetches + 1
    # An unknown kid doesn't make every launch refetch the keys: at most once per window.
    for _ in range(3):
        assert launch(lms, platform, kid="nope", key=platform.keys["k1"]).status_code == 401
    assert platform.fetches == fetches + 1
    later = time.time() + lti.JWKS_REFETCH_MIN_S + 1
    monkeypatch.setattr(lti, "_now", lambda: later)
    for _ in range(3):
        assert launch(lms, platform, kid="nope", key=platform.keys["k1"]).status_code == 401
    assert platform.fetches == fetches + 2


def test_deleting_the_account_removes_the_lti_link(lms, platform, test_db):
    assert launch(lms, platform).status_code == 303
    r = lms.request("DELETE", "/me/data", params={"include_account": "true"})
    assert r.status_code == 200, r.text
    assert test_db.query(models.LtiIdentity).count() == 0
    assert test_db.query(models.User).count() == 0


def test_config_lists_the_urls_to_register(lms):
    cfg = lms.get("/lti/config").json()
    assert cfg["login_url"] == "https://testserver/lti/login"
    assert cfg["redirect_uri"] == cfg["target_link_uri"] == "https://testserver/lti/launch"
    assert cfg["jwks_url"] == "https://testserver/lti/jwks"


def test_tool_jwks_publishes_only_the_public_key(lms, tmp_path, monkeypatch):
    assert lms.get("/lti/jwks").json() == {"keys": []}
    path = tmp_path / "lti.pem"
    lti.generate_key(path)
    assert path.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):
        lti.generate_key(path)
    monkeypatch.setattr(settings, "LTI_PRIVATE_KEY_PATH", path)
    keys = lms.get("/lti/jwks").json()["keys"]
    assert len(keys) == 1
    assert keys[0]["kty"] == "RSA" and keys[0]["alg"] == "RS256" and keys[0]["kid"]
    assert "d" not in keys[0] and "p" not in keys[0]


def test_platforms_need_https_urls_and_a_deployment(test_db):
    with pytest.raises(ValueError):
        lti.add_platform(test_db, name="x", issuer=ISS, client_id="c", deployment_ids=["d"],
                         auth_login_url="http://lms.example/auth", jwks_url=f"{ISS}/jwks")
    with pytest.raises(ValueError):
        lti.add_platform(test_db, name="x", issuer=ISS, client_id="c", deployment_ids=[],
                         auth_login_url=f"{ISS}/auth", jwks_url=f"{ISS}/jwks")
