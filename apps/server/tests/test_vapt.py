"""Regression tests for the VAPT findings of 7 Dec 2026 (F1-F12)."""
import http.server
import threading
import time
import uuid

import pyotp
import pytest

from tt_server import csv_safe, webhooks
from tt_server.auth.principal import Grant, Principal
from tt_server.config import Settings, check_config, config_problems, get_settings

from .conftest import login_as


# ---------------------------------------------------------------- F1: company logins and site-wide data


def test_company_roles_get_no_site_wide_reports_or_billing():
    acct, site = uuid.uuid4(), uuid.uuid4()
    for role in ("company_viewer", "company_manager"):
        p = Principal(user_id=uuid.uuid4(), kind="staff", grants=[Grant(role, "company", None, None, acct)])
        assert not p.can("report.view", site) and not p.can("billing.view", site)
        assert p.can("company.view", site)  # their own company's pages still work
    mgr = Principal(user_id=uuid.uuid4(), kind="staff", grants=[Grant("company_manager", "company", None, None, acct)])
    assert mgr.can("company.users", site)


def test_company_login_cannot_read_another_sites_reports(client, make):
    site = make.site("Someone else's site")
    acct = make.account("Other trek co")
    login_as(client, make, "company_manager", scope="company", account=acct)
    for path in (f"/app/v1/sites/{site.id}/reports/daily", f"/app/v1/sites/{site.id}/billing-policy",
                 f"/app/v1/sites/{site.id}/billing", f"/app/v1/sites/{site.id}/labels"):
        assert client.get(path).status_code == 403, path


# ---------------------------------------------------------------- F2: webhooks


@pytest.mark.parametrize("ip", ["10.0.0.1", "127.0.0.1", "169.254.169.254", "100.64.0.1", "100.100.100.200",
                                "192.0.0.8", "198.18.0.1", "::1", "fd00::1", "::ffff:10.0.0.1", "64:ff9b::a00:1",
                                "2002:0a00:0001::1", "224.0.0.1"])
def test_webhook_refuses_non_public_addresses(ip):
    import ipaddress
    assert not webhooks._public(ipaddress.ip_address(ip))


def test_webhook_accepts_public_address():
    import ipaddress
    assert webhooks._public(ipaddress.ip_address("8.8.8.8"))


def test_webhook_delivery_does_not_follow_redirects(monkeypatch):
    monkeypatch.setattr(get_settings(), "webhook_allow_private", True)
    hits = []

    class Internal(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    class Redirect(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers.get("content-length", 0)))
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{internal.server_port}/latest/meta-data/")
            self.end_headers()

        def log_message(self, *a):
            pass

    internal = http.server.HTTPServer(("127.0.0.1", 0), Internal)
    redirect = http.server.HTTPServer(("127.0.0.1", 0), Redirect)
    for srv in (internal, redirect):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        code, err = webhooks._post(f"http://127.0.0.1:{redirect.server_port}/hook", b"{}",
                                   {"Content-Type": "application/json"})
        assert code == 302 and err == "HTTP 302"
        time.sleep(0.2)
        assert hits == []
    finally:
        internal.shutdown()
        redirect.shutdown()


def test_webhook_post_refuses_private_host_even_if_check_was_skipped(monkeypatch):
    monkeypatch.setattr(get_settings(), "webhook_allow_private", False)
    code, err = webhooks._post("https://127.0.0.1/hook", b"{}", {})
    assert code == 0 and "private" in err


# ---------------------------------------------------------------- F3: unsafe defaults


def test_strict_config_refuses_defaults():
    s = Settings(strict_config=True)
    problems = config_problems(s)
    assert any("MEDIA_READ_TOKEN" in p for p in problems) and any("COOKIE_SECURE" in p for p in problems)
    with pytest.raises(SystemExit):
        check_config(s)


def test_strict_config_accepts_installer_settings():
    check_config(Settings(strict_config=True, cookie_secure=True, media_read_token="a" * 48,
                          media_auth_callers="172.31.250.0/24"))


def test_cloud_role_is_always_strict():
    with pytest.raises(SystemExit):
        check_config(Settings(role="cloud"))


def test_non_strict_dev_machine_starts():
    check_config(Settings())


# ---------------------------------------------------------------- F4: login


def test_authenticator_code_works_once(client, make):
    u, secret = make.user()
    make.grant(u, "operator", "site", make.site())
    code = pyotp.TOTP(secret).now()
    body = {"username": u.username, "password": "correct horse", "totp": code}
    assert client.post("/app/v1/session/login", json=body).status_code == 200
    assert client.post("/app/v1/session/stepup", json={"totp": code}).status_code == 401  # replayed
    assert client.post("/app/v1/session/login", json=body).status_code == 401


def test_many_usernames_from_one_address_are_throttled(client, make, monkeypatch):
    from tt_server.api import session

    monkeypatch.setattr(get_settings(), "login_ip_max_failures", 5)
    monkeypatch.setattr(session, "FAILURES", session._FailuresByAddress())
    for i in range(5):
        assert client.post("/app/v1/session/login",
                           json={"username": f"nobody{i}", "password": "x"}).status_code == 401
    u, _ = make.user()
    r = client.post("/app/v1/session/login", json={"username": u.username, "password": "correct horse"})
    assert r.status_code == 429


def test_unknown_username_takes_as_long_as_a_wrong_password(client, make):
    u, _ = make.user()

    def timed(name):
        t = time.perf_counter()
        client.post("/app/v1/session/login", json={"username": name, "password": "wrong"})
        return time.perf_counter() - t

    timed("warm-up")
    known = min(timed(u.username) for _ in range(3))
    unknown = min(timed(f"ghost{uuid.uuid4().hex[:6]}") for _ in range(3))
    assert unknown > known * 0.5  # both run a full password hash


# ---------------------------------------------------------------- F5: media sign-in check


def test_media_auth_only_answers_the_media_server(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "media_auth_callers", "172.31.250.0/24")
    r = client.post("/media/auth", json={"action": "read", "path": "live/x", "user": "station", "password": "x",
                                         "ip": "127.0.0.1"})
    assert r.status_code == 403  # the test client is not on the station network


def test_media_auth_throttles_guessing(client, monkeypatch):
    from tt_server.api import media

    monkeypatch.setattr(media, "FAILURES", media._Failures())
    for _ in range(media._Failures.LIMIT):
        client.post("/media/auth", json={"action": "read", "path": "live/x", "user": "station", "password": "guess",
                                         "ip": "127.0.0.1"})
    tok = get_settings().media_read_token
    r = client.post("/media/auth", json={"action": "read", "path": "live/x", "user": "station", "password": tok,
                                         "ip": "127.0.0.1"})
    assert r.status_code == 429


# ---------------------------------------------------------------- F6: wristband code guessing


def test_wrong_wristband_codes_are_throttled(client, monkeypatch):
    from tt_server.api import session

    monkeypatch.setattr(get_settings(), "login_ip_max_failures", 3)
    monkeypatch.setattr(session, "FAILURES", session._FailuresByAddress())
    for _ in range(3):
        assert client.post("/app/v1/tracker/sessions",
                           json={"credential_token": uuid.uuid4().hex}).status_code == 401
    assert client.post("/app/v1/tracker/sessions", json={"credential_token": uuid.uuid4().hex}).status_code == 429


# ---------------------------------------------------------------- F7: uploaded video


def test_uploaded_files_are_opened_as_local_media_only():
    from tt_server.perception.frames import UPLOAD_INPUT_LIMITS

    i = UPLOAD_INPUT_LIMITS.index("-protocol_whitelist")
    assert UPLOAD_INPUT_LIMITS[i + 1] == "file"
    formats = UPLOAD_INPUT_LIMITS[UPLOAD_INPUT_LIMITS.index("-format_whitelist") + 1].split(",")
    assert "hls" not in formats and "concat" not in formats and "mp4" in formats


# ---------------------------------------------------------------- F11: CSV formulas


@pytest.mark.parametrize("value", ["=1+1", "+SUM(A1)", "-2+3", "@cmd", "\t=x"])
def test_csv_cells_cannot_start_formulas(value):
    assert csv_safe.cell(value) == "'" + value


def test_csv_keeps_numbers_and_plain_text():
    assert csv_safe.row([-5, 3.2, "G-1", "Kudremukh"]) == [-5, 3.2, "G-1", "Kudremukh"]


# ---------------------------------------------------------------- F12: live-video WebSocket


def test_overlay_websocket_refuses_other_origins_and_url_tokens(client, make):
    from starlette.websockets import WebSocketDisconnect

    site = make.site()
    login_as(client, make, "operator", site)
    url = f"/app/v1/sites/{site.id}/video-sources/{uuid.uuid4()}/overlay"
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
            url, headers={"origin": "https://evil.example"}) as ws:
        ws.receive_json()
    client.cookies.clear()
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(url + "?token=anything") as ws:
        ws.receive_json()
