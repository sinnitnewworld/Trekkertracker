"""Paper pack for a total failure (T-EDGE-10a, D37): one printable page set per trek.

Route and checkpoints with coordinates and expected times, restricted areas, expected groups with a QR code each,
a sheet of spare wristband codes, a radio log and incident forms. Printed from the browser to paper or PDF.
"""
import html
import secrets
from datetime import datetime, timedelta

import segno
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..models.operations import Incident
from ..models.people import Registration, Trek, TrekGroup
from ..models.platform import DutyRoster, OperatorAccount, Site, SiteAgency, User
from ..models.site_config import Checkpoint, MapArea, Route, RoutePoint
from ..rules.engine import trek_start

E = html.escape


def _qr(data: str, scale: int = 3) -> str:
    return segno.make(data, error="m").svg_inline(scale=scale, dark="#000", light="#fff")


def _xy(db: Session, table: str, id_) -> tuple[float, float]:
    r = db.execute(text(f"SELECT ST_Y(ST_Centroid(geom)) lat, ST_X(ST_Centroid(geom)) lon FROM {table} WHERE id = :i"),
                   {"i": id_}).first()
    return r.lat, r.lon


def build(db: Session, trek: Trek, spare_wristbands: int = 24) -> str:
    site = db.get(Site, trek.site_id)
    route = db.get(Route, trek.route_id)
    start = trek_start(db, trek)
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(site.timezone)
    cps = db.scalars(select(Checkpoint).where(Checkpoint.route_id == route.id).order_by(Checkpoint.seq)).all()
    pts = db.scalars(select(RoutePoint).where(RoutePoint.route_id == route.id)).all()
    areas = db.scalars(select(MapArea).where(MapArea.config_version_id == trek.config_version_id,
                                             MapArea.kind.in_(["restricted", "hazard"]))).all()
    regs = db.execute(select(Registration, OperatorAccount.name).outerjoin(
        OperatorAccount, OperatorAccount.id == Registration.operator_account_id).where(
        Registration.trek_id == trek.id, Registration.status != "cancelled")).all()
    groups = {g.registration_id: g for g in db.scalars(select(TrekGroup).where(TrekGroup.trek_id == trek.id)).all()}
    roster = db.execute(select(DutyRoster, User.display_name).join(User, User.id == DutyRoster.user_id).where(
        DutyRoster.site_id == site.id, DutyRoster.ends_at.is_(None))).all()
    agencies = db.scalars(select(SiteAgency).where(SiteAgency.site_id == site.id)).all()
    open_inc = db.scalars(select(Incident).where(Incident.site_id == site.id,
                                                 Incident.status.notin_(["resolved", "false_alarm"]))).all()

    def t(minutes: int) -> str:
        return (start + timedelta(minutes=minutes)).astimezone(tz).strftime("%H:%M")

    rows_pts = "".join(
        f"<tr><td>{E(p.kind.title())}</td><td>{E(p.label or '')}</td><td>{'%.5f, %.5f' % _xy(db, 'site_config.route_point', p.id)}</td><td></td></tr>"
        for p in pts)
    rows_cp = "".join(
        f"<tr><td>{c.seq}. {E(c.label)}</td><td>{t(c.expected_offset_min)} (late after {t(c.expected_offset_min + c.tolerance_min)})</td>"
        f"<td>{'%.5f, %.5f' % _xy(db, 'site_config.checkpoint', c.id)}</td><td></td></tr>" for c in cps)
    rows_areas = "".join(
        f"<tr><td>{E(a.kind.title())}</td><td>{E(a.label)}</td><td>{'%.5f, %.5f' % _xy(db, 'site_config.map_area', a.id)} (centre)</td></tr>"
        for a in areas) or "<tr><td colspan=3>None on this map</td></tr>"
    group_cards = "".join(
        f"""<div class="card">{_qr(f"TT-REG:{r.id}")}<div><b>{E(r.booking_ref or ('Walk-in' if r.source == 'onsite' else 'Provisional'))}</b><br>
        {E(name or 'No company')}<br>{r.participant_count} trekkers{' · under-18s' if r.minors_present else ''}<br>
        Group {E(groups[r.id].code) if r.id in groups else '____'}<br>In ____ · Out ____</div></div>""" for r, name in regs) \
        or "<p>No bookings yet.</p>"
    spares = "".join(f'<div class="band">{_qr(c, 2)}<code>{c}</code></div>'
                     for c in (secrets.token_urlsafe(16) for _ in range(spare_wristbands)))
    roster_rows = "".join(f"<li>{E(n)}: {E(r.duty.replace('_', ' '))}{', ' + E(r.phone) if r.phone else ''}</li>"
                          for r, n in roster) or "<li>No one on the roster</li>"
    agency_rows = "".join(f"<li>{E(a.name)}{', radio ' + E(a.radio_channel) if a.radio_channel else ''}"
                          f"{', ' + E(a.phone) if a.phone else ''}</li>" for a in agencies) or "<li>None listed</li>"
    log_rows = "".join("<tr><td>&nbsp;</td><td></td><td></td><td></td></tr>" for _ in range(18))
    printed = datetime.now(tz).strftime("%d %b %Y %H:%M")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Paper pack · {E(route.name)} · {trek.start_date}</title>
<style>
body{{font:12pt/1.4 "Noto Sans",Arial,sans-serif;margin:16mm;color:#000}} h1{{font-size:18pt;margin:0}} h2{{font-size:14pt;margin:18px 0 6px}}
table{{width:100%;border-collapse:collapse}} td,th{{border:1px solid #444;padding:4px 6px;text-align:left;vertical-align:top}}
.cards{{display:grid;grid-template-columns:1fr 1fr;gap:8px}} .card{{display:flex;gap:10px;border:1px solid #444;padding:8px;break-inside:avoid}}
.bands{{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}} .band{{border:1px dashed #444;padding:6px;text-align:center;break-inside:avoid}}
.band code{{display:block;font-size:7pt;word-break:break-all}} .page{{break-before:page}} .muted{{color:#444}}
@media screen{{body{{max-width:900px;margin:24px auto;padding:0 16px}} .print{{position:sticky;top:0;background:#fff;padding:8px 0}}}}
@media print{{.print{{display:none}}}}
</style></head><body>
<div class="print"><button type="button" data-print>Print or save as PDF</button></div><script src="/print.js" defer></script>
<h1>Paper pack: {E(route.name)}, {trek.start_date:%d %b %Y} at {trek.start_time:%H:%M}</h1>
<p class="muted">{E(site.name)} · printed {printed} · use only if the field station and phones are down. Record everything; enter it into the system later.</p>
{"<p><b>Open incidents when printed: " + ", ".join(E(i.code) for i in open_inc) + "</b></p>" if open_inc else ""}
<h2>Entry, exit and turnaround points</h2><table><tr><th>Kind</th><th>Name</th><th>Lat, lon</th><th>Notes</th></tr>{rows_pts}</table>
<h2>Checkpoints</h2><table><tr><th>Checkpoint</th><th>Expected</th><th>Lat, lon</th><th>Groups seen</th></tr>{rows_cp}</table>
<h2>Restricted and hazard areas</h2><table><tr><th>Kind</th><th>Name</th><th>Where</th></tr>{rows_areas}</table>
<h2>Contacts</h2><div class="cards"><div><b>Duty roster</b><ul>{roster_rows}</ul></div><div><b>Outside agencies</b><ul>{agency_rows}</ul></div></div>
<h2 class="page">Expected groups</h2><p class="muted">Tick in and out at the gate. The QR code identifies the booking when the system is back.</p>
<div class="cards">{group_cards}</div>
<h2 class="page">Radio log</h2><table><tr><th style="width:12%">Time</th><th style="width:18%">From / to</th><th>Message</th><th style="width:15%">Action</th></tr>{log_rows}</table>
<h2 class="page">Incident form</h2><table>
<tr><th style="width:30%">Time noticed</th><td></td></tr><tr><th>Group code and how many people</th><td></td></tr>
<tr><th>What happened</th><td style="height:80px"></td></tr><tr><th>Where (lat, lon or landmark)</th><td></td></tr>
<tr><th>Team sent (who, when)</th><td></td></tr><tr><th>Agency told (who, how, when)</th><td></td></tr>
<tr><th>Outcome and time</th><td style="height:60px"></td></tr><tr><th>Operator</th><td></td></tr></table>
<h2 class="page">Spare wristband codes</h2><p class="muted">Each code works once. Cut out and attach; scan or type it at check-in.</p>
<div class="bands">{spares}</div>
</body></html>"""
