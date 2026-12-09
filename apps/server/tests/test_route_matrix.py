"""Security sweep over every guarded route (VAPT, December 2026).

For each route that needs a login, call it with placeholder ids and an empty body:
  * with no login → must be refused (401/403), never 2xx or 5xx;
  * as a site lead of ANOTHER site, on routes that name a site in the path → 403;
  * as a guide (check-in only) → no route needing another permission may answer 2xx;
  * with a broken site_id → a clean 4xx, never 5xx.
"""

import re
import uuid

from fastapi.routing import APIRoute

from tt_server.api import deps
from tt_server.auth.roles import ROLE_PERMISSIONS

from .conftest import login_as


def _flat(routes):
    for r in routes:
        if type(r).__name__ == "_IncludedRouter":
            yield from _flat(r.original_router.routes)
        else:
            yield r


def _guards(dep, out):
    for s in dep.dependencies:
        q = getattr(s.call, "__qualname__", "")
        if q.startswith(("require.<locals>", "require_any.<locals>")):
            cells = [c.cell_contents for c in (s.call.__closure__ or ())]
            perms = [x for x in cells if isinstance(x, str)]
            perms += [y for x in cells if isinstance(x, tuple) for y in x]
            out.add(("perm", tuple(perms)))
        elif s.call in (deps.current_session, deps.current_principal):
            out.add(("login", ()))
        _guards(s, out)


def _routes(app):
    for r in _flat(app.routes):
        if not isinstance(r, APIRoute):
            continue
        g: set = set()
        _guards(r.dependant, g)
        if not g:
            continue
        perms = {p for kind, ps in g if kind == "perm" for p in ps}
        for m in sorted(r.methods - {"HEAD", "OPTIONS"}):
            yield r.path, m, perms


def _fill(path, site):
    def sub(m):
        name = m.group(1).split(":")[0]
        if name == "site_id":
            return str(site)
        if name.endswith("id") or name in {"uid"}:
            return str(uuid.uuid4())
        return "x1"
    return re.sub(r"{([^}]+)}", sub, path)


def _call(client, method, url):
    return client.request(method, url, json={} if method in {"POST", "PUT", "PATCH"} else None)


def test_every_guarded_route_refuses_strangers_other_sites_and_bad_input(client, make):
    app = client.app
    rows = list(_routes(app))
    assert len(rows) > 150
    home, other = make.site("Home"), make.site("Other")
    bad: list[str] = []

    # 1. No login at all.
    for path, m, _ in rows:
        r = _call(client, m, _fill(path, other.id))
        if r.status_code < 400 or r.status_code >= 500:
            bad.append(f"anonymous {m} {path} → {r.status_code}")

    # 2. A site lead of another site, on routes that name the site.
    login_as(client, make, "site_lead", site=home)
    for path, m, perms in rows:
        if "{site_id}" not in path or not perms:
            continue
        r = _call(client, m, _fill(path, other.id))
        if r.status_code != 403:
            bad.append(f"other-site lead {m} {path} → {r.status_code}")
    # Broken site ids are refused cleanly, never a server error.
    for path, m, perms in rows:
        if "{site_id}" in path:
            r = _call(client, m, _fill(path, other.id).replace(str(other.id), "not-a-uuid"))
            if r.status_code >= 500:
                bad.append(f"bad site id {m} {path} → {r.status_code}")
    r = client.get("/app/v1/alerts", params={"site_id": "not-a-uuid"})
    assert r.status_code < 500, r.text
    client.post("/app/v1/session/logout")
    client.cookies.clear()

    # 3. A guide at the home site: nothing beyond check-in.
    login_as(client, make, "guide", site=home)
    guide = ROLE_PERMISSIONS["guide"]
    for path, m, perms in rows:
        if not perms or perms & guide:
            continue
        r = _call(client, m, _fill(path, home.id))
        if 200 <= r.status_code < 300 or r.status_code >= 500:
            bad.append(f"guide {m} {path} → {r.status_code}")

    assert not bad, "\n".join(bad)
