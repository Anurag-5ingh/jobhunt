// Workday "Use My Last Application" in ONE call (2nd+ application on a tenant where an application already exists).
// Replace __JOB_URL__ and __PDF__, then run with browser_run_code_unsafe. Carries over My Information + My Experience,
// sets "How did you hear" (not carried over), swaps in the tailored resume, answers the dropdown questions by wording
// (RULES; first match wins, last rule = default No), ticks the single terms checkbox and submits.
// Stops and returns the log at the first page with errors. Review the RULES for a new tenant before using it.
async (page) => {
  const JOB = '__JOB_URL__', PDF = '__PDF__';
  const ME = /*ME*/globalThis.ME/*ME*/ || {}; const YN = v => v ? 'Yes' : 'No', IN = /india/i.test((ME.nationality || '') + ' ' + (ME.country || ''));
  // legal answers from answers.json eligibility; review the RULES for a new tenant
  const RULES = [[/PAN card/i, YN(IN)], [/Passport Holder/i, YN(ME.holds_passport !== false)], [/legally authorized/i, YN(ME.authorized !== false)], [/sponsorship/i, YN(!!ME.needs_sponsorship)],
                 [/machine learning/i, ME.screening_style === 'truthful' ? 'No' : 'Yes'], [/^/, 'No']];
  const w = ms => page.waitForTimeout(ms); const log = [];
  const step = () => page.evaluate(() => document.body.innerText.match(/current step \d of \d\n[^\n]+/)?.[0] || 'none');
  const next = async () => { await page.locator('[data-automation-id="pageFooterNextButton"]').click({timeout: 5000}); await w(4500);
    const errs = await page.locator('[data-automation-id="errorMessage"], [data-automation-id="inlineErrorMessage"]').allInnerTexts();
    log.push((await step()).replace('\n', ' ') + (errs.length ? ' ERRS:' + errs.join('/') : '')); return errs.length === 0; };
  await page.goto(JOB); await w(3500);
  await page.getByRole('button', {name: 'Apply', exact: true}).first().click({timeout: 8000}); await w(2500);
  await page.getByRole('button', {name: 'Use My Last Application'}).click({timeout: 8000}); await w(7000);
  const src = page.locator('#source--source');
  if (await src.isVisible().catch(() => false)) {
    await src.click({timeout: 5000}); await src.fill('Career'); await src.press('Enter'); await w(2000);
    const o = page.locator('[data-automation-id="promptOption"]').filter({hasText: /Careers|Website/i}).first();
    if (await o.isVisible().catch(() => false)) await o.click(); await w(600); await page.keyboard.press('Escape');
  }
  log.push('sel: ' + (await page.locator('[data-automation-id="selectedItem"]').allInnerTexts()).join(','));
  if (!(await next())) return log;
  for (let i = 0; i < 3; i++) { const del = page.locator('[data-automation-id="delete-file"]').first(); if (!(await del.isVisible().catch(() => false))) break; await del.click(); await w(800); }
  await page.locator('input[type=file][data-automation-id="file-upload-input-ref"]').first().setInputFiles(PDF); await w(5000);
  log.push('file: ' + (await page.locator('[data-automation-id="file-upload-item-name"]').allInnerTexts()).join(','));
  if (!(await next())) return log;
  const qs = await page.evaluate(() => [...document.querySelectorAll('button[aria-haspopup=listbox]')].filter(b => b.offsetParent && b.innerText !== 'Settings')
    .map((b, i) => { b.dataset.q = 'q' + i; let p = b; for (let k = 0; k < 8 && p; k++) { p = p.parentElement; const l = p && p.querySelector('label, legend'); if (l && l.innerText.trim()) return l.innerText.trim(); } return ''; }));
  for (let i = 0; i < qs.length; i++) {
    const want = RULES.find(([re]) => re.test(qs[i]))[1];
    const b = page.locator(`button[data-q="q${i}"]`); await b.click({timeout: 5000}); await w(600);
    const opt = page.locator('[role=listbox] [role=option]').filter({hasText: new RegExp('^\\s*' + want)}).first();
    if (await opt.isVisible().catch(() => false)) { await opt.click(); await w(400); } else { await page.keyboard.press('Escape'); log.push('NOOPT ' + qs[i].slice(0, 60)); }
    log.push(`${qs[i].slice(0, 50)} -> ${(await b.innerText()).slice(0, 30)}`);
  }
  if (!(await next())) return log;
  const cbs = page.locator('input[type=checkbox]:visible');
  if ((await cbs.count()) === 1) { await cbs.first().check(); await w(400); } else { log.push('checkboxes: ' + await cbs.count()); return log; }
  if (!(await next())) return log;
  await page.locator('[data-automation-id="pageFooterNextButton"]').click({timeout: 5000}); await w(6000);
  log.push(await page.evaluate(() => document.body.innerText.replace(/\n{2,}/g, '\n').match(/My Applications[\s\S]{0,260}/)?.[0]));
  return log;
}
