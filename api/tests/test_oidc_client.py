"""OidcClient without a network or a database: each ID-token rule in isolation (ADR-0002)."""

import base64
import hashlib
import hmac
import json
import time
from collections.abc import Callable
from typing import Any

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from acp.oidc import OidcClient, OidcError, pkce_pair
from tests.fake_idp import CLIENT_ID, CLIENT_SECRET, ISSUER, FakeIdp

NONCE = "n-123"


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def claims(**over: Any) -> dict[str, Any]:
    now = int(time.time())
    base: dict[str, Any] = {
        "iss": ISSUER,
        "aud": CLIENT_ID,
        "sub": "user-1",
        "iat": now,
        "exp": now + 300,
        "nonce": NONCE,
        "email": "Ana@Example.COM ",
        "email_verified": True,
        "name": "Ana",
        "amr": ["pwd", "otp"],
    }
    base.update(over)
    return {k: v for k, v in base.items() if v is not None}


def make_client(idp: FakeIdp, handler: Callable[..., httpx2.Response] | None = None) -> OidcClient:
    transport = httpx2.MockTransport(handler or idp.handle)
    return OidcClient(
        ISSUER,
        CLIENT_ID,
        CLIENT_SECRET,
        "https://acp.test/auth/callback",
        http=httpx2.Client(transport=transport),
    )


@pytest.fixture(scope="module")
def idp() -> FakeIdp:
    return FakeIdp()


def test_valid_token_normalises_identity(idp: FakeIdp) -> None:
    ident = make_client(idp).verify(idp.sign(claims()), NONCE)
    assert ident.issuer == ISSUER
    assert ident.subject == "user-1"
    assert ident.email == "ana@example.com"
    assert ident.email_verified is True
    assert ident.amr == ("pwd", "otp")


@pytest.mark.parametrize(
    ("over", "nonce"),
    [
        ({"iss": "https://evil.test/realms/acp"}, NONCE),
        ({"aud": "other-client"}, NONCE),
        ({"exp": int(time.time()) - 3600}, NONCE),
        ({"nonce": None}, NONCE),
        ({}, "another-nonce"),
        ({"azp": "other-client"}, NONCE),
        ({"aud": [CLIENT_ID, "other-client"]}, NONCE),
        ({"email": None}, NONCE),
        ({"email": "not-an-email"}, NONCE),
        ({"sub": None}, NONCE),
    ],
    ids=[
        "issuer",
        "audience",
        "expired",
        "nonce-missing",
        "nonce-mismatch",
        "azp",
        "multi-aud-without-azp",
        "email-missing",
        "email-invalid",
        "sub-missing",
    ],
)
def test_rejects_invalid_claims(idp: FakeIdp, over: dict[str, Any], nonce: str) -> None:
    with pytest.raises(OidcError):
        make_client(idp).verify(idp.sign(claims(**over)), nonce)


def test_multi_audience_with_matching_azp_is_accepted(idp: FakeIdp) -> None:
    token = idp.sign(claims(aud=[CLIENT_ID, "other-client"], azp=CLIENT_ID))
    assert make_client(idp).verify(token, NONCE).subject == "user-1"


def test_email_verified_must_be_boolean_true(idp: FakeIdp) -> None:
    ident = make_client(idp).verify(idp.sign(claims(email_verified="true")), NONCE)
    assert ident.email_verified is False


def test_rejects_alg_none(idp: FakeIdp) -> None:
    token = jwt.encode(claims(), None, algorithm="none", headers={"kid": idp.kid})
    with pytest.raises(OidcError):
        make_client(idp).verify(token, NONCE)


def test_rejects_hs256_signed_with_public_key_material(idp: FakeIdp) -> None:
    # Algorithm confusion: an attacker signs with HMAC using a value they can read.
    # PyJWT refuses to sign this itself, so the token is built by hand.
    secret = json.dumps(idp.jwks()["keys"][0]).encode()
    header = {"alg": "HS256", "typ": "JWT", "kid": idp.kid}
    signing_input = f"{b64(json.dumps(header).encode())}.{b64(json.dumps(claims()).encode())}"
    sig = hmac.new(secret, signing_input.encode(), hashlib.sha256).digest()
    token = f"{signing_input}.{b64(sig)}"
    with pytest.raises(OidcError):
        make_client(idp).verify(token, NONCE)


def test_rejects_token_signed_by_unknown_key(idp: FakeIdp) -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode(claims(), other, algorithm="RS256", headers={"kid": idp.kid})
    with pytest.raises(OidcError):
        make_client(idp).verify(token, NONCE)


def test_unknown_kid_refreshes_jwks_once_then_fails(idp: FakeIdp) -> None:
    calls = {"certs": 0}

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/certs"):
            calls["certs"] += 1
        return idp.handle(request)

    client = make_client(idp, handler)
    client.verify(idp.sign(claims()), NONCE)
    assert calls["certs"] == 1
    token = jwt.encode(claims(), idp.key, algorithm="RS256", headers={"kid": "rotated"})
    with pytest.raises(OidcError):
        client.verify(token, NONCE)
    assert calls["certs"] == 2


def test_discovery_issuer_mismatch_is_refused(idp: FakeIdp) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/.well-known/openid-configuration"):
            return httpx2.Response(200, json={"issuer": "https://evil.test", "jwks_uri": "x"})
        return idp.handle(request)

    with pytest.raises(OidcError):
        make_client(idp, handler).metadata()


def test_token_endpoint_error_is_oidc_error(idp: FakeIdp) -> None:
    # The fake IdP knows no codes, so the exchange is refused with 400.
    with pytest.raises(OidcError):
        make_client(idp).exchange("unknown-code", "verifier", NONCE)


def test_authorization_url_uses_pkce_s256(idp: FakeIdp) -> None:
    verifier, challenge = pkce_pair()
    url = make_client(idp).authorization_url("st", NONCE, challenge)
    assert url.startswith(f"{ISSUER}/auth?")
    assert "code_challenge_method=S256" in url
    assert f"code_challenge={challenge}" in url
    assert verifier not in url
