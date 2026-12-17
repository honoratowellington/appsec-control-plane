"""In-process OIDC provider for tests: real RSA signatures, real JWKS, real PKCE check."""

import base64
import hashlib
import json
import secrets
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx2
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

ISSUER = "https://idp.test/realms/acp"
CLIENT_ID = "acp-api"
CLIENT_SECRET = "test-secret"  # noqa: S105


class FakeIdp:
    def __init__(self) -> None:
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = "k1"
        self.codes: dict[str, dict[str, Any]] = {}
        self.transport = httpx2.MockTransport(self.handle)
        self.last_authorize: dict[str, list[str]] = {}

    def jwks(self) -> dict[str, Any]:
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        jwk.update({"kid": self.kid, "use": "sig", "alg": "RS256"})
        return {"keys": [jwk]}

    def sign(self, claims: dict[str, Any]) -> str:
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": self.kid})

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.endswith("/.well-known/openid-configuration"):
            return httpx2.Response(
                200,
                json={
                    "issuer": ISSUER,
                    "authorization_endpoint": f"{ISSUER}/auth",
                    "token_endpoint": f"{ISSUER}/token",
                    "jwks_uri": f"{ISSUER}/certs",
                },
            )
        if path.endswith("/certs"):
            return httpx2.Response(200, json=self.jwks())
        if path.endswith("/token"):
            form = parse_qs(request.content.decode())
            expected = "Basic " + base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
            if request.headers.get("authorization") != expected:
                return httpx2.Response(401, json={"error": "invalid_client"})
            grant = self.codes.pop(form["code"][0], None)
            if grant is None:
                return httpx2.Response(400, json={"error": "invalid_grant"})
            challenge = (
                base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"][0].encode()).digest())
                .rstrip(b"=")
                .decode()
            )
            if challenge != grant["challenge"]:
                return httpx2.Response(400, json={"error": "invalid_grant"})
            return httpx2.Response(200, json={"id_token": self.sign(grant["claims"])})
        return httpx2.Response(404)

    def login(
        self,
        client: TestClient,
        sub: str,
        email: str,
        *,
        mfa: bool = True,
        email_verified: bool = True,
        tamper: dict[str, Any] | None = None,
        next_path: str | None = None,
        broker: str | None = None,
        sso: str | None = None,
    ) -> httpx2.Response:
        params: dict[str, str] = {"next": next_path} if next_path else {}
        if sso is not None:
            params["sso"] = sso
        r = client.get("/auth/login", params=params or None, follow_redirects=False)
        assert r.status_code == 303, r.text
        q = parse_qs(urlparse(r.headers["location"]).query)
        self.last_authorize = q
        if "state" not in q:  # the API answered without going to the IdP (e.g. unknown SSO)
            return r
        now = int(time.time())
        claims: dict[str, Any] = {
            "iss": ISSUER,
            "aud": CLIENT_ID,
            "sub": sub,
            "iat": now,
            "exp": now + 300,
            "nonce": q["nonce"][0],
            "email": email,
            "email_verified": email_verified,
            "name": sub,
            "amr": ["pwd", "otp"] if mfa else ["pwd"],
        }
        if broker is not None:
            claims["idp"] = broker  # Keycloak's session note mapper for brokered logins
        claims.update(tamper or {})
        code = secrets.token_urlsafe(16)
        self.codes[code] = {"claims": claims, "challenge": q["code_challenge"][0]}
        return client.get(
            "/auth/callback", params={"code": code, "state": q["state"][0]}, follow_redirects=False
        )
