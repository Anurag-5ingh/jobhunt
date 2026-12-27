// jobs.apple.com apply flow up to Review (learned 2026-11-22). Needs the user's Apple ID session in the browser.
// Set window.__appleCv (absolute PDF path) via page.evaluate first, open https://jobs.apple.com/app/en-in/apply/<jobId>, then run (filename).
// CV step: swap the attached CV for the tailored one. Profile step: "Skip, use my existing profile details" (never overwrite the
// saved profile from the CV). Self-disclosure: keeps the carried-over answers. Questions: apple_questions.js answers. Stops on Review.
async (page) => {
  const cv = await page.evaluate(() => window.__appleCv);
  const w = (ms) => page.waitForTimeout(ms);
  const cont = async () => { await page.getByRole('button', { name: 'Continue' }).last().click(); await w(8000); };
  const step = () => new URL(page.url()).searchParams.get('stepName');
  const log = [];
  for (let guard = 0; guard < 8; guard++) {
    const s = step(); log.push('step ' + s);
    if (s === 'resume') {
      const rm = page.getByRole('button', { name: /^Remove / });
      if (await rm.count()) { await rm.first().click(); await w(2500); }
      await page.locator('input[type=file]').setInputFiles(cv); await w(6000);
      await cont();
    } else if (s === 'resumeParsedinfo') {
      const manual = page.locator('#manualOption');
      if (await manual.count()) { await manual.check({ force: true }); await w(800); }
      await cont();
    } else if (s === 'selfDisclosure') {
      const c = page.locator('main').getByText('I consent', { exact: true });
      if (await c.count()) await c.first().click({ force: true });
      await cont();
    } else if (s === 'questionnaire') {
      return log.join('\n') + '\nnow on Questions: run apple_questions.js';
    } else break;
  }
  return log.join('\n') + '\nURL ' + page.url();
}
