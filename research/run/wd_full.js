// One-pass Workday apply (2026-12-23): window.__wdFull = {wd: 'research/run/wd_x.js', submit: false}.
// Runs the generated wd script to Review, saves review_dump output to /tmp/jh/review.txt, and clicks Submit only when submit is true.
async (page) => { const fs = require('fs'); const C = await page.evaluate(() => window.__wdFull);
  const run = async f => { const fn = eval(fs.readFileSync((globalThis.REPO || '.') + '/' + f, 'utf8')); return fn(page); };
  const r1 = await run(C.wd);
  const s = JSON.stringify(r1);
  if (!/REVIEW \(not submitted\)/.test(s)) { const q = await page.evaluate(() => [...document.querySelectorAll('[data-automation-id^="formField"]')].map(f => f.innerText.replace(/\s+/g, ' ').slice(0, 400)).join('\n')); fs.writeFileSync('/tmp/jh/wd_page.txt', q); return {stopped: r1}; }
  const rev = await run('jobhunt/browser/review_dump.js');
  fs.writeFileSync('/tmp/jh/review.txt', typeof rev === 'string' ? rev : JSON.stringify(rev, null, 1));
  if (!C.submit) return {review: 'saved', steps: r1};
  const sub = await run('research/run/wd_submit.js');
  return {submitted: sub, steps: r1.slice(-2)};
}
