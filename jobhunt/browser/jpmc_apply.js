// JPMorgan (Oracle HCM CX_1001) one-call apply for a profile that is already complete.
// Use with browser_run_code_unsafe after replacing __JOB__ (requisition id) and __PDF__ (absolute path).
// Returns {step, ...}. step "code" means a 6-digit email code is needed: read Gmail, then run jpmc_code.js.
async (page) => {
  const ME = /*ME*/globalThis.ME/*ME*/ || {}, REPO = /*REPO*/globalThis.REPO/*REPO*/ || '.';
  const JOB = '__JOB__', PDF = '__PDF__';
  const base = 'https://jpmc.fa.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001';
  const wait = (ms) => page.waitForTimeout(ms);
  await page.goto(`${base}/job/${JOB}`);
  await page.locator('button:has-text("Apply Now")').first().waitFor({ timeout: 30000 });
  const accept = page.getByRole('button', { name: 'Accept' });
  if (await accept.isVisible().catch(() => false)) await accept.click();
  await page.locator('button:has-text("Apply Now")').first().click();
  await wait(4000);
  if (page.url().includes('/apply/email')) {
    await page.getByRole('textbox', { name: 'Email Address' }).fill(ME.email);
    const terms = page.locator('label:has-text("I agree with the terms and conditions")');
    if (await terms.isVisible().catch(() => false)) {
      await terms.click();
      const agree = page.getByRole('button', { name: 'Agree' });
      await agree.waitFor({ state: 'visible', timeout: 10000 }).then(() => agree.click()).catch(() => {});  // the dialog can take >3s to open
    }
    await page.locator('button:has-text("Next")').click();
    await wait(5000);
    if (await page.getByText('Confirm Your Identity').isVisible().catch(() => false)) return { step: 'code', url: page.url() };
  }
  return await (async () => { /* continue */ return { step: 'form', url: page.url() }; })();
}
