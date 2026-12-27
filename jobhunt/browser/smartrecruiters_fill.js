// SmartRecruiters "Easy apply" (oneclick-ui): city, work experience and education. Generated per job by
// research/sr_scripts.py (replaces __DATA__ with the workspace's form_fields + education). Personal fields, profiles and
// the resume upload are simple textboxes, fill those with browser_fill_form. Returns a log; check for "NOOPT"/"FAILED".
// Typeaheads only accept a picked option (typed text alone is cleared), and their options are only reachable by role name.
async (page) => {
  const D = __DATA__;
  const log = [];
  const w = (ms) => page.waitForTimeout(ms);
  // the sticky job top bar covers anything near the top of the viewport, so center each field before using it
  const center = (loc) => loc.evaluate((e) => e.scrollIntoView({ block: 'center' })).catch(() => {});
  const click = async (loc) => { await center(loc); await loc.click({ timeout: 5000 }).catch(() => loc.dispatchEvent('click')); };
  const pick = async (scope, name, text, optName) => {
    const box = scope.getByRole('combobox', { name }).first();
    await center(box); await box.click(); await box.fill(''); await box.pressSequentially(text, { delay: 40 }); await w(2000);
    let o = page.getByRole('option', { name: optName || text, exact: true }).first();
    if (!(await o.count())) o = page.getByRole('option', { name: new RegExp('^' + text, 'i') }).first();  // free-text entry is offered as an option
    if (await o.count()) { await click(o); await w(700); return log.push(`${name} -> ${await box.inputValue().catch(() => '?')}`); }
    const all = await page.getByRole('listbox').last().ariaSnapshot().catch(() => '');
    log.push(`NOOPT ${name} ${text}: ${all.slice(0, 200)}`);
  };
  // month picker: dialog with a "Year" spinbutton, "Previous year"/"Next year" buttons and gridcells named "May 1, 2026"
  const FULL = { Jan: 'January', Feb: 'February', Mar: 'March', Apr: 'April', May: 'May', Jun: 'June', Jul: 'July',
    Aug: 'August', Sep: 'September', Oct: 'October', Nov: 'November', Dec: 'December' };
  const pickMonth = async (scope, name, mon, year) => {
    await click(scope.getByRole('textbox', { name, exact: true })); await w(700);
    const dlg = page.getByRole('dialog', { name }).last();
    for (let i = 0; i < 30; i++) {
      const y = parseInt(await dlg.getByRole('spinbutton', { name: 'Year' }).inputValue().catch(() => '0'), 10);
      if (!y) { log.push(`FAILED year spinbutton for ${name}`); break; }
      if (y === +year) break;
      await click(dlg.getByRole('button', { name: y > +year ? 'Previous year' : 'Next year' })); await w(200);
    }
    await click(dlg.getByRole('gridcell', { name: `${FULL[mon]} 1, ${year}` })); await w(500);
    log.push(`${name} -> ${await scope.getByRole('textbox', { name, exact: true }).inputValue()}`);
  };
  // only one entry editor is open at a time, so its fields are unique on the page; the two "Add" buttons are
  // Experience then Education
  const add = async (i) => { await click(page.getByRole('button', { name: 'Add', exact: true }).nth(i)); await w(1500); };
  const f = page;

  if (D.city) await pick(page, 'City', D.city.search, D.city.option);

  for (const e of D.experience) {
    await add(0);
    await pick(f, 'Title', e.title);
    await pick(f, 'Company', e.company);
    if (e.location) await pick(f, 'Office location', e.location);
    await f.getByRole('textbox', { name: 'Description', exact: true }).fill(e.description);
    const [sm, sy] = e.start.split(' ');
    await pickMonth(f, 'From', sm.slice(0, 3), sy);
    if (e.end === 'Present') await click(f.getByRole('checkbox', { name: 'I currently work here' }));
    else { const [em, ey] = e.end.split(' '); await pickMonth(f, 'To', em.slice(0, 3), ey); }
    await click(f.getByRole('button', { name: 'Save', exact: true })); await w(1500);
    const err = await f.getByText(/is required|invalid/i).filter({ visible: true }).allInnerTexts().catch(() => []);
    log.push(`job ${e.company}` + (err.length ? ` FAILED ${err.join('; ')}` : ''));
  }
  for (const ed of D.education) {
    await add(1);
    await pick(f, 'Institution', ed.school_search, ed.school);
    await f.getByRole('textbox', { name: 'Major', exact: true }).fill(ed.major);
    await f.getByRole('textbox', { name: 'Degree', exact: true }).fill(ed.degree);
    const [sm, sy] = ed.start.split(' '); const [em, ey] = ed.end.split(' ');
    await pickMonth(f, 'From', sm, sy);
    await pickMonth(f, 'To', em, ey);
    await click(f.getByRole('button', { name: 'Save', exact: true })); await w(1500);
    const err = await f.getByText(/is required|invalid/i).filter({ visible: true }).allInnerTexts().catch(() => []);
    log.push('education' + (err.length ? ` FAILED ${err.join('; ')}` : ''));
  }
  return log;
}
