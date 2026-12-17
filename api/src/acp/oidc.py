"""OIDC Relying Party: Authorization Code + PKCE, ID token verification (ADR-0002).

Provider-agnostic: uses only discovery, JWKS and the token endpoint.
"""

import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx2
import jwt

ALLOWED_ALGS = ["RS256", "PS256", "ES256"]


class OidcError(Exception):
    """Login could not be completed; details are logged, not shown to users."""


@dataclass(frozen=True)
class Identity:
    issuer: str
    subject: str
    email: str
    email_verified: bool
    name: str
    amr: tuple[str, ...]
    # Keycloak identity provider that brokered the login (company SAML), if any (ADR-0023).
    idp: str | None = None


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge.rstrip(b"=").decode()


class OidcClient:
    def __init__(
        self,
        issuer: str,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        http: httpx2.Client | None = None,
        cache_seconds: int = 300,
    ) -> None:
        self.issuer = issuer.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.http = http or httpx2.Client(timeout=10.0, follow_redirects=False)
        self.cache_seconds = cache_seconds
        self._meta: dict[str, Any] | None = None
        self._meta_at = 0.0
        self._jwks: jwt.PyJWKSet | None = None
        self._jwks_at = 0.0

    def _get_json(self, url: str) -> dict[str, Any]:
        r = self.http.get(url, headers={"Accept": "application/json"})
        if r.status_code != 200:
            raise OidcError(f"GET {url} -> {r.status_code}")
        data = r.json()
        if not isinstance(data, dict):
            raise OidcError("unexpected JSON")
        return data

    def metadata(self) -> dict[str, Any]:
        if self._meta is None or time.monotonic() - self._meta_at > self.cache_seconds:
            meta = self._get_json(f"{self.issuer}/.well-known/openid-configuration")
            if meta.get("issuer", "").rstrip("/") != self.issuer:
                raise OidcError("issuer mismatch in discovery")
            self._meta, self._meta_at = meta, time.monotonic()
        return self._meta

    def _keys(self, refresh: bool = False) -> jwt.PyJWKSet:
        if refresh or self._jwks is None or time.monotonic() - self._jwks_at > self.cache_seconds:
            self._jwks = jwt.PyJWKSet.from_dict(self._get_json(self.metadata()["jwks_uri"]))
            self._jwks_at = time.monotonic()
        return self._jwks

    def authorization_url(
        self, state: str, nonce: str, code_challenge: str, idp_hint: str | None = None
    ) -> str:
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        if idp_hint:
            # Keycloak skips its own login form and goes straight to the company's IdP.
            params["kc_idp_hint"] = idp_hint
        return f"{self.metadata()['authorization_endpoint']}?{urlencode(params)}"

    def exchange(self, code: str, code_verifier: str, nonce: str) -> Identity:
        r = self.http.post(
            self.metadata()["token_endpoint"],
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.redirect_uri,
                "code_verifier": code_verifier,
            },
            auth=(self.client_id, self.client_secret),
            headers={"Accept": "application/json"},
        )
        if r.status_code != 200:
            raise OidcError(f"token endpoint -> {r.status_code}")
        id_token = r.json().get("id_token")
        if not isinstance(id_token, str):
            raise OidcError("no id_token")
        return self.verify(id_token, nonce)

    def verify(self, id_token: str, nonce: str) -> Identity:
        try:
            kid = str(jwt.get_unverified_header(id_token).get("kid") or "")
            keys = self._keys()
            if kid not in {k.key_id for k in keys.keys}:
                keys = self._keys(refresh=True)
            key = keys[kid]
            claims = jwt.decode(
                id_token,
                key=key,
                algorithms=ALLOWED_ALGS,
                audience=self.client_id,
                issuer=self.metadata()["issuer"],
                options={"require": ["exp", "iat", "iss", "aud", "sub", "nonce"]},
                leeway=30,
            )
        except (jwt.PyJWTError, KeyError) as exc:
            raise OidcError(f"invalid id_token: {exc}") from exc
        if not secrets.compare_digest(str(claims["nonce"]), nonce):
            raise OidcError("nonce mismatch")
        azp = claims.get("azp")
        if azp is not None and azp != self.client_id:
            raise OidcError("azp mismatch")
        aud = claims["aud"]
        if isinstance(aud, list) and len(aud) > 1 and azp is None:
            # OIDC Core 3.1.3.7 (4): a token minted for several audiences must say who it is for.
            raise OidcError("azp required with multiple audiences")
        email = claims.get("email")
        if not isinstance(email, str) or "@" not in email:
            raise OidcError("email claim required")
        amr = claims.get("amr") or []
        idp = claims.get("idp")
        return Identity(
            issuer=str(claims["iss"]).rstrip("/"),
            subject=str(claims["sub"]),
            email=email.strip().lower(),
            email_verified=claims.get("email_verified") is True,
            name=str(claims.get("name") or "")[:200],
            amr=tuple(str(a) for a in amr) if isinstance(amr, list) else (),
            idp=idp[:64] if isinstance(idp, str) and idp else None,
        )
