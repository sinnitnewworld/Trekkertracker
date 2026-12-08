import { useCallback, useEffect, useState } from 'react';
import { AppShell, Button, Card, EmptyState, Skeleton } from '@trekker-tracker/ui';
import { api } from '../shared/api';
import { useStored } from '../shared/hooks';
import { Login } from '../shared/Login';
import type { Me, SiteRef } from '../shared/types';
import { AlertsPage } from './Alerts';
import { AttentionBanner, MyPages } from './Attention';
import { DronesPage } from './Drones';
import { CampsPage } from './Camps';
import { BriefingPage, IncidentPage, IncidentsPage } from './Incidents';
import { ReportsPage } from './Reports';
import { ReviewPage } from './Review';
import { SetupPage } from './Setup';
import { MapSetupPage } from './MapSetup';
import { StatusBanner } from '../shared/StatusBanner';
import { ShiftPage } from './Shift';
import { BreakGlassBanner, SupportPage } from './Support';
import { SyncStatusChip } from './Sync';
import { OverviewPage } from './Overview';
import { TreksPage } from './Treks';

function useHashRoute(): [string[], (to: string) => void] {
  const read = () => (window.location.hash.replace(/^#\/?/, '') || 'overview').split('/');
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const on = () => setRoute(read());
    window.addEventListener('hashchange', on);
    return () => window.removeEventListener('hashchange', on);
  }, []);
  return [route, (to: string) => { window.location.hash = `/${to}`; }];
}

export function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [sites, setSites] = useState<SiteRef[] | null>(null);
  const [siteId, setSiteId] = useStored<string | null>('tt.site', null);
  const [route, go] = useHashRoute();
  const [alertCount, setAlertCount] = useState(0);

  const loadMe = useCallback(async () => {
    try {
      setMe(await api<Me>('/app/v1/session/me'));
      setSites(await api<SiteRef[]>('/app/v1/session/sites'));
    } catch {
      setMe(null);
    }
  }, []);
  useEffect(() => void loadMe(), [loadMe]);

  if (me === undefined) return <div className="center-page"><div className="narrow"><Skeleton lines={4} /></div></div>;
  if (me === null) return <Login onDone={() => void loadMe()} />;
  if (!sites) return null;

  const logout = async () => {
    await api('/app/v1/session/logout', { method: 'POST' }).catch(() => undefined);
    setMe(null);
  };
  // Support engineers see no site data unless a site lead has let them in (break-glass, read only).
  const supportOnly = me.roles.length > 0 && me.roles.every((r) => ['support_engineer', 'break_glass'].includes(r.role));
  const glassSites = new Set(me.roles.filter((r) => r.role === 'break_glass').map((r) => r.site_id));
  if (supportOnly && !(siteId && glassSites.has(siteId))) {
    return (
      <AppShell site="Support" nav={[{ id: 'support', label: 'Support access', icon: 'help' }]} activeId="support" onNavigate={() => undefined}
        actions={<Button variant="ghost" onClick={logout}>Log out</Button>}>
        <SupportPage sites={sites} onOpen={(id) => { setSiteId(id); void loadMe(); }} />
      </AppShell>
    );
  }

  const site = sites.find((s) => s.id === siteId) ?? (sites.length === 1 ? sites[0] : undefined);
  if (!site) {
    return (
      <div className="center-page">
        <div className="narrow stack-lg">
          <h1 className="text-title">Choose a site</h1>
          {sites.length === 0 ? (
            <Card><EmptyState title="No sites yet" text="Ask your platform admin to give you a role at a site." /></Card>
          ) : (
            <div className="stack">
              {sites.map((s) => <Button key={s.id} block onClick={() => setSiteId(s.id)}>{s.name}</Button>)}
            </div>
          )}
        </div>
      </div>
    );
  }

  const [page, arg, sub] = route;
  if (page === 'incidents' && arg && sub === 'briefing') return <BriefingPage siteId={site.id} incidentId={arg} go={go} />;
  const isLead = me.roles.some((r) => r.site_id === site.id && r.role === 'site_lead');

  return (
    <AppShell
      site={site.name}
      activeId={page}
      onNavigate={(id) => go(id)}
      nav={[
        { id: 'overview', label: 'Overview', icon: 'dashboard' },
        { id: 'alerts', label: 'Alerts', icon: 'bell', count: alertCount },
        { id: 'incidents', label: 'Incidents', icon: 'siren' },
        { id: 'treks', label: 'Treks', icon: 'users' },
        { id: 'camps', label: 'Camps', icon: 'radio' },
        { id: 'drones', label: 'Drones', icon: 'drone' },
        { id: 'review', label: 'Review', icon: 'eye' },
        { id: 'shift', label: 'Shift', icon: 'timer' },
        { id: 'reports', label: 'Reports', icon: 'report' },
        ...(isLead ? [{ id: 'map', label: 'Map', icon: 'map' as const }, { id: 'setup', label: 'Setup', icon: 'settings' as const }] : []),
      ]}
      banner={<div className="stack"><StatusBanner siteId={site.id} /><BreakGlassBanner siteId={site.id} isLead={isLead} go={go} /><AttentionBanner siteId={site.id} go={go} /><MyPages siteId={site.id} go={go} /></div>}
      actions={
        <div className="row">
          <SyncStatusChip siteId={site.id} />
          {(sites.length > 1 || supportOnly) && <Button variant="ghost" onClick={() => setSiteId(null)}>{supportOnly ? 'Support access' : 'Switch site'}</Button>}
          <Button variant="ghost" onClick={logout}>Log out</Button>
        </div>
      }
    >
      {page === 'alerts' && <AlertsPage siteId={site.id} onCount={setAlertCount} go={go} />}
      {page === 'incidents' && !arg && <IncidentsPage siteId={site.id} go={go} />}
      {page === 'incidents' && arg && <IncidentPage siteId={site.id} incidentId={arg} go={go} />}
      {page === 'treks' && <TreksPage siteId={site.id} canSchedule={isLead} />}
      {page === 'camps' && <CampsPage siteId={site.id} canShift={me.roles.some((r) => (r.site_id === site.id && ['site_lead', 'operator'].includes(r.role)) || r.scope_type === 'platform')} />}
      {page === 'shift' && <ShiftPage siteId={site.id} />}
      {page === 'reports' && <ReportsPage siteId={site.id} roles={new Set(me.roles.filter((r) => r.site_id === site.id || r.scope_type === 'platform').map((r) => r.role))} />}
      {page === 'drones' && <DronesPage siteId={site.id} canEdit={me.roles.some((r) => (r.site_id === site.id && r.role === 'site_lead') || r.scope_type === 'platform')} />}
      {page === 'review' && <ReviewPage siteId={site.id} canAnswer={me.roles.some((r) => (r.site_id === site.id && ['site_lead', 'operator'].includes(r.role)) || r.scope_type === 'platform')} />}
      {page === 'setup' && isLead && <SetupPage siteId={site.id} />}
      {page === 'map' && isLead && <MapSetupPage siteId={site.id} />}
      {page === 'overview' && <OverviewPage siteId={site.id} go={go} onCount={setAlertCount} />}
    </AppShell>
  );
}
