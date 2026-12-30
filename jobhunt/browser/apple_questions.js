// jobs.apple.com apply flow, "Questions" step (learned 2026-11-22). Run with browser_run_code_unsafe (filename).
// Picks Yes/No per question by regex, then clicks Continue. Unknown questions are reported, not guessed.
async (page) => {
  const ME = /*ME*/globalThis.ME/*ME*/ || {}; const YN = v => v ? 'Yes' : 'No';  // legal answers from answers.json eligibility
  const ANS = [[/18 years of age/i, 'Yes'], [/ever been employed by Apple/i, 'No'], [/temporary agency worker|independent contractor/i, 'No'],
    [/legally authori[sz]ed/i, YN(ME.authorized !== false)], [/sponsorship/i, YN(!!ME.needs_sponsorship)], [/relative|family member.*Apple/i, 'No'], [/non-compete|restrictive/i, 'No']];
  const groups = await page.locator('main fieldset, main [role=radiogroup]').all();
  const log = [];
  for (const g of groups) {
    const q = (await g.innerText()).replace(/\s+/g, ' ');
    const hit = ANS.find(([re]) => re.test(q));
    if (!hit) { log.push('UNKNOWN: ' + q.slice(0, 120)); continue; }
    await g.getByText(hit[1], { exact: true }).first().click({ force: true });
    log.push(q.slice(0, 60) + ' -> ' + hit[1]);
  }
  if (log.some(l => l.startsWith('UNKNOWN'))) return log.join('\n');
  await page.getByRole('button', { name: 'Continue' }).last().click();
  await page.waitForTimeout(8000);
  return log.join('\n') + '\nURL ' + page.url();
}
