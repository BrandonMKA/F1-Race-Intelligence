import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { mkdir, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { gzipSync } from 'node:zlib';
import { chromium } from 'playwright';
import { evaluateBudget } from './experience-budget.mjs';

const origin = 'http://127.0.0.1:4174';
const base = new URL(process.argv[2] || '/', origin);
assert(base.origin === origin && base.pathname.endsWith('/') && !base.search && !base.hash);
const event = process.argv[3] || '2026-12-race';
assert(/^\d{4}-\d{2,3}-race$/.test(event));
const race = `/seasons/${event.slice(0, 4)}/races/${event}`;
const events = await (await fetch(new URL('data/events.json',base))).json();
const manifest = await (await fetch(new URL('data/manifest.json',base))).json();
const omitted = events.filter(e => manifest.delivery.telemetry.includes(e.event_id) && !manifest.delivery.replay.includes(e.event_id));
assert.deepEqual(omitted.map(e=>e.event_id), ['2026-06-race']);
const historyPath = `/seasons/${omitted[0].season}/races/${omitted[0].event_id}?view=replay`;
const axe = createRequire(import.meta.url).resolve('axe-core/axe.min.js');
assert(process.argv[4], 'Supply evidence output');
const output = resolve(process.argv[4]);
await mkdir(output, { recursive: true });
const report = { base: base.href, event, cases: [], performance: [], manual: [
  'Visible focus, meaningful chart alternatives, screen reader announcements and contrast in custom graphics',
  'Reduced-motion equivalent for all interactive replay and chart states',
  'Actual Safari/iOS and keyboard-only completion of research workflows',
], limits: 'Automated WCAG checks are partial; gzip is a local estimate, LCP is a synthetic observation, not field Core Web Vitals.' };
let browser;
try {
  browser = await chromium.launch();
  for (const profile of [{ theme: 'dark', width: 1440, height: 900 }, { theme: 'light', width: 375, height: 812 }]) {
    const context = await browser.newContext({ viewport: { width: profile.width, height: profile.height }, reducedMotion: 'reduce', serviceWorkers: 'block' });
    await context.addInitScript(t => localStorage.setItem('f1-theme', t), profile.theme);
    const external = [];
    await context.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.origin === origin || ['data:', 'blob:'].includes(url.protocol)) return route.continue();
      external.push(url.href); return route.abort();
    });
    try {
      for (const path of ['/', '/drivers', '/constructors', '/circuits', '/research', '/operations', `/seasons/${event.slice(0, 4)}`, race, race+'?view=telemetry', race+'?view=replay', race+'?view=strategy', historyPath, race+'?view=predictions', race+'?view=pace']) {
        const result = { profile, path, status: 'failed', errors: [], violations: [], incomplete: [] };
        report.cases.push(result);
        const page = await context.newPage();
        page.on('pageerror', error => result.errors.push(String(error)));
        const before = external.length;
        try {
          await page.goto(new URL('#'+path, base).href, { waitUntil: 'load' });
          await page.locator('.route-stage h1').first().waitFor({ timeout: 20000 });
          await page.addScriptTag({ path: axe });
          const scan = await page.evaluate(async () => {
            const r = await window.axe.run({ runOnly: { type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa'] } });
            const compact = entries => entries.map(v => ({ id:v.id, impact:v.impact, description:v.description, nodes:v.nodes.map(n=>{
              let el;
              try { if(n.target.length===1 && typeof n.target[0]==='string') el=document.querySelector(n.target[0]); } catch { /* complex axe selectors need manual inspection */ }
              const style=el?getComputedStyle(el):null;
              return {target:n.target,summary:n.failureSummary,html:n.html,
                computed:style?{color:style.color,background:style.backgroundColor,fontSize:style.fontSize,fontWeight:style.fontWeight,opacity:style.opacity}:null,
                checks:[...n.any,...n.all,...n.none].map(c=>({id:c.id,message:c.message,data:c.data??null}))};
            }) }));
            return { violations:compact(r.violations), incomplete:compact(r.incomplete) };
          });
          Object.assign(result, scan);
          if (path.includes('/races/')) {
            const selected = page.locator('.race-workspace-nav [aria-pressed="true"]');
            assert(await selected.evaluate(el => {
              const box = el.parentElement.getBoundingClientRect();
              const tab = el.getBoundingClientRect();
              return tab.left >= box.left - 1 && tab.right <= box.right + 1;
            }), 'Active race workspace is clipped');
          }
          if (process.env.V2_DIAGNOSTICS === '1') {
            await page.screenshot({ path: resolve(output, 'workspace-'+report.cases.length+'.jpg'), quality: 82 });
          }
          assert.equal(await page.locator('main').count(), 1, 'Expected one main landmark');
          const skip = page.getByRole('link', { name: 'Skip to content' });
          await page.keyboard.press('Tab');
          assert(await skip.evaluate(el=>document.activeElement===el), 'Skip link must be first keyboard stop');
          await page.keyboard.press('Enter');
          assert(await page.locator('#main-content').evaluate(el=>document.activeElement===el), 'Skip link did not focus main');
          assert(await page.evaluate(()=>matchMedia('(prefers-reduced-motion: reduce)').matches));
          assert(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth+2), 'Horizontal overflow');
          if (path === '/') {
            const search=page.getByRole('button',{name:/Search archive/});
            await search.focus();
            await page.keyboard.press('Enter');
            const dialog=page.getByRole('dialog',{name:'Go anywhere.'});
            const field=dialog.getByRole('searchbox');
            assert(await field.evaluate(el=>el===document.activeElement),'Search input must receive focus');
            await page.keyboard.press('ArrowDown');
            const first=dialog.locator('[data-result="0"]');
            assert(await first.evaluate(el=>el===document.activeElement),'First arrow must focus first result');
            await page.keyboard.press('ArrowDown');
            assert(await dialog.locator('[data-result="1"]').evaluate(el=>el===document.activeElement),'Second arrow must focus second result');
            await page.keyboard.press('ArrowUp');
            assert(await first.evaluate(el=>el===document.activeElement),'Arrow up must return to first result');
            await page.keyboard.press('Escape');
            await dialog.waitFor({state:'hidden'});
            await page.waitForFunction(()=>document.activeElement?.classList.contains('global-search-trigger'));
            result.searchKeyboard='passed';
          }
        } catch (error) { result.errors.push(String(error)); }
        finally {
          result.errors.push(...external.slice(before).map(url=>'External request: '+url));
          result.status = result.errors.length || result.violations.length ? 'failed' : 'passed';
          await page.close();
        }
      }
    } finally { await context.close(); }
  }
  // Three independent cold contexts; throttle only this synthetic mobile experiment.
  for (let run=1; run<=3; run++) {
    const result = { run, status:'failed', errors:[] }; report.performance.push(result);
    const context = await browser.newContext({ viewport:{width:375,height:812}, serviceWorkers:'block', reducedMotion:'reduce' });
    try {
      await context.route('**/*', route=>new URL(route.request().url()).origin===origin ? route.continue() : (result.errors.push('External request: '+route.request().url()),route.abort()));
      await context.addInitScript(()=>{
        window.__reviewLcp = null;
        try { new PerformanceObserver(list=>{for(const entry of list.getEntries()) window.__reviewLcp=entry.startTime;}).observe({type:'largest-contentful-paint',buffered:true}); } catch { /* unsupported becomes a failed measurement */ }
      });
      const page = await context.newPage();
      page.on('pageerror', e=>result.errors.push(String(e)));
      const cdp = await context.newCDPSession(page);
      await cdp.send('Network.enable');
      await cdp.send('Network.setCacheDisabled',{cacheDisabled:true});
      await cdp.send('Network.emulateNetworkConditions',{offline:false,latency:150,downloadThroughput:200000,uploadThroughput:93750});
      await cdp.send('Emulation.setCPUThrottlingRate',{rate:4});
      const responses = [];
      page.on('response', response=>responses.push(response));
      await page.goto(new URL('#/',base).href,{waitUntil:'load',timeout:90000});
      await page.locator('.route-stage h1').first().waitFor({timeout:90000});
      await page.waitForLoadState('networkidle',{timeout:90000});
      await page.waitForTimeout(2000);
      result.lcpMs = await page.evaluate(()=>window.__reviewLcp);
      result.resources=[];
      for (const response of [...responses]) {
        if (!response.ok()) { result.errors.push(`HTTP ${response.status()}: ${response.url()}`); continue; }
        const body = await response.body();
        result.resources.push({url:response.url(),decodedBytes:body.length,gzipEstimateBytes:gzipSync(body).length});
      }
      Object.assign(result,evaluateBudget(result.resources,result.lcpMs));
      result.status = result.errors.length || !result.withinBudget ? 'failed':'passed';
    } catch(error) {result.errors.push(String(error));}
    finally {await context.close();}
  }
} catch(error) {report.blocked=String(error);}
finally {if(browser) await browser.close();}
report.passed = !report.blocked && report.cases.length===28 && report.performance.length===3 && [...report.cases,...report.performance].every(c=>c.status==='passed');
await writeFile(resolve(output,'report.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({output,passed:report.passed,accessibility:report.cases.map(({path,profile,status,violations,incomplete,errors,searchKeyboard})=>({path,profile,status,violations:violations.length,manualNodes:incomplete.reduce((sum,item)=>sum+item.nodes.length,0),searchKeyboard,errors})),performance:report.performance.map(({resources:_resources,...r})=>r),blocked:report.blocked},null,2));
process.exitCode=report.passed?0:1;
