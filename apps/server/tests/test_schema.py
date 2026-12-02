"""Schema rules: no personal data (T-PRV-1), migrations match models, required structures exist."""
import re

from alembic import command
from sqlalchemy import inspect

from tt_server.models import Base

# Tables about trekkers and bookings must have no column that could hold personal data (D12).
TREKKER_SCHEMAS = {"booking", "identity", "tracking"}
FORBIDDEN = re.compile(
    r"(^|_)(name|first_?name|last_?name|full_?name|phone|mobile|email|e_?mail|aadhaar|pan|passport|address|"
    r"dob|birth|age|gender|photo|face|selfie|nationality)($|_)", re.I)
ALLOWED = {("identity", "trek_group", "partner_label")}  # PII-screened at intake (T-REG-2)


def test_no_personal_data_columns_in_trekker_tables():
    offenders = []
    for t in Base.metadata.tables.values():
        if t.schema in TREKKER_SCHEMAS:
            for c in t.columns:
                if FORBIDDEN.search(c.name) and (t.schema, t.name, c.name) not in ALLOWED:
                    offenders.append(f"{t.schema}.{t.name}.{c.name}")
    assert offenders == [], f"Personal-data-like columns found: {offenders}"


def test_trekker_table_has_only_allowed_columns():
    t = Base.metadata.tables["identity.trekker"]
    assert {c.name for c in t.columns} == {"id", "site_id", "group_id", "short_code", "role", "status"}


def test_migrations_match_models(database):
    command.check(database)  # raises if models and migration differ


def test_database_has_all_tables(db):
    insp = inspect(db.bind)
    for t in Base.metadata.tables.values():
        assert insp.has_table(t.name, schema=t.schema), f"missing {t.schema}.{t.name}"


def test_site_level_zones_and_route_points_exist():
    zone = Base.metadata.tables["site_config.zone"]
    assert "site_id" in zone.columns and "route_id" not in zone.columns  # D40
    kinds = Base.metadata.tables["site_config.route_point"].columns["kind"]
    assert kinds is not None  # entry | exit | turnaround | camp (D47, D54)
