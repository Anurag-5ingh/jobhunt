// JPMorgan (Oracle HCM) apply flow, sections 1-4 + Submit, for the saved profile (permanent address and work history from ME).
// Run after jpmc_apply.js reached the form (and the email code, if asked, was entered). Replace __PDF__.
// Answers come from data/answers.json. Returns a log of what it did and the final page state.
async (page) => {
  const ME = /*ME*/globalThis.ME/*ME*/ || {}, REPO = /*REPO*/globalThis.REPO/*REPO*/ || '.';
  const PDF = '__PDF__';
  const log = [];
  const wait = (ms) => page.waitForTimeout(ms);
  const next = async () => { await page.locator('button:has-text("Next")').click(); await wait(3500); };
  const radio = async (q, a) => {
    const g = page.getByRole('radiogroup', { name: q });
    if (await g.count()) { await g.first().getByRole('radio', { name: a, exact: true }).click(); log.push(`${q.slice(0, 40)} -> ${a}`); }
  };
  const combo = async (name, value) => {
    const c = page.getByRole('combobox', { name, exact: true });
    if (!(await c.count()) || (await c.first().inputValue()) === value) return;
    await c.first().fill(''); await c.first().pressSequentially(value); await wait(1500);
    await page.locator(`role=gridcell[name="${value}"]`).first().click(); log.push(`${name} -> ${value}`);
  };
  const pick = async (name, value) => {  // dropdowns that only open from their arrow button; retried (they open late)
    const c = page.getByRole('combobox', { name, exact: true });
    if (!(await c.count()) || (await c.first().inputValue()) === value) return;
    for (let i = 0; i < 3; i++) {
      await page.keyboard.press('Escape'); await wait(500);
      await page.locator(`button[aria-label="Open the drop-down list for ${name}."]`).first().click(); await wait(1500);
      const cell = page.getByRole('gridcell', { name: value, exact: true }).first();
      if (await cell.isVisible().catch(() => false)) { await cell.click(); await wait(800); log.push(`${name} -> ${value}`); return; }
    }
    log.push(`FAILED ${name}`);
  };
  const agree = page.getByRole('button', { name: 'Agree' });
  if (await agree.isVisible({ timeout: 3000 }).catch(() => false)) { await agree.click(); await wait(1500); log.push('terms agreed'); }
  const section = () => Number((page.url().match(/section\/(\d)/) || [0, 1])[1]);
  // 1 Personal info: fix address if the profile still carries an old one
  if (section() === 1) {
    const a1 = page.getByRole('textbox', { name: 'Address Line 1' });
    if (await a1.count() && (await a1.inputValue()) !== ME.perm_line1) {
      await a1.fill(ME.perm_line1); await page.getByRole('textbox', { name: 'Pin Code' }).fill(ME.perm_postal);
      await combo('State', ME.perm_state); await combo('City', ME.perm_city + ', ' + ME.perm_state);
    }
    await next();
  }
  // 2 Questions (the years question appears only after the high-school answer)
  if (section() === 2) {
    await radio('Are you at least 18 years of age?', 'Yes');
    const YN = v => v ? 'Yes' : 'No', IN = /india/i.test((ME.nationality || '') + ' ' + (ME.country || ''));  // answers.json eligibility (truthful)
    await radio('For the position you are applying to, are you legally authorized', YN(ME.authorized !== false));
    await radio('Will you now or in the future require sponsorship', YN(!!ME.needs_sponsorship));
    await radio('Do you hold an Indian Passport?', YN(IN && ME.holds_passport !== false));
    await radio('Do you hold citizenship or a passport of any country other than India?', YN(!IN));
    await radio('Do you have a High School diploma', 'Yes');
    await wait(2000);
    await radio('Please select the relevant years of work experience', 'At least 2 years of experience');
    const groups = await page.getByRole('radiogroup').count();
    const checked = await page.locator('[role=radiogroup] [role=radio][aria-checked=true], [role=radiogroup] input[type=radio]:checked').count();
    if (checked < groups) {
      const labels = await page.getByRole('radiogroup').evaluateAll(gs => gs.map(g => g.getAttribute('aria-label')));
      return { step: 'questions', groups, checked, labels, log };
    }
    await next();
  }
  // 3 Experience (already in profile)
  if (section() === 3) await next();
  // 4 Resume, diversity, e-signature
  if (!log.includes('uploaded')) {
    const remove = page.getByRole('button', { name: 'Remove Resume' });
    if (await remove.count()) { await remove.click(); await wait(1500); }
    await page.locator('input[type=file][name="attachment-upload"]').first().setInputFiles(PDF);
    await wait(4000); log.push('uploaded');
  }
  await pick('Ethnicity', 'Asian');
  await pick('Gender', 'Male');
  await pick('Have you served in any of the below India Uniformed forces?', 'No');
  await page.getByRole('textbox', { name: 'Full Name' }).fill(ME.name);
  const uploaded = await page.locator('button:has-text(".pdf")').allInnerTexts();
  await page.getByRole('button', { name: 'Submit' }).click();
  await wait(8000);
  const errors = await page.locator('.oj-message-error, [role=alert]').allInnerTexts().catch(() => []);
  return { step: 'submitted?', url: page.url(), uploaded, errors: errors.filter(Boolean).slice(0, 5), log };
}
