"""Global search (UX-04): results respect the caller's scope."""

from collections.abc import Callable

import pytest
from test_identity import User, app, idp, join, org, user  # noqa: F401
from test_inventory import link, mk_asset, mk_system

pytestmark = pytest.mark.db


def names(r: dict[str, list[dict[str, str]]], key: str) -> set[str]:
    return {h["name"] for h in r[key]}


def test_search_finds_systems_and_assets(org: tuple[User, str]) -> None:
    admin, org_id = org
    mk_system(admin, org_id, "Checkout Web")
    mk_asset(admin, org_id, kind="repository", name="api", external_id="github:acme/checkout-api")
    r = admin.get(f"/v1/orgs/{org_id}/search", params={"q": "checkout"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert names(body, "systems") == {"Checkout Web"}
    assert names(body, "assets") == {"api"}  # matched by external id
    hit = body["assets"][0]
    assert hit["detail"] == "github:acme/checkout-api" and hit["kind"] == "repository"
    assert body["systems"][0]["kind"] is None


def test_search_treats_wildcards_literally(org: tuple[User, str]) -> None:
    admin, org_id = org
    mk_system(admin, org_id, "Billing")
    for q in ("%%", "__", "\\\\"):
        body = admin.get(f"/v1/orgs/{org_id}/search", params={"q": q}).json()
        assert body["systems"] == [] and body["assets"] == []


def test_search_validates_length(org: tuple[User, str]) -> None:
    admin, org_id = org
    assert admin.get(f"/v1/orgs/{org_id}/search", params={"q": "a"}).status_code == 422
    assert admin.get(f"/v1/orgs/{org_id}/search", params={"q": "a" * 101}).status_code == 422


def test_search_respects_developer_scope(org: tuple[User, str], user: Callable[..., User]) -> None:
    admin, org_id = org
    dev = user()
    join(admin, org_id, dev, "developer")
    mine = mk_system(admin, org_id, "Acme Mine")
    other = mk_system(admin, org_id, "Acme Other")
    a_mine = mk_asset(admin, org_id, kind="repository", name="acme-mine-repo")
    a_other = mk_asset(admin, org_id, kind="repository", name="acme-other-repo")
    assert link(admin, org_id, mine["id"], a_mine["id"]) == 204
    assert link(admin, org_id, other["id"], a_other["id"]) == 204
    admin.c.put(
        f"/v1/orgs/{org_id}/systems/{mine['id']}/assignments/{dev.id}", headers=admin.headers()
    )
    body = dev.get(f"/v1/orgs/{org_id}/search", params={"q": "acme"}).json()
    assert names(body, "systems") == {"Acme Mine"}
    assert names(body, "assets") == {"acme-mine-repo"}


def test_search_denied_to_billing_and_other_orgs(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin, org_id = org
    billing, stranger = user(), user()
    join(admin, org_id, billing, "billing")
    assert billing.get(f"/v1/orgs/{org_id}/search", params={"q": "ab"}).status_code == 403
    assert stranger.get(f"/v1/orgs/{org_id}/search", params={"q": "ab"}).status_code == 404
