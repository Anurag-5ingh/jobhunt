// Naukri "Apply" in one browser_run_code_unsafe call (filename): open the job page first, then
//   await page.evaluate(() => { window.__nkExp = '18'; });   // expected CTC in LPA (expected_ctc_rule)
// and run this file. It clicks Apply, answers the recruiter chatbot with naukri_chat.js, and returns a log:
//   "applied: true {...200}"  -> done (Apply Confirmation page; any other code, e.g. 406, means not accepted)
//   "ASK: <question>"          -> unknown question: ask the user, answer it by hand, run again (resumes)
//   "ASSESSMENT: <url>"        -> a test is required: replied that it will be done today; mark assessment --action
async (page) => {
  const HELPER = (/*REPO*/globalThis.REPO/*REPO*/ || '.') + '/jobhunt/browser/naukri_chat.js';
  const w = ms => page.waitForTimeout(ms); const log = [];
  const done = () => page.url().includes('saveApply');
  const expected = await page.evaluate(() => window.__nkExp || String((window.ME || {}).expected_ctc || ''));
  if (!done()) {
    // an applied job has no Apply button, only an "Applied" status text: don't wait 30 s for it (2026-12-01)
    if (!(await page.locator('button:has-text("Apply")').count())) return [/\nApplied\n/.test(await page.locator('body').innerText()) ? 'ALREADY APPLIED' : 'ERROR: no Apply button'];
    const btn = page.locator('button:has-text("Apply")').first();
    const label = (await btn.innerText().catch(() => '')).trim();
    if (/company site/i.test(label)) return ['EXTERNAL: Apply on company site'];
    if (/^applied$/i.test(label)) return ['ALREADY APPLIED'];
    if (!(await page.locator('[class*=chatbot] .botMsg').count())) { await btn.click(); await w(4000); }
    // the chatbot can take a few seconds to show its first question (Paxcom 2026-11-23 returned an empty ASK)
    await page.locator('[class*=chatbot] .botMsg').first().waitFor({timeout: 6000}).catch(() => {});
  }
  let retried = false;
  for (let i = 0; i < 20 && !done(); i++) {
    if (!(await page.evaluate(() => !!window.__nk))) await page.addScriptTag({path: HELPER});
    const r = await page.evaluate(() => __nk.next());
    if (r.done) break;
    if (/something went wrong/i.test(r.q)) {
      if (retried) { log.push('ERROR: Naukri chatbot keeps failing (reload the page and run again)'); break; }
      retried = true; await page.reload(); await w(4000);
      await page.locator('button:has-text("Apply")').first().click(); await w(4000); continue;
    }
    let a = r.answer === '__EXPECTED__' ? expected : r.answer;
    const test = (r.q.match(/https?:\/\/\S+/) || [])[0];
    if (a === null && test && /assessment|test|assignment/i.test(r.q)) { a = 'Sure, I will complete the online assessment today.'; log.push('ASSESSMENT: ' + test); }
    // our own answer echoed back ("Yes") while the next question loads: wait, don't ASK (Paxcom 2026-11-23)
    if (a === null && r.opts.some(o => o.toLowerCase() === r.q.toLowerCase())) { await w(3000); continue; }
    if (a === null) { log.push('ASK: ' + r.q + (r.opts.length ? ' opts=' + r.opts.join('/') : '')); break; }
    if (r.kind === 'choice') {
      // two-line option labels ("Strong Exposure\nBuilt ...") join without a space in textContent: let spaces match nothing too
      const esc = a.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/ +/g, '\\s*');
      await page.locator('[class*=chatbot] label, [class*=chatbot] .chatbot_Chip').filter({hasText: new RegExp('^\\s*' + esc + '\\s*$')}).first().click();
    } else {
      await page.locator('[class*=chatbot] [contenteditable]').first().click(); await page.keyboard.type(a, {delay: 20});
    }
    await w(400);
    log.push(r.q.slice(0, 90) + ' -> ' + a);
    // the Save button's container intercepts pointer events: click it through the DOM
    const saved = await page.evaluate(() => { const s = document.querySelector('.sendMsgbtn_container:not(.visibility-hidden) .sendMsg'); if (s) { s.click(); return true; } return false; });
    if (!saved && r.kind === 'text') await page.keyboard.press('Enter');
    await w(3000);
  }
  // saveApply with a non-200 code (406 = "not accepted due to incomplete information") is a failure: re-run
  const resp = decodeURIComponent((page.url().match(/multiApplyResp=([^&]*)/) || ['', ''])[1]);
  log.push('applied: ' + (done() && /:\s*200\b/.test(resp)) + ' ' + resp);
  return log;
}
