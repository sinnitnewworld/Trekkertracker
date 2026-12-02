from tt_server import audit
from tt_server.models.operations import AuditEvent


def test_audit_chain_links_and_detects_tampering(db):
    for i in range(5):
        audit.record(db, action=f"test.{i}", actor_kind="system", payload={"i": i})
    db.commit()
    assert audit.verify_chain(db)
    ev = db.query(AuditEvent).filter(AuditEvent.action == "test.2").one()
    ev.action = "test.tampered"
    db.commit()
    assert not audit.verify_chain(db)
    ev.action = "test.2"  # restore so other tests see a valid chain
    db.commit()
    assert audit.verify_chain(db)
