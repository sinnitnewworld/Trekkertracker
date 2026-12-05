"""Login, PIN, step-up and permission checks over HTTP (T-SEC-1, T-ROLE-4, T-ROLE-5)."""
from datetime import UTC, datetime, timedelta

from fastapi import Depends

from tt_server.api.deps import require
from tt_server.models.platform import AuthSession

from .conftest import past, totp_now


def login(client, user, secret, password="correct horse"):
    return client.post("/app/v1/session/login", json={"username": user.username, "password": password,
                                                       "totp": totp_now(secret)})


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_login_needs_password_and_code(client, make):
    u, secret = make.user()
    assert client.post("/app/v1/session/login", json={"username": u.username, "password": "wrong",
                                                      "totp": totp_now(secret)}).status_code == 401
    assert client.post("/app/v1/session/login", json={"username": u.username, "password": "correct horse",
                                                      "totp": "000000"}).status_code == 401
    r = login(client, u, secret)
    assert r.status_code == 200
    assert client.get("/app/v1/session/me").json()["user_id"] == str(u.id)


def test_password_alone_logs_in_but_risky_actions_ask_for_the_code(client, make):  # D76
    _add_probe_routes(client)
    site = make.site()
    lead, secret = make.user()
    make.grant(lead, "site_lead", "site", site)
    assert client.post("/app/v1/session/login", json={"username": lead.username, "password": "wrong"}).json()[
        "title"] == "Wrong username or password"
    assert client.post("/app/v1/session/login", json={"username": lead.username,
                                                      "password": "correct horse"}).status_code == 200
    # Alerts and incidents work straight away; publishing settings asks for the authenticator code first.
    assert client.post(f"/probe/{site.id}/escalate").status_code == 200
    r = client.post(f"/probe/{site.id}/publish")
    assert r.status_code == 403 and r.json()["code"] == "step_up_required"
    assert client.post("/app/v1/session/stepup", json={"totp": totp_now(secret)}).status_code == 204
    assert client.post(f"/probe/{site.id}/publish").status_code == 200


def test_a_station_can_still_ask_for_the_code_at_login(client, make, monkeypatch):  # D76
    from tt_server.config import get_settings

    monkeypatch.setattr(get_settings(), "login_code_required", True)
    u, secret = make.user()
    r = client.post("/app/v1/session/login", json={"username": u.username, "password": "correct horse"})
    assert r.status_code == 401 and r.json()["code"] == "code_required"
    assert login(client, u, secret).status_code == 200


def test_errors_use_problem_details(client):
    r = client.get("/app/v1/session/me")
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["code"] == "unauthenticated"


def test_disabled_user_cannot_log_in(client, make, db):
    u, secret = make.user()
    u.disabled_at = datetime.now(UTC)
    db.commit()
    assert login(client, u, secret).status_code == 401


def test_expired_role_assignment_is_ignored(client, make):
    site = make.site()
    u, secret = make.user()
    make.grant(u, "operator", "site", site, until=past(1))
    login(client, u, secret)
    assert client.get("/app/v1/session/me").json()["roles"] == []


def test_pin_login_and_lockout_after_five_wrong(client, make):
    site = make.site()
    dev, token = make.device(site)
    guide, _ = make.user(pin="482913")
    make.grant(guide, "guide", "site", site)
    ok = client.post("/app/v1/session/pin", json={"device_token": token, "username": guide.username, "pin": "482913"})
    assert ok.status_code == 200
    for _ in range(5):
        bad = client.post("/app/v1/session/pin", json={"device_token": token, "username": guide.username,
                                                       "pin": "000000"})
        assert bad.status_code == 401
    locked = client.post("/app/v1/session/pin", json={"device_token": token, "username": guide.username,
                                                      "pin": "482913"})
    assert locked.status_code == 423 and locked.json()["code"] == "pin_locked"


def test_pin_rejected_on_unenrolled_device(client, make):
    guide, _ = make.user(pin="482913")
    r = client.post("/app/v1/session/pin", json={"device_token": "nope", "username": guide.username, "pin": "482913"})
    assert r.status_code == 401


def _add_probe_routes(client):
    app = client.app

    @app.post("/probe/{site_id}/publish")
    def publish(p=Depends(require("config.publish"))):
        return {"ok": True}

    @app.post("/probe/{site_id}/escalate")
    def escalate(p=Depends(require("alert.escalate"))):
        return {"ok": True}


def test_permissions_and_step_up(client, make, db):
    _add_probe_routes(client)
    site, other = make.site(), make.site("Other site")
    lead, secret = make.user()
    make.grant(lead, "site_lead", "site", site)
    login(client, lead, secret)
    # Fresh login counts as step-up.
    assert client.post(f"/probe/{site.id}/publish").status_code == 200
    # Wrong site: forbidden.
    assert client.post(f"/probe/{other.id}/publish").status_code == 403
    # Age the step-up: publishing now needs the code again, escalation never does.
    db.query(AuthSession).filter(AuthSession.user_id == lead.id).update(
        {AuthSession.last_stepup_at: datetime.now(UTC) - timedelta(minutes=30)})
    db.commit()
    r = client.post(f"/probe/{site.id}/publish")
    assert r.status_code == 403 and r.json()["code"] == "step_up_required"
    assert client.post(f"/probe/{site.id}/escalate").status_code == 200
    assert client.post("/app/v1/session/stepup", json={"totp": totp_now(secret)}).status_code == 204
    assert client.post(f"/probe/{site.id}/publish").status_code == 200


def test_pilot_cannot_escalate(client, make):
    _add_probe_routes(client)
    site = make.site()
    pilot, secret = make.user()
    make.grant(pilot, "pilot", "site", site)
    login(client, pilot, secret)
    assert client.post(f"/probe/{site.id}/escalate").status_code == 403


def test_logout_ends_session(client, make):
    u, secret = make.user()
    login(client, u, secret)
    assert client.post("/app/v1/session/logout").status_code == 204
    assert client.get("/app/v1/session/me").status_code == 401
