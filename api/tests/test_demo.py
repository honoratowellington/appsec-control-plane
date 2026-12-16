"""Example inventory: admin only, empty org only, clearly labelled, audited."""

from collections.abc import Callable

import pytest
from test_identity import User, app, idp, join, org, user  # noqa: F401 - fixtures

pytestmark = pytest.mark.db


def test_admin_loads_labelled_examples_once(org: tuple[User, str]) -> None:
    admin, org_id = org
    r = admin.post(f"/v1/orgs/{org_id}/demo-data", {})
    assert r.status_code == 201, r.text
    assert r.json() == {"systems": 5, "assets": 6}
    systems = admin.get(f"/v1/orgs/{org_id}/systems").json()
    assert len(systems) == 5 and all(s["name"].startswith("Exemplo · ") for s in systems)
    summary = admin.get(f"/v1/orgs/{org_id}/inventory/summary").json()
    assert summary["assets_unique"] == 6 and summary["assets_shared"] == 1
    assert summary["assets_unlinked"] == 1 and summary["systems_unclassified"] == 1
    actions = [e["action"] for e in admin.get(f"/v1/orgs/{org_id}/audit").json()]
    assert "demo.load" in actions
    again = admin.post(f"/v1/orgs/{org_id}/demo-data", {})
    assert again.status_code == 409 and again.json()["detail"]["code"] == "org_not_empty"


def test_non_admin_cannot_load(org: tuple[User, str], user: Callable[..., User]) -> None:
    admin, org_id = org
    appsec = user()
    join(admin, org_id, appsec, "appsec")
    assert appsec.post(f"/v1/orgs/{org_id}/demo-data", {}).status_code == 403
