"""The admin command line used during UAT before admin screens exist."""
import re

from sqlalchemy import select

from tt_server import cli
from tt_server.models.platform import RoleAssignment, Site, User


def test_cli_creates_site_user_role_and_device(database, db, capsys, monkeypatch):
    cli.main(["create-site", "--name", "CLI site", "--utm-epsg", "32643"])
    site_id = capsys.readouterr().out.strip()
    assert db.get(Site, __import__("uuid").UUID(site_id)) is not None

    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": "s3cret-pass" if "Password" in prompt else "123456")
    cli.main(["create-user", "--username", "cli-lead", "--kind", "staff", "--display-name", "CLI lead"])
    out = capsys.readouterr().out
    assert re.search(r"TOTP secret .*: [A-Z2-7]{32}", out)
    cli.main(["set-pin", "--username", "cli-lead"])
    cli.main(["assign-role", "--username", "cli-lead", "--role", "site_lead", "--scope", "site", "--site-id", site_id])
    user = db.scalars(select(User).where(User.username == "cli-lead")).one()
    assert user.pin_hash
    assert db.scalars(select(RoleAssignment).where(RoleAssignment.user_id == user.id)).one().role == "site_lead"

    cli.main(["enrol-device", "--site-id", site_id, "--kind", "checkpoint", "--label", "Base phone"])
    assert "device token (shown once):" in capsys.readouterr().out


def test_cli_refuses_role_at_wrong_scope(database):
    import pytest

    with pytest.raises(SystemExit, match="can't be assigned at scope"):
        cli.main(["assign-role", "--username", "x", "--role", "site_lead", "--scope", "platform"])


def test_cli_account_site_link_and_api_key(database, db, capsys):
    cli.main(["create-site", "--name", "Key site", "--utm-epsg", "32643"])
    site_id = capsys.readouterr().out.strip()
    cli.main(["create-account", "--name", "Trek Co"])
    acct = capsys.readouterr().out.strip()
    cli.main(["link-site", "--account-id", acct, "--site-id", site_id])
    cli.main(["issue-api-key", "--account-id", acct])
    out = capsys.readouterr().out
    assert re.search(r"API key \(shown once\): tt_[0-9a-f]{8}_\S+", out)


def test_benchmark_reports_fps_and_latency(tmp_path, capsys):
    import json
    import subprocess

    from tt_server.cli import main

    clip = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x2a6b2a:s=320x180:d=2:r=10",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    main(["benchmark", "--video", str(clip), "--fps", "5"])
    out = json.loads(capsys.readouterr().out)
    assert out["detector"] == "test-marker" and out["frames"] == 10
    assert out["analysed_fps"] > 0 and out["latency_ms_p95"] >= out["latency_ms_p50"]
