"""Roles and permissions, exactly as in architecture doc 11 (D61).

Roles map to permission sets in code, so any change goes through review (§11.6).
"""
from typing import Final

PERMISSIONS: Final = frozenset({
    "dashboard.view", "video.view", "evidence.view", "alert.handle", "alert.escalate", "incident.manage",
    "noflight.set", "patrol.fly", "checkin.all", "checkin.own_company", "checkin.override.approve",
    "turnback.approve", "stage.shift", "trek.close", "trekker.resolve", "config.edit", "config.publish",
    "site.settings", "shift.take", "company.view", "company.users", "authority.view", "report.view",
    "billing.view", "billing.manage", "evidence.export.request", "evidence.export.approve",
    "evidence.export.execute", "erasure.execute", "audit.view", "fleet.view", "release.deploy",
    "platform.admin", "model.publish", "user.lock_local", "breakglass.grant",
})

_OPERATOR = {
    "dashboard.view", "video.view", "evidence.view", "alert.handle", "alert.escalate", "incident.manage",
    "noflight.set", "checkin.all", "turnback.approve", "stage.shift", "trek.close", "config.edit",
    "shift.take", "company.view", "authority.view", "report.view", "fleet.view",
}

ROLE_PERMISSIONS: Final[dict[str, frozenset[str]]] = {
    # Our team
    "platform_admin": frozenset({"platform.admin", "model.publish", "release.deploy", "fleet.view", "audit.view",
                                 "report.view", "billing.view", "billing.manage", "company.users",
                                 "breakglass.grant"}),
    "site_lead": frozenset(_OPERATOR | {"patrol.fly", "checkin.override.approve", "trekker.resolve",
                                         "config.publish", "site.settings", "billing.view",
                                         "evidence.export.request", "evidence.export.approve", "audit.view",
                                         "user.lock_local", "breakglass.grant"}),
    "operator": frozenset(_OPERATOR),
    "pilot": frozenset({"dashboard.view", "video.view", "evidence.view", "noflight.set", "patrol.fly"}),
    "guide": frozenset({"checkin.all"}),
    "compliance_officer": frozenset({"evidence.view", "evidence.export.request", "evidence.export.execute",
                                     "erasure.execute", "audit.view"}),
    "support_engineer": frozenset({"fleet.view", "release.deploy"}),
    "finance": frozenset({"billing.view", "billing.manage", "report.view"}),
    # Trekking companies
    "company_manager": frozenset({"company.view", "company.users", "report.view", "billing.view"}),
    "company_viewer": frozenset({"company.view", "report.view"}),
    "company_guide": frozenset({"checkin.own_company"}),
    # Site authority
    "authority_viewer": frozenset({"authority.view", "report.view", "evidence.export.request"}),
    "authority_approver": frozenset({"authority.view", "report.view", "evidence.export.request",
                                     "evidence.export.approve"}),
    # Not assignable: comes only from an approved, time-limited break-glass grant (T-ROLE-10). Read-only.
    "break_glass": frozenset({"dashboard.view", "video.view", "evidence.view", "report.view", "audit.view"}),
}

# Which scope each role may be assigned at (doc 11 §11.2, §11.4).
ROLE_SCOPES: Final[dict[str, frozenset[str]]] = {
    "platform_admin": frozenset({"platform"}),
    "compliance_officer": frozenset({"platform", "site"}),
    "support_engineer": frozenset({"platform", "site"}),
    "finance": frozenset({"platform"}),
    "site_lead": frozenset({"site"}),
    "operator": frozenset({"site", "control_point"}),
    "pilot": frozenset({"site", "control_point"}),
    "guide": frozenset({"site"}),
    "company_manager": frozenset({"company"}),
    "company_viewer": frozenset({"company"}),
    "company_guide": frozenset({"company_site"}),
    "authority_viewer": frozenset({"site"}),
    "authority_approver": frozenset({"site"}),
    "break_glass": frozenset(),  # never assigned: only an approved break-glass grant gives it
}

# Actions that need a fresh second-factor check (doc 11 ⚠, T-ROLE-4).
STEP_UP: Final = frozenset({
    "config.publish", "site.settings", "company.users", "evidence.export.request", "evidence.export.approve",
    "evidence.export.execute", "erasure.execute", "platform.admin", "model.publish", "breakglass.grant",
})

# Never slowed down by step-up (R6): escalation and incident handling.
NEVER_STEP_UP: Final = frozenset({"alert.handle", "alert.escalate", "incident.manage"})
