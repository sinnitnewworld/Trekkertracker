from alembic import context
from geoalchemy2 import alembic_helpers
from sqlalchemy import create_engine, text

from tt_server.config import get_settings
from tt_server.models import SCHEMAS, Base

target_metadata = Base.metadata


def include_object(obj, name, type_, reflected, compare_to):
    # Ignore PostGIS's own tables (spatial_ref_sys, tiger, topology).
    if type_ == "table" and reflected and compare_to is None:
        return False
    return alembic_helpers.include_object(obj, name, type_, reflected, compare_to)


def run() -> None:
    url = context.config.get_main_option("sqlalchemy.url") or get_settings().database_url
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        for s in SCHEMAS:
            conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{s}"'))
    with engine.connect() as conn:
        context.configure(
            connection=conn,
            target_metadata=target_metadata,
            include_schemas=True,
            include_object=include_object,
            process_revision_directives=alembic_helpers.writer,
            render_item=alembic_helpers.render_item,
            version_table_schema="platform",
        )
        with context.begin_transaction():
            context.run_migrations()


run()
