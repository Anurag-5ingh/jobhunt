// JioStar Workday (jiostar.wd102) "Use My Last Application" in ONE call (2026-11-22). Sign in first (standard login).
// Set window.__wdJob = '<job URL>' and window.__wdPdf = '<tailored PDF>' on the current page, then run by filename.
// Steps: source Careers Site > Job Site, swap the resume, questions (Experienced / eligible Yes / ex-employee No /
// disability No / declaration Yes / notice Immediate, portfolio = GitHub, compensation = annual INR from __wdComp or 1800000),
// voluntary page (DOB, gender, citizenship India > Citizen (India), terms checkbox), submit. Stops at the first page with errors.
async (page) => {
  const ME = /*ME*/globalThis.ME/*ME*/ || {}, REPO = /*REPO*/globalThis.REPO/*REPO*/ || '.';
  const w = ms => page.waitForTimeout(ms); const log = [];
  const [JOB, PDF, COMP] = await page.evaluate(() => [window.__wdJob, window.__wdPdf, window.__wdComp || '1800000']);
  const step = () => page.evaluate(() => document.body.innerText.match(/current step \d of \d\n[^\n]+/)?.[0] || 'none');
  const next = async () => { await page.locator('[data-automation-id="pageFooterNextButton"]').click({timeout: 5000}); await w(5000);
    const errs = await page.locator('[data-automation-id="errorMessage"], [data-automation-id="inlineErrorMessage"]').allInnerTexts();
    log.push((await step()).replace('\n', ' ') + (errs.length ? ' ERRS:' + errs.join('/') : '')); return errs.length === 0; };
  const pick = async (btn, re) => { await btn.scrollIntoViewIfNeeded(); await btn.click(); await w(700);
    const o = page.locator('[role=listbox] [role=option]').filter({hasText: re}).first();
    if (await o.isVisible().catch(() => false)) { await o.click(); await w(500); return true; } await page.keyboard.press('Escape'); return false; };
  const label = b => b.evaluate(b => { let p = b; for (let k = 0; k < 8 && p; k++) { p = p.parentElement; const l = p && p.querySelector('label, legend'); if (l && l.innerText.trim()) return l.innerText.trim(); } return ''; });

  await page.goto(JOB); await w(4000);
  await page.getByRole('button', {name: 'Apply', exact: true}).first().click({timeout: 8000}); await w(2500);
  await page.getByRole('button', {name: 'Use My Last Application'}).click({timeout: 8000}); await w(7000);
  if (/signIn|createAccount/i.test(await page.title())) return ['NOT SIGNED IN: sign in first'];
  const src = page.locator('#source--source');
  if (await src.isVisible().catch(() => false) && !(await page.locator('[data-automation-id="selectedItem"]').filter({hasText: 'Job Site'}).count())) {
    await src.click(); await w(1500);
    for (const re of [/^Careers Site$/, /Job Site/]) { const o = page.locator('[data-automation-id="promptOption"]').filter({hasText: re}).first(); if (await o.isVisible().catch(() => false)) { await o.click(); await w(1200); } }
    await page.keyboard.press('Escape'); await w(400);
  }
  log.push('sel: ' + (await page.locator('[data-automation-id="selectedItem"]').allInnerTexts()).join(','));
  if (!(await next())) return log;

  for (let i = 0; i < 3; i++) { const del = page.locator('[data-automation-id="delete-file"]').first(); if (!(await del.isVisible().catch(() => false))) break; await del.click(); await w(1000); }
  await page.locator('input[type=file][data-automation-id="file-upload-input-ref"]').first().setInputFiles(PDF); await w(6000);
  log.push('file ok: ' + await page.locator('[data-automation-id="file-upload-successful"]').count());
  if (!(await next())) return log;

  // getByLabel misses Workday's text questions: fill them through form.js
  await page.addScriptTag({path: REPO + '/jobhunt/browser/form.js'});
  const texts = (await page.evaluate(() => __jh.scan())).flatMap(f => /portfolio/i.test(f.label) ? [{id: f.id, value: ME.github || ME.portfolio}]
    : /compensation/i.test(f.label) ? [{id: f.id, value: COMP}] : []);
  log.push('texts: ' + (await page.evaluate(v => __jh.fill(v), texts)).map(r => r.label.slice(0, 20) + '=' + r.ok).join(','));
  const RULES = [[/professional category/i, /^\s*Experienced\s*$/], [/notice period/i, /^\s*Immediate\s*$/], [/legally eligible/i, /^\s*Yes\s*$/],
                 [/previously employed/i, /^\s*No\s*$/], [/disability/i, /^\s*No\s*$/], [/undertake|true and accurate/i, /^\s*Yes\s*$/]];
  for (let pass = 0; pass < 2; pass++) {  // "Experienced" reveals the notice-period question
    const btns = page.locator('button[aria-haspopup=listbox]').filter({hasText: /^Select One$/});
    for (let n = await btns.count(); n > 0; n--) {
      const b = btns.first(); const q = await label(b); const r = RULES.find(([re]) => re.test(q));
      if (!r || !(await pick(b, r[1]))) { log.push('ASK: ' + q.slice(0, 100)); return log; }
      log.push(q.slice(0, 50) + ' -> ' + r[1].source.replace(/\\s\*|\^|\$/g, ''));
    }
  }
  if (!(await next())) return log;

  if (/Voluntary/.test(await step())) {
    await page.locator('[data-automation-id="dateSectionMonth-input"]').first().focus();
    for (const s of [(ME.dob_mmddyyyy || '').slice(0, 2), (ME.dob_mmddyyyy || '').slice(2, 4), (ME.dob_mmddyyyy || '').slice(4)]) { await page.keyboard.type(s, {delay: 100}); await w(300); }
    const g = page.locator('button[aria-haspopup=listbox]').filter({hasText: /^Select One$/}).first();
    if (await g.isVisible().catch(() => false)) await pick(g, /^\s*Male\s*$/);
    await page.addScriptTag({path: REPO + '/jobhunt/browser/form.js'});
    const cid = (await page.evaluate(() => __jh.scan())).find(f => /citizenship/i.test(f.label || ''))?.id;
    const c = page.locator(`[data-jh="${cid}"]`);
    if (await c.isVisible().catch(() => false) && !(await page.locator('[data-automation-id="selectedItem"]').filter({hasText: 'Citizen (India)'}).count())) {
      await c.scrollIntoViewIfNeeded(); await c.focus(); await page.keyboard.press('Enter'); await w(1500);
      for (let i = 0; i < 40; i++) {  // the country list ignores typed text: scroll to India, then the sub-option
        const india = page.locator('[data-automation-id="promptOption"]').filter({hasText: /^India$/}).first();
        if (await india.isVisible().catch(() => false)) { await india.click(); await w(1500); break; }
        await page.evaluate(() => [...document.querySelectorAll('[data-automation-id="promptOption"]')].pop()?.scrollIntoView()); await w(500);
      }
      const cit = page.locator('[data-automation-id="promptOption"]').filter({hasText: /^Citizen \(India\)$/}).first();
      if (await cit.isVisible().catch(() => false)) { await cit.click(); await w(1000); }
      await page.keyboard.press('Escape'); await w(400);
    }
    const cb = page.locator('input[type=checkbox]:visible').first(); if (await cb.count()) { await cb.scrollIntoViewIfNeeded(); await cb.check({force: true}); }
    log.push('voluntary sel: ' + (await page.locator('[data-automation-id="selectedItem"]').allInnerTexts()).join(','));
    if (!(await next())) return log;
  }
  if (!/Review/.test(await step())) { log.push('not on Review'); return log; }
  await page.locator('[data-automation-id="pageFooterNextButton"]').click({timeout: 5000}); await w(7000);
  log.push(await page.evaluate(() => document.body.innerText.replace(/\n{2,}/g, '\n').match(/My Applications[\s\S]{0,300}/)?.[0]));
  return log;
}
