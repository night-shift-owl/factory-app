// Night Shift checks service. The agent calls it through `scripts/ns.py ui|check`; nothing here touches the project except
// reading e2e specs and writing screenshots under /runs/<project>/screens.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { chromium } from '@playwright/test';
const require = createRequire(import.meta.url);
const AXE = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const PUBLIC = (process.env.FACTORY_PUBLIC_URL || 'http://localhost:3100').replace(/\/$/, '');
const INTERNAL = 'http://caddy:3100';
const SPEED_BUDGET_MS = Number(process.env.SPEED_BUDGET_MS || 3000);
const VIEWPORTS = { phone: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 },
                    desktop: { viewport: { width: 1440, height: 900 } } };

const inside = (u) => u.replace(PUBLIC, INTERNAL).replace(/^https?:\/\/localhost:3100/, INTERNAL);
const send = (res, code, obj) => { res.writeHead(code, { 'content-type': 'application/json' }); res.end(JSON.stringify(obj, null, 2)); };
const body = (req) => new Promise((ok) => { let b = ''; req.on('data', (c) => (b += c)); req.on('end', () => ok(b ? JSON.parse(b) : {})); });

async function audit({ url, project }) {
  const target = inside(url), problems = [], summary = {}, screens = {};
  const out = `/runs/${project}/screens`; fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  try {
    for (const [name, opts] of Object.entries(VIEWPORTS)) {
      const ctx = await browser.newContext(opts), page = await ctx.newPage();
      const errors = [], bad = [];
      page.on('pageerror', (e) => errors.push(String(e).slice(0, 160)));
      page.on('console', (m) => m.type() === 'error' && errors.push(m.text().slice(0, 160)));
      page.on('response', (r) => r.status() >= 400 && bad.push(`${r.status()} ${r.url().slice(0, 100)}`));
      const t0 = Date.now();
      try { await page.goto(target, { waitUntil: 'load', timeout: 20000 }); } catch (e) { problems.push(`${name}: page did not load (${String(e).slice(0, 100)})`); await ctx.close(); continue; }
      const ms = Date.now() - t0; summary[`${name} load`] = `${ms} ms`;
      if (ms > SPEED_BUDGET_MS) problems.push(`${name}: slow, ${ms} ms (budget ${SPEED_BUDGET_MS} ms)`);
      await page.waitForTimeout(500);
      const file = `${out}/${name}.png`; await page.screenshot({ path: file, fullPage: true }); screens[name] = file.replace('/runs/', 'runs/');
      const text = (await page.innerText('body').catch(() => '')).trim();
      if (text.length < 15) problems.push(`${name}: the page looks empty`);
      if (name === 'phone') {
        const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        if (over > 1) problems.push(`phone: content is ${over}px wider than the screen (horizontal scroll)`);
      }
      if (errors.length) problems.push(`${name}: ${errors.length} console/page error(s): ${errors[0]}`);
      if (bad.length) problems.push(`${name}: failed requests: ${bad.slice(0, 3).join('; ')}`);
      await page.addScriptTag({ content: AXE });
      const ax = await page.evaluate(async () => (await window.axe.run(document, { resultTypes: ['violations'] })).violations.map((v) => ({ id: v.id, impact: v.impact, n: v.nodes.length })));
      const serious = ax.filter((v) => ['serious', 'critical'].includes(v.impact));
      summary[`${name} accessibility`] = serious.length ? `${serious.length} serious issue(s)` : `ok (${ax.length} minor)`;
      for (const v of serious) problems.push(`${name}: accessibility ${v.impact}: ${v.id} (${v.n} element${v.n > 1 ? 's' : ''})`);
      await ctx.close();
    }
  } finally { await browser.close(); }
  return { ok: problems.length === 0, problems, summary, screens, url: target };
}

function journey({ project, url }) {
  return new Promise((ok) => {
    const src = `/projects/${project}/e2e`;
    if (!fs.existsSync(src)) return ok({ ok: false, problems: [`no e2e/ folder in projects/${project}: the tester must write user-journey tests there`] });
    const dst = `/work/e2e-${project}`; fs.rmSync(dst, { recursive: true, force: true }); fs.cpSync(src, dst, { recursive: true });
    fs.writeFileSync(`${dst}/pw.config.mjs`, `export default { testDir: '.', timeout: 30000, reporter: [['json']], use: { baseURL: ${JSON.stringify(inside(url))}, screenshot: 'only-on-failure' } };`);
    const p = spawn('npx', ['playwright', 'test', '-c', `${dst}/pw.config.mjs`], { cwd: '/work' }); let o = '', e = '';
    p.stdout.on('data', (d) => (o += d)); p.stderr.on('data', (d) => (e += d));
    p.on('close', () => {
      try {
        const r = JSON.parse(o), s = r.stats; const failed = [];
        // Verbose on purpose: the agent needs the real error (file:line, expected vs received), not just the test name.
        const clean = (m) => String(m || '').replace(/\u001b\[[0-9;]*m/g, '').trim().slice(0, 900);
        const walk = (suite) => {
          (suite.specs || []).forEach((sp) => {
            if (sp.ok) return;
            const res = (sp.tests || []).flatMap((t) => t.results || []).find((x) => x.status !== 'passed') || {};
            const err = res.error || (res.errors || [])[0] || {};
            failed.push(`journey failed: ${sp.title} (${sp.file}:${sp.line})\n${clean(err.message)}${err.location ? `\n  at ${err.location.file.split('/').pop()}:${err.location.line}` : ''}`);
          });
          (suite.suites || []).forEach(walk);
        }; (r.suites || []).forEach(walk);
        const base = inside(url);
        const hint = failed.length ? [`note: baseURL is ${base}. Use page.goto('./') or a relative path like page.goto('cart'); page.goto('/') leaves the app (it opens the factory root).`] : [];
        ok({ ok: s.unexpected === 0 && s.expected > 0, passed: s.expected, failed: s.unexpected, baseURL: base, problems: [...failed, ...hint] });
      } catch { ok({ ok: false, problems: ['could not run journeys: ' + (e || o).slice(-300)] }); }
    });
  });
}

http.createServer(async (req, res) => {
  try {
    if (req.url === '/health') return send(res, 200, { ok: true });
    const b = await body(req);
    if (req.url === '/audit' && req.method === 'POST') return send(res, 200, await audit(b));
    if (req.url === '/journey' && req.method === 'POST') return send(res, 200, await journey(b));
    send(res, 404, { error: 'POST /audit {url, project} or POST /journey {url, project}' });
  } catch (e) { send(res, 500, { ok: false, problems: [String(e)] }); }
}).listen(8095, () => console.log('checks service on :8095'));
