/**
 * End-to-end check of the three screens against a running server with the demo seed (tt_server.demo).
 *   node e2e/run.mjs <demo.json> [baseUrl] [screenshotDir]
 * Uses the machine's Playwright (no project install). Exits non-zero on the first failed step.
 */
import { createHmac } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { execFileSync, spawn } from 'node:child_process';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium, devices } = require('playwright');
const [demoPath, base = 'http://127.0.0.1:8000', shots = 'e2e/screenshots'] = process.argv.slice(2);
const demo = JSON.parse(readFileSync(demoPath, 'utf8'));
mkdirSync(shots, { recursive: true });

function totp(secret) {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  let bits = '';
  for (const ch of secret.replace(/=+$/, '')) bits += alphabet.indexOf(ch).toString(2).padStart(5, '0');
  const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const h = createHmac('sha1', key).update(counter).digest();
  const o = h[h.length - 1] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1e6).padStart(6, '0');
}

/** Choose a dropdown option whose text matches a regular expression. */
async function pick(page, label, re) {
  const select = page.getByLabel(label, { exact: true });
  await select.locator('option', { hasText: re }).first().waitFor({ state: 'attached' });
  const value = await select.locator('option', { hasText: re }).first().getAttribute('value');
  await select.selectOption(value);
}


// ---------------------------------------------------------------- accessibility and design-system audit
// Every screenshot also runs axe (WCAG 2.1 A/AA) in light and dark mode, and on touch screens checks that every
// control is at least 44 px (design system: control-touch). Findings are collected and checked at the end.
const axeSource = readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const findings = [];
async function audit(page, where) {
  // Measure the colours people see once the theme has settled, not halfway through a colour transition.
  const still = await page.addStyleTag({ content: '*, *::before, *::after { transition: none !important; animation: none !important; }' });
  for (const scheme of ['light', 'dark']) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.waitForTimeout(100);
    if (!(await page.evaluate(() => 'axe' in window))) await page.evaluate(axeSource); // not a <script> tag: the page's CSP forbids inline scripts
    const res = await page.evaluate(async () => {
      const r = await window.axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] } });
      return r.violations.map((v) => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.slice(0, 3).map((n) => n.target.join(' ')), count: v.nodes.length }));
    });
    for (const v of res) findings.push({ where, scheme, ...v });
  }
  await page.emulateMedia({ colorScheme: null });
  await still.evaluate((el) => el.remove());
  const touch = await page.evaluate(() => matchMedia('(pointer: coarse)').matches);
  if (touch) {
    const small = await page.evaluate(() => [...document.querySelectorAll('button, a.tt-btn, input:not([type=hidden]):not([type=checkbox]):not([type=radio]), select, [role=tab]')]
      .filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden' && r.height < 43.5; })
      .map((e) => `${e.tagName.toLowerCase()} "${(e.textContent || e.getAttribute('aria-label') || e.getAttribute('type') || '').trim().slice(0, 30)}" ${Math.round(e.getBoundingClientRect().height)}px`));
    for (const x of [...new Set(small)]) findings.push({ where, scheme: 'touch', id: 'touch-target', impact: 'serious', help: 'Touch target under 44 px', nodes: [x], count: 1 });
  }
}
async function snap(page, path) {
  await audit(page, path.split('/').pop());
  await page.screenshot({ path, fullPage: true });
}

// Pictures for the user guides (docs/guides): with E2E_GUIDE=<folder>, each step of the flow is also saved as a
// screen-sized picture, with the control to press outlined in red. Without it, nothing extra happens.
const guideDir = process.env.E2E_GUIDE;
if (guideDir) mkdirSync(guideDir, { recursive: true });
async function g(page, name, target) {
  if (!guideDir) return;
  const el = target && (await target.count().catch(() => 0)) ? target.first() : null;
  if (el) await el.scrollIntoViewIfNeeded().catch(() => {});
  const before = el ? await el.evaluate((e) => {
    const old = [e.style.outline, e.style.outlineOffset];
    e.style.outline = '4px solid #e0115f'; e.style.outlineOffset = '3px';
    return old;
  }).catch(() => null) : null;
  await page.waitForTimeout(150);
  await page.screenshot({ path: `${guideDir}/${name}.jpg`, type: 'jpeg', quality: 70, scale: 'css' });
  if (before) await el.evaluate((e, [o, oo]) => { e.style.outline = o; e.style.outlineOffset = oo; }, before).catch(() => {});
}

let step = 0;
async function check(name, fn) {
  step += 1;
  try {
    await fn();
    console.log(`ok ${step} - ${name}`);
  } catch (e) {
    console.log(`not ok ${step} - ${name}\n  ${String(e.message).split('\n').slice(0, 6).join('\n  ')}`);
    process.exitCode = 1;
    for (const ctx of browser.contexts()) for (const [i, pg] of ctx.pages().entries()) await snap(pg, `${shots}/failure-${step}-${i}.png`).catch(() => {});
    throw e;
  }
}

// Optional, for a watchable recording: E2E_SLOWMO (ms between actions) and E2E_VIDEO (a folder for .webm files).
const browser = await chromium.launch({ slowMo: Number(process.env.E2E_SLOWMO || 0) });
const video = process.env.E2E_VIDEO;
let vision = null;
/** Stops the analysis runner and its children (uv starts python as a child). */
function stopVision() {
  if (vision) { try { process.kill(-vision.pid, 'SIGTERM'); } catch { /* already gone */ } vision = null; }
}
const errors = [];
async function context(opts) {
  const rec = video ? { recordVideo: { dir: video, size: opts.viewport && opts.viewport.width > 600 ? { width: 1280, height: 800 } : { width: 412, height: 860 } } } : {};
  const ctx = await browser.newContext({ baseURL: base, ...opts, ...rec });
  ctx.on('page', (p) => {
    p.on('pageerror', (e) => errors.push(e.message));
    // The content security policy (T-SEC-9) must not block anything the screens need.
    p.on('console', (m) => { if (/Content Security Policy/i.test(m.text())) errors.push(`CSP: ${m.text()}`); });
  });
  return ctx;
}

async function loginDashboard(page, role = 'operator') {
  const u = demo.users[role];
  await page.goto('/');
  await page.getByLabel('Username').fill(u.username);
  await page.getByLabel('Password').fill(demo.password);
  await page.getByRole('button', { name: 'Log in' }).click();
  await page.getByRole('heading', { name: /^Today/ }).waitFor();
}

try {
  // ---------------------------------------------------------------- operator dashboard (desktop)
  const desk = await context({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const d = await desk.newPage();

  await check('dashboard: username and password only, no code box; a wrong password is refused clearly', async () => {
    await d.goto('/');
    await d.getByLabel('Username').fill(demo.users.operator.username);
    await d.getByLabel('Password').waitFor();
    if (await d.getByLabel('Code from your authenticator app').count()) throw new Error('code box shown at login');
    await g(d, 'all-01-login', d.getByRole('button', { name: 'Log in' }));
    await d.getByLabel('Password').fill('not-the-password');
    await d.getByRole('button', { name: 'Log in' }).click();
    await d.getByRole('alert').filter({ hasText: 'Wrong username or password' }).waitFor();
  });

  await check('dashboard: operator logs in and sees the late and off-trail alerts', async () => {
    await loginDashboard(d);
    await d.getByText('G-1 is 7 min late at Stream crossing').first().waitFor();
    await d.getByText(/G-1 is \d+ m off the trail/).first().waitFor();
    await d.getByText('Updated').first().waitFor();
    await d.getByText('Cloud link not set up').waitFor();  // T-SYNC-8: this test station has no cloud configured
    await snap(d, `${shots}/dashboard-overview-desktop.png`);
    await g(d, 'op-01-overview');
  });

  await check('dashboard: unacknowledged alerts show a banner', async () => {
    await d.getByRole('alert').filter({ hasText: /2 alerts are not acknowledged/ }).waitFor();
  });

  await check('dashboard: acknowledge the off-trail alert', async () => {
    await d.goto('/#/alerts');
    await d.getByRole('heading', { name: 'Alerts', exact: true }).waitFor();
    const card = d.locator('.tt-alert', { hasText: 'off the trail' });
    await g(d, 'op-02-alert-acknowledge', card.getByRole('button', { name: /Acknowledge/ }));
    await card.getByRole('button', { name: /Acknowledge/ }).click();
    await card.getByText(/Acknowledged/i).first().waitFor();
  });

  await check('dashboard: dismissing needs a reason', async () => {
    const card = d.locator('.tt-alert', { hasText: 'off the trail' });
    await card.getByRole('button', { name: /Dismiss/ }).click();
    const submit = d.getByRole('button', { name: 'Dismiss alert' });
    if (!(await submit.isDisabled())) throw new Error('Dismiss allowed without a reason');
    await d.getByRole('button', { name: 'Cancel' }).click();
  });

  let incidentUrl;
  await check('dashboard: escalate the late alert to an incident', async () => {
    const card = d.locator('.tt-alert', { hasText: 'late at Stream crossing' });
    await g(d, 'op-03-alert-escalate', card.getByRole('button', { name: /Escalate/ }));
    await card.getByRole('button', { name: /Escalate/ }).click();
    await d.getByRole('heading', { name: 'INC-0001' }).waitFor();
    incidentUrl = d.url();
  });

  await check('incident: radio script names the landmark and coordinates; read out marks the team told', async () => {
    await d.getByText(/Stream crossing/).first().waitFor();
    await d.getByText(/13\.\d{5}/).first().waitFor();
    await snap(d, `${shots}/dashboard-incident-desktop.png`);
    await g(d, 'op-04-incident-radio-script', d.getByRole('button', { name: 'I have read this out' }));
    await d.getByRole('button', { name: 'I have read this out' }).click();
    await d.getByText('Marked as read out').waitFor();
  });

  await check('incident: full-screen briefing for the ground team', async () => {
    await d.getByRole('button', { name: 'Full-screen briefing' }).click();
    await d.getByText(/Last known position/).waitFor();
    await d.getByRole('button', { name: 'Back to the incident' }).click();
  });

  await check('incident: next step, SMS to the duty roster, agency handover, resolve', async () => {
    await g(d, 'op-05-incident-next-step', d.getByRole('button', { name: 'Mark: Team on the way' }));
    await d.getByRole('button', { name: 'Mark: Team on the way' }).click();
    await d.getByText('Marked: Team on the way.').waitFor();
    await d.getByRole('checkbox', { name: /Operator/ }).check();
    await g(d, 'op-06-incident-sms', d.getByRole('button', { name: 'Queue SMS' }));
    await d.getByRole('button', { name: 'Queue SMS' }).click();
    await d.getByText(/SMS queued for 1 people/).waitFor();
    await d.getByLabel('Agency').selectOption({ label: 'Forest range office, radio Ch 4' });
    await g(d, 'op-07-incident-handover', d.getByRole('button', { name: 'Record handover' }));
    await d.getByRole('button', { name: 'Record handover' }).click();
    await d.getByText(/Handed to Forest range office by radio/).waitFor();
    await g(d, 'op-08-incident-resolve', d.getByRole('button', { name: 'Resolved', exact: true }));
    await d.getByRole('button', { name: 'Resolved', exact: true }).click();
    await d.getByText('Marked: Resolved.').waitFor();
  });

  await check('dashboard: zones show status and expected people', async () => {
    await d.goto('/#/overview');
    await d.getByRole('heading', { name: 'Zones' }).waitFor();
    await d.locator('.tt-zone').first().click();
    await d.getByText(/expected now/).waitFor();
  });

  await check('dashboard: set no-fly for weather, then allow flying again', async () => {
    await pick(d, 'Stop flying because', /Weather/);
    await g(d, 'op-09-no-fly', d.getByRole('button', { name: 'Set no-fly' }));
    await d.getByRole('button', { name: 'Set no-fly' }).click();
    await d.getByText('No flying: weather').waitFor();
    await d.getByRole('button', { name: 'Allow flying again' }).click();
    await d.getByText('Flying allowed').waitFor();
  });

  await check('treks: readiness checklist and printable paper pack', async () => {
    await d.goto('/#/treks');
    const ridge = d.getByRole('region', { name: /^Ridge trail/ });
    await ridge.getByText('Ready to start?').waitFor();
    // Items still to do are listed; the ready ones fold away until opened.
    await ridge.getByText('Background checks running').waitFor();
    if (await ridge.getByText('Duty roster').isVisible()) throw new Error('ready items should be folded away');
    await ridge.getByText(/^\d+ checks ready$/).click();
    await ridge.getByText('Duty roster').waitFor();
    await g(d, 'lead-15-trek-readiness', ridge.getByRole('link', { name: 'Print paper pack' }));
    const [pack] = await Promise.all([d.context().waitForEvent('page'), ridge.getByRole('link', { name: 'Print paper pack' }).click()]);
    await pack.getByRole('heading', { name: /Paper pack: Ridge trail/ }).waitFor();
    await pack.getByText('Spare wristband codes').waitFor();
    await pack.screenshot({ path: `${shots}/paper-pack.png` });
    await pack.close();
  });

  await check('shift: review the handover and take over', async () => {
    await d.goto('/#/shift');
    await d.getByRole('heading', { name: 'Shift handover' }).waitFor();
    await g(d, 'op-00-shift-take-over', d.getByRole('button', { name: /take over the shift/ }));
    await d.getByRole('button', { name: /take over the shift/ }).click();
    await d.getByText('You are now the operator on shift.').waitFor();
    // T-OPS-4: the status banner tops every screen, and the station health is part of the handover.
    await d.locator('.tt-banner').first().waitFor();
    const health = d.locator('.tt-card', { hasText: 'Station health' });
    await health.getByText('Background checks').waitFor();
    await health.getByText('Disk space').waitFor();
    await snap(d, `${shots}/dashboard-shift-desktop.png`);
    await g(d, 'op-00b-station-health', health);
  });

  await check('treks: close is blocked while people are on the trail, and says who', async () => {
    await d.getByRole('link', { name: 'Treks' }).or(d.getByRole('button', { name: 'Treks' })).first().click();
    await d.getByRole('region', { name: /^Ridge trail/ }).getByRole('button', { name: 'Close trek' }).click();
    await d.getByText('Everyone must be accounted for before the trek can close').waitFor();
    await d.getByText(/^T-\d+: /).first().waitFor();
    await g(d, 'op-20-close-trek-blocked');
  });

  // ---------------------------------------------------------------- Checkpoint App (phone)
  const phone = await context({ ...devices['Pixel 7'] });
  const cp = await phone.newPage();

  await check('checkpoint: a typed device code (or a pasted setup link) also sets up a phone', async () => {
    const other = await (await context({ ...devices['Pixel 7'] })).newPage();
    await other.goto('/checkpoint.html');
    await other.getByLabel('Device code').waitFor();
    await g(other, 'guide-00-device-code', other.getByLabel('Device code'));
    await other.getByLabel('Device code').fill(`https://station.example/checkpoint.html#device=${demo.device_token}`);
    await other.getByRole('button', { name: 'Save' }).click();
    await other.getByLabel('Guide name').waitFor();
    if (await other.evaluate(() => JSON.parse(localStorage.getItem('tt.cp.device') ?? 'null')) !== demo.device_token) {
      throw new Error('the pasted link was not reduced to the device code');
    }
    await other.context().close();
  });

  await check('checkpoint: set up the phone from its setup link (QR code) and log in with a PIN', async () => {
    // The phone's camera opens the setup link (D75); the page keeps the code and clears it from the address bar.
    await cp.goto(`/checkpoint.html#device=${demo.device_token}`);
    await cp.getByLabel('Guide name').waitFor();
    if (cp.url().includes('#device=')) throw new Error('the device code was left in the address bar');
    await cp.getByLabel('Guide name').fill(demo.users.guide.username);
    await cp.getByLabel('PIN').fill(demo.pin);
    await g(cp, 'guide-01-login', cp.getByRole('button', { name: 'Log in' }));
    await cp.getByRole('button', { name: 'Log in' }).click();
    await cp.getByText(/Day list loaded/).waitFor();
    await cp.getByText('Everything sent').waitFor();
    await g(cp, 'guide-02-day-list');
  });

  await check('checkpoint: one extra trekker needs a supervisor', async () => {
    await pick(cp, 'Booking', /BK-102/);
    await g(cp, 'guide-03-choose-booking', cp.getByLabel('Booking', { exact: true }));
    await cp.getByRole('button', { name: 'More: Trekkers' }).click();
    await cp.getByText('1 more trekker than booked').waitFor();
    await cp.getByLabel('Supervisor name').fill(demo.users.site_lead.username);
    await cp.getByLabel('Supervisor PIN').fill(demo.pin);
    await g(cp, 'guide-04-supervisor-approves', cp.getByRole('button', { name: 'Approve' }));
    await cp.getByRole('button', { name: 'Approve' }).click();
    await cp.getByText('Supervisor approved').waitFor();
  });

  await check('checkpoint: check in 5 trekkers and 1 guide with new wristband codes', async () => {
    await cp.getByRole('button', { name: 'Fill empty with new codes' }).click();
    await snap(cp, `${shots}/checkpoint-checkin-phone.png`);
    await g(cp, 'guide-05-check-in', cp.getByRole('button', { name: 'Check in 6 people' }));
    await cp.getByRole('button', { name: 'Check in 6 people' }).click();
    await cp.getByText(/Saved: 5 trekkers and 1 staff/).waitFor();
    await cp.getByText(/Check-in BK-102.*: done, group G-2/).waitFor();
    await cp.getByText('Everything sent').waitFor();
  });

  await check('checkpoint: scans made offline wait on the phone and send when back online', async () => {
    await cp.getByRole('button', { name: 'Scan', exact: true }).click();
    await pick(cp, 'Trek', /Ridge trail/); // the demo also has a 3-day trek on the valley circuit
    await cp.getByLabel('Checkpoint', { exact: true }).selectOption({ label: '1. Stream crossing' });
    await phone.setOffline(true);
    await cp.getByLabel('Wristband or person code').fill(demo.wristbands[0]);
    await g(cp, 'guide-06-scan-at-checkpoint', cp.getByRole('button', { name: 'Record scan' }));
    await cp.getByRole('button', { name: 'Record scan' }).click();
    await cp.getByText('1 waiting to send').waitFor();
    await snap(cp, `${shots}/checkpoint-offline-phone.png`);
    await g(cp, 'guide-07-waiting-to-send', cp.getByText('1 waiting to send'));
    await phone.setOffline(false); // the phone sends by itself when the connection returns (or with "Send now")
    await cp.getByText('Everything sent').waitFor();
    await cp.getByText(/Scan at 1\. Stream crossing: done/).waitFor();
  });

  await check('checkpoint: an unknown wristband is reported in plain words', async () => {
    await cp.getByLabel('Wristband or person code').fill('not-a-real-wristband-code');
    await cp.getByRole('button', { name: 'Record scan' }).click();
    await cp.getByText(/1 not accepted \(wristband not recognised\)/).waitFor();
  });

  await check('checkpoint: a group splits on the trail, then joins up again', async () => {
    await cp.getByRole('button', { name: 'Split or join' }).click();
    await pick(cp, 'Group', /G-2/);
    const boxes = cp.getByRole('checkbox');
    await boxes.nth(0).check();
    await boxes.nth(1).check();
    await cp.getByLabel('Reason').fill('Slower walkers going at their own pace');
    await g(cp, 'guide-08-split', cp.getByRole('button', { name: 'Split off 2 people' }));
    await cp.getByRole('button', { name: 'Split off 2 people' }).click();
    const done = cp.getByText(/2 people are now group (G-\d+)\./);
    await done.waitFor();
    const code = (await done.textContent()).match(/group (G-\d+)/)[1];
    await snap(cp, `${shots}/checkpoint-split-phone.png`);
    await cp.getByRole('radio', { name: 'Groups are joining' }).check();
    await pick(cp, 'Group', new RegExp(`^${code}\\b`));
    await pick(cp, 'Joining', /G-2/);
    await cp.getByRole('button', { name: 'Join groups' }).click();
    await cp.getByText(`${code} has joined G-2.`).waitFor();
  });

  // ---------------------------------------------------------------- R3: multi-day trek, camps and roll calls
  await check('checkpoint: roll call at a camp records who is here; the one missing is left out', async () => {
    await cp.getByRole('button', { name: 'Roll call' }).click();
    await cp.getByRole('radio', { name: 'Arriving' }).check();
    await pick(cp, 'Camp', /Camp 2/);
    await pick(cp, 'Group', /Hill Walkers/);
    await cp.getByLabel('All present').check();
    await cp.getByRole('checkbox').nth(2).uncheck();
    await snap(cp, `${shots}/checkpoint-rollcall-phone.png`);
    await g(cp, 'guide-09-roll-call', cp.getByRole('button', { name: 'Record 4 of 5 arrived' }));
    await cp.getByRole('button', { name: 'Record 4 of 5 arrived' }).click();
    await cp.getByText(/4 of 5 recorded\. 1 missing/).waitFor();
    await cp.getByText(/Roll call: G-1 arrived at Camp 2 \(4 of 5\): done/).waitFor();
  });

  await check('dashboard: camps page shows camp kits, the 3-day plan with roll calls, and camp messages', async () => {
    await d.goto('/#/camps');
    await d.getByRole('heading', { name: 'Camps and multi-day treks' }).waitFor();
    await d.getByText('No update').waitFor(); // Camp 2 has been quiet for longer than its report interval
    await d.getByText(/min ago by radio/).waitFor();
    await d.getByRole('cell', { name: '4 of 5' }).waitFor();
    await d.getByText(/by satellite/).first().waitFor();
    await snap(d, `${shots}/dashboard-camps-desktop.png`);
    await g(d, 'op-13-camps');
  });

  await check('dashboard: a weather hold moves the remaining stages, with the reason', async () => {
    await d.getByRole('button', { name: 'Weather hold' }).click();
    await d.getByLabel('From stage').selectOption('3');
    await d.getByLabel('Hours').fill('3');
    await d.getByLabel('Reason').fill('Storm over the pass, holding at Camp 2');
    await d.getByRole('button', { name: 'Move stages' }).click();
    await d.getByText('Moved: Storm over the pass, holding at Camp 2').waitFor();
  });

  await check('dashboard: a pasted text that is not a camp message is refused in plain words', async () => {
    await d.getByLabel('Paste a satellite text from a camp').fill('hello from the hills');
    await d.getByRole('button', { name: 'Add message' }).click();
    await d.getByText(/Camp messages start with TT1/).waitFor();
  });

  await check('checkpoint: turn back two trekkers without an escort asks the control room', async () => {
    await cp.getByRole('button', { name: 'Turn back' }).click();
    await pick(cp, 'Group', /G-2/);
    const boxes = cp.getByRole('checkbox');
    await boxes.nth(0).check();
    await boxes.nth(1).check();
    await cp.getByLabel('Reason').selectOption('tired');
    await g(cp, 'guide-10-turn-back', cp.getByRole('button', { name: 'Turn back 2 people' }));
    await cp.getByRole('button', { name: 'Turn back 2 people' }).click();
    await cp.getByText(/Turning back as group G-2-R\. No escort/).waitFor();
  });

  await check('dashboard: operator approves the turn back from the alert', async () => {
    await d.goto('/#/alerts');
    await d.getByRole('heading', { name: 'Alerts', exact: true }).waitFor();
    await g(d, 'op-14-approve-turn-back', d.getByRole('button', { name: 'Approve turn back' }));
    await d.getByRole('button', { name: 'Approve turn back' }).click();
    await d.getByText('Turn back approved. Tell the guide by radio.').waitFor();
  });

  // The language switch (T-UI-10): the guide's screens in Kannada and Hindi, then back to English.
  async function language(page, code) {
    await Promise.all([page.waitForEvent('load'), page.getByLabel(/^Language/).selectOption(code)]);
    await page.evaluate(() => document.fonts.ready);
  }
  await check('checkpoint: the guide screens in Kannada and Hindi', async () => {
    for (const [code, tab, sent] of [['kn', 'ಚೆಕ್-ಇನ್', 'ಎಲ್ಲವೂ ಕಳುಹಿಸಲಾಗಿದೆ'], ['hi', 'चेक-इन', 'सब भेज दिया गया']]) {
      await language(cp, code);
      await cp.getByText(sent).waitFor();
      const lang = await cp.evaluate(() => document.documentElement.lang);
      if (lang !== `${code}-IN`) throw new Error(`the page says its language is ${lang}`);
      await cp.getByRole('button', { name: tab, exact: true }).click();
      await snap(cp, `${shots}/checkpoint-${code}-phone.png`);
      await g(cp, `guide-11-language-${code}`, cp.getByLabel(/^Language/));
    }
    await language(cp, 'en');
    await cp.getByText('Everything sent').waitFor();
  });

  // ---------------------------------------------------------------- Tracker App (phone)
  const trk = await context({ ...devices['iPhone 13'], geolocation: { latitude: 13.2001, longitude: 75.705 }, permissions: ['geolocation'] });
  const t = await trk.newPage();

  await check('tracker: start sharing from a wristband; the first position is sent', async () => {
    await t.goto('/tracker.html');
    await t.getByLabel('Your wristband code').fill(demo.wristbands[1]);
    await g(t, 'leader-01-wristband-code', t.getByRole('button', { name: 'Start sharing' }));
    await t.getByRole('button', { name: 'Start sharing' }).click();
    await t.getByRole('heading', { name: 'Sharing location' }).waitFor();
    await t.getByText('13.20010, 75.70500').waitFor();
    await t.locator('.list li', { hasText: 'Waiting to send' }).getByText('None').waitFor();
    await t.screenshot({ path: `${shots}/tracker-sharing-phone.png` });
    await g(t, 'leader-02-sharing', t.getByRole('button', { name: 'Stop sharing' }));
  });

  await check('tracker: stop sharing', async () => {
    await t.getByRole('button', { name: 'Stop sharing' }).click();
    await t.getByText('You stopped sharing.').waitFor();
  });

  await check("tracker: the group leader's screen in Kannada", async () => {
    await language(t, 'kn');
    await t.getByRole('heading', { name: 'ನಿಮ್ಮ ಗುಂಪಿನ ಸ್ಥಳ ಹಂಚಿಕೊಳ್ಳಿ' }).waitFor();
    await snap(t, `${shots}/tracker-kn-phone.png`);
    await language(t, 'en');
  });

  await check('checkpoint: check-out at the exit ends the wristband', async () => {
    await cp.getByRole('button', { name: 'Check out' }).click();
    await pick(cp, 'Trek', /Ridge trail/);
    await cp.getByLabel('Exit point').selectOption({ label: 'Village road' });
    await cp.getByLabel('Wristband or person code').fill(demo.wristbands[2]);
    await g(cp, 'guide-12-check-out', cp.getByRole('button', { name: 'Check out this person' }));
    await cp.getByRole('button', { name: 'Check out this person' }).click();
    await cp.getByText(/Check-out at Village road: done/).waitFor();
  });

  await check('tracker: a checked-out wristband cannot start sharing', async () => {
    await t.getByLabel('Your wristband code').fill(demo.wristbands[2]);
    await t.getByRole('button', { name: 'Start sharing' }).click();
    await t.getByText("That wristband isn't active").waitFor();
  });

  // ---------------------------------------------------------------- pilot page (phone), live analysis, drones page
  const pc = await context({ ...devices['Pixel 7'] });
  const pl = await pc.newPage();
  const lavfi = 'lavfi:color=c=0x3d6b35:s=1280x720:r=25,drawbox=x=620:y=330:w=36:h=70:color=red:t=fill';

  async function fillStart(wind) {
    await pick(pl, 'Drone', /Atom 2/);
    await pl.getByLabel('Capture card or window on the station').check();
    await pl.getByLabel('Capture device').fill(lavfi);
    await pl.getByLabel('Battery level now (%)').fill('85');
    await pl.getByLabel('Wind (m/s)').fill(wind);
    await pl.getByLabel('Temperature (°C)').fill('24');
    await pl.getByRole('button', { name: 'Start patrol' }).click();
  }

  await check('pilot: a start outside the weather limits is refused with the reason', async () => {
    const u = demo.users.pilot;
    await pl.goto('/pilot.html');
    await pl.getByLabel('Username').fill(u.username);
    await pl.getByLabel('Password').fill(demo.password);
    await g(pl, 'pilot-01-login', pl.getByRole('button', { name: 'Log in' }));
    await pl.getByRole('button', { name: 'Log in' }).click();
    await pl.getByText('Start a patrol').waitFor();
    await g(pl, 'pilot-02-start-form', pl.getByLabel('Drone', { exact: true }));
    await fillStart('12');
    await pl.getByRole('alert').filter({ hasText: 'Wind 12 m/s is above the 8 m/s limit' }).waitFor();
    await snap(pl, `${shots}/pilot-start-blocked-phone.png`);
    await g(pl, 'pilot-03-weather-refused', pl.getByRole('alert').filter({ hasText: 'Wind 12 m/s' }));
  });

  await check('pilot: the site forecast and how many zones this battery covers show before take-off', async () => {
    await pl.getByText('Sample forecast (demo data, not real)').waitFor();
    await pl.getByText('Within its limits').waitFor();
    await pl.getByRole('table').filter({ hasText: 'Next hours' }).waitFor();
    const plan = pl.locator('.tt-card', { hasText: 'This flight' });
    await plan.getByText(/About \d+ min/).waitFor();
    if (await plan.locator('.plan-list li').count() < 1) throw new Error('no zones in the flight plan');
    await snap(pl, `${shots}/pilot-forecast-plan-phone.png`);
    await g(pl, 'pilot-04-forecast-and-plan', plan);
  });

  await check('pilot: start the patrol and get the next zone to check', async () => {
    await fillStart('3');
    await pl.getByText('Next check').waitFor();
    await pl.getByRole('button', { name: 'Start scan' }).waitFor();
    const src = await pl.evaluate(async (site) => {
      const ps = await (await fetch(`/app/v1/sites/${site}/patrols?active=true`)).json();
      return ps[0].video_sources[0].id;
    }, demo.site_id);
    const server = fileURLToPath(new URL('../../server', import.meta.url));
    vision = spawn('uv', ['run', 'tt-vision', 'capture', '--source', src], { cwd: server, env: process.env, stdio: 'ignore', detached: true });
    await pl.getByText('Video arriving').waitFor({ timeout: 30000 });
    await snap(pl, `${shots}/pilot-instruction-phone.png`);
    await g(pl, 'pilot-05-next-check', pl.getByRole('button', { name: 'Start scan' }));
  });

  await check('pilot: start scan, finish it, and the zone is counted', async () => {
    // Wait for the station to actually analyse frames during the scan (slow CI runners take a while), not a fixed time.
    // The newest sighting time before the scan (server clock), then wait for one newer than that.
    const newest = () => pl.evaluate(async (sid) => {
      const r = await fetch(`/app/v1/sites/${sid}/observations?since_min=5&cls=person`);
      const rows = r.ok ? await r.json() : [];
      return rows.length ? rows[0].t : '';
    }, demo.site_id);
    await pl.getByRole('button', { name: 'Start scan' }).click();
    await pl.getByText(/s left|Time up/).waitFor();
    const start = await newest();
    for (let i = 0; i < 90 && (await newest()) <= start; i++) await pl.waitForTimeout(1000);
    await pl.waitForTimeout(1500);
    await g(pl, 'pilot-06-scanning', pl.getByRole('button', { name: 'Scan done' }));
    await pl.getByRole('button', { name: 'Scan done' }).click();
    await g(pl, 'pilot-07-how-much-covered', pl.getByRole('button', { name: 'The whole zone' }));
    await pl.getByRole('button', { name: 'The whole zone' }).click();
    // "Found X of Y expected", or "N people seen, nobody expected" when no group is due in the zone now.
    await pl.getByText(/Found [1-9]\d* of \d+ expected|[1-9]\d* (person|people) seen, nobody expected/).waitFor();
    await pl.getByText('What the AI sees').waitFor();
    await snap(pl, `${shots}/pilot-scan-result-phone.png`);
    await g(pl, 'pilot-08-scan-result');
  });

  await check('dashboard: drones page shows the live patrol with AI boxes', async () => {
    await d.goto('/#/drones');
    await d.getByRole('heading', { name: 'Drones', exact: true }).waitFor();
    await d.getByText(/[1-9] (person|people) in view/).waitFor({ timeout: 20000 });
    await d.getByText('Picture not playing here; AI boxes still shown').waitFor();
    await snap(d, `${shots}/dashboard-drones-desktop.png`);
    await g(d, 'op-15-drones-live');
  });

  await check('dashboard: review page shows the second look and the AI findings to confirm (D80)', async () => {
    await d.goto('/#/review');
    await d.getByRole('heading', { name: 'Review', exact: true }).waitFor();
    // The finished scan queued a second look; no second-look worker runs in this test, so it waits.
    await d.getByText('after a zone scan').first().waitFor({ timeout: 20000 });
    await d.getByRole('heading', { name: /^Check what the AI found/ }).waitFor();
    await d.getByText(/Nothing recorded|Each button is one minute/).waitFor();
    const shot = d.locator('figure img').first();
    if (await shot.count()) {
      await d.waitForFunction(() => { const i = document.querySelector('figure img'); return i && i.complete && i.naturalWidth > 0; }, null, { timeout: 15000 });
    }
    await snap(d, `${shots}/dashboard-review-desktop.png`);
    await g(d, 'op-16-review-answer', d.getByRole('button', { name: 'Person', exact: true }));
    if (guideDir) {
      // What finished second looks look like. No second-look service runs in this test and its live capture isn't
      // recorded, so for this one picture the list is an example (the verdict words are the real ones).
      const at = (m) => new Date(Date.now() - m * 60000).toISOString();
      const look = (id, m, reason, kind, text, people, live, expected) => ({ id, patrol_id: 'x', instruction_id: null, reason,
        status: 'done', from: at(m + 3), to: at(m), created_at: at(m), finished_at: at(m - 1), error: null,
        verdict: { kind, text }, people, people_live: live, expected, points: [], frames: 360, model: 'dfine-s', seconds_taken: 95 });
      const looks = (u) => u.pathname.endsWith('/second-looks');
      await d.route(looks, (r) => r.fulfill({ json: [
        look('a', 2, 'scan', 'go_to', 'Zone 3: a possible person lying down, seen in more than one look with a person there. Fly there and look.', 6, 6, 8),
        look('b', 9, 'scan', 'recheck', 'Zone 2: saw 6 of 8 expected. Fly the zone again, lower and slower.', 6, 5, 8),
        look('c', 16, 'timed', 'clear', 'Zone 1: 8 of 8 expected seen, nothing needing a look. The drone can move on.', 8, 8, 8)] }));
      await d.reload();
      await d.getByText('Can move on', { exact: true }).waitFor();
      await g(d, 'op-17-second-look-verdicts', d.getByText('Go there', { exact: true }).first());
      await d.unroute(looks);
    }
  });

  await check('dashboard: search replay plays a look-here spot slowly, marks it, and "Person here" is sent (D81)', async () => {
    // No second-look worker or recording runs in this test, so the look, its spots and a 20 s piece of video are
    // stand-ins served to the page; marking itself is tested against the server in test_search.py.
    // WebM: the test browser (open-source Chromium) can't play H.264; real recordings are MP4 for Chrome and Safari.
    const clip = `${tmpdir()}/tt-e2e-replay.webm`;
    execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'lavfi', '-i',
      'color=c=0x3d6b35:s=640x360:r=10,drawbox=x=300:y=150:w=12:h=24:color=0x2a2a2a:t=fill', '-t', '20',
      '-c:v', 'libvpx', '-b:v', '200k', '-pix_fmt', 'yuv420p', clip]);
    const from = Date.now() - 5 * 60000;
    const at = (s) => new Date(from + s * 1000).toISOString();
    const spot = (s, kind, conf, moving) => ({ t: from / 1000 + s, at: at(s), box: [0.469, 0.417, 0.488, 0.483], kind, conf,
      moving, movement: moving ? 4.2 : 1.1, score: conf + (moving ? 0.3 : 0), track_id: 7 });
    let marked = null;
    const look = () => ({ id: 'look-1', patrol_id: 'x', instruction_id: null, reason: 'scan', status: 'done', from: at(0), to: at(20),
      created_at: at(20), finished_at: at(25), error: null, verdict: { kind: 'clear', text: 'Zone 2: 6 of 6 expected seen, nothing needing a look. The drone can move on.' },
      people: 6, people_live: 6, expected: 6, points: [], frames: 40, model: 'dfine-s', seconds_taken: 31, size: '1920×1080',
      look_here: [spot(6, 'person', 0.36, true),
        { ...spot(14, 'lying', 0.31, false), opinions: [{ model: 'dfine-m', conf: 0.62 }, { model: 'gdino-tiny', conf: 0.12 }], agree: true }],
      marks: marked ? [{ ...marked, at: at(6), alert_id: 'a1' }] : [] });
    const looks = (u) => u.pathname.endsWith('/second-looks');
    const pieces = (u) => u.pathname.endsWith('/recordings');
    const file = (u) => u.pathname.includes('/recordings/piece/');
    const marks = (u) => u.pathname.endsWith('/second-looks/look-1/marks');
    await d.route(looks, (r) => r.fulfill({ json: [look()] }));
    await d.route(pieces, (r) => r.fulfill({ json: [{ name: 'piece/clip.mp4', from: at(0), to: at(20), bytes: 1000 }] }));
    const bytes = readFileSync(clip);
    await d.route(file, (r) => { // byte ranges, like the station's server (seeking needs them)
      const m = /bytes=(\d+)-(\d*)/.exec(r.request().headers().range ?? '');
      if (!m) return r.fulfill({ body: bytes, contentType: 'video/webm', headers: { 'accept-ranges': 'bytes' } });
      const a = Number(m[1]); const z = m[2] ? Math.min(Number(m[2]), bytes.length - 1) : bytes.length - 1;
      return r.fulfill({ status: 206, body: bytes.subarray(a, z + 1), contentType: 'video/webm',
        headers: { 'accept-ranges': 'bytes', 'content-range': `bytes ${a}-${z}/${bytes.length}` } });
    });
    await d.route(marks, (r) => { marked = r.request().postDataJSON(); r.fulfill({ status: 201, json: look() }); });
    await d.goto('/#/review');
    await d.getByText('2 places to look at').waitFor({ timeout: 20000 });
    await d.locator('.tt-card', { hasText: 'Second look' }).getByRole('button', { name: 'Replay and look' }).click();
    const card = d.locator('.tt-card', { hasText: 'Look for people' });
    await card.getByText('Maybe someone lying down').waitFor();
    await card.getByText('Moving', { exact: true }).waitFor();
    // The place a slower model agrees on is listed first, with what each model said.
    const first = card.locator('ol > li').first();
    await first.getByText('Another model agrees').waitFor();
    await first.getByText('medium model 62%, heavy model 12%').waitFor();
    await card.locator('ol > li').nth(1).getByRole('button', { name: 'Show' }).click();
    await d.waitForFunction(() => { const v = document.querySelector('video[aria-label^="Recorded video"]');
      return v && v.readyState >= 2 && Math.abs(v.currentTime - 6) < 0.5 && v.paused && v.playbackRate === 0.5; }, null, { timeout: 15000 });
    await card.getByTestId('look-here-box').waitFor();
    await card.scrollIntoViewIfNeeded();
    await snap(d, `${shots}/dashboard-review-replay.png`);
    await g(d, 'op-17b-search-replay', card.getByRole('button', { name: 'Person here' }));
    await card.getByRole('button', { name: 'Person here' }).click();
    // Draw a box around the person: the place's own box is shown first; drag a new one over the figure.
    await card.getByText('Drag a box around the person').waitFor();
    await card.getByTestId('drawn-box').waitFor();
    const area = await card.getByTestId('draw-box-area').boundingBox();
    await d.mouse.move(area.x + area.width * 0.45, area.y + area.height * 0.38);
    await d.mouse.down();
    await d.mouse.move(area.x + area.width * 0.5, area.y + area.height * 0.45, { steps: 5 });
    await d.mouse.move(area.x + area.width * 0.52, area.y + area.height * 0.52, { steps: 5 });
    await d.mouse.up();
    await snap(d, `${shots}/dashboard-review-draw.png`);
    await g(d, 'op-17c-draw-a-box', card.getByRole('button', { name: 'Save: person here' }));
    await card.getByRole('button', { name: 'Save: person here' }).click();
    await card.getByText(/an alert is raised.*teach the next model/).waitFor();
    const near = (a, b) => Math.abs(a - b) < 0.01;
    if (!marked || marked.answer !== 'person' || marked.spot !== 0 || Math.abs(marked.t - (from / 1000 + 6)) > 0.01
      || !marked.box || !near(marked.box[0], 0.45) || !near(marked.box[1], 0.38) || !near(marked.box[2], 0.52) || !near(marked.box[3], 0.52)) {
      throw new Error(`mark not sent as expected: ${JSON.stringify(marked)}`);
    }
    await card.getByText('Person marked').waitFor({ timeout: 20000 });
    for (const u of [looks, pieces, file, marks]) await d.unroute(u);
  });

  await check('dashboard: the drone\'s own uploaded recording has its own replay; "Person here" goes to that upload (D81)', async () => {
    // Stand-ins as above: an analysed upload with one place, and its video (WebM, byte ranges).
    const clip = `${tmpdir()}/tt-e2e-replay.webm`;
    const bytes = readFileSync(clip);
    const from = Date.now() - 30 * 60000;
    const at = (s) => new Date(from + s * 1000).toISOString();
    let marked = null;
    const footage = () => [{ id: 'up-1', patrol_id: 'x', filename: 'DJI_0042.MP4', status: 'done', created_at: at(60),
      from: at(0), to: at(19.5), size: '2560×1440', frames: 40, second_opinion_s: 12,
      look_here: [{ t: from / 1000 + 9, at: at(9), box: [0.469, 0.417, 0.488, 0.483], kind: 'person', conf: 0.33, moving: false,
        movement: 1.2, score: 0.33, track_id: 4, opinions: [{ model: 'dfine-m', conf: 0.08 }], agree: false }],
      marks: marked ? [{ ...marked, at: at(9), alert_id: 'a2', evidence_id: null }] : [] }];
    const list = (u) => u.pathname.endsWith('/uploaded-footage');
    const file = (u) => u.pathname.endsWith('/uploads/up-1/video');
    const marks = (u) => u.pathname.endsWith('/uploads/up-1/marks');
    await d.route(list, (r) => r.fulfill({ json: footage() }));
    await d.route(file, (r) => {
      const m = /bytes=(\d+)-(\d*)/.exec(r.request().headers().range ?? '');
      if (!m) return r.fulfill({ body: bytes, contentType: 'video/webm', headers: { 'accept-ranges': 'bytes' } });
      const a = Number(m[1]); const z = m[2] ? Math.min(Number(m[2]), bytes.length - 1) : bytes.length - 1;
      return r.fulfill({ status: 206, body: bytes.subarray(a, z + 1), contentType: 'video/webm',
        headers: { 'accept-ranges': 'bytes', 'content-range': `bytes ${a}-${z}/${bytes.length}` } });
    });
    await d.route(marks, (r) => { marked = r.request().postDataJSON(); r.fulfill({ status: 201, json: footage()[0] }); });
    await d.goto('/#/review');
    const ups = d.locator('.tt-card', { hasText: "The drone's own recordings" });
    await ups.getByText('DJI_0042.MP4').waitFor({ timeout: 20000 });
    await ups.getByText('searched at 2560×1440', { exact: false }).waitFor();
    await ups.getByRole('button', { name: 'Replay and look' }).click();
    const card = d.locator('.tt-card', { hasText: 'Look for people: DJI_0042.MP4' });
    await card.getByText('medium model 8%').waitFor();
    await card.getByRole('button', { name: 'Show' }).click();
    await d.waitForFunction(() => { const v = document.querySelector('video[aria-label^="Recorded video"]');
      return v && v.readyState >= 2 && Math.abs(v.currentTime - 9) < 0.5 && v.paused; }, null, { timeout: 15000 });
    await card.getByRole('button', { name: 'Person here' }).click();
    await card.getByRole('button', { name: 'Save without a box' }).click();
    await card.getByText(/an alert is raised/).waitFor();
    if (!marked || marked.answer !== 'person' || marked.spot !== 0 || marked.box !== null) {
      throw new Error(`upload mark not sent as expected: ${JSON.stringify(marked)}`);
    }
    await card.getByText('Person marked').waitFor({ timeout: 20000 });
    await snap(d, `${shots}/dashboard-review-upload-replay.png`);
    for (const u of [list, file, marks]) await d.unroute(u);
  });

  await check('dashboard: the detailed map (sample terrain pack) shows the trail, zones and drone sightings', async () => {
    await d.goto('/#/overview');
    const fig = d.locator('figure.sitemap');
    const tm = fig.locator('.terrain-map[data-ready="true"]');
    await tm.waitFor({ timeout: 20000 });
    await fig.getByText(/Sample terrain: made-up hills/).waitFor();
    await fig.getByText('Contour line (every 20 m)').waitFor();
    await d.waitForFunction(() => /[1-9]\d* sightings/.test(document.querySelector('.terrain-map')?.dataset.counts ?? ''), null, { timeout: 20000 });
    if (!/^[1-9]\d* zones/.test(await tm.getAttribute('data-counts'))) throw new Error('no zones on the map');
    await d.waitForTimeout(1500); // let tiles and contours draw before the picture
    await fig.screenshot({ path: `${shots}/dashboard-map.png` });
    await g(d, 'op-18-map');
  });

  await check('dashboard: without a map pack, the plain map is drawn from the site geometry', async () => {
    const p = d;
    await p.route('**/map-pack', (r) => r.fulfill({ json: { status: { state: 'none' }, manifest: null, base: null } }));
    await p.reload();
    const fig = p.locator('figure.sitemap');
    await fig.locator('svg').waitFor({ timeout: 20000 });
    if (await fig.locator('path').count() < 5) throw new Error('map has too few shapes');
    await fig.locator('circle title', { hasText: /^Drone saw: person/ }).first().waitFor({ state: 'attached', timeout: 20000 });
    await fig.screenshot({ path: `${shots}/dashboard-map-plain.png` });
    await p.unroute('**/map-pack');
  });

  await check('pilot: end the patrol after landing', async () => {
    await g(pl, 'pilot-09-landed', pl.getByRole('button', { name: 'Landed: end patrol' }));
    await pl.getByRole('button', { name: 'Landed: end patrol' }).click();
    await g(pl, 'pilot-10-end-patrol', pl.getByRole('button', { name: 'End patrol' }));
    await pl.getByRole('button', { name: 'End patrol' }).click();
    await pl.getByText('Start a patrol').waitFor();
    stopVision();
  });

  // ---------------------------------------------------------------- R2: reports, company and authority pages
  await check('dashboard: reports page; only the site lead sees evidence exports and billing', async () => {
    await d.goto('/#/reports');
    await d.getByRole('heading', { name: 'Reports', exact: true }).waitFor();
    await d.getByText(/Daily summary/).first().waitFor();
    await d.getByText('Trail mode and searches').waitFor();
    if (await d.getByText('Evidence exports').count()) throw new Error('the operator should not see evidence exports');
    await g(d, 'op-21-reports');
    const ctx = await context({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
    const p = await ctx.newPage();
    await loginDashboard(p, 'site_lead');
    await p.goto('/#/reports');
    await p.getByText('Evidence exports').waitFor();
    await p.getByText('Who pays for walk-in bookings').waitFor();
    await p.getByText('Billable trekkers').waitFor();
    await snap(p, `${shots}/dashboard-reports-desktop.png`);
    await g(p, 'lead-20-evidence-exports', p.locator('.tt-card', { hasText: 'Evidence exports' }));
    await ctx.close();
  });

  async function loginPage(page, path, role) {
    const u = demo.users[role];
    await page.goto(path);
    await page.getByLabel('Username').fill(u.username);
    await page.getByLabel('Password').fill(demo.password);
    await page.getByRole('button', { name: 'Log in' }).click();
  }

  await check('company: the manager sees only their own bookings, with group progress', async () => {
    const ctx = await context({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2 });
    const p = await ctx.newPage();
    await loginPage(p, '/company.html', 'company_manager');
    await p.getByRole('heading', { name: /Trek Co/ }).waitFor();
    await p.getByText('Bookings', { exact: true }).waitFor();
    if (await p.getByText(/Hill Walkers/).count()) throw new Error('another company\'s booking is visible');
    await snap(p, `${shots}/company-desktop.png`);
    await g(p, 'company-01-bookings');
    await ctx.close();
  });

  await check('authority: the viewer sees counts by zone, incidents and the 7-day report', async () => {
    for (const [name, opts] of [['desktop', { viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2 }], ['phone', { ...devices['Pixel 7'] }]]) {
      const ctx = await context(opts);
      const p = await ctx.newPage();
      await loginPage(p, '/authority.html', 'authority_viewer');
      await p.getByText('People on the trail').waitFor();
      await p.getByText('People by zone').waitFor();
      await p.getByText(/^Last 7 days/).waitFor();
      const overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (overflow > 1) throw new Error(`${name}: page is ${overflow}px wider than the screen`);
      await snap(p, `${shots}/authority-${name}.png`);
      await g(p, `authority-01-${name}`);
      await ctx.close();
    }
  });

  // ---------------------------------------------------------------- R4: detection feedback, site setup, support access
  let stepUpShown = false;
  /** Settings changes may ask for a fresh authenticator code; enter it if asked. */
  async function stepUpIfAsked(page, role) {
    const form = page.getByRole('form', { name: "Confirm it's you" });
    // Since D76 a login alone isn't a step-up, so the form usually comes; give it a moment to appear.
    if (await form.waitFor({ timeout: 5000 }).then(() => true, () => false)) {
      if (!stepUpShown) { stepUpShown = true; await g(page, 'all-02-confirm-code', form.getByLabel('Code from your authenticator app')); }
      await form.getByLabel('Code from your authenticator app').fill(totp(demo.users[role].totp_secret));
      await form.getByRole('button', { name: 'Confirm' }).click();
    }
  }

  await check('dashboard: the operator says whether a drone detection was right', async () => {
    await d.goto('/#/alerts');
    const card = d.locator('.stack', { has: d.locator('.tt-alert', { hasText: 'Trail may be blocked' }) }).last();
    const group = card.getByRole('group', { name: 'Was the drone detection right?' });
    await g(d, 'op-19-was-detection-right', group);
    await group.getByRole('button', { name: 'Right', exact: true }).click();
    await card.getByText('Thanks. Marked as right.').waitFor();
    if (await d.locator('.tt-alert', { hasText: 'off the trail' }).getByRole('group', { name: 'Was the drone detection right?' }).count()) {
      throw new Error('a GPS alert should not ask about the drone');
    }
  });

  const lc = await context({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const lead = await lc.newPage();
  await check('setup: the site lead sees the support request and approves it', async () => {
    await loginDashboard(lead, 'site_lead');
    if (await d.getByText(/asks for support access/).count()) throw new Error('only the site lead should be asked');
    await lead.getByText(/Support Engineer asks for support access/).waitFor();
    await g(lead, 'lead-01-overview', lead.getByRole('button', { name: 'Review' }));
    await lead.getByRole('button', { name: 'Review' }).click();
    await lead.getByRole('heading', { name: 'Site setup' }).waitFor();
    const card = lead.locator('.tt-card', { hasText: 'Support access (break-glass)' });
    await card.getByText('ticket 4512').waitFor();
    await g(lead, 'lead-21-support-approve', card.getByRole('button', { name: 'Approve' }));
    await card.getByRole('button', { name: 'Approve' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await card.getByText(/Approved: Support Engineer has read-only access for 2 h/).waitFor();
    await lead.getByText('Support access is on.').waitFor();
  });

  await check('setup: wildlife list, booking import check, detection feedback table', async () => {
    const wild = lead.locator('.tt-card', { hasText: 'Dangerous wildlife' });
    await wild.getByRole('button', { name: 'Remove Gaur' }).click();
    await wild.getByLabel('Add an animal').fill('Sloth bear');
    await wild.getByRole('button', { name: 'Add', exact: true }).click();
    await g(lead, 'lead-07-wildlife', wild.getByRole('button', { name: 'Save list' }));
    await wild.getByRole('button', { name: 'Save list' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await wild.getByText('Saved.').waitFor();
    await wild.getByText('Sloth bear').waitFor();
    if (await wild.getByRole('button', { name: 'Remove Gaur' }).count()) throw new Error('gaur was not removed');

    const imp = lead.locator('.tt-card', { hasText: 'Import bookings (CSV)' });
    await pick(lead, 'Company', /Hill Walkers/);
    const { date: day, time } = demo.ridge_trek;
    await imp.getByLabel('Bookings file').setInputFiles({ name: 'bookings.csv', mimeType: 'text/csv', buffer: Buffer.from(
      `booking_ref,route,trek_date,start_time,participant_count,minors_present,guardian_consent_confirmed,leader_phone\r\n` +
      `BK-301,Ridge trail,${day},${time},5,no,,9876543210\r\nBK-302,No such trail,${day},${time},3,no,,\r\n`) });
    await imp.getByRole('button', { name: 'Check file' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await imp.getByText('Checked, nothing changed yet:').waitFor();
    await imp.getByText("No route called 'No such trail'").waitFor();
    await imp.getByText('Not read and not stored: leader_phone.').waitFor();
    await g(lead, 'lead-13-import-bookings', imp.getByRole('button', { name: 'Import 1 booking' }));
    await imp.getByRole('button', { name: 'Import 1 booking' }).click();
    await imp.getByText('Imported: 1 new, 0 updated, 1 with problems not imported.').waitFor();

    const fb = lead.locator('.tt-card', { hasText: 'Detection feedback' });
    await fb.getByRole('cell', { name: 'Trail may be blocked' }).waitFor();
    await fb.getByRole('cell', { name: '100 %' }).waitFor();
    await snap(lead, `${shots}/dashboard-setup-desktop.png`);
    await g(lead, 'lead-22-detection-feedback', fb);
  });

  await check('support: the engineer sees only the request page until let in, then a read-only dashboard', async () => {
    const ctx = await context({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2 });
    const p = await ctx.newPage();
    await loginPage(p, '/', 'support_engineer');
    await p.getByRole('heading', { name: 'Support access' }).waitFor();
    const mine = p.locator('.tt-card', { hasText: 'Your requests' });
    await mine.getByText(/Open until/).waitFor();
    await snap(p, `${shots}/support-request-desktop.png`);
    await g(p, 'support-01-request', mine.getByRole('button', { name: 'Open site' }));
    await mine.getByRole('button', { name: 'Open site' }).click();
    await p.getByRole('heading', { name: /^Today/ }).waitFor();
    await p.getByText('Support access is on.').waitFor();
    if (await p.getByRole('button', { name: 'Setup' }).count()) throw new Error('support should not see Setup');
    await ctx.close();
  });

  await check('setup: the site lead ends support access early; phone layout fits', async () => {
    const card = lead.locator('.tt-card', { hasText: 'Support access (break-glass)' });
    await card.getByRole('button', { name: 'End now' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await card.getByText('Access ended.').waitFor();
    const ctx = await context({ ...devices['Pixel 7'] });
    const p = await ctx.newPage();
    await loginDashboard(p, 'site_lead');
    await p.goto('/#/setup');
    await p.getByText('Zone reference pictures').waitFor();
    await p.getByRole('button', { name: 'Save list' }).waitFor();
    await p.getByRole('cell', { name: '100 %' }).waitFor();
    await p.getByRole('form', { name: 'Portal columns' }).waitFor();
    await p.getByText('Ended', { exact: true }).first().waitFor();
    const overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (overflow > 1) throw new Error(`phone: page is ${overflow}px wider than the screen`);
    await snap(p, `${shots}/dashboard-setup-phone.png`);
    await ctx.close();
  });


  await check('setup: the site lead puts someone on duty, adds a tracker gateway and an outside agency', async () => {
    await lead.goto('/#/setup');
    const roster = lead.locator('.tt-card', { hasText: 'On duty now' });
    await pick(lead, 'Person', /Pilot/);
    await pick(lead, 'Duty', /Pilot/);
    await g(lead, 'lead-14-on-duty', roster.getByRole('button', { name: 'Put on duty' }));
    await roster.getByRole('button', { name: 'Put on duty' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await roster.getByText('On duty.').waitFor();
    const dev = lead.locator('.tt-card', { hasText: 'Checkpoint phones and tracker gateways' });
    await pick(lead, 'Kind of device', /GPS tracker gateway/);
    await dev.getByLabel('Name').fill('LoRa gateway');
    await dev.getByRole('button', { name: 'Set up' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await dev.getByText('Setup code for LoRa gateway').waitFor();
    await dev.getByRole('button', { name: 'Done' }).click();
    await dev.getByText('Tracker gateway · not used yet').waitFor();
    // A checkpoint phone: its setup QR code, shown once (D75).
    await pick(lead, 'Kind of device', /Checkpoint phone/);
    await dev.getByLabel('Name').fill('Gate phone 2');
    await dev.getByRole('button', { name: 'Set up' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await dev.getByRole('img', { name: 'Setup QR code for Gate phone 2' }).waitFor();
    await g(lead, 'lead-06-checkpoint-phone-qr', dev.getByRole('img', { name: 'Setup QR code for Gate phone 2' }));
    await dev.getByRole('button', { name: 'Done' }).click();
    const ag = lead.locator('.tt-card', { hasText: 'Outside agencies' });
    await ag.getByLabel('Name').fill('Subramanya range office');
    await pick(lead, 'Kind of agency', /Forest department/);
    await ag.getByLabel('Radio channel').fill('Ch 4');
    await g(lead, 'lead-08-outside-agency', ag.getByRole('button', { name: 'Add agency' }));
    await ag.getByRole('button', { name: 'Add agency' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await ag.getByRole('cell', { name: 'Subramanya range office' }).waitFor();
  });

  await check('treks: the site lead schedules a trek for tomorrow', async () => {
    await lead.goto('/#/treks');
    const card = lead.locator('.tt-card', { hasText: 'Schedule a trek' });
    await pick(lead, 'Route', /Ridge trail/);
    await card.getByLabel('Start time (24-hour)').fill('06:45');
    await g(lead, 'lead-12-schedule-trek', card.getByRole('button', { name: 'Schedule trek' }));
    await card.getByRole('button', { name: 'Schedule trek' }).click();
    await card.getByText(/Scheduled: Ridge trail/).waitFor();
    await card.getByRole('cell', { name: '06:45' }).waitFor();
  });

  await check('treks: plan from the trail list (16 organisers) by organiser, trail, group size and date; the trail map loads', async () => {
    const card = lead.locator('.tt-card', { hasText: 'Plan a trek from the trail list' });
    await card.getByLabel('Organiser', { exact: true }).selectOption({ label: 'Plan The Unplanned' });
    await card.getByLabel('Trail', { exact: true }).selectOption({ label: 'Kudremukh' });
    await card.getByText(/Weekend trek group, based in Bengaluru.*public event page/).waitFor();
    await card.getByText('Drone permission not checked').waitFor();
    await card.getByText('Kudremukh National Park', { exact: true }).waitFor();
    await card.locator('.terrain-map[data-ready="true"]').waitFor({ timeout: 20000 });
    await card.getByText(/not the real ground around this trail/).waitFor();
    await card.getByLabel('Group size (people, including guides)').fill('14');
    await card.getByLabel('Start time (24-hour)').fill('05:30');
    if (!(await card.getByRole('button', { name: 'Schedule trek' }).isDisabled())) throw new Error('scheduling allowed without a route');
    await card.getByLabel('Route for this trail').selectOption({ label: 'Ridge trail' });
    await card.getByRole('button', { name: 'Link route' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await card.getByText(/Linked: Kudremukh runs on Ridge trail/).waitFor();
    await card.getByText('Route linked').waitFor();
    await card.getByText(/Ridge trail is \d+ km from Kudremukh's known points/).waitFor(); // the demo route is elsewhere
    await lead.waitForTimeout(1200);
    await snap(lead, `${shots}/dashboard-plan-trek-desktop.png`);
    await g(lead, 'lead-11-plan-from-trail-list', card.getByRole('button', { name: 'Schedule trek' }));
    await card.getByRole('button', { name: 'Schedule trek' }).click();
    await card.getByText(/Scheduled: Kudremukh with Plan The Unplanned, 14 people/).waitFor();
    await lead.getByRole('cell', { name: 'Plan The Unplanned, Kudremukh' }).waitFor();
  });

  await check('map: the site lead imports a route, splits zones, adds points and a checkpoint, and publishes', async () => {
    lead.once('dialog', (dlg) => dlg.accept());
    await lead.goto('/#/map');
    await lead.getByRole('heading', { name: 'Map and routes' }).waitFor();
    await lead.getByRole('button', { name: 'Edit the map' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await lead.getByText(/Draft started|Opened the draft/).waitFor();
    await g(lead, 'lead-02-map-draft');
    const gpx = '<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>' +
      '<trkpt lat="13.160" lon="75.700"/><trkpt lat="13.1605" lon="75.712"/><trkpt lat="13.160" lon="75.724"/></trkseg></trk></gpx>';
    const add = lead.locator('.tt-card', { hasText: 'Add a route' });
    await add.getByLabel('Route name').fill('Waterfall loop');
    await add.getByLabel('Track file (GPX, KML or GeoJSON)').setInputFiles({ name: 'waterfall.gpx', mimeType: 'application/gpx+xml', buffer: Buffer.from(gpx) });
    await g(lead, 'lead-03-import-route', add.getByRole('button', { name: 'Import route' }));
    await add.getByRole('button', { name: 'Import route' }).click();
    await lead.getByText('Route imported.').waitFor();
    // Publishing too early lists what is missing, in plain words.
    await lead.getByRole('button', { name: 'Check and publish' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await lead.getByText('Route Waterfall loop: Add at least one entry point').waitFor();
    await g(lead, 'lead-04-what-is-missing', lead.getByText('Route Waterfall loop: Add at least one entry point'));
    const route = lead.getByRole('region', { name: 'Waterfall loop' });
    await route.getByRole('button', { name: 'Split into zones' }).click();
    await lead.getByText('Zones made along the route.').waitFor();
    for (const [kind, name] of [[/^Entry$/, 'Waterfall gate'], [/^Exit$/, 'Waterfall exit']]) {
      const form = route.getByRole('form', { name: 'Add a point on Waterfall loop' });
      const sel = form.getByLabel('Kind of point', { exact: true });
      await sel.selectOption(await sel.locator('option', { hasText: kind }).first().getAttribute('value'));
      await form.getByLabel('Name').fill(name);
      await form.getByRole('button', { name: 'Add point' }).click();
      await route.getByText(name).waitFor();
    }
    const cp = route.getByRole('form', { name: 'Add a checkpoint on Waterfall loop' });
    await cp.getByLabel('Name').fill('Falls viewpoint');
    await cp.getByLabel('Expected, minutes after start').fill('45');
    await cp.getByRole('button', { name: 'Add checkpoint' }).click();
    await route.getByText('1. Falls viewpoint').waitFor();
    await snap(lead, `${shots}/dashboard-map-editor-desktop.png`);
    await g(lead, 'lead-05-zones-points-checkpoints', route.getByRole('button', { name: 'Add checkpoint' }));
    await lead.getByRole('button', { name: 'Check and publish' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await lead.getByText(/Version \d+ is published/).waitFor();
    await g(lead, 'lead-05b-published', lead.getByText(/Version \d+ is published/));
  });

  await check('map: the site lead sees the offline map card and asks for a real pack', async () => {
    const card = lead.locator('.tt-card', { has: lead.getByRole('heading', { name: 'Offline map' }) });
    await card.getByText('Sample terrain (demo data, not real)').waitFor({ timeout: 15000 });
    await card.getByText(/MB on this station/).waitFor();
    await lead.locator('.terrain-map[data-ready="true"]').waitFor({ timeout: 20000 });
    await card.getByRole('button', { name: 'Make the offline map' }).click();
    await stepUpIfAsked(lead, 'site_lead');
    await card.getByText(/Asked for the map pack/).waitFor();
    await card.getByText(/Making the map pack/).waitFor();
    await lead.waitForTimeout(1000);
    await snap(lead, `${shots}/dashboard-map-pack-desktop.png`);
    await g(lead, 'lead-09-offline-map', card);
    if (guideDir) {
      await lead.goto('/#/drones');
      await lead.getByRole('heading', { name: 'Drones', exact: true }).waitFor();
      await g(lead, 'lead-10-drones', lead.locator('.tt-card', { hasText: 'Add a drone' }).last());
      await lead.goto('/#/review');
      await lead.getByRole('heading', { name: 'Review', exact: true }).waitFor();
      await g(lead, 'lead-16-review-recordings', lead.locator('.tt-card', { hasText: 'Recorded video' }));
    }
  });

  await check('admin: the platform admin adds a person, gives a role, and sees the login once', async () => {
    const ctx = await context({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
    const p = await ctx.newPage();
    await loginPage(p, '/admin.html', 'platform_admin');
    await p.getByRole('heading', { name: 'Sites' }).waitFor();
    await p.getByText(/Live since|Not live yet/).first().waitFor();
    await snap(p, `${shots}/admin-sites-desktop.png`);
    await g(p, 'admin-01-sites', p.getByRole('button', { name: 'Add site' }));
    await p.getByRole('link', { name: 'People' }).click();
    const add = p.locator('.tt-card', { hasText: 'Add a person' });
    await add.getByLabel('Name shown to colleagues').fill('Ravi (operator)');
    await add.getByLabel('Username').fill('ravi.op');
    await g(p, 'admin-02-add-person', add.getByRole('button', { name: 'Add and make a login' }));
    await add.getByRole('button', { name: 'Add and make a login' }).click();
    await stepUpIfAsked(p, 'platform_admin');
    const once = p.getByRole('region', { name: 'Login for Ravi (operator)' });
    await once.getByRole('img', { name: 'Authenticator code for ravi.op' }).waitFor();
    await once.getByText('Temporary password').waitFor();
    await snap(p, `${shots}/admin-new-login-desktop.png`);
    await g(p, 'admin-03-login-shown-once', once);
    await once.getByRole('button', { name: 'Done' }).click();
    const row = p.locator('li.person', { hasText: 'ravi.op' });
    await row.getByRole('button', { name: 'Give a role' }).click();
    await pick(p, 'Role', /^Operator$/);
    await pick(p, 'Site for the role', /Demo site/);
    await g(p, 'admin-04-give-role', row.getByRole('button', { name: 'Give role' }));
    await row.getByRole('button', { name: 'Give role' }).click();
    await row.getByText(/Operator · Demo site/).waitFor();
    await p.getByRole('link', { name: 'Companies' }).click();
    await p.getByRole('heading', { name: 'Trekking companies' }).waitFor();
    await g(p, 'admin-05-companies');
    await ctx.close();
    const ph = await context({ ...devices['Pixel 7'] });
    const q = await ph.newPage();
    await loginPage(q, '/admin.html', 'platform_admin');
    await q.getByText(/Live since|Not live yet/).first().waitFor();
    const overflow = await q.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (overflow > 1) throw new Error(`admin phone: page is ${overflow}px wider than the screen`);
    await snap(q, `${shots}/admin-sites-phone.png`);
    await ph.close();
  });

  // ---------------------------------------------------------------- the user guides on the station
  await check('guides: the login links to the station\'s guides; pages, pictures and PDFs load on a phone', async () => {
    const ctx = await context({ ...devices['Pixel 7'] });
    const p = await ctx.newPage();
    await p.goto('/');
    await p.getByRole('link', { name: 'Step-by-step guides (in English)' }).click();
    await p.getByRole('heading', { level: 1, name: 'Trekker Tracker user guides' }).waitFor();
    await p.getByRole('link', { name: 'Operator', exact: true }).first().click();
    await p.getByRole('heading', { level: 1, name: 'Operator guide' }).waitFor();
    const broken = await p.evaluate(async () => {
      for (const img of document.images) { img.loading = 'eager'; if (!img.complete) await new Promise((r) => { img.onload = img.onerror = r; }); }
      return [...document.images].filter((i) => !i.naturalWidth).map((i) => i.getAttribute('src'));
    });
    if (broken.length) throw new Error(`pictures not loading: ${broken.join(', ')}`);
    const overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (overflow > 1) throw new Error(`the guide is ${overflow}px wider than the phone`);
    const pdf = await p.request.get(await p.getByRole('link', { name: 'Download PDF' }).getAttribute('href', { timeout: 5000 })
      .then((h) => new URL(h, p.url()).href));
    if (pdf.status() !== 200 || !(await pdf.body()).subarray(0, 5).equals(Buffer.from('%PDF-'))) throw new Error(`PDF: ${pdf.status()}`);
    await p.goto('/guides/together.html#a9-the-team-gets-ready');
    await p.getByRole('heading', { name: 'A9. The team gets ready' }).waitFor();
    await snap(p, `${shots}/guides-phone.png`);
    await ctx.close();
  });

  // ---------------------------------------------------------------- responsive screenshots
  await check('dashboard: tablet and phone layouts (overview and camps) load without horizontal scroll', async () => {
    for (const [name, dev] of [['tablet', devices['iPad (gen 7)']], ['phone', devices['Pixel 7']]]) {
      const ctx = await context({ ...dev });
      const p = await ctx.newPage();
      await loginDashboard(p);
      await p.getByText('Groups today').waitFor();
      let overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (overflow > 1) throw new Error(`${name}: page is ${overflow}px wider than the screen`);
      await snap(p, `${shots}/dashboard-overview-${name}.png`);
      await p.goto('/#/camps');
      await p.getByText('Messages from camps').waitFor();
      await p.getByRole('cell', { name: '4 of 5' }).waitFor();
      overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (overflow > 1) throw new Error(`${name}: page is ${overflow}px wider than the screen`);
      await snap(p, `${shots}/dashboard-camps-${name}.png`);
      await ctx.close();
    }
  });

  await check('accessibility and design system: no WCAG AA violations, touch targets 44 px', async () => {
    writeFileSync(`${shots}/audit.json`, JSON.stringify(findings, null, 2));
    const bad = findings.filter((f) => ['serious', 'critical'].includes(f.impact));
    if (bad.length) throw new Error(bad.map((f) => `${f.where} [${f.scheme}] ${f.id}: ${f.help} (${f.count}) ${f.nodes.join(' | ')}`).join('\n'));
  });

  await check('no script errors and nothing blocked by the security policy on any page', async () => {
    if (errors.length) throw new Error(errors.join('\n'));
  });
} catch {
  // reported above
} finally {
  await browser.close();
  stopVision();
}
console.log(process.exitCode ? 'FAILED' : `PASSED ${step} checks`);
