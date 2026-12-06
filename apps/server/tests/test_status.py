"""System status banner levels (T-OPS-4): background checks, no drone, no-fly, internet."""
from datetime import UTC, datetime, timedelta

from tt_server.aerial.profiles import profile_for
from tt_server.api.status import heartbeat_path, worker_beat
from tt_server.config import get_settings
from tt_server.models.operations import Drone

from .conftest import login_as


def test_status_levels(client, make, db, monkeypatch, tmp_path):
    monkeypatch.setenv("TT_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        site = make.site()
        login_as(client, make, "operator", site)
        url = f"/app/v1/sites/{site.id}/status"
        r = client.get(url).json()
        # No worker yet, no drone: GPS and scans only.
        assert r["level"] == "L3" and "No drone set up" in r["reasons"]
        assert "Background checks not started" in r["reasons"]

        db.add(Drone(site_id=site.id, label="Atom", model="Potensic Atom 2",
                     capability_profile=profile_for("Potensic Atom 2")))
        db.commit()
        worker_beat()
        r = client.get(url).json()
        assert r["level"] == "L0", r
        assert {c["key"]: c["state"] for c in r["checks"]}["worker"] == "ok"

        client.post(f"/app/v1/sites/{site.id}/no-fly", json={"reason": "weather", "note": "Storm"})
        r = client.get(url).json()
        assert r["level"] == "L3" and "No flying: weather" in r["reasons"]

        # The worker stopped: alerts no longer fire, so the screen says to use paper and radio.
        worker_beat(datetime.now(UTC) - timedelta(minutes=10))
        r = client.get(url).json()
        assert r["level"] == "L4" and any("stopped" in x for x in r["reasons"])
        assert heartbeat_path().parent == tmp_path

        # Someone from another site can't read it.
        login_as(client, make, "operator", make.site("Other"))
        assert client.get(url).status_code == 403
    finally:
        monkeypatch.delenv("TT_DATA_DIR")
        get_settings.cache_clear()


def test_the_dashboard_says_when_backups_have_stopped(client, make, monkeypatch, tmp_path):
    """A backup that failed while Docker was off once left an empty file and no warning."""
    from tt_server.api.status import backup_path

    monkeypatch.setenv("TT_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        site = make.site()
        login_as(client, make, "operator", site)
        url = f"/app/v1/sites/{site.id}/status"

        def backup():
            return next(c for c in client.get(url).json()["checks"] if c["key"] == "backup")

        assert backup()["state"] == "warn" and "None made yet" in backup()["detail"]
        backup_path().write_text((datetime.now(UTC) - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        assert backup()["state"] == "ok"
        backup_path().write_text((datetime.now(UTC) - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        r = client.get(url).json()
        assert backup()["state"] == "warn" and "No backup for 3 days" in r["reasons"]
    finally:
        monkeypatch.delenv("TT_DATA_DIR")
        get_settings.cache_clear()
