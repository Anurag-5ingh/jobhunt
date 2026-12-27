// Mastercard Workday (mastercard.wd1/CorporateCareers), learned 2026-11-21. Two steps, run with browser_run_code_unsafe (filename)
// on the active tab. Set window.__mcStep first: page.evaluate(() => { window.__mcStep = 'info' })
//   'info'      -> My Information page: previous worker No, name, city (ME.city), phone (Mobile, +91), source Job Board > LinkedIn, Next
//   (then run .browser-output/scripts/wd_exp.js for My Experience and click Next yourself)
//   'questions' -> Application Questions 1 + 2, Voluntary Disclosures consent, stops on Review (Submit is yours)
// Answers: authorized Yes, sponsorship No, restrictive covenant No, gender Male, worked for Mastercard No,
// desired salary window.__mcSalary (annual INR, default 2200000), six conflict-of-interest questions No.
async (page) => {
  const ME = /*ME*/globalThis.ME/*ME*/ || {}, REPO = /*REPO*/globalThis.REPO/*REPO*/ || '.';
  const step = await page.evaluate(() => window.__mcStep || 'info');
  const salary = await page.evaluate(() => window.__mcSalary || '2200000');
  const w = (ms) => page.waitForTimeout(ms);
  const log = [];
  const next = async () => {
    await page.locator('[data-automation-id="pageFooterNextButton"]').click(); await w(8000);
    const err = await page.evaluate(() => [...document.querySelectorAll('[data-automation-id="errorMessage"]')].map((e) => e.innerText.trim()).filter(Boolean));
    if (err.length) throw new Error('page errors: ' + err.join(' | '));
  };
  const pick = async (btn, re) => {
    await btn.click(); await w(800);
    const o = page.locator('[role=listbox]:visible [role=option]').filter({ hasText: re }).first();
    if (await o.count()) await o.click(); else { await page.keyboard.press('Escape'); log.push('NOOPT ' + re); }
    await w(600);
  };
  const stepName = () => page.evaluate(() => (document.body.innerText.replace(/\s+/g, ' ').match(/current step \d of \d (.+?)(?= step \d| \*|$)/) || [])[1] || '');
  if (step === 'info') {
    const rb = page.locator('input[name="candidateIsPreviousWorker"][value="false"]');
    if (await rb.count()) { await rb.check({ force: true }); await w(1500); }
    for (const [n, v] of Object.entries({ 'legalName--firstName': ME.first_name, 'legalName--lastName': ME.last_name, city: ME.city, phoneNumber: ME.phone })) {
      const el = page.locator(`input[name="${n}"]`); await el.fill(v); await el.press('Tab'); await w(200);
    }
    await page.keyboard.press('Escape');
    await pick(page.locator('[data-automation-id="formField-phoneType"] button').first(), /^\s*Mobile\s*$/);
    const src = page.locator('[data-automation-id="formField-source"]');
    if (!/LinkedIn/.test(await src.innerText())) {
      await src.locator('input').first().click({ force: true }); await w(1500);
      const c = page.locator('[data-automation-id="activeListContainer"] [data-automation-id="promptOption"]');
      await c.filter({ hasText: /^Job Board$/ }).first().click(); await w(1500);
      await c.filter({ hasText: /^LinkedIn$/ }).first().click(); await w(1000);
      await page.keyboard.press('Escape');
    }
    log.push('source: ' + (await src.innerText()).replace(/\s+/g, ' '));
    await next();
    log.push('now on: ' + await stepName());
    return log;
  }
  // questions: page 1 (5 dropdowns + salary), page 2 (six conflict questions), voluntary disclosures
  const ANS1 = [[/legally authorized/i, /^\s*Yes\s*$/], [/sponsorship/i, /^\s*No\s*$/], [/restrictive covenant|non-compete/i, /^\s*No\s*$/],
    [/^Gender/i, /^\s*Male\s*$/], [/ever worked for Mastercard/i, /^\s*No\s*$/]];
  for (let guard = 0; guard < 4; guard++) {
    const name = await stepName();
    log.push('step: ' + name);
    if (/^Review/.test(name)) break;
    if (/Voluntary/.test(name)) {
      const cb = page.locator('[data-automation-id="applyFlowPage"] input[type=checkbox]').first();
      if (!(await cb.isChecked())) await cb.check({ force: true });
      await next(); continue;
    }
    const fields = page.locator('[data-automation-id="applyFlowPage"] [data-automation-id^="formField"]');
    const n = await fields.count();
    for (let i = 0; i < n; i++) {
      const f = fields.nth(i); const label = (await f.innerText()).replace(/\s+/g, ' ');
      const btn = f.locator('button[aria-haspopup="listbox"]');
      if (await btn.count()) {
        const hit = ANS1.find(([q]) => q.test(label));
        await pick(btn.first(), hit ? hit[1] : /^\s*No\s*$/);  // page 2: conflict-of-interest questions -> No
        log.push(label.slice(0, 50) + ' -> ' + (await btn.first().innerText()));
      } else if (/desired salary/i.test(label)) {
        const inp = f.locator('input, textarea').first(); await inp.fill(salary); await inp.press('Tab'); log.push('salary ' + salary);
      }
    }
    await next();
  }
  return log;
}
