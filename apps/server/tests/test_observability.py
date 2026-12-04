"""T-OPS-6: JSON logs and Prometheus metrics, with no personal data or real ids in labels."""
import json
import logging

from tt_server.observability import JsonFormatter

from .conftest import login_as


def test_metrics_count_requests_by_route_template(client, make):
    site = make.site()
    login_as(client, make, "operator", site)
    client.get(f"/app/v1/sites/{site.id}/status")
    text = client.get("/metrics").text
    assert 'route="/app/v1/sites/{site_id}/status"' in text and str(site.id) + "/status" not in text
    assert "tt_http_request_duration_seconds_bucket" in text and "tt_degradation_level" in text


def test_metrics_need_the_token_from_other_machines(client, monkeypatch):
    from tt_server.config import get_settings

    monkeypatch.setenv("TT_METRICS_TOKEN", "s3cret")
    get_settings.cache_clear()
    try:
        assert client.get("/metrics").status_code == 403
        assert client.get("/metrics", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    finally:
        monkeypatch.delenv("TT_METRICS_TOKEN")
        get_settings.cache_clear()


def test_json_log_lines():
    r = logging.LogRecord("tt.http", logging.INFO, __file__, 1, "request", None, None)
    r.route, r.status = "/app/v1/sites/{site_id}/status", 200
    out = json.loads(JsonFormatter().format(r))
    assert out["msg"] == "request" and out["route"].endswith("/status") and out["status"] == 200
