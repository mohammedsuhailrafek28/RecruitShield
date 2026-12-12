"""Public-demo isolation (RECRUITSHIELD_PUBLIC_DEMO=1): per-client case visibility, forced-off live lookups, rate limits."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from recruitshield.api import main
from recruitshield.storage.db import Store

A = {"X-RS-Client": "a" * 32}
B = {"X-RS-Client": "b" * 32}
import json
from pathlib import Path

CASE = json.loads(
    (Path(__file__).resolve().parents[2] / "demo/cases/05_insufficient_evidence.json")
    .read_text(encoding="utf-8")
)["request"]
CASE["live_providers"] = True


@pytest.fixture
def public(tmp_path, monkeypatch) -> Iterator[TestClient]:  # noqa: ANN001
    monkeypatch.setattr(main, "PUBLIC", True)
    monkeypatch.setattr(main, "PUBLIC_ALLOW_LIVE", False)
    monkeypatch.setattr(main, "RATE_PER_CLIENT", 3)
    monkeypatch.setattr(main, "RATE_PER_IP", 100)
    main._hits.clear()
    main.set_store(Store(tmp_path / "pub.sqlite3"))
    yield TestClient(main.app)
    main._hits.clear()


def test_cases_are_visible_only_to_the_client_that_created_them(public: TestClient) -> None:
    cid = public.post("/api/investigations", json=CASE, headers=A).json()["investigation_id"]
    assert public.get(f"/api/investigations/{cid}", headers=A).status_code == 200
    assert public.get(f"/api/investigations/{cid}", headers=B).status_code == 404
    assert public.get(f"/api/investigations/{cid}").status_code == 404
    assert [r["investigation_id"] for r in public.get("/api/investigations", headers=A).json()] == [cid]
    assert public.get("/api/investigations", headers=B).json() == []
    assert public.get("/api/investigations").json() == []


def test_missing_client_key_is_rejected(public: TestClient) -> None:
    assert public.post("/api/investigations", json=CASE).status_code == 400
    assert public.post("/api/investigations", json=CASE, headers={"X-RS-Client": "short"}).status_code == 400


def test_live_lookups_are_forced_off(public: TestClient) -> None:
    cid = public.post("/api/investigations", json=CASE, headers=A).json()["investigation_id"]
    inv = public.get(f"/api/investigations/{cid}", headers=A).json()
    live = [p for p in inv["provider_runs"] if p["provider"] in ("official_website", "dns", "rdap", "greenhouse_board", "web_search")]
    assert live and all(p["status"] in ("skipped", "not_configured") for p in live)


def test_per_client_rate_limit(public: TestClient) -> None:
    codes = [public.post("/api/investigations", json=CASE, headers=A).status_code for _ in range(4)]
    assert codes == [202, 202, 202, 429]
    assert public.post("/api/investigations", json=CASE, headers=B).status_code == 202  # other clients unaffected


def test_default_mode_is_unchanged(tmp_path, monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(main, "PUBLIC", False)
    main.set_store(Store(tmp_path / "local.sqlite3"))
    c = TestClient(main.app)
    cid = c.post("/api/investigations", json={"recruiter_message": "Hello there, an opening for you."}).json()["investigation_id"]
    assert c.get(f"/api/investigations/{cid}").status_code == 200
    assert len(c.get("/api/investigations").json()) == 1


def test_unapproved_public_case_is_rejected(public):
    response = public.post(
        "/api/investigations",
        json={"recruiter_message": "Unapproved arbitrary input"},
        headers=A,
    )
    assert response.status_code == 422
