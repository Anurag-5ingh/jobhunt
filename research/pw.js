// Low-token browser runner (2026-12-12). Runs one of our `async (page) => {...}` scripts in the same Chrome profile
// as the Playwright MCP, from Bash, so the script source is never echoed back and big results stay on disk.
// The MCP browser must be closed first (they share .browser-profile): use browser_close, or this exits with a lock error.
//
//   node research/pw.js <script.js> [--goto <url>] [--var name=<json>]... [--max 1200] [--keep]
//
// --var sets window.<name> on EVERY page (addInitScript), so values survive navigation (nkQueue, hrQueue, extSlugs, wdJob...).
// The full result goes to /tmp/jh/<script-name>.out; stdout gets only the first --max chars (default 1200).
// --keep leaves the browser open afterwards for a follow-up run (Ctrl-C/kill to close); default closes it.
const fs = require('fs'), path = require('path'), os = require('os');
const npx = path.join(os.homedir(), '.npm/_npx');
const pwDir = fs.readdirSync(npx).map(d => path.join(npx, d, 'node_modules/playwright')).find(p => fs.existsSync(p));
if (!pwDir) { console.error('playwright not found in ~/.npm/_npx (run the playwright MCP once)'); process.exit(2); }
const { chromium } = require(pwDir);

const args = process.argv.slice(2);
const script = args.shift();
const vars = {}; let max = 1200, keep = false, gotoUrl = null, show = false;
for (let i = 0; i < args.length; i++) {
  if (args[i] === '--var') { const [k, ...v] = args[++i].split('='); vars[k] = JSON.parse(v.join('=')); }
  else if (args[i] === '--max') max = +args[++i];
  else if (args[i] === '--keep') keep = true;
  else if (args[i] === '--goto') gotoUrl = args[++i];
  else if (args[i] === '--show') show = true;  // visible window (CAPTCHAs, clipboard password paste)
}
// Profile (2026-12-27): data/me.json (gitignored, written by `python3 -m jobhunt build`) is exposed as global ME in this
// Node context and as window.ME on every page, so committed scripts never hardcode personal values.
const meFile = path.join(__dirname, '..', 'data', 'me.json');
global.ME = fs.existsSync(meFile) ? JSON.parse(fs.readFileSync(meFile, 'utf8')) : {};
if (!('ME' in vars)) vars.ME = global.ME;
global.REPO = path.join(__dirname, '..');
const src = fs.readFileSync(script, 'utf8').trim().replace(/;\s*$/, '');
const fn = eval('(' + src + '\n)');
const outDir = '/tmp/jh'; fs.mkdirSync(outDir, { recursive: true });
const outFile = path.join(outDir, path.basename(script).replace(/\.js$/, '') + '.out');

(async () => {
  const ctx = await chromium.launchPersistentContext(path.join(__dirname, '..', '.browser-profile'),
    // 2026-12-18 (user: the window keeps popping over my work): headless by default; --show opens a real window
    show ? { channel: 'chrome', headless: false, viewport: null, args: ['--window-size=1280,900'] }
         : { channel: 'chrome', headless: true, viewport: { width: 1280, height: 900 },
             userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36',
             args: ['--disable-blink-features=AutomationControlled'] });
  if (Object.keys(vars).length) await ctx.addInitScript(v => Object.assign(window, v), vars);
  const page = ctx.pages()[0] || await ctx.newPage();
  page.setDefaultTimeout(30000);
  if (gotoUrl) { await page.goto(gotoUrl).catch(() => {}); await page.waitForTimeout(5000); }
  let res, code = 0;
  try { res = await fn(page); } catch (e) { res = 'ERROR ' + (e && e.stack || e); code = 1; }
  const text = typeof res === 'string' ? res : JSON.stringify(res, null, 1);
  fs.writeFileSync(outFile, text || '');
  console.log(text.length > max ? text.slice(0, max) + `\n… [${text.length} chars, full: ${outFile}]` : text);
  console.log('url: ' + page.url());
  if (!keep) { await ctx.close(); process.exit(code); }
  // --keep: command channel (2026-12-13). Write a script path to /tmp/jh/pw.cmd; it runs on the same page, its result goes to
  // /tmp/jh/<name>.out and /tmp/jh/pw.done is touched. Write 'exit' to close.   Helper: research/pwcmd.sh <script.js>
  const cmdFile = path.join(outDir, 'pw.cmd'), doneFile = path.join(outDir, 'pw.done');
  for (;;) {
    await new Promise(r => setTimeout(r, 700));
    if (!fs.existsSync(cmdFile)) continue;
    const c = fs.readFileSync(cmdFile, 'utf8').trim(); fs.unlinkSync(cmdFile);
    if (c === 'exit') { await ctx.close(); process.exit(0); }
    let r; try { const f2 = eval('(' + fs.readFileSync(c, 'utf8').trim().replace(/;\s*$/, '') + '\n)'); r = await f2(page); } catch (e) { r = 'ERROR ' + (e && e.stack || e); }
    const t2 = typeof r === 'string' ? r : JSON.stringify(r, null, 1);
    fs.writeFileSync(path.join(outDir, path.basename(c).replace(/\.js$/, '') + '.out'), t2 || ''); fs.writeFileSync(doneFile, c);
  }
})();
