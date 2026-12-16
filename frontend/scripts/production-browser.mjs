import assert from 'node:assert/strict';
import { mkdir, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { chromium, firefox, webkit } from 'playwright';

// Only an explicitly served private static review is eligible. No external traffic.
const origin = 'http://127.0.0.1:4174';
const base = new URL(process.argv[2] || '/', origin);
assert.equal(base.origin, origin, 'Use the loopback static review server on port 4174');
assert(base.pathname.endsWith('/') && !base.search && !base.hash, 'Supply a base path ending in /');
const eventId = process.argv[3] || '2026-12-race';
assert(/^\d{4}-\d{2,3}-race$/.test(eventId));
const requested = process.argv[4] || 'all';
const engines = { chromium, firefox, webkit };
assert(requested === 'all' || Object.hasOwn(engines, requested), 'Unknown browser');
const report = { started: new Date().toISOString(), base: base.href, eventId, cases: [] };
assert(process.argv[5], 'Supply evidence output');
const out = resolve(process.argv[5]);
await mkdir(out, { recursive: true });
async function json(path) {
  const r = await fetch(new URL(path, base));
  assert(r.ok, `Missing ${path}: ${r.status}`);
  return r.json();
}
const events = await json('data/events.json');
const event = events.find(e => e.event_id === eventId);
assert(event, 'Race not in static snapshot');
const telemetry = await json('telemetry-index.json');
const tracks = await json('track-index.json');
assert(telemetry.includes(eventId) && tracks.includes(eventId), 'Stage a race with both detailed datasets first');
const seasons = [...new Set(events.map(e => e.season))].sort((a,b)=>a-b);
assert.equal(seasons.length, 2, 'Expected two-season delivery');
assert.equal(seasons[1], seasons[0]+1);
const omitted = events.filter(e => telemetry.includes(e.event_id) && !tracks.includes(e.event_id));
assert.deepEqual(omitted.map(e=>e.event_id), ['2026-06-race'], 'Unexpected replay omission');
const omittedPath = `/seasons/${omitted[0].season}/races/${omitted[0].event_id}`;
const expiredPath = `/seasons/${seasons[0]-1}/races/${seasons[0]-1}-01-race`;
const summary = await json(`data/races/${eventId}/summary.json`);
const prefix = `telemetry-packed/${eventId}/`;
let selected;
for (const driver of summary.results) {
  try {
    const availability = await json(`${prefix}${driver.driver_code}-availability.json`);
    const candidates = availability.eligible;
    if (Array.isArray(candidates) && candidates.some(Number.isInteger)) {
      selected = { code: driver.driver_code, lap: candidates.find(Number.isInteger) };
      break;
    }
  } catch { /* other drivers may have no eligible laps */ }
}
// Select an actual staged lap rather than assuming lap five exists.
assert(selected, 'No eligible telemetry lap in selected race');
const race = `/seasons/${event.season}/races/${eventId}`;
const profiles = [
  { name: 'desktop-dark', viewport: { width: 1440, height: 900 }, theme: 'dark', reducedMotion: 'no-preference' },
  { name: 'tablet-light', viewport: { width: 768, height: 1024 }, theme: 'light', reducedMotion: 'reduce' },
  { name: 'phone-light', viewport: { width: 375, height: 812 }, theme: 'light', reducedMotion: 'reduce' },
  { name: 'small-phone', viewport: { width: 320, height: 700 }, theme: 'dark', reducedMotion: 'reduce' },
];
for (const [engine, type] of Object.entries(engines)) {
  if (requested !== 'all' && requested !== engine) continue;
  let browser;
  try { browser = await type.launch(); }
  catch (error) { report.cases.push({ engine, status: 'blocked', error: String(error) }); continue; }
  try {
    for (const { name, theme, ...options } of profiles) {
      const result = { engine, profile: name, checks: [], errors: [], status: 'failed' };
      report.cases.push(result);
      const context = await browser.newContext({ ...options, serviceWorkers: 'block' });
      await context.addInitScript(t => {
        if (location.protocol === 'http:') localStorage.setItem('f1-theme', t);
      }, theme);
      await context.route('**/*', route => {
        if (new URL(route.request().url()).origin === origin) return route.continue();
        result.errors.push('External request: ' + route.request().url());
        return route.abort();
      });
      const page = await context.newPage();
      page.setDefaultTimeout(15000);
      page.on('pageerror', e => result.errors.push(String(e)));
      const check = async (label, fn) => {
        try { await fn(); result.checks.push({ label, status: 'pass' }); }
        catch (error) { result.checks.push({ label, status: 'fail', error: String(error) }); }
      };
      const visit = async path => {
        // Start each deep link in a fresh document. Hash-only navigation can
        // otherwise satisfy a heading assertion with the previous route.
        await page.goto('about:blank');
        await page.goto(new URL('#' + path, base).href);
        await page.waitForURL(url => url.hash === '#'+path);
        await page.locator('.route-stage h1').first().waitFor({ state: 'visible' });
      };
      const fit = async () => {
        const dimensions = await page.evaluate(() => ({ content: document.documentElement.scrollWidth, viewport: document.documentElement.clientWidth }));
        assert(dimensions.content <= dimensions.viewport + 2, `Horizontal overflow ${dimensions.content} > ${dimensions.viewport}`);
      };
      await check('Home, theme, search keyboard dismissal', async () => {
        await visit('/');
        assert.equal(await page.locator('html').getAttribute('data-theme'), theme);
        await page.getByRole('button', { name: theme === 'dark' ? 'Light mode' : 'Dark mode' }).click();
        await page.waitForFunction(t => document.documentElement.dataset.theme !== t, theme);
        await page.getByRole('button', { name: 'Search archive' }).click();
        await page.getByRole('dialog').waitFor({ state: 'visible' });
        await page.keyboard.press('Escape');
        await page.getByRole('dialog').waitFor({ state: 'hidden' });
        await fit();
      });
      for (const path of [`/seasons/${event.season}`, '/drivers', '/constructors', '/circuits', '/research', '/operations']) {
        await check(`Route and viewport ${path}`, async () => { await visit(path); await fit(); });
      }
      await check('Expired race and reviewed replay omission', async () => {
        const detail = [];
        const capture = request => { if (/telemetry-(packed|local)\//.test(request.url())) detail.push(request.url()); };
        page.on('request',capture);
        try {
          await page.goto('about:blank');
          await page.goto(new URL('#'+expiredPath, base).href);
          await page.getByRole('heading',{name:'Race not found'}).waitFor();
          await fit();
          await visit(omittedPath+'?view=replay');
          const nav=page.getByRole('navigation',{name:'Race workspaces'});
          assert.equal(await nav.getByRole('button',{name:'Replay',exact:true}).count(),0);
          await nav.getByRole('button',{name:'Telemetry',exact:true}).waitFor();
          await page.getByText(/Showing pace and sector analysis/).waitFor();
          await page.getByRole('heading',{name:'Driver selection'}).waitFor();
          await fit();
          assert.deepEqual(detail,[]);
        } finally {page.off('request',capture);}
      });
      await check('Race workspace and direct refresh', async () => {
        await visit(race);
        const nav = page.getByRole('navigation', { name: 'Race workspaces' });
        await nav.waitFor();
        await nav.getByRole('button', { name: 'Pace & sectors' }).click();
        await page.getByRole('heading', { name: 'Driver selection' }).waitFor();
        await page.reload();
        await page.getByRole('heading', { name: 'Driver selection' }).waitFor();
        await fit();
      });
      await check('Static telemetry: decode and display a recorded lap', async () => {
        await visit(race + '?view=telemetry');
        await page.getByRole('heading', { name: 'Lap comparison' }).waitFor();
        await page.getByLabel('Driver B').selectOption('');
        await page.getByLabel('Driver A').selectOption(selected.code);
        await page.getByLabel('Lap', { exact: true }).fill(String(selected.lap));
        await Promise.all([
          page.waitForResponse(r => r.url().endsWith(`/${selected.code}-${selected.lap}.pack`) && r.ok()),
          page.getByRole('button', { name: 'Load traces' }).click(),
        ]);
        await page.getByText(`OpenF1 · ${selected.code} · Lap ${selected.lap}`, { exact: true }).waitFor();
        await fit();
      });
      await check('Static full replay: decoded map, tower and playback', async () => {
        await visit(race + '?view=replay');
        await page.getByRole('button', { name: 'Full race', exact: true }).click();
        await Promise.all([
          page.waitForResponse(r => r.url().endsWith('/circuit-manifest.pack') && r.ok()),
          page.getByRole('button', { name: 'Load full race' }).click(),
        ]);
        const replay = page.getByLabel('Race playback', { exact: true });
        await replay.getByLabel('Timing tower').waitFor();
        await replay.getByLabel('Recorded driver trajectories on a continuous race clock').waitFor();
        const slider = replay.locator('input[type=range]').first();
        const before = Number(await slider.inputValue());
        await replay.getByRole('button', { name: 'Play', exact: true }).click();
        await page.waitForFunction(v => Number(document.querySelector('[aria-label="Race playback"] input[type=range]')?.value) > v, before);
        await replay.getByRole('button', { name: 'Pause', exact: true }).click();
        await fit();
      });
      await check('No uncaught runtime errors or external requests', async () => assert.deepEqual(result.errors, []));
      result.status = result.checks.every(c => c.status === 'pass') ? 'passed' : 'failed';
      await page.screenshot({ path: resolve(out, `${engine}-${name}.png`) }).catch(e => { result.screenshotError = String(e); });
      await context.close();
      console.log(engine, name, result.status);
      if (result.status === 'failed') console.error(result.checks.find(c => c.status === 'fail'));
    }
  } finally { await browser.close(); }
}
report.finished = new Date().toISOString();
await writeFile(resolve(out, 'report.json'), JSON.stringify(report, null, 2));
console.log('Evidence:', out);
process.exitCode = report.cases.length && report.cases.every(c => c.status === 'passed') ? 0 : 1;
