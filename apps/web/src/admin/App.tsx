import { useCallback, useEffect, useState } from 'react';
import { AppShell, Badge, Button, Card, DashboardGrid, EmptyState, Skeleton, TextField } from '@trekker-tracker/ui';
import { api } from '../shared/api';
import { usePoll } from '../shared/hooks';
import { Login } from '../shared/Login';
import { errorText, useStepUp } from '../shared/StepUp';
import type { Me } from '../shared/types';
import { when } from '../shared/when';

interface AdminSite {
  id: string; name: string; timezone: string; utm_epsg: number; retention: Record<string, number> | null;
  area_permission: { ref?: string; valid_until?: string } | null; power: string | null; activated_at: string | null; missing: string[];
}
interface Role { id: string; role: string; scope_type: string; site_id: string | null; site: string | null; company: string | null; valid_until: string | null }
interface AdminUser { id: string; username: string; display_name: string; kind: string; disabled: boolean; locked_local: boolean; has_pin: boolean; roles: Role[] }
interface Company { id: string; name: string; status: string; sites: { id: string; name: string }[]; api_keys: { id: string; prefix: string; created_at: string; revoked_at: string | null }[] }
interface Creds { username: string; password: string; totp_secret: string; otpauth: string; qr_image: string }
type Msg = { ok: boolean; text: string } | null;

const Note = ({ m }: { m: Msg }) => (m ? <p className={`notice ${m.ok ? 'is-ok' : 'is-error'}`} role="status">{m.text}</p> : null);
const nice = (s: string) => s.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());

/** Roles a platform admin gives, with the scopes each allows (architecture doc 11). */
const ROLES: { role: string; label: string; scopes: string[] }[] = [
  { role: 'site_lead', label: 'Site lead', scopes: ['site'] },
  { role: 'operator', label: 'Operator', scopes: ['site'] },
  { role: 'pilot', label: 'Pilot', scopes: ['site'] },
  { role: 'guide', label: 'Guide (ours)', scopes: ['site'] },
  { role: 'company_manager', label: 'Company manager', scopes: ['company'] },
  { role: 'company_viewer', label: 'Company viewer', scopes: ['company'] },
  { role: 'company_guide', label: 'Company guide', scopes: ['company_site'] },
  { role: 'authority_viewer', label: 'Authority viewer', scopes: ['site'] },
  { role: 'authority_approver', label: 'Authority approver', scopes: ['site'] },
  { role: 'compliance_officer', label: 'Compliance officer', scopes: ['platform', 'site'] },
  { role: 'support_engineer', label: 'Support engineer', scopes: ['platform', 'site'] },
  { role: 'finance', label: 'Finance', scopes: ['platform'] },
  { role: 'platform_admin', label: 'Platform admin', scopes: ['platform'] },
];

/** Admin (our head office): sites, people and their roles, trekking companies and their API keys. */
export function AdminApp() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const load = useCallback(async () => { try { setMe(await api<Me>('/app/v1/session/me')); } catch { setMe(null); } }, []);
  useEffect(() => void load(), [load]);
  const [page, setPage] = useState(() => window.location.hash.replace(/^#\/?/, '') || 'sites');
  useEffect(() => { const on = () => setPage(window.location.hash.replace(/^#\/?/, '') || 'sites'); window.addEventListener('hashchange', on); return () => window.removeEventListener('hashchange', on); }, []);
  if (me === undefined) return <div className="center-page"><div className="narrow"><Skeleton lines={4} /></div></div>;
  if (me === null) return <Login onDone={() => void load()} />;
  const logout = async () => { await api('/app/v1/session/logout', { method: 'POST' }).catch(() => 0); setMe(null); };
  if (!me.permissions_platform.includes('platform.admin')) {
    return (
      <div className="center-page"><div className="narrow stack">
        <Card><EmptyState title="For platform admins" text="This page sets up sites, people and companies. Your login doesn't have the platform admin role." /></Card>
        <Button variant="ghost" onClick={logout}>Log out</Button>
      </div></div>
    );
  }
  return (
    <AppShell site="Admin" activeId={page} onNavigate={(id) => { window.location.hash = `/${id}`; }}
      nav={[{ id: 'sites', label: 'Sites', icon: 'map' }, { id: 'people', label: 'People', icon: 'users' }, { id: 'companies', label: 'Companies', icon: 'route' }]}
      actions={<Button variant="ghost" onClick={logout}>Log out</Button>}>
      {page === 'sites' && <SitesPage />}
      {page === 'people' && <PeoplePage meId={me.user_id} />}
      {page === 'companies' && <CompaniesPage />}
    </AppShell>
  );
}

// ------------------------------------------------------------------ sites

function SitesPage() {
  const sites = usePoll<AdminSite[]>('/app/v1/admin/sites', 60000);
  const [name, setName] = useState('');
  const [epsg, setEpsg] = useState('32643');
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  async function create(e: React.FormEvent) {
    e.preventDefault(); setMsg(null);
    try { await run(() => api('/app/v1/admin/sites', { method: 'POST', json: { name, utm_epsg: Number(epsg), timezone: 'Asia/Kolkata' } })); setName(''); setMsg({ ok: true, text: 'Site created. Set how long data is kept and the permission to fly before it goes live.' }); await sites.reload(); }
    catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
  }
  return (
    <div className="stack-lg">
      <h1 className="text-title">Sites</h1>
      {!sites.data && <Card loading loadingHeight={160} />}
      {sites.data?.map((s) => <SiteCard key={s.id} site={s} onChange={sites.reload} />)}
      <Card title="Add a site">
        <form className="stack" onSubmit={create}>
          <TextField id="site-name" label="Site name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Kumara Parvatha trail" required minLength={2} />
          <TextField id="site-epsg" label="UTM zone (EPSG code)" inputMode="numeric" value={epsg} onChange={(e) => setEpsg(e.target.value.replace(/\D/g, ''))}
            hint="For distances in metres. Most of Karnataka: 32643 (zone 43N). East of 78° E: 32644." required />
          <div><Button type="submit" variant="primary" disabled={name.trim().length < 2}>Add site</Button></div>
          <Note m={msg} />
        </form>
        {prompt}
      </Card>
    </div>
  );
}

function SiteCard({ site, onChange }: { site: AdminSite; onChange: () => Promise<void> }) {
  const r = site.retention ?? {};
  const [ret, setRet] = useState({ routine_evidence_days: String(r.routine_evidence_days ?? ''), incident_evidence_days: String(r.incident_evidence_days ?? ''), raw_video_days: String(r.raw_video_days ?? ''), position_fix_days: String(r.position_fix_days ?? ''), min_evidence_days: String(r.min_evidence_days ?? '') });
  const [ref, setRef] = useState(site.area_permission?.ref ?? '');
  const [until, setUntil] = useState(site.area_permission?.valid_until?.slice(0, 10) ?? '');
  const [power, setPower] = useState(site.power ?? '');
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  async function act(fn: () => Promise<unknown>, ok: string) {
    setMsg(null);
    try { await run(fn); setMsg({ ok: true, text: ok }); await onChange(); } catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
  }
  const num = (v: string) => (v === '' ? undefined : Number(v));
  const setR = (k: keyof typeof ret) => (e: React.ChangeEvent<HTMLInputElement>) => setRet({ ...ret, [k]: e.target.value.replace(/\D/g, '') });
  return (
    <Card title={site.name} actions={site.activated_at ? <Badge tone="ok" icon="check">Live since {when(site.activated_at)}</Badge> : <Badge tone="neutral">Not live yet</Badge>}>
      <div className="stack">
        {site.missing.length > 0 && <p className="text-small">Before it goes live: {site.missing.join('; ')}.</p>}
        <form className="stack panel" aria-label={`How long data is kept at ${site.name}`} onSubmit={(e) => { e.preventDefault(); void act(() => api(`/app/v1/admin/sites/${site.id}/retention`, { method: 'PUT', json: { routine_evidence_days: num(ret.routine_evidence_days), incident_evidence_days: num(ret.incident_evidence_days), raw_video_days: num(ret.raw_video_days), position_fix_days: num(ret.position_fix_days), min_evidence_days: num(ret.min_evidence_days) } }), 'Saved.'); }}>
          <p className="text-body-strong">How long data is kept (days)</p>
          <p className="muted text-small">From the contract with this site. There are no defaults.</p>
          <div className="grid-2">
            <TextField id={`r1-${site.id}`} label="Evidence pictures" inputMode="numeric" value={ret.routine_evidence_days} onChange={setR('routine_evidence_days')} required />
            <TextField id={`r2-${site.id}`} label="Evidence of incidents" inputMode="numeric" value={ret.incident_evidence_days} onChange={setR('incident_evidence_days')} required />
            <TextField id={`r3-${site.id}`} label="Raw drone video" inputMode="numeric" value={ret.raw_video_days} onChange={setR('raw_video_days')} required />
            <TextField id={`r4-${site.id}`} label="GPS positions" inputMode="numeric" value={ret.position_fix_days} onChange={setR('position_fix_days')} required />
            <TextField id={`r5-${site.id}`} label="Evidence when minors were present (optional)" inputMode="numeric" value={ret.min_evidence_days} onChange={setR('min_evidence_days')} />
          </div>
          <div><Button type="submit">Save</Button></div>
        </form>
        <form className="stack panel" aria-label={`Permission to fly at ${site.name}`} onSubmit={(e) => { e.preventDefault(); void act(() => api(`/app/v1/admin/sites/${site.id}`, { method: 'PATCH', json: { area_permission_ref: ref, area_permission_valid_until: until ? new Date(`${until}T23:59:59`).toISOString() : undefined, power } }), 'Saved.'); }}>
          <p className="text-body-strong">Permission to fly and power</p>
          <div className="grid-2">
            <TextField id={`ap-${site.id}`} label="Permission reference" value={ref} onChange={(e) => setRef(e.target.value)} placeholder="e.g. DGCA or forest department letter number" />
            <TextField id={`apu-${site.id}`} label="Valid until" type="date" value={until} onChange={(e) => setUntil(e.target.value)} />
          </div>
          <TextField id={`pw-${site.id}`} label="Power setup" value={power} onChange={(e) => setPower(e.target.value)} placeholder="e.g. Solar panel, 100 Ah battery and UPS" />
          <div><Button type="submit">Save</Button></div>
        </form>
        {!site.activated_at && (
          <div><Button variant="primary" disabled={site.missing.length > 0} onClick={() => act(() => api(`/app/v1/admin/sites/${site.id}/activate`, { method: 'POST' }), 'The site is live.')}>Make the site live</Button></div>
        )}
        {prompt}
        <Note m={msg} />
      </div>
    </Card>
  );
}

// ------------------------------------------------------------------ people

function ShowOnce({ title, children, onDone }: { title: string; children: React.ReactNode; onDone: () => void }) {
  return (
    <div className="stack panel once" role="region" aria-label={title}>
      <p className="text-body-strong">{title}</p>
      <p className="text-small">Shown only now. Give it to them in person; it can't be shown again (you can make a new one).</p>
      {children}
      <div><Button onClick={onDone}>Done</Button></div>
    </div>
  );
}

function CredsView({ c }: { c: Creds }) {
  return (
    <div className="creds">
      <img src={c.qr_image} alt={`Authenticator code for ${c.username}`} width={164} height={164} />
      <dl className="kv">
        <dt>Username</dt><dd className="text-data">{c.username}</dd>
        <dt>Temporary password</dt><dd className="text-data">{c.password}</dd>
        <dt>Authenticator key</dt><dd className="text-data">{c.totp_secret}</dd>
      </dl>
      <p className="muted text-small">They log in with the username and password. They also scan the picture with an authenticator app (or type the key): risky actions, like publishing settings or exporting evidence, ask for its 6-digit code. It works offline.</p>
    </div>
  );
}

function PeoplePage({ meId }: { meId: string }) {
  const users = usePoll<AdminUser[]>('/app/v1/admin/users', 60000);
  const sites = usePoll<AdminSite[]>('/app/v1/admin/sites', 300000);
  const companies = usePoll<Company[]>('/app/v1/admin/companies', 300000);
  const [filter, setFilter] = useState('');
  const [username, setUsername] = useState('');
  const [display, setDisplay] = useState('');
  const [kind, setKind] = useState<'staff' | 'company' | 'authority'>('staff');
  const [account, setAccount] = useState('');
  const [shown, setShown] = useState<{ title: string; body: React.ReactNode } | null>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  async function create(e: React.FormEvent) {
    e.preventDefault(); setMsg(null);
    try {
      const r = await run(() => api<AdminUser & { credentials: Creds }>('/app/v1/admin/users', { method: 'POST', json: { username, display_name: display, kind, operator_account_id: kind === 'company' ? account : null } }));
      setShown({ title: `Login for ${r.display_name}`, body: <CredsView c={r.credentials} /> });
      setUsername(''); setDisplay(''); await users.reload();
    } catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
  }
  const list = (users.data ?? []).filter((u) => !filter || `${u.display_name} ${u.username}`.toLowerCase().includes(filter.toLowerCase()));
  return (
    <div className="stack-lg">
      <h1 className="text-title">People</h1>
      {shown && <ShowOnce title={shown.title} onDone={() => setShown(null)}>{shown.body}</ShowOnce>}
      <DashboardGrid>
          <Card span="wide" title="Everyone with a login" loading={!users.data}>
            <div className="stack">
              <TextField id="people-filter" label="Find someone" value={filter} onChange={(e) => setFilter(e.target.value)} />
              {list.length === 0 && <p className="muted">No one matches.</p>}
              <ul className="list people">
                {list.map((u) => <PersonRow key={u.id} u={u} me={u.id === meId} sites={sites.data ?? []} companies={companies.data ?? []} onShow={setShown} onChange={users.reload} />)}
              </ul>
            </div>
          </Card>
          <Card span="third" title="Add a person">
            <form className="stack" onSubmit={create}>
              <TextField id="new-display" label="Name shown to colleagues" value={display} onChange={(e) => setDisplay(e.target.value)} placeholder="e.g. Asha (site lead)" required minLength={2} />
              <TextField id="new-username" label="Username" value={username} onChange={(e) => setUsername(e.target.value.toLowerCase().replace(/[^a-z0-9._-]/g, ''))} hint="Lower case letters, digits, dot, dash" required minLength={3} autoCapitalize="off" />
              <label className="field-label">Works for
                <select className="select" aria-label="Works for" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
                  <option value="staff">Our team or the site</option><option value="company">A trekking company</option><option value="authority">A site authority</option>
                </select>
              </label>
              {kind === 'company' && (
                <label className="field-label">Company
                  <select className="select" aria-label="Company of the new person" value={account} onChange={(e) => setAccount(e.target.value)} required>
                    <option value="">Choose the company</option>
                    {companies.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </select>
                </label>
              )}
              <div><Button type="submit" variant="primary">Add and make a login</Button></div>
              <Note m={msg} />
            </form>
            {prompt}
          </Card>
      </DashboardGrid>
    </div>
  );
}

function PersonRow({ u, me, sites, companies, onShow, onChange }: { u: AdminUser; me: boolean; sites: AdminSite[]; companies: Company[]; onShow: (s: { title: string; body: React.ReactNode }) => void; onChange: () => Promise<void> }) {
  const [adding, setAdding] = useState(false);
  const [role, setRole] = useState('operator');
  const [site, setSite] = useState('');
  const [company, setCompany] = useState('');
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  const def = ROLES.find((r) => r.role === role)!;
  const [scope, setScope] = useState(def.scopes[0]);
  useEffect(() => setScope(def.scopes[0]), [def]);
  async function act<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setMsg(null);
    try { const r = await run(fn); await onChange(); return r; } catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); return undefined; }
  }
  const needsSite = scope === 'site' || scope === 'company_site';
  const needsCompany = scope === 'company' || scope === 'company_site';
  return (
    <li className="person">
      <div className="stack" style={{ gap: 4, minWidth: 0 }}>
        <span className="row"><strong>{u.display_name}</strong><span className="muted text-small text-data">{u.username}</span>
          {u.disabled && <Badge tone="neutral">Disabled</Badge>}{u.locked_local && <Badge tone="warning">Locked at a site</Badge>}</span>
        <span className="row wrap">
          {u.roles.length === 0 && <span className="muted text-small">No role yet</span>}
          {u.roles.map((r) => (
            <span key={r.id} className="chip">{nice(r.role)}{r.site ? ` · ${r.site}` : r.company ? ` · ${r.company}` : r.scope_type === 'platform' ? ' · all sites' : ''}
              {!me && <button type="button" aria-label={`Remove ${nice(r.role)}${r.site ? ` at ${r.site}` : ''} from ${u.display_name}`} onClick={() => act(() => api(`/app/v1/admin/roles/${r.id}`, { method: 'DELETE' }))}>×</button>}
            </span>
          ))}
        </span>
        {adding && (
          <form className="stack panel" aria-label={`Give ${u.display_name} a role`} onSubmit={async (e) => { e.preventDefault(); const ok = await act(() => api(`/app/v1/admin/users/${u.id}/roles`, { method: 'POST', json: { role, scope_type: scope, site_id: needsSite ? site : null, operator_account_id: needsCompany ? company : null } })); if (ok) setAdding(false); }}>
            <label className="field-label">Role
              <select className="select" aria-label="Role" value={role} onChange={(e) => setRole(e.target.value)}>
                {ROLES.map((r) => <option key={r.role} value={r.role}>{r.label}</option>)}
              </select>
            </label>
            {def.scopes.length > 1 && (
              <label className="field-label">Where
                <select className="select" aria-label="Where" value={scope} onChange={(e) => setScope(e.target.value)}>
                  {def.scopes.map((s) => <option key={s} value={s}>{s === 'platform' ? 'All sites' : 'One site'}</option>)}
                </select>
              </label>
            )}
            {needsSite && (
              <label className="field-label">Site
                <select className="select" aria-label="Site for the role" value={site} onChange={(e) => setSite(e.target.value)} required>
                  <option value="">Choose the site</option>
                  {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </label>
            )}
            {needsCompany && (
              <label className="field-label">Company
                <select className="select" aria-label="Company for the role" value={company} onChange={(e) => setCompany(e.target.value)} required>
                  <option value="">Choose the company</option>
                  {companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </label>
            )}
            <div className="row"><Button type="submit" variant="primary">Give role</Button><Button variant="ghost" onClick={() => setAdding(false)}>Cancel</Button></div>
          </form>
        )}
        {prompt}
        <Note m={msg} />
      </div>
      {!u.disabled ? (
        <div className="row wrap person-actions">
          <Button size="sm" onClick={() => setAdding(true)}>Give a role</Button>
          <Button size="sm" variant="ghost" onClick={async () => { const r = await act(() => api<{ credentials: Creds }>(`/app/v1/admin/users/${u.id}/reset`, { method: 'POST' })); if (r) onShow({ title: `New login for ${u.display_name}`, body: <CredsView c={r.credentials} /> }); }}>New password and code</Button>
          <Button size="sm" variant="ghost" onClick={async () => { const r = await act(() => api<{ pin: string }>(`/app/v1/admin/users/${u.id}/pin`, { method: 'POST' })); if (r) onShow({ title: `Checkpoint PIN for ${u.display_name}`, body: <p className="big-code text-data">{r.pin}</p> }); }}>New PIN</Button>
          {!me && <Button size="sm" variant="ghost" onClick={() => act(() => api(`/app/v1/admin/users/${u.id}/disable`, { method: 'POST' }))}>Disable</Button>}
        </div>
      ) : (
        <Button size="sm" onClick={() => act(() => api(`/app/v1/admin/users/${u.id}/enable`, { method: 'POST' }))}>Enable</Button>
      )}
    </li>
  );
}

// ------------------------------------------------------------------ companies

function CompaniesPage() {
  const companies = usePoll<Company[]>('/app/v1/admin/companies', 60000);
  const sites = usePoll<AdminSite[]>('/app/v1/admin/sites', 300000);
  const [name, setName] = useState('');
  const [shown, setShown] = useState<{ title: string; key: string } | null>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  async function act<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setMsg(null);
    try { const r = await run(fn); await companies.reload(); return r; } catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); return undefined; }
  }
  return (
    <div className="stack-lg">
      <h1 className="text-title">Trekking companies</h1>
      {shown && (
        <ShowOnce title={shown.title} onDone={() => setShown(null)}>
          <p className="big-code text-data break">{shown.key}</p>
          <p className="muted text-small">They send it as: Authorization: Bearer &lt;key&gt;. If it leaks, revoke it here and make a new one.</p>
        </ShowOnce>
      )}
      {prompt}
      <Note m={msg} />
      {!companies.data && <Card loading loadingHeight={120} />}
      {companies.data?.length === 0 && <Card><EmptyState title="No companies yet" text="Add the first one below." /></Card>}
      {companies.data?.map((c) => (
        <Card key={c.id} title={c.name}>
          <div className="stack">
            <p className="text-small">Books at: {c.sites.length ? c.sites.map((s) => s.name).join(', ') : 'no site yet'}</p>
            <label className="field-label">Let them book at
              <select className="select" aria-label={`Let ${c.name} book at`} value="" onChange={(e) => e.target.value && act(() => api(`/app/v1/admin/companies/${c.id}/sites`, { method: 'POST', json: { site_id: e.target.value } }))}>
                <option value="">Choose a site</option>
                {sites.data?.filter((s) => !c.sites.some((x) => x.id === s.id)).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </label>
            <div className="table-wrap" tabIndex={0}><table className="table">
              <caption className="text-small muted">Booking API keys</caption>
              <thead><tr><th>Key</th><th>Made</th><th>State</th><th>Action</th></tr></thead>
              <tbody>
                {c.api_keys.length === 0 && <tr><td colSpan={4} className="muted">None yet</td></tr>}
                {c.api_keys.map((k) => (
                  <tr key={k.id}><td className="text-data">{k.prefix}</td><td>{when(k.created_at)}</td>
                    <td>{k.revoked_at ? <Badge tone="neutral">Revoked</Badge> : <Badge tone="ok">In use</Badge>}</td>
                    <td>{!k.revoked_at && <Button size="sm" variant="ghost" onClick={() => act(() => api(`/app/v1/admin/api-keys/${k.id}`, { method: 'DELETE' }))}>Revoke</Button>}</td></tr>
                ))}
              </tbody>
            </table></div>
            <div><Button onClick={async () => { const r = await act(() => api<{ api_key: string }>(`/app/v1/admin/companies/${c.id}/api-keys`, { method: 'POST' })); if (r) setShown({ title: `New API key for ${c.name}`, key: r.api_key }); }}>Make an API key</Button></div>
          </div>
        </Card>
      ))}
      <Card title="Add a company">
        <form className="code-row" onSubmit={async (e) => { e.preventDefault(); const r = await act(() => api('/app/v1/admin/companies', { method: 'POST', json: { name } })); if (r) setName(''); }}>
          <TextField id="co-name" label="Company name" value={name} onChange={(e) => setName(e.target.value)} required minLength={2} />
          <Button type="submit" variant="primary" disabled={name.trim().length < 2}>Add</Button>
        </form>
      </Card>
    </div>
  );
}
