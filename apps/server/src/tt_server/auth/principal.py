"""Who is calling, what they may do, and where (T-ROLE-1, T-ROLE-2)."""
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.platform import RoleAssignment, User
from .roles import ROLE_PERMISSIONS

# A company-scope grant (company_manager, company_viewer) is not tied to one site. At a given site it gives only the
# permissions whose endpoints filter by the caller's own company (VAPT F1). Site-wide data such as the site's reports,
# billing and detections stays with site staff: those endpoints read every company's data at the site.
COMPANY_PERMISSIONS_AT_A_SITE = frozenset({"company.view", "company.users"})


@dataclass(frozen=True)
class Grant:
    role: str
    scope_type: str
    site_id: uuid.UUID | None
    control_point_id: uuid.UUID | None
    operator_account_id: uuid.UUID | None


@dataclass
class Principal:
    user_id: uuid.UUID
    kind: str
    grants: list[Grant] = field(default_factory=list)
    stepped_up: bool = False
    break_glass_sites: set = field(default_factory=set)

    def only_by_break_glass(self, permission: str, site_id: uuid.UUID | None) -> bool:
        """True when this permission at this site comes from break-glass alone (so the access is logged)."""
        if site_id not in self.break_glass_sites:
            return False
        return not any(permission in ROLE_PERMISSIONS[g.role] and g.role != "break_glass" and (
            g.scope_type == "platform" or g.scope_type == "company" or g.site_id == site_id) for g in self.grants)

    def permissions(self, site_id: uuid.UUID | None = None) -> set[str]:
        """Permissions that apply at a site (or platform-wide when site_id is None)."""
        perms: set[str] = set()
        for g in self.grants:
            if g.scope_type == "platform" or (
                site_id is not None and g.site_id == site_id and g.scope_type in {"site", "control_point", "company_site"}
            ):
                perms |= ROLE_PERMISSIONS[g.role]
            elif g.scope_type == "company":
                perms |= ROLE_PERMISSIONS[g.role] if site_id is None else \
                    ROLE_PERMISSIONS[g.role] & COMPANY_PERMISSIONS_AT_A_SITE
        return perms

    def can(self, permission: str, site_id: uuid.UUID | None = None) -> bool:
        return permission in self.permissions(site_id)

    def site_ids(self) -> set[uuid.UUID] | None:
        """Sites this principal may read. None means every site (platform scope)."""
        if any(g.scope_type == "platform" for g in self.grants):
            return None
        return {g.site_id for g in self.grants if g.site_id is not None}

    def operator_account_ids(self) -> set[uuid.UUID]:
        """Company scoping (ADR-018): company roles see only these accounts' data."""
        return {g.operator_account_id for g in self.grants if g.operator_account_id is not None}

    @property
    def is_company_only(self) -> bool:
        return bool(self.grants) and all(g.scope_type in {"company", "company_site"} for g in self.grants)


def load_principal(db: Session, user: User, at: datetime | None = None) -> Principal:
    at = at or datetime.now(UTC)
    rows = db.scalars(select(RoleAssignment).where(RoleAssignment.user_id == user.id)).all()
    grants = [
        Grant(r.role, r.scope_type, r.scope_id, r.control_point_id, r.operator_account_id)
        for r in rows
        if (r.valid_from is None or r.valid_from <= at) and (r.valid_until is None or r.valid_until > at)
    ]
    from ..models.platform import BreakGlassGrant  # noqa: PLC0415

    glass = db.scalars(select(BreakGlassGrant).where(
        BreakGlassGrant.user_id == user.id, BreakGlassGrant.status == "active", BreakGlassGrant.starts_at <= at,
        BreakGlassGrant.ends_at > at)).all()
    grants += [Grant("break_glass", "site", g.site_id, None, None) for g in glass if g.site_id]
    return Principal(user_id=user.id, kind=user.kind, grants=grants, break_glass_sites={g.site_id for g in glass})
