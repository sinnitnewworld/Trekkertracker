"""Admin command line, used until the admin screens exist (R0/R1).

  tt-admin create-site --name "Route A test site" --utm-epsg 32643
  tt-admin create-user --username asha --kind staff --display-name "Asha (site lead)"   # prints TOTP secret
  tt-admin set-pin --username ravi                                                        # prompts for 6 digits
  tt-admin assign-role --username asha --role site_lead --scope site --site-id <uuid>
  tt-admin enrol-device --site-id <uuid> --kind checkpoint --label "Base phone 1"         # prints device token
"""
import argparse
import getpass
import uuid

from sqlalchemy import select

from . import audit
from .auth.roles import ROLE_SCOPES
from .auth.security import hash_secret, new_token, new_totp_secret, valid_pin
from .db import engine, get_session
from .models.platform import DeviceEnrolment, RoleAssignment, Site, User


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
    d = sub.add_parser("enrol-device")
    d.add_argument("--site-id", required=True)
    d.add_argument("--kind", choices=["checkpoint", "replica", "field_station", "camp_kit", "gateway"], required=True)
    d.add_argument("--label", required=True)
    a = ap.parse_args(argv)
    engine()
    db = next(get_session())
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
    elif a.cmd == "enrol-device":
        token, h = new_token()
        dev = DeviceEnrolment(site_id=uuid.UUID(a.site_id), kind=a.kind, label=a.label, token_hash=h)
        db.add(dev)
        audit.record(db, action="device.enrol", actor_kind="system", entity="device", entity_id=str(dev.id))
        db.commit()
        print(f"device {dev.id}\ndevice token (shown once): {token}")


if __name__ == "__main__":
    main()
