"""Admin command line, used until the admin screens exist (R0/R1).

  tt-admin create-site --name "Route A test site" --utm-epsg 32643
  tt-admin create-user --username asha --kind staff --display-name "Asha (site lead)"   # prints TOTP secret
  tt-admin set-pin --username ravi                                                        # prompts for 6 digits
  tt-admin assign-role --username asha --role site_lead --scope site --site-id <uuid>
  tt-admin enrol-device --kind checkpoint --label "Base phone 1" --link-base https://<station>  # code, link, QR
  tt-admin create-account --name "Trek Co"; tt-admin link-site --account-id <a> --site-id <s>
  tt-admin issue-api-key --account-id <a>                                                  # prints key once
  tt-admin model list | model install [dfine-s]                    # person-detection models (D74; internet once)
  tt-admin clear-activity [--yes]                                 # delete activity, keep logins and site setup
  tt-admin labels export --out DIR                                 # review answers as an evaluation set (D80)
  tt-admin model compare --labels DIR --candidate dfine-m          # is a new model better on our own footage? (D80)
  tt-admin model add dfine-s-aerial --file model.onnx --source "..." # register a model from tools/training
"""
import argparse
import getpass
import secrets
import uuid

from sqlalchemy import select

from . import audit
from .auth.roles import ROLE_SCOPES
from .auth.security import hash_secret, new_token, new_totp_secret, token_hash, valid_pin
from .db import engine, get_session
from .phone_setup import qr_text, safe_origin, setup_link
from .models.platform import ApiKey, DeviceEnrolment, OperatorAccount, OperatorSite, RoleAssignment, Site, User


def model_command(a) -> None:
    import json  # noqa: PLC0415
    import pathlib  # noqa: PLC0415

    from .config import get_settings  # noqa: PLC0415
    from .perception import models  # noqa: PLC0415
    from .perception.detector import ModelError  # noqa: PLC0415
    if a.action == "compare":
        from .perception import learning  # noqa: PLC0415
        from .perception.detector import get_detector  # noqa: PLC0415
        s = get_settings()
        if not a.labels or not a.candidate:
            raise SystemExit("usage: tt-admin model compare --labels DIR --candidate MODEL [--current MODEL]")
        folder = pathlib.Path(a.labels)
        results = [learning.score(get_detector(m, s.model_registry, s.model_dir, s.release_build), folder)
                   for m in (a.current or s.detector, a.candidate)]
        for r in results:
            print(f"{r['model']:12} found {r['found']} of {r['people']} confirmed people; called "
                  f"{r['still_called_person']} of {r['rejected_boxes']} rejected boxes a person"
                  + (f"; found {r['missed_found']} of {r['missed_by_ai']} people the AI had missed (marked on the "
                     "replay)" if r.get("missed_by_ai") else ""))
        print(learning.compare(*results))
        print("Nothing was switched. To use the candidate: set TT_DETECTOR to its id (a catalogue model needs "
              "tt-admin model install <id> first; one made with tools/training needs tt-admin model add).")
        return
    if a.action == "add":
        if not a.model_id or not a.file or not a.source:
            raise SystemExit('usage: tt-admin model add <new-id> --file model.onnx --source "fine-tuned from ... on ..." '
                             "[--licence Apache-2.0]")
        folder = pathlib.Path(a.dir or pathlib.Path(get_settings().data_dir) / "models")
        try:
            reg = models.add_local(a.file, a.model_id, folder, licence=a.licence, source=a.source)
        except (ModelError, OSError) as e:
            raise SystemExit(f"Not added: {e}") from e
        print(json.dumps({"added": a.model_id, "registry": str(reg)}))
        print(f"Not switched on. Check it first: tt-admin model compare --labels DIR --candidate {a.model_id}")
        return
    if a.action == "list":
        for m in models.listing():
            print(f"{m['id']:8} {m['title']}  [{m['licence']}, {m['size_mb']} MB]{'  (default)' if m['default'] else ''}")
            print(f"         {m['note']}")
        return
    folder = pathlib.Path(a.dir or pathlib.Path(get_settings().data_dir) / "models")
    try:
        reg = models.install(a.model_id or models.DEFAULT, folder)
    except (ModelError, OSError) as e:
        raise SystemExit(f"Not installed: {e}") from e
    print(json.dumps({"installed": a.model_id or models.DEFAULT, "registry": str(reg)}))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="tt-admin")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("create-site")
    s.add_argument("--name", required=True)
    s.add_argument("--utm-epsg", type=int, required=True)
    u = sub.add_parser("create-user")
    u.add_argument("--username", required=True)
    u.add_argument("--kind", choices=["staff", "company", "authority"], required=True)
    u.add_argument("--display-name", required=True)
    pn = sub.add_parser("set-pin")
    pn.add_argument("--username", required=True)
    r = sub.add_parser("assign-role")
    r.add_argument("--username", required=True)
    r.add_argument("--role", choices=sorted(ROLE_SCOPES), required=True)
    r.add_argument("--scope", choices=["platform", "site", "control_point", "company", "company_site"], required=True)
    r.add_argument("--site-id")
    r.add_argument("--operator-account-id")
    ac = sub.add_parser("create-account")
    ac.add_argument("--name", required=True)
    ls = sub.add_parser("link-site")
    ls.add_argument("--account-id", required=True)
    ls.add_argument("--site-id", required=True)
    ik = sub.add_parser("issue-api-key")
    ik.add_argument("--account-id", required=True)
    d = sub.add_parser("enrol-device")
    d.add_argument("--site-id", help="Can be left out when the station has only one site")
    d.add_argument("--kind", choices=["checkpoint", "replica", "field_station", "camp_kit", "gateway"], required=True)
    d.add_argument("--label", required=True)
    d.add_argument("--link-base", help="The station's address, e.g. https://192.168.0.105: also prints a setup link "
                   "and a QR code a checkpoint phone's camera opens (D75)")
    b = sub.add_parser("benchmark", help="How fast a model analyses video on this machine (T-OPS-3)")
    b.add_argument("--video", required=True)
    b.add_argument("--detector", default="test-marker")
    b.add_argument("--fps", type=float, default=5.0)
    b.add_argument("--batch", type=int, default=4)
    b.add_argument("--frames", type=int, default=0, help="Stop after this many frames (0: whole file)")
    md = sub.add_parser("model", help="Person-detection models: list, or install one (needs internet once; D74)")
    md.add_argument("action", choices=["list", "install", "compare", "add"])
    md.add_argument("model_id", nargs="?", default=None)
    md.add_argument("--dir", help="Where to keep models (default: the station's data folder, models/)")
    md.add_argument("--labels", help="compare: a folder made by `labels export`")
    md.add_argument("--candidate", help="compare: the model to test")
    md.add_argument("--current", help="compare: the model to test against (default: the station's own)")
    md.add_argument("--file", help="add: an ONNX model made with tools/training")
    md.add_argument("--source", help="add: where it came from, e.g. 'fine-tuned from dfine-s on HERIDAL + our marks'")
    md.add_argument("--licence", default="Apache-2.0", help="add: the trained model's licence (approved list only)")
    lb = sub.add_parser("labels", help="Review answers as an evaluation set (D80); never retrains anything")
    lb.add_argument("action", choices=["export"])
    lb.add_argument("--out", required=True)
    lb.add_argument("--site-id")
    ca = sub.add_parser("clear-activity", help="Delete treks, alerts, patrols, pictures and recordings; keep logins "
                                               "and site setup (used by trekker-station reset-data --keep-logins)")
    ca.add_argument("--yes", action="store_true", help="really delete (without it, only counts what would go)")
    mp = sub.add_parser("map-pack", help="Make the site's offline map pack (needs internet once; D72)")
    mp.add_argument("--site-id", help="The site's own pack (its published routes and zones)")
    mp.add_argument("--trail", help="A trail from the catalogue (its known points plus 5 km), e.g. kudremukh")
    mp.add_argument("--basemap-url", help="A Protomaps .pmtiles build (URL or file). Default: the newest daily build")
    mp.add_argument("--no-basemap", action="store_true", help="Terrain only")
    mp.add_argument("--no-terrain", action="store_true", help="Base map only")
    mp.add_argument("--margin-m", type=float, default=3000, help="Extra area around the routes and zones")
    mp.add_argument("--maxzoom", type=int, default=15)
    mp.add_argument("--sample", action="store_true", help="Made-up terrain for a demo; no internet, not real data")
    a = ap.parse_args(argv)
    if a.cmd == "benchmark":  # needs no database
        from .bench import main as bench  # noqa: PLC0415

        bench(a.video, a.detector, a.fps, a.batch, a.frames)
        return
    if a.cmd == "model":  # needs no database
        model_command(a)
        return
    engine()
    db = next(get_session())
    if a.cmd == "clear-activity":
        from . import reset  # noqa: PLC0415
        if not a.yes:
            print("Would empty:", ", ".join(reset.activity_tables()))
            print("Kept:", ", ".join(sorted(reset.KEEP)))
            return
        r = reset.clear_activity(db)
        print(f"Deleted {r['rows']} rows from {r['tables']} tables and {r['files']} files. Logins and site setup kept.")
        return
    if a.cmd == "create-site":
        site = Site(name=a.name, utm_epsg=a.utm_epsg)
        db.add(site)
        audit.record(db, action="site.create", actor_kind="system", entity="site", entity_id=str(site.id))
        db.commit()
        print(site.id)
    elif a.cmd == "create-user":
        pw = getpass.getpass("Password: ")
        secret = new_totp_secret()
        user = User(username=a.username, kind=a.kind, display_name=a.display_name, password_hash=hash_secret(pw),
                    totp_secret=secret)
        db.add(user)
        audit.record(db, action="user.create", actor_kind="system", entity="user", entity_id=str(user.id))
        db.commit()
        print(f"user {user.id}\nTOTP secret (add to an authenticator app): {secret}")
    elif a.cmd == "set-pin":
        user = db.scalars(select(User).where(User.username == a.username)).one()
        pin = getpass.getpass("6-digit PIN: ")
        if not valid_pin(pin):
            raise SystemExit("PIN must be exactly 6 digits")
        user.pin_hash = hash_secret(pin)
        audit.record(db, action="user.set_pin", actor_kind="system", entity="user", entity_id=str(user.id))
        db.commit()
    elif a.cmd == "assign-role":
        if a.scope not in ROLE_SCOPES[a.role]:
            raise SystemExit(f"{a.role} can't be assigned at scope {a.scope}; allowed: {sorted(ROLE_SCOPES[a.role])}")
        user = db.scalars(select(User).where(User.username == a.username)).one()
        ra = RoleAssignment(user_id=user.id, role=a.role, scope_type=a.scope,
                            scope_id=uuid.UUID(a.site_id) if a.site_id else None,
                            operator_account_id=uuid.UUID(a.operator_account_id) if a.operator_account_id else None)
        db.add(ra)
        audit.record(db, action="role.assign", actor_kind="system", entity="user", entity_id=str(user.id),
                     payload={"role": a.role, "scope": a.scope})
        db.commit()
    elif a.cmd == "create-account":
        acct = OperatorAccount(name=a.name)
        db.add(acct)
        audit.record(db, action="account.create", actor_kind="system", entity="operator_account", entity_id=str(acct.id))
        db.commit()
        print(acct.id)
    elif a.cmd == "map-pack":
        from . import catalogue, maps  # noqa: PLC0415
        if bool(a.site_id) == bool(a.trail):
            raise SystemExit("Give either --site-id or --trail")
        key, bbox = (uuid.UUID(a.site_id), None) if a.site_id else (maps.trail_key(a.trail), None)
        if a.trail:
            t = catalogue.trail(a.trail)
            if t is None or not catalogue.has_points(t):
                raise SystemExit(f"{a.trail}: not in the catalogue, or no known points yet")
            bbox = catalogue.bbox(t)
        try:
            if a.sample:
                man = maps.build_sample(db, key, margin_m=a.margin_m, progress=print, bbox=bbox)
            else:
                man = maps.build(db, key, basemap_url=a.basemap_url, basemap=not a.no_basemap,
                                 terrain=not a.no_terrain, margin_m=a.margin_m, maxzoom=a.maxzoom, progress=print,
                                 bbox=bbox)
        except maps.PackError as e:
            raise SystemExit(str(e)) from None
        print(f"Map pack ready: {man['size_bytes'] / 1e6:.1f} MB in {maps.pack_dir(key)}")
    elif a.cmd == "labels":
        import pathlib  # noqa: PLC0415

        from .perception import learning  # noqa: PLC0415
        ids = [uuid.UUID(a.site_id)] if a.site_id else db.scalars(select(Site.id)).all()
        if len(ids) != 1:
            raise SystemExit(f"This station has {len(ids)} sites: give --site-id")
        got = learning.export(db, ids[0], pathlib.Path(a.out))
        audit.record(db, action="labels.export", actor_kind="system", site_id=ids[0], payload=got)
        db.commit()
        print(f"Exported {got['images']} frames: {got['confirmed']} confirmed, {got['rejected']} rejected, to {a.out}")
        print("These frames show people: keep them on the station or an encrypted drive, and delete them when done.")
    elif a.cmd == "link-site":
        db.add(OperatorSite(operator_account_id=uuid.UUID(a.account_id), site_id=uuid.UUID(a.site_id)))
        db.commit()
    elif a.cmd == "issue-api-key":
        prefix = secrets.token_hex(4)
        key = f"tt_{prefix}_{secrets.token_urlsafe(32)}"
        db.add(ApiKey(operator_account_id=uuid.UUID(a.account_id), prefix=prefix, key_hash=token_hash(key),
                      scopes=["registrations:write", "registrations:read"]))
        audit.record(db, action="api_key.issue", actor_kind="system", entity="operator_account",
                     entity_id=a.account_id)
        db.commit()
        print(f"API key (shown once): {key}")
    elif a.cmd == "enrol-device":
        origin = None
        if a.link_base:
            origin = safe_origin(a.link_base)
            if not origin:
                raise SystemExit("--link-base must be an address like https://192.168.0.105")
        if a.site_id:
            site_id = uuid.UUID(a.site_id)
        else:
            ids = db.scalars(select(Site.id)).all()
            if len(ids) != 1:
                raise SystemExit(f"This station has {len(ids)} sites: give --site-id")
            site_id = ids[0]
        token, h = new_token()
        dev = DeviceEnrolment(site_id=site_id, kind=a.kind, label=a.label, token_hash=h)
        db.add(dev)
        audit.record(db, action="device.enrol", actor_kind="system", entity="device", entity_id=str(dev.id))
        db.commit()
        print(f"device {dev.id}\ndevice token (shown once): {token}")
        if origin and a.kind == "checkpoint":
            link = setup_link(origin, token)
            print(f"setup link (shown once): {link}\n")
            print(qr_text(link))


if __name__ == "__main__":
    main()
