import React from 'react';
import { icons, type IconName } from './icons';

/* ------------------------------------------------------------------ */
/* Shared types (mirror the domain in docs/TRD.md and docs/api)        */
/* ------------------------------------------------------------------ */

/** Zone status values from TRD §7.3 and architecture doc 3 §3.4.1. */
export type ZoneStatus = 'clear' | 'warning' | 'alert' | 'stale' | 'unknown' | 'aerial_unavailable';
export type Severity = 'critical' | 'warning' | 'info';
export type DegradationLevel = 'L0' | 'L1' | 'L2' | 'L3' | 'L4';

const cx = (...c: Array<string | false | null | undefined>) => c.filter(Boolean).join(' ');

/* ------------------------------------------------------------------ */
/* Icon                                                                */
/* ------------------------------------------------------------------ */

export interface IconProps {
  name: IconName;
  /** Pixel size. Default 16. */
  size?: number;
  /** Accessible name. Omit when the icon sits next to visible text. */
  label?: string;
  className?: string;
}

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

/* ------------------------------------------------------------------ */
/* Button                                                              */
/* ------------------------------------------------------------------ */

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  /** primary = pine fill; secondary = outlined; danger = escalate only; ghost = quiet table actions. */
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost';
  /** sm 32px (dense tables), md 40px (default), lg 48px (tablets, gloves, escalate). */
  size?: 'sm' | 'md' | 'lg';
  icon?: IconName;
  /** Renders a square icon-only button; children become its accessible label. */
  iconOnly?: boolean;
}

export function Button({ variant = 'secondary', size = 'md', icon, iconOnly, children, className, type = 'button', ...rest }: ButtonProps) {
  return (
    <button
      type={type}
      className={cx('tt-btn', `tt-btn--${variant}`, `tt-btn--${size}`, iconOnly && 'tt-btn--icon', 'text-body-strong', className)}
      aria-label={iconOnly && typeof children === 'string' ? children : undefined}
      {...rest}
    >
      {icon && <Icon name={icon} size={size === 'lg' ? 20 : 16} />}
      {!iconOnly && children}
    </button>
  );
}

/* ------------------------------------------------------------------ */
/* StatusPill                                                          */
/* ------------------------------------------------------------------ */

const STATUS_META: Record<ZoneStatus, { label: string; icon: IconName }> = {
  clear: { label: 'Clear', icon: 'check' },
  warning: { label: 'Warning', icon: 'warning' },
  alert: { label: 'Alert', icon: 'alert' },
  stale: { label: 'No confirmation', icon: 'stale' },
  unknown: { label: 'Unknown', icon: 'unknown' },
  aerial_unavailable: { label: 'No-fly', icon: 'noFly' },
};

export interface StatusPillProps {
  status: ZoneStatus;
  /** Overrides the default word. Keep it short: "Count mismatch", "Overdue 18 min". */
  label?: string;
  className?: string;
}

/** Status is always icon + word + colour, never colour alone. */
export function StatusPill({ status, label, className }: StatusPillProps) {
  const m = STATUS_META[status];
  return (
    <span className={cx('tt-pill', `tt-pill--${status}`, 'text-label', className)}>
      <Icon name={m.icon} size={14} />
      {label ?? m.label}
    </span>
  );
}

/* ------------------------------------------------------------------ */
/* SeverityTag                                                         */
/* ------------------------------------------------------------------ */

export interface SeverityTagProps {
  severity: Severity;
  className?: string;
}

const SEVERITY_META: Record<Severity, { label: string; icon: IconName }> = {
  critical: { label: 'Critical', icon: 'siren' },
  warning: { label: 'Warning', icon: 'warning' },
  info: { label: 'Info', icon: 'info' },
};

export function SeverityTag({ severity, className }: SeverityTagProps) {
  const m = SEVERITY_META[severity];
  return (
    <span className={cx('tt-sev', `tt-sev--${severity}`, 'text-label', className)}>
      <Icon name={m.icon} size={14} />
      {m.label}
    </span>
  );
}

/* ------------------------------------------------------------------ */
/* ZoneStrip                                                           */
/* ------------------------------------------------------------------ */

export interface ZoneCell {
  id: string;
  /** Short label shown in the cell, e.g. "Z4". */
  label: string;
  status: ZoneStatus;
  /** People seen at the last check. */
  seen?: number;
  /** People expected now (expected-presence engine). */
  expected?: number;
}

export interface ZoneStripProps {
  zones: ZoneCell[];
  selectedId?: string;
  onSelect?: (id: string) => void;
  className?: string;
}

/** The route as a strip of zones, start to finish. Each cell shows its status pattern, label and seen/expected. */
export function ZoneStrip({ zones, selectedId, onSelect, className }: ZoneStripProps) {
  return (
    <ol className={cx('tt-zones', className)} aria-label="Zones along the route">
      {zones.map((z) => (
        <li key={z.id}>
          <button
            type="button"
            className={cx('tt-zone', `tt-zone--${z.status}`, z.id === selectedId && 'is-selected')}
            aria-pressed={z.id === selectedId}
            aria-label={`${z.label}: ${STATUS_META[z.status].label}${z.seen != null ? `, ${z.seen} seen` : ''}${z.expected != null ? ` of ${z.expected} expected` : ''}`}
            onClick={() => onSelect?.(z.id)}
          >
            <span className="tt-zone__bar" />
            <span className="tt-zone__label text-label">{z.label}</span>
            <span className="tt-zone__count text-data">
              {z.seen ?? '–'}
              {z.expected != null && <span className="tt-muted">/{z.expected}</span>}
            </span>
          </button>
        </li>
      ))}
    </ol>
  );
}

/* ------------------------------------------------------------------ */
/* ConfidenceMeter                                                     */
/* ------------------------------------------------------------------ */

export interface ConfidenceMeterProps {
  /** 0–1 */
  value: number;
  /** Site alert threshold, drawn as a tick. */
  threshold?: number;
  label?: string;
  className?: string;
}

export function ConfidenceMeter({ value, threshold, label = 'Confidence', className }: ConfidenceMeterProps) {
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <div className={cx('tt-conf', className)}>
      <span className="text-small tt-muted">{label}</span>
      <span className="tt-conf__track" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label={label}>
        <span className="tt-conf__fill" style={{ width: `${pct}%` }} />
        {threshold != null && <span className="tt-conf__tick" style={{ left: `${Math.round(threshold * 100)}%` }} />}
      </span>
      <span className="text-data">{pct}%</span>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Panel                                                               */
/* ------------------------------------------------------------------ */

export interface PanelProps {
  title: string;
  /** Right side of the title bar: a count, a StatusPill or ghost Buttons. */
  actions?: React.ReactNode;
  children?: React.ReactNode;
  /** Removes body padding, for tables and lists that run edge to edge. */
  flush?: boolean;
  className?: string;
}

/** A dashboard panel. Command-centre panels are resizable in the app; this is the frame. */
export function Panel({ title, actions, children, flush, className }: PanelProps) {
  return (
    <section className={cx('tt-panel', className)} aria-label={title}>
      <header className="tt-panel__bar">
        <h2 className="text-label">{title}</h2>
        {actions && <div className="tt-panel__actions">{actions}</div>}
      </header>
      <div className={cx('tt-panel__body', flush && 'is-flush')}>{children}</div>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* StatTile                                                            */
/* ------------------------------------------------------------------ */

export interface StatTileProps {
  label: string;
  value: React.ReactNode;
  /** Shown as "/ expected". */
  expected?: number;
  status?: ZoneStatus;
  caption?: string;
  className?: string;
}

export function StatTile({ label, value, expected, status, caption, className }: StatTileProps) {
  return (
    <div className={cx('tt-stat', className)}>
      <div className="tt-stat__head">
        <span className="text-label tt-muted">{label}</span>
        {status && <StatusPill status={status} />}
      </div>
      <div className="text-data-lg">
        {value}
        {expected != null && <span className="tt-muted"> / {expected}</span>}
      </div>
      {caption && <div className="text-small tt-muted">{caption}</div>}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* SystemBanner                                                        */
/* ------------------------------------------------------------------ */

const LEVEL_META: Record<DegradationLevel, { title: string; tone: 'ok' | 'info' | 'warning' | 'alert'; icon: IconName }> = {
  L0: { title: 'Full operation', tone: 'ok', icon: 'check' },
  L1: { title: 'Offline. Everything on site still works', tone: 'info', icon: 'offline' },
  L2: { title: 'Reduced perception', tone: 'warning', icon: 'warning' },
  L3: { title: 'No aerial coverage. GPS and scans only', tone: 'warning', icon: 'noFly' },
  L4: { title: 'Manual procedure. Use the paper pack and radio', tone: 'alert', icon: 'alert' },
};

export interface SystemBannerProps {
  level: DegradationLevel;
  /** Why the level is what it is, e.g. "Drone video lost 40 s". */
  reasons?: string[];
  sync?: { online: boolean; queued: number; oldestMin?: number };
  className?: string;
}

/** The degradation level (architecture doc 3 §3.2) and sync state, always at the top of the dashboard. */
export function SystemBanner({ level, reasons = [], sync, className }: SystemBannerProps) {
  const m = LEVEL_META[level];
  return (
    <div className={cx('tt-banner', `tt-banner--${m.tone}`, className)} role="status">
      <Icon name={m.icon} size={18} />
      <span className="text-label tt-banner__level">{level}</span>
      <span className="text-body-strong">{m.title}</span>
      {reasons.length > 0 && <span className="text-small tt-banner__reasons">{reasons.join(' · ')}</span>}
      {sync && (
        <span className="tt-banner__sync text-data">
          <Icon name={sync.online ? 'sync' : 'offline'} size={14} />
          {sync.online ? 'Synced' : 'Offline'} · {sync.queued} queued
          {sync.oldestMin != null && sync.queued > 0 ? ` · oldest ${sync.oldestMin} min` : ''}
        </span>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* AlertCard                                                           */
/* ------------------------------------------------------------------ */

export interface AlertSummary {
  id: string;
  title: string;
  /** Rule id A1–A12 and its plain name. */
  rule: string;
  zone: string;
  severity: Severity;
  confidence: number;
  /** Minutes since first seen. */
  ageMin: number;
  /** "lat, lon" as text. */
  coords?: string;
  /** e.g. "Group G-12 expected here". */
  context?: string;
  status: 'open' | 'acknowledged';
}

export interface AlertCardProps {
  alert: AlertSummary;
  /** Evidence frame or clip element. The card shows a placeholder when omitted. */
  evidence?: React.ReactNode;
  threshold?: number;
  onAcknowledge?: () => void;
  onDismiss?: () => void;
  onReinspect?: () => void;
  onEscalate?: () => void;
  className?: string;
}

/** One alert with its evidence and the four operator actions. Escalate is the only path to an incident. */
export function AlertCard({ alert, evidence, threshold, onAcknowledge, onDismiss, onReinspect, onEscalate, className }: AlertCardProps) {
  return (
    <article className={cx('tt-alert', `tt-alert--${alert.severity}`, className)} aria-label={alert.title}>
      <header className="tt-alert__head">
        <SeverityTag severity={alert.severity} />
        <span className="text-small tt-muted">{alert.rule}</span>
        <span className="text-data tt-alert__age">
          <Icon name="timer" size={14} /> {alert.ageMin} min
        </span>
      </header>
      <div className="tt-alert__body">
        <div className="tt-alert__evidence">{evidence ?? <span className="text-small">Evidence frame</span>}</div>
        <div className="tt-alert__text">
          <h3 className="text-title">{alert.title}</h3>
          <div className="tt-alert__meta">
            <span className="text-body-strong">{alert.zone}</span>
            {alert.coords && <span className="text-data tt-muted">{alert.coords}</span>}
          </div>
          {alert.context && <p className="text-small tt-muted">{alert.context}</p>}
          <ConfidenceMeter value={alert.confidence} threshold={threshold} />
        </div>
      </div>
      <footer className="tt-alert__actions">
        {alert.status === 'open' && (
          <Button size="sm" variant="secondary" icon="tick" onClick={onAcknowledge}>
            Acknowledge
          </Button>
        )}
        <Button size="sm" variant="ghost" icon="x" onClick={onDismiss}>
          Dismiss
        </Button>
        <Button size="sm" variant="secondary" icon="eye" onClick={onReinspect}>
          Re-inspect
        </Button>
        <Button size="sm" variant="danger" icon="siren" onClick={onEscalate} className="tt-alert__escalate">
          Escalate
        </Button>
      </footer>
    </article>
  );
}

/* ------------------------------------------------------------------ */
/* IncidentTimeline                                                    */
/* ------------------------------------------------------------------ */

export interface TimelineStep {
  label: string;
  /** "10:58" */
  at?: string;
  by?: string;
  note?: string;
  state: 'done' | 'current' | 'pending';
}

export interface IncidentTimelineProps {
  steps: TimelineStep[];
  className?: string;
}

/** Incident progress: Open → Team notified → En route → On scene → Resolved. */
export function IncidentTimeline({ steps, className }: IncidentTimelineProps) {
  return (
    <ol className={cx('tt-timeline', className)}>
      {steps.map((s, i) => (
        <li key={i} className={cx('tt-timeline__step', `is-${s.state}`)} aria-current={s.state === 'current' ? 'step' : undefined}>
          <span className="tt-timeline__dot">{s.state === 'done' && <Icon name="tick" size={12} />}</span>
          <div>
            <div className="text-body-strong">{s.label}</div>
            {(s.at || s.by) && (
              <div className="text-data tt-muted">
                {s.at}
                {s.by ? ` · ${s.by}` : ''}
              </div>
            )}
            {s.note && <div className="text-small tt-muted">{s.note}</div>}
          </div>
        </li>
      ))}
    </ol>
  );
}

/* ------------------------------------------------------------------ */
/* RadioScript                                                         */
/* ------------------------------------------------------------------ */

export interface RadioScriptProps {
  incidentId: string;
  /** Lines in reading order. */
  lines: string[];
  /** Decimal degrees, shown large and selectable. */
  coords: string;
  /** Site grid reference. */
  grid?: string;
  readOut?: boolean;
  onReadOut?: () => void;
  className?: string;
}

/** The script the operator reads over handheld radio (D16). Large type, coordinates set apart. */
export function RadioScript({ incidentId, lines, coords, grid, readOut, onReadOut, className }: RadioScriptProps) {
  return (
    <section className={cx('tt-radio', className)} aria-label={`Radio script for incident ${incidentId}`}>
      <header className="tt-radio__head">
        <Icon name="radio" size={18} />
        <span className="text-label">Read over radio</span>
        <span className="text-data tt-muted">{incidentId}</span>
      </header>
      <div className="tt-radio__lines text-script">
        {lines.map((l, i) => (
          <p key={i}>{l}</p>
        ))}
      </div>
      <div className="tt-radio__coords">
        <span className="text-label tt-muted">Location</span>
        <span className="text-data-lg">{coords}</span>
        {grid && <span className="text-data tt-muted">Grid {grid}</span>}
      </div>
      <footer>
        {readOut ? (
          <span className="tt-radio__done text-body-strong">
            <Icon name="check" size={18} /> Read out. Team notified
          </span>
        ) : (
          <Button variant="primary" size="lg" icon="radio" onClick={onReadOut}>
            Mark as read out
          </Button>
        )}
      </footer>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* ReadinessChecklist                                                  */
/* ------------------------------------------------------------------ */

export interface ReadinessItem {
  label: string;
  state: 'ok' | 'warn' | 'fail';
  detail?: string;
}

export interface ReadinessChecklistProps {
  items: ReadinessItem[];
  className?: string;
}

const READY_META = {
  ok: { icon: 'check' as IconName, word: 'Ready' },
  warn: { icon: 'warning' as IconName, word: 'Check' },
  fail: { icon: 'failed' as IconName, word: 'Blocks start' },
};

/** Pre-trek readiness (TRD T-SYNC-7, D35). Any fail blocks Start trek. */
export function ReadinessChecklist({ items, className }: ReadinessChecklistProps) {
  const fails = items.filter((i) => i.state === 'fail').length;
  return (
    <div className={cx('tt-ready', className)}>
      <ul>
        {items.map((it, i) => (
          <li key={i} className={`tt-ready__item is-${it.state}`}>
            <Icon name={READY_META[it.state].icon} size={18} />
            <span className="text-body">{it.label}</span>
            <span className="text-label tt-ready__word">{READY_META[it.state].word}</span>
            {it.detail && <span className="text-small tt-muted tt-ready__detail">{it.detail}</span>}
          </li>
        ))}
      </ul>
      <p className={cx('text-body-strong', fails ? 'tt-ready__summary is-fail' : 'tt-ready__summary')}>
        {fails ? `${fails} item${fails > 1 ? 's' : ''} must be fixed before the trek can start` : 'Ready to start'}
      </p>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* TextField                                                           */
/* ------------------------------------------------------------------ */

export interface TextFieldProps extends React.InputHTMLAttributes<HTMLInputElement> {
  id: string;
  label: string;
  hint?: string;
  /** Says what went wrong and how to fix it. */
  error?: string;
  /** Monospace input for IDs, coordinates and booking references. */
  mono?: boolean;
}

export function TextField({ id, label, hint, error, mono, className, ...rest }: TextFieldProps) {
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ') || undefined;
  return (
    <div className={cx('tt-field', error && 'has-error', className)}>
      <label htmlFor={id} className="text-body-strong">
        {label}
      </label>
      <input id={id} className={cx('tt-input', mono ? 'text-data' : 'text-body')} aria-invalid={!!error} aria-describedby={describedBy} {...rest} />
      {hint && !error && (
        <span id={`${id}-hint`} className="text-small tt-muted">
          {hint}
        </span>
      )}
      {error && (
        <span id={`${id}-error`} className="text-small tt-field__error">
          <Icon name="alert" size={14} /> {error}
        </span>
      )}
    </div>
  );
}
