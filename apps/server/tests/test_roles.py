"""Role and permission rules from architecture doc 11 (D61)."""
import uuid

from tt_server.auth.principal import Grant, Principal
from tt_server.auth.roles import NEVER_STEP_UP, PERMISSIONS, ROLE_PERMISSIONS, ROLE_SCOPES, STEP_UP


def test_every_role_uses_known_permissions_and_has_scopes():
    for role, perms in ROLE_PERMISSIONS.items():
        assert perms <= PERMISSIONS, role
        assert role in ROLE_SCOPES, role


def test_only_operator_and_site_lead_can_escalate():  # D10, R2, T-ROLE-3
    assert {r for r, p in ROLE_PERMISSIONS.items() if "alert.escalate" in p} == {"operator", "site_lead"}
    assert {r for r, p in ROLE_PERMISSIONS.items() if "incident.manage" in p} == {"operator", "site_lead"}


def test_outsiders_never_see_video_or_evidence():  # R4, R5
    for role in ["company_manager", "company_viewer", "company_guide", "authority_viewer", "authority_approver",
                 "support_engineer", "finance", "guide"]:
        assert not ROLE_PERMISSIONS[role] & {"video.view", "evidence.view", "dashboard.view"}, role


def test_escalation_never_needs_step_up():  # R6
    assert not (STEP_UP & NEVER_STEP_UP)


def test_export_request_approve_execute_are_split():  # T-ROLE-8
    execute = {r for r, p in ROLE_PERMISSIONS.items() if "evidence.export.execute" in p}
    approve = {r for r, p in ROLE_PERMISSIONS.items() if "evidence.export.approve" in p}
    assert execute == {"compliance_officer"}
    assert not execute & approve


def _p(*grants):
    return Principal(user_id=uuid.uuid4(), kind="staff", grants=list(grants))


def test_site_scope_applies_only_at_that_site():
    a, b = uuid.uuid4(), uuid.uuid4()
    p = _p(Grant("operator", "site", a, None, None))
    assert p.can("alert.escalate", a)
    assert not p.can("alert.escalate", b)
    assert not p.can("alert.escalate", None)
    assert p.site_ids() == {a}


def test_platform_scope_applies_everywhere():
    p = _p(Grant("platform_admin", "platform", None, None, None))
    assert p.can("platform.admin", uuid.uuid4())
    assert p.site_ids() is None
    assert not p.can("alert.escalate", uuid.uuid4())  # admins don't make rescue decisions


def test_roles_combine():  # R9: pilot + operator at a camp
    s = uuid.uuid4()
    p = _p(Grant("pilot", "control_point", s, uuid.uuid4(), None), Grant("operator", "control_point", s, None, None))
    assert p.can("patrol.fly", s) and p.can("alert.escalate", s)


def test_company_roles_are_scoped_to_their_account():
    acct = uuid.uuid4()
    p = _p(Grant("company_viewer", "company", None, None, acct))
    assert p.is_company_only
    assert p.operator_account_ids() == {acct}
    assert p.can("company.view", uuid.uuid4())
    assert not p.can("dashboard.view", uuid.uuid4())
