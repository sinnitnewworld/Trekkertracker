const h = React.createElement, T = window.TT;
function Dashboard() {
  const [zone, setZone] = React.useState('z3');
  const [page, setPage] = React.useState('overview');
  const zones = [
    ['z1', 'Zone 1', 'clear', 6, 6], ['z2', 'Zone 2', 'clear', 4, 4], ['z3', 'Zone 3', 'alert', 14, 13],
    ['z4', 'Zone 4', 'warning', 3, 6], ['z5', 'Zone 5', 'stale'], ['z6', 'Zone 6', 'unknown'],
    ['z7', 'Zone 7', 'aerial_unavailable'], ['z8', 'Zone 8', 'clear', 0, 0],
  ].map(([id, label, status, seen, expected]) => ({ id, label, status, seen, expected }));
  return h(T.AppShell, {
    site: 'Route A · 14 Dec 2026', activeId: page, onNavigate: setPage,
    nav: [
      { id: 'overview', label: 'Overview', icon: 'dashboard' }, { id: 'map', label: 'Map', icon: 'map' },
      { id: 'alerts', label: 'Alerts', icon: 'bell', count: 2 }, { id: 'treks', label: 'Treks', icon: 'users' },
      { id: 'drones', label: 'Drones', icon: 'drone' }, { id: 'reports', label: 'Reports', icon: 'report' },
    ],
    actions: h(T.Button, { variant: 'ghost', iconOnly: true, icon: 'settings' }, 'Settings'),
    banner: h(T.SystemBanner, { level: 'L1', reasons: ['Internet lost at 10:41'], sync: { online: false, queued: 132, oldestMin: 14 } }),
  },
    h('h1', { className: 'text-display', style: { margin: 0 } }, 'Overview'),
    h(T.DashboardGrid, null,
      h(T.MetricCard, { span: 'third', label: 'On the trail', value: 96, of: 100, caption: '4 not yet scanned at Checkpoint 1' }),
      h(T.MetricCard, { span: 'third', label: 'Zones checked', value: 9, of: 12, status: 'stale', caption: 'Zone 5 last checked 14 min ago' }),
      h(T.MetricCard, { span: 'third', label: 'Open alerts', value: 2, status: 'alert', caption: 'Oldest 11 min ago' }),
      h(T.Card, { span: 'full', title: 'Zones along the route', actions: h('span', { className: 'text-small tt-muted' }, 'Updated 10:58') },
        h(T.ZoneStrip, { zones, selectedId: zone, onSelect: setZone })),
      h(T.AlertCard, { className: 'tt-span-wide', threshold: 0.6, alert: { id: 'a1', title: 'Possible lost or injured trekker', rule: 'Off the trail and not moving', zone: 'Zone 3', severity: 'critical', confidence: 0.78, ageMin: 11, coords: '13.2123, 75.2551', context: '82 m from the trail for 11 minutes. Group G-12 is expected nearby.', status: 'open' } }),
      h(T.Card, { span: 'third', title: 'Incident INC-0412', actions: h(T.StatusBadge, { status: 'alert', label: 'Open' }) },
        h(T.IncidentTimeline, { steps: [
          { label: 'Opened', at: '11:09', by: 'Control room', state: 'done' },
          { label: 'Team told', at: '11:10', by: 'Radio', state: 'done' },
          { label: 'On the way', at: '11:12', state: 'current' },
          { label: 'Arrived', state: 'pending' }, { label: 'Resolved', state: 'pending' } ] })),
      h(T.Card, { span: 'wide', title: 'Map', loading: true, loadingHeight: 280 }),
      h(T.Card, { span: 'third', title: 'Drone' },
        h(T.EmptyState, { icon: 'drone', title: 'No drone in the air', text: 'Zone 5 and Zone 6 need a check.', action: h(T.Button, { variant: 'primary', icon: 'drone' }, 'Start patrol') })),
    ));
}
ReactDOM.createRoot(document.getElementById('root')).render(h(Dashboard));
