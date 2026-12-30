// Workday "My Experience" step: work history, education, resume upload. Generated per job by
// research/workday_scripts.py (replaces __DATA__ with the workspace's form_fields + education, __PDF__ with the PDF).
// Clears whatever autofill left behind first. Returns a log; check for "NOOPT"/"FAILED" entries.
async (page) => {
  const D = __DATA__, PDF = '__PDF__';
  const log = [];
  const w = (ms) => page.waitForTimeout(ms);
  const typeDate = async (sel, v) => { const i = page.locator(sel).first(); if (!(await i.count())) return;
    // MSD 2026-12-04: an existing 05/2026 became 05/5202 (Control+A selects nothing on macOS): clear the year, then the month, first
    for (const s2 of [sel.replace('Month-input', 'Year-input'), sel]) { const x = page.locator(s2).first(); if (await x.count()) { await x.focus(); for (let k = 0; k < 6; k++) await page.keyboard.press('Backspace'); } }
    await i.focus(); await page.keyboard.type(v, { delay: 40 }); };
  // tenants title sections "Work Experience" or "Work History (Optional)", "Education" or "Education (Optional)"
  const SEC = { 'Work Experience': /^(Work (Experience|History)|Where have you worked\?)( \(Optional\))?$/, 'Education': /^(Education|Schools Attended)( \(Optional\))?$/ };
  const group = (name) => page.getByRole('group').filter({ has: page.getByRole('heading', { name: SEC[name] || name }) }).last();  // innermost
  // drop existing entries (autofill, earlier attempts)
  for (const sec of ['Work Experience', 'Education']) {
    for (let i = 0; i < 6; i++) {
      const del = group(sec).getByRole('button', { name: /^Delete/ }).first();
      if (!(await del.isVisible().catch(() => false))) break;
      await del.click(); await w(800);
    }
  }
  const addBtn = async (sec) => {
    return group(sec).getByRole('button', { name: /^Add/ }).last().click();
  };
  for (const [n, e] of D.experience.entries()) {
    if ((await page.locator('[id^="workExperience-"][id$="--jobTitle"]').count()) <= n) { await addBtn('Work Experience'); await w(1200); }
    const p = page.locator('[id^="workExperience-"][id$="--jobTitle"]').nth(n);
    const id = (await p.getAttribute('id')).replace('--jobTitle', '');
    await page.locator(`#${id}--jobTitle`).fill(e.title);
    await page.locator(`#${id}--companyName`).fill(e.company);
    if (e.location || e.default_location) await page.locator(`#${id}--location`).fill(e.location || e.default_location).catch(() => {});
    const current = e.end === 'Present';
    if (current) await page.locator(`#${id}--currentlyWorkHere`).check().catch(() => {});
    await typeDate(`#${id}--startDate-dateSectionMonth-input`, e.start_mm + e.start_yyyy);
    if (!current) await typeDate(`#${id}--endDate-dateSectionMonth-input`, e.end_mm + e.end_yyyy);
    await page.locator(`#${id}--roleDescription`).fill(e.description).catch(() => log.push(`no description field ${n}`));
    log.push(`job ${e.company}`);
  }
  for (const [n, ed] of D.education.entries()) {
    const SCHOOL = '[id^="education-"][id$="--school"], [id^="education-"][id$="--schoolName"]';  // searchBox or free text
    if ((await page.locator(SCHOOL).count()) <= n) { await addBtn('Education'); await w(1200); }
    const s = page.locator(SCHOOL).nth(n);
    const id = (await s.getAttribute('id')).replace(/--school(Name)?$/, '');
    if ((await s.getAttribute('data-automation-id')) === 'searchBox' || (await s.evaluate((e) => !!e.closest('[data-automation-id*="multiSelect"], [data-uxi-widget-type="multiselect"]')))) {  // Visa 2026-11-26: search box without the automation id
      // tenants without the user's college usually list its affiliating university (answers.json education.university)
      let picked = false;
      for (const q of [].concat(ed.school_search)) {
        await s.click({ force: true }); await s.fill(''); await page.keyboard.type(q, { delay: 30 }); await page.keyboard.press('Enter'); await w(2500);
        const opt = page.locator('[data-automation-id="promptOption"]').filter({ hasText: new RegExp(q, 'i') }).first();
        if (await opt.isVisible().catch(() => false)) { log.push('school picked: ' + (await opt.innerText().catch(() => ''))); await opt.click(); picked = true; break; }
      }
      if (!picked) {
        const other = page.locator('[data-automation-id="promptOption"]').filter({ hasText: /^Other/i }).first();
        if (await other.isVisible().catch(() => false)) { await other.click(); log.push('school -> Other'); }
        else log.push('NOOPT school');
      }
      await page.keyboard.press('Escape'); await w(800);
    } else await s.fill(ed.school);
    const deg = page.locator(`#${id}--degree`);
    if (await deg.count()) {
      await deg.click(); await w(2000);  // the list can still show the previous dropdown's options for a moment
      let opts = await page.locator('[role=listbox] [role=option]').allInnerTexts();
      if (opts.length < 3) { await page.keyboard.press('Escape'); await w(800); await deg.click(); await w(2000); opts = await page.locator('[role=listbox] [role=option]').allInnerTexts(); }
      const pick = ed.degree_options.map((d) => opts.find((o) => o.trim().toLowerCase() === d.toLowerCase())).find(Boolean)
        || opts.find((o) => /bachelor/i.test(o) && /(tech|engineer)/i.test(o)) || opts.find((o) => /4 ?yr technical degree/i.test(o)) || opts.find((o) => /^three to four year university bachelor/i.test(o.trim()))  /* FactSet 2026-11-23 */ || opts.find((o) => /^bachelors \(\+3 to \+4 yrs\)$/i.test(o.trim()))  /* Rockwell 2026-11-23 */  /* FactSet 2026-11-23 */ || opts.find((o) => /^(bachelor\s*\/\s*)?undergraduate degree$/i.test(o.trim()))
        || opts.find((o) => /^bachelor'?s \(b\.a\.,? b\.s\./i.test(o.trim()))  /* NorthernTrust 2026-11-24 */
        || opts.find((o) => /^(be\s*\/\s*b\.?\s?tech|b\.eng\.?)$/i.test(o.trim()))  /* Light & Wonder "BE/B.Tech", Citi "B.Eng" 2026-11-24 */
        || opts.find((o) => /^\d+-bachelor'?s?$/i.test(o.trim()))  /* Broadcom 2026-11-24: "70-Bachelor" */
        || opts.find((o) => /^bachelor'?s( degree)? \(\D?16 years/i.test(o.trim()))  /* HPE + Abbott 2026-11-26: "Bachelor's Degree (±16 years)" */  /* HPE 2026-11-25: "Bachelors (±16 years of education)" */
        || opts.find((o) => /^bachelor.s or equivalent first-degree/i.test(o.trim()))  /* Visa 2026-11-26: ISCED 6 wording */ || opts.find((o) => /^bachelor degree\/int.l equiv$/i.test(o.trim()))  /* MSD 2026-12-03 */
        || opts.find((o) => /^bachelor'?s?( degree)?$/i.test(o.trim()));  // never an unrelated bachelor (Music, Arts...)
      if (pick) { await page.locator('[role=listbox] [role=option]').filter({ hasText: pick }).first().click(); log.push('degree -> ' + pick); }
      else { log.push('NOOPT degree: ' + opts.join(' | ')); await page.keyboard.press('Escape'); }
      await w(800);
    }
    const fos = page.locator(`#${id}--fieldOfStudy`);
    if (await fos.count()) {
      // some tenants ignore the search text and list the first 100 alphabetically: only take a matching option
      let done = false;
      // order from answers.json education.field_of_study_search; options matching autofill_wrong-style terms are avoided
      const OK = new RegExp(((typeof ME !== 'undefined' && ME.field_search) || ['Computer Science']).map(x => String(x).split(' ')[0]).join('|') || 'computer', 'i'), BAD = new RegExp((typeof ME !== 'undefined' && ME.field_avoid) || '(?!x)x', 'i');
      for (const q of [ed.field_search, ...((typeof ME !== 'undefined' && ME.field_search) || ['Computer Science'])].filter(Boolean)) {  // answers.json education.field_of_study_search
        await fos.click({ force: true }); await fos.fill(q); await page.keyboard.press('Enter'); await w(2500);
        const pills = page.locator('[data-automation-id="selectedItem"]');
        const sel = (await pills.allInnerTexts()).find((t) => OK.test(t) && !BAD.test(t));
        if (sel) { log.push('field -> ' + sel); done = true; break; }  // a single match gets selected by Enter
        const wrong = pills.filter({ hasText: BAD }).first();  // Enter auto-picked a bad single match: clear it
        if (await wrong.count()) { await wrong.click(); await page.keyboard.press('Backspace'); await w(600); await fos.click({ force: true }); await fos.fill(q); await page.keyboard.press('Enter'); await w(2500); }
        const EXACT = /^(electronics( (and|&) communications?( engineering)?| engineering)?|information technology|computer science( (and|&) engineering)?)$/i;  // HPE 2026-11-25 listed "Biomedical Electronics" first
        const ex = page.locator('[data-automation-id="promptOption"]').filter({ hasText: EXACT });
        const o = (await ex.count()) ? ex.first() : page.locator('[data-automation-id="promptOption"]').filter({ hasText: OK }).filter({ hasNotText: BAD }).first();
        if (await o.isVisible().catch(() => false)) { log.push('field -> ' + (await o.innerText())); await o.click(); done = true; break; }
        await page.keyboard.press('Escape'); await w(400);
      }
      if (!done) { await fos.fill(''); log.push('NOOPT field of study (left blank)'); }
      await page.keyboard.press('Escape');
    }
    await page.locator(`#${id}--gradeAverage`).fill(ed.gpa).catch(() => {});
    await typeDate(`#${id}--firstYearAttended-dateSectionYear-input`, ed.start_yyyy);
    await typeDate(`#${id}--lastYearAttended-dateSectionYear-input`, ed.end_yyyy);
  }
  // resume: replace any earlier upload
  for (let i = 0; i < 3; i++) {
    const del = page.locator('[data-automation-id="delete-file"]').first();
    if (!(await del.isVisible().catch(() => false))) break;
    await del.click(); await w(800);
  }
  await page.locator('input[type=file][data-automation-id="file-upload-input-ref"]').first().setInputFiles(PDF);
  await w(5000);
  log.push('uploaded: ' + (await page.locator('[data-automation-id="file-upload-item-name"]').allInnerTexts()).join(','));
  return log;
}
