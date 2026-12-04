import React from 'react';
import { icons, type IconName } from './icons';

/* Domain types (see docs/TRD.md §7.3 and docs/architecture/03-edge-case-architecture.md §3.4.1) */
export type ZoneStatus = 'clear' | 'warning' | 'alert' | 'stale' | 'unknown' | 'aerial_unavailable';
export type Tone = 'ok' | 'warning' | 'alert' | 'neutral' | 'brand';
export type Severity = 'critical' | 'warning' | 'info';
export type DegradationLevel = 'L0' | 'L1' | 'L2' | 'L3' | 'L4';

const cx = (...c: Array<string | false | null | undefined>) => c.filter(Boolean).join(' ');

/* ================================================================== */
/* Foundations                                                        */
/* ================================================================== */

export interface IconProps {
  name: IconName;
  /** Pixel size. Default 16. */
  size?: number;
  /** Accessible name. Only when the icon is shown without text. */
  label?: string;
  className?: string;
}

/** A Lucide icon in the current text colour. */
export function Icon({ name, size = 16, label, className }: IconProps) {
  return (
    <svg
      className={cx('tt-icon', className)}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      dangerouslySetInnerHTML={{ __html: icons[name] }}
    />
  );
}

export interface SkeletonProps {
  /** Number of text lines. Default 3. Ignored when height is set. */
  lines?: number;
  /** A single block of this height (e.g. for a chart, map or image). */
  height?: number | string;
  className?: string;
}

/** Grey placeholder shapes shown while content loads. */
export function Skeleton({ lines = 3, height, className }: SkeletonProps) {
  if (height != null) return <div className={cx('tt-skel', 'tt-skel--block', className)} style={{ height }} aria-hidden="true" />;
  return (
    <div className={cx('tt-skel-lines', className)} aria-hidden="true">
      {Array.from({ length: lines }, (_, i) => (
        <div key={i} className="tt-skel" style={{ width: i === lines - 1 && lines > 1 ? '60%' : '100%' }} />
      ))}
    </div>
  );
}

/* ================================================================== */
/* Actions and inputs                                                 */
/* ================================================================== */

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  /** primary: the main action. secondary: everything else. ghost: quiet actions in lists. danger: Escalate only. */
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  /** sm is for dense desktop tables only. On touch screens every button is at least 44px. */
  size?: 'sm' | 'md';
  icon?: IconName;
  /** Square button with only an icon; children (a string) becomes its accessible name. */
  iconOnly?: boolean;
  /** Shows a spinner and blocks repeat presses while an action is running. */
  loading?: boolean;
  /** Stretches to the full width of its container (phones, dialogs). */
  block?: boolean;
}

export function Button({ variant = 'secondary', size = 'md', icon, iconOnly, loading, block, children, className, type = 'button', disabled, ...rest }: ButtonProps) {
  return (
    <button
      type={type}
      className={cx('tt-btn', `tt-btn--${variant}`, size === 'sm' && 'tt-btn--sm', iconOnly && 'tt-btn--icon', block && 'tt-btn--block', 'text-body-strong', className)}
      aria-label={iconOnly && typeof children === 'string' ? children : undefined}
      aria-busy={loading || undefined}
      disabled={disabled || loading}
      {...rest}
    >
      {loading ? <span className="tt-spinner" aria-hidden="true" /> : icon && <Icon name={icon} size={16} />}
      {!iconOnly && children}
    </button>
  );
}

export interface TextFieldProps extends React.InputHTMLAttributes<HTMLInputElement> {
  id: string;
  label: string;
  hint?: string;
  /** What went wrong and how to fix it. */
  error?: string;
  /** Monospace for codes, IDs and coordinates. */
  mono?: boolean;
}

export function TextField({ id, label, hint, error, mono, className, ...rest }: TextFieldProps) {
  const describedBy = [hint && !error && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ') || undefined;
  return (
    <div className={cx('tt-field', error && 'has-error', className)}>
      <label htmlFor={id} className="text-body-strong">{label}</label>
      <input id={id} className={cx('tt-input', mono ? 'text-data' : 'text-body')} aria-invalid={!!error} aria-describedby={describedBy} {...rest} />
      {hint && !error && <span id={`${id}-hint`} className="text-small tt-muted">{hint}</span>}
      {error && (
        <span id={`${id}-error`} className="text-small tt-field__error">
          <Icon name="alert" size={14} /> {error}
        </span>
      )}
    </div>
  );
}

/* ================================================================== */
/* Status                                                             */
/* ================================================================== */

export interface BadgeProps {
  tone: Tone;
  icon?: IconName;
  /** Solid fill. Use only for the most important badge on a card (e.g. an open alert). */
  solid?: boolean;
  children: React.ReactNode;
  className?: string;
}

// Status never relies on colour alone: ok, warning and alert badges get an icon even when none is passed.
const TONE_ICON: Partial<Record<Tone, IconName>> = { ok: 'check', warning: 'warning', alert: 'alert' };

/** A small label with a colour, an icon and a word. */
export function Badge({ tone, icon, solid, children, className }: BadgeProps) {
  const shown = icon ?? TONE_ICON[tone];
  return (
    <span className={cx('tt-badge', `tt-badge--${tone}`, solid && 'is-solid', 'text-small', className)}>
      {shown && <Icon name={shown} size={14} />}
      {children}
    </span>
  );
}

const STATUS: Record<ZoneStatus, { tone: Tone; icon: IconName; label: string; solid?: boolean }> = {
  clear: { tone: 'ok', icon: 'check', label: 'All clear' },
  warning: { tone: 'warning', icon: 'warning', label: 'Needs attention' },
  stale: { tone: 'warning', icon: 'stale', label: 'Check overdue' },
  alert: { tone: 'alert', icon: 'alert', label: 'Alert', solid: true },
  unknown: { tone: 'neutral', icon: 'unknown', label: 'Not checked' },
  aerial_unavailable: { tone: 'neutral', icon: 'noFly', label: 'No drone check' },
};

/** Plain-language label for a zone status. */
export const statusLabel = (s: ZoneStatus) => STATUS[s].label;

export interface StatusBadgeProps {
  status: ZoneStatus;
  /** A more specific word, e.g. "Count mismatch", "Late 18 min", or for aerial_unavailable "No-fly", "Weather", "Night". */
  label?: string;
  className?: string;
}

/** The status of a zone, group or item: green all clear, amber needs attention, red alert, grey no information. */
export function StatusBadge({ status, label, className }: StatusBadgeProps) {
  const m = STATUS[status];
  return (
    <Badge tone={m.tone} icon={m.icon} solid={m.solid} className={className}>
      {label ?? m.label}
    </Badge>
  );
}

export interface ZoneCell {
  id: string;
  /** e.g. "Zone 4" */
  label: string;
  status: ZoneStatus;
  seen?: number;
  expected?: number;
}

export interface ZoneStripProps {
  zones: ZoneCell[];
  selectedId?: string;
  onSelect?: (id: string) => void;
  className?: string;
}

/** Every zone of the route in order, with its status and people seen against people expected. Wraps on small screens. */
export function ZoneStrip({ zones, selectedId, onSelect, className }: ZoneStripProps) {
  return (
    <ol className={cx('tt-zones', className)} aria-label="Zones along the route">
      {zones.map((z) => {
        const m = STATUS[z.status];
        return (
          <li key={z.id}>
            <button
              type="button"
              className={cx('tt-zone', `tt-zone--${m.tone}`, z.id === selectedId && 'is-selected')}
              aria-pressed={z.id === selectedId}
              onClick={() => onSelect?.(z.id)}
            >
              <span className="tt-zone__top">
                <span className="text-body-strong">{z.label}</span>
                <Icon name={m.icon} size={16} label={m.label} />
              </span>
              <span className="text-small tt-muted">
                {z.seen != null ? `${z.seen}${z.expected != null ? ` of ${z.expected}` : ''} seen` : m.label}
              </span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}

export interface ConfidenceMeterProps {
  /** 0–1 */
  value: number;
  /** The site's alert threshold, 0–1. */
  threshold?: number;
  label?: string;
  className?: string;
}

/** How sure the AI is, as a bar and a percentage. */
export function ConfidenceMeter({ value, threshold, label = 'AI confidence', className }: ConfidenceMeterProps) {
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <div className={cx('tt-conf', className)}>
      <div className="tt-conf__row">
        <span className="text-small tt-muted">{label}</span>
        <span className="text-body-strong tt-num">{pct}%</span>
      </div>
      <span className="tt-conf__track" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label={label}>
        <span className="tt-conf__fill" style={{ width: `${pct}%` }} />
        {threshold != null && <span className="tt-conf__tick" style={{ left: `${Math.round(threshold * 100)}%` }} title={`Alert threshold ${Math.round(threshold * 100)}%`} />}
      </span>
    </div>
  );
}

type Translate = (text: string, vars?: Record<string, string | number>) => string;
const fill: Translate = (s, v) => (v ? s.replace(/\{(\w+)\}/g, (m, k: string) => (k in v ? String(v[k]) : m)) : s);
let translate: Translate = fill;
/** Lets an app show these components' own words in its language (the phone screens: Kannada and Hindi). The English
 * text is the key; `{name}` marks a value filled in. Without this, the words stay English. */
export function setTranslate(fn: Translate) { translate = fn; }
const tr: Translate = (s, v) => translate(s, v);

const LEVEL: Record<DegradationLevel, { title: string; tone: Tone; icon: IconName }> = {
  L0: { title: 'All systems working', tone: 'ok', icon: 'check' },
  L1: { title: 'No internet. Everything here still works.', tone: 'neutral', icon: 'offline' },
  L2: { title: 'Drone view limited', tone: 'warning', icon: 'warning' },
  L3: { title: 'No drone. Using GPS and checkpoint scans only.', tone: 'warning', icon: 'noFly' },
  L4: { title: 'System down. Use the paper pack and radio.', tone: 'alert', icon: 'alert' },
};

export interface SystemBannerProps {
  level: DegradationLevel;
  /** Short reasons, e.g. "Internet lost at 10:41". */
  reasons?: string[];
  sync?: { online: boolean; queued: number; oldestMin?: number };
  className?: string;
}

/** One line at the top of every screen: is the system fully working, and is data synced. */
export function SystemBanner({ level, reasons = [], sync, className }: SystemBannerProps) {
  // Level 0 with something to look at (e.g. disk filling up) is not "all working": say so, in amber, not red.
  const m = level === 'L0' && reasons.length > 0 ? { title: 'Working. Something needs a look', tone: 'warning' as Tone, icon: 'warning' as IconName } : LEVEL[level];
  return (
    <div className={cx('tt-banner', `tt-banner--${m.tone}`, className)} role="status">
      <Icon name={m.icon} size={18} />
      <div className="tt-banner__text">
        <span className="text-body-strong">{tr(m.title)}</span>
        {reasons.length > 0 && <span className="text-small tt-banner__reasons">{reasons.join(' · ')}</span>}
      </div>
      {sync && (
        <span className="tt-banner__sync text-small">
          <Icon name={sync.online ? 'sync' : 'offline'} size={14} />
          {sync.online && sync.queued === 0 ? tr('Up to date') : `${tr('{n} waiting to sync', { n: sync.queued })}${sync.oldestMin != null ? ` · ${tr('{n} min', { n: sync.oldestMin })}` : ''}`}
        </span>
      )}
    </div>
  );
}

/* ================================================================== */
/* Layout                                                             */
/* ================================================================== */

export interface NavItem {
  id: string;
  label: string;
  icon: IconName;
  /** A count shown on the item, e.g. open alerts. */
  count?: number;
}

export interface AppShellProps {
  product?: string;
  /** The trail or site, e.g. "Route A · 14 Dec". */
  site: string;
  nav: NavItem[];
  activeId: string;
  onNavigate?: (id: string) => void;
  /** Usually a SystemBanner. */
  banner?: React.ReactNode;
  /** Right side of the top bar: user, theme switch. */
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}

/**
 * The frame of every operator screen. Desktop (≥1024px): side navigation.
 * Tablet (640–1023px): icon rail. Phone (<640px): bottom tab bar with up to 5 items.
 */
export function AppShell({ product = 'Trekker Tracker', site, nav, activeId, onNavigate, banner, actions, children, className }: AppShellProps) {
  // Phones show 5 tabs: with more pages, the first 4 and "More", which opens the rest.
  const [moreOpen, setMoreOpen] = React.useState(false);
  const overflow = nav.length > 5;
  const extraIds = new Set(overflow ? nav.slice(4).map((n) => n.id) : []);
  const extraActive = extraIds.has(activeId);
  const extraCount = nav.filter((n) => extraIds.has(n.id)).reduce((a, n) => a + (n.count ?? 0), 0);
  const item = (n: NavItem) => (
    <li key={n.id} className={extraIds.has(n.id) ? 'tt-nav__extra' : undefined}>
      <a
        href={`#${n.id}`}
        className={cx('tt-nav__item', n.id === activeId && 'is-active')}
        aria-current={n.id === activeId ? 'page' : undefined}
        onClick={(e) => {
          setMoreOpen(false);
          if (onNavigate) {
            e.preventDefault();
            onNavigate(n.id);
          }
        }}
      >
        <Icon name={n.icon} size={20} />
        <span className="tt-nav__label">{n.label}</span>
        {n.count ? <span className="tt-nav__count text-small">{n.count}</span> : null}
      </a>
    </li>
  );
  return (
    <div className={cx('tt-shell', className)}>
      <header className="tt-topbar">
        <div className="tt-topbar__brand">
          <span className="text-heading">{product}</span>
          <span className="text-small tt-muted tt-topbar__site">{site}</span>
        </div>
        {actions && <div className="tt-topbar__actions">{actions}</div>}
      </header>
      <nav className={cx('tt-nav', overflow && 'has-more', moreOpen && 'is-more-open')} aria-label={tr('Main')}>
        <ul id="tt-nav-list">
          {nav.map(item)}
          {overflow && (
            <li className="tt-nav__more">
              <button type="button" className={cx('tt-nav__item', extraActive && 'is-active')} aria-expanded={moreOpen}
                aria-controls="tt-nav-list" onClick={() => setMoreOpen(!moreOpen)}>
                <Icon name="menu" size={20} />
                <span className="tt-nav__label">{tr('More')}</span>
                {extraCount ? <span className="tt-nav__count text-small">{extraCount}</span> : null}
              </button>
            </li>
          )}
        </ul>
      </nav>
      <main className="tt-main">
        {banner && <div className="tt-main__banner">{banner}</div>}
        {children}
      </main>
    </div>
  );
}

export interface DashboardGridProps {
  children: React.ReactNode;
  className?: string;
}

/** Responsive grid for Cards: 12 columns on desktop, 6 on tablet, 1 on phones. Set each Card's span. */
export function DashboardGrid({ children, className }: DashboardGridProps) {
  return <div className={cx('tt-grid', className)}>{children}</div>;
}

export interface CardProps {
  title?: string;
  /** Right side of the header: a badge, a count or ghost buttons. */
  actions?: React.ReactNode;
  children?: React.ReactNode;
  /** Width inside a DashboardGrid. full = whole row, wide = 2/3, half, third. Phones always stack. */
  span?: 'full' | 'wide' | 'half' | 'third';
  /** Shows a skeleton instead of children. */
  loading?: boolean;
  /** Height of the loading placeholder for maps, video and charts. Default: three text lines. */
  loadingHeight?: number;
  /** No body padding, for lists and tables. */
  flush?: boolean;
  className?: string;
}

/** The basic container of the dashboard. */
export function Card({ title, actions, children, span, loading, loadingHeight, flush, className }: CardProps) {
  return (
    <section className={cx('tt-card', span && `tt-span-${span}`, className)} aria-label={title} aria-busy={loading || undefined}>
      {(title || actions) && (
        <header className="tt-card__head">
          {title && <h2 className="text-heading">{title}</h2>}
          {actions && <div className="tt-card__actions">{actions}</div>}
        </header>
      )}
      <div className={cx('tt-card__body', flush && !loading && 'is-flush')}>{loading ? (loadingHeight ? <Skeleton height={loadingHeight} /> : <Skeleton lines={3} />) : children}</div>
    </section>
  );
}

export interface MetricCardProps {
  label: string;
  value: React.ReactNode;
  /** Shown as "of N". */
  of?: number;
  status?: ZoneStatus;
  caption?: string;
  loading?: boolean;
  span?: CardProps['span'];
  className?: string;
}

/** One number people check often, e.g. "96 of 100 on the trail". */
export function MetricCard({ label, value, of, status, caption, loading, span, className }: MetricCardProps) {
  return (
    <section className={cx('tt-card', 'tt-metric', span && `tt-span-${span}`, className)} aria-busy={loading || undefined}>
      <div className="tt-metric__head">
        <span className="text-body tt-muted">{label}</span>
        {status && !loading && <StatusBadge status={status} />}
      </div>
      {loading ? (
        <Skeleton height={36} />
      ) : (
        <div className="text-number tt-num">
          {value}
          {of != null && <span className="tt-metric__of text-body tt-muted"> of {of}</span>}
        </div>
      )}
      {caption && !loading && <div className="text-small tt-muted">{caption}</div>}
    </section>
  );
}

export interface EmptyStateProps {
  icon?: IconName;
  title: string;
  text?: string;
  action?: React.ReactNode;
  className?: string;
}

/** What a card shows when there is nothing to show yet, and what to do about it. */
export function EmptyState({ icon = 'info', title, text, action, className }: EmptyStateProps) {
  return (
    <div className={cx('tt-empty', className)}>
      <span className="tt-empty__icon"><Icon name={icon} size={24} /></span>
      <div className="text-body-strong">{title}</div>
      {text && <p className="text-body tt-muted">{text}</p>}
      {action}
    </div>
  );
}

/* ================================================================== */
/* Safety workflow                                                    */
/* ================================================================== */

const SEVERITY: Record<Severity, { tone: Tone; icon: IconName; label: string }> = {
  critical: { tone: 'alert', icon: 'siren', label: 'Critical' },
  warning: { tone: 'warning', icon: 'warning', label: 'Warning' },
  info: { tone: 'neutral', icon: 'info', label: 'Info' },
};

export interface AlertSummary {
  id: string;
  title: string;
  /** Plain description of the rule, e.g. "Off the trail and not moving". */
  rule: string;
  zone: string;
  severity: Severity;
  /** AI confidence 0–1. Omit for alerts from GPS or scans, which have no confidence score. */
  confidence?: number | null;
  ageMin: number;
  coords?: string;
  context?: string;
  status: 'open' | 'acknowledged';
}

export interface AlertCardProps {
  alert: AlertSummary;
  /** Evidence image or video element. A placeholder is shown when omitted. */
  evidence?: React.ReactNode;
  threshold?: number;
  onAcknowledge?: () => void;
  onDismiss?: () => void;
  onReinspect?: () => void;
  onEscalate?: () => void;
  className?: string;
}

/** One alert, its evidence, and the four operator actions. Escalate is the only way an incident is created. */
export function AlertCard({ alert, evidence, threshold, onAcknowledge, onDismiss, onReinspect, onEscalate, className }: AlertCardProps) {
  const sev = SEVERITY[alert.severity];
  return (
    <article className={cx('tt-card', 'tt-alert', `tt-alert--${alert.severity}`, className)} aria-label={alert.title}>
      <header className="tt-alert__head">
        <Badge tone={sev.tone} icon={sev.icon} solid={alert.severity === 'critical'}>{sev.label}</Badge>
        {alert.status === 'acknowledged' && <Badge tone="neutral" icon="tick">Acknowledged</Badge>}
        <span className="text-small tt-muted tt-alert__age"><Icon name="timer" size={14} /> {alert.ageMin} min ago</span>
      </header>
      <div className={cx('tt-alert__body', !evidence && 'is-text-only')}>
        {evidence && <div className="tt-alert__evidence">{evidence}</div>}
        <div className="tt-alert__text">
          <h3 className="text-title">{alert.title}</h3>
          <p className="text-body">
            <strong>{alert.zone}</strong> · {alert.rule}
          </p>
          {alert.context && <p className="text-body tt-muted">{alert.context}</p>}
          {alert.coords && <p className="text-data tt-muted">{alert.coords}</p>}
          {alert.confidence != null && <ConfidenceMeter value={alert.confidence} threshold={threshold} />}
        </div>
      </div>
      {(onAcknowledge || onReinspect || onDismiss || onEscalate) && <footer className="tt-alert__actions">
        {alert.status === 'open' && onAcknowledge && <Button icon="tick" onClick={onAcknowledge}>Acknowledge</Button>}
        {onReinspect && <Button icon="eye" onClick={onReinspect}>Look again</Button>}
        {onDismiss && <Button variant="ghost" icon="x" onClick={onDismiss}>Dismiss</Button>}
        {onEscalate && <Button variant="danger" icon="siren" onClick={onEscalate} className="tt-alert__escalate">Escalate</Button>}
      </footer>}
    </article>
  );
}

export interface TimelineStep {
  label: string;
  at?: string;
  by?: string;
  note?: string;
  state: 'done' | 'current' | 'pending';
}

export interface IncidentTimelineProps {
  steps: TimelineStep[];
  className?: string;
}

/** Progress of an incident: Opened, Team told, On the way, Arrived, Resolved. */
export function IncidentTimeline({ steps, className }: IncidentTimelineProps) {
  return (
    <ol className={cx('tt-timeline', className)}>
      {steps.map((s, i) => (
        <li key={i} className={cx('tt-timeline__step', `is-${s.state}`)} aria-current={s.state === 'current' ? 'step' : undefined}>
          <span className="tt-timeline__dot">{s.state === 'done' && <Icon name="tick" size={12} />}</span>
          <div>
            <div className="text-body-strong">{s.label}</div>
            {(s.at || s.by) && <div className="text-small tt-muted">{[s.at, s.by].filter(Boolean).join(' · ')}</div>}
            {s.note && <div className="text-small tt-muted">{s.note}</div>}
          </div>
        </li>
      ))}
    </ol>
  );
}

export interface RadioScriptProps {
  incidentId: string;
  lines: string[];
  coords: string;
  grid?: string;
  readOut?: boolean;
  onReadOut?: () => void;
  className?: string;
}

/** The message the operator reads over the radio, in large type, with the location set apart. */
export function RadioScript({ incidentId, lines, coords, grid, readOut, onReadOut, className }: RadioScriptProps) {
  return (
    <section className={cx('tt-card', 'tt-radio', className)} aria-label={`Radio message for incident ${incidentId}`}>
      <header className="tt-radio__head">
        <Icon name="radio" size={20} />
        <span className="text-heading">Read this over the radio</span>
        <span className="text-data tt-muted">{incidentId}</span>
      </header>
      <div className="tt-radio__lines text-script">
        {lines.map((l, i) => <p key={i}>{l}</p>)}
      </div>
      <div className="tt-radio__coords">
        <span className="text-small tt-muted">Location</span>
        <span className="tt-radio__coord-value text-data">{coords}</span>
        {grid && <span className="text-small tt-muted">Map grid {grid}</span>}
      </div>
      {readOut ? (
        <span className="tt-radio__done text-body-strong"><Icon name="check" size={18} /> Read out. Team told.</span>
      ) : (
        <Button variant="primary" icon="radio" onClick={onReadOut} block>I have read this out</Button>
      )}
    </section>
  );
}

export interface ReadinessItem {
  label: string;
  state: 'ok' | 'warn' | 'fail';
  detail?: string;
}

export interface ReadinessChecklistProps {
  items: ReadinessItem[];
  className?: string;
}

const READY: Record<ReadinessItem['state'], { tone: Tone; icon: IconName; word: string }> = {
  ok: { tone: 'ok', icon: 'check', word: 'Ready' },
  warn: { tone: 'warning', icon: 'warning', word: 'Check' },
  fail: { tone: 'alert', icon: 'failed', word: 'Must fix' },
};

/** The checklist before a trek starts. Any "Must fix" item blocks Start trek. */
export function ReadinessChecklist({ items, className }: ReadinessChecklistProps) {
  const fails = items.filter((i) => i.state === 'fail').length;
  return (
    <div className={cx('tt-ready', className)}>
      <ul>
        {items.map((it, i) => (
          <li key={i} className="tt-ready__item">
            <div>
              <div className="text-body">{it.label}</div>
              {it.detail && <div className="text-small tt-muted">{it.detail}</div>}
            </div>
            <Badge tone={READY[it.state].tone} icon={READY[it.state].icon}>{READY[it.state].word}</Badge>
          </li>
        ))}
      </ul>
      <p className={cx('text-body-strong', 'tt-ready__summary', fails ? 'is-fail' : 'is-ok')}>
        {fails ? `Fix ${fails} item${fails > 1 ? 's' : ''} before the trek can start.` : 'Ready to start.'}
      </p>
    </div>
  );
}
