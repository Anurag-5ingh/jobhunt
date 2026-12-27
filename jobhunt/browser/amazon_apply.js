// amazon.jobs apply in one browser_run_code_unsafe call (already signed in; open .../applicant/jobs/<id>/apply first).
// Replace __PDF__. Answers job-specific selects (total exp 3-4 yrs, design 2-3 yrs, every Yes/No about a skill = Yes),
// work eligibility (previously applied Yes 2026-11, never employed/government, no sponsorship/non-compete),
// replaces the resume on Review and submits. Unknown select -> returns ASK (nothing submitted).
async (page) => {
  const PDF = '__PDF__';
  const w = ms => page.waitForTimeout(ms); const log = [];
  const pick = (q, opts) => {
    if (opts.includes('Yes') && opts.includes('No') && opts.length <= 3) return 'Yes';  // Yes/No skill questions first (2026-11-27: 'building complex software systems' Yes/No)
    // years bands differ per job: 3 years (design 2), mapped onto whatever bands the select offers (2026-11-27)
    const band = n => opts.find(o => { const m = o.match(/(\d+) years? to less than (\d+)/i); return m && n >= +m[1] && n < +m[2]; })
      || opts.find(o => { const m = o.match(/more than (\d+)/i); return m && n >= +m[1]; });
    if (/design or architecture/i.test(q) && band(2)) return band(2);
    if (/^Which option best describes your total/i.test(q) && !/video games|gaming industry/i.test(q) && band(3)) return band(3);
    if (/highest level of education/i.test(q)) return opts.find(o => /^Bachelor/i.test(o));
    if (/design or architecture/i.test(q)) return '2 years to less than 3 years';
    if (/video games|gaming industry/i.test(q)) return opts.find(o => /less than/i.test(o));
    if (opts.includes('Yes')) return 'Yes';  // programming language, degree, cloud, containers... (user rule: never No for a skill)
    return null;
  };
  for (let step = 0; step < 6; step++) {
    if (/Apply in English/.test(await page.evaluate(() => document.body.innerText))) { await page.getByText('Apply in English', {exact: true}).click(); await w(6000); }
    const sels = page.locator('select:visible');
    const n = await sels.count();
    const radios = await page.locator('input[type=radio][name=GEF_EXT_GOVERNMENT_EMPLOYEE]').count();
    if (await page.getByRole('button', {name: /^Submit/}).count()) break;
    if (radios) {
      const set = async (name, v) => { const r = page.locator(`input[name="${name}"][value="${v}"]`); if (await r.count() && !(await r.isChecked())) await r.check({force: true}); };
      await set('HAVE_YOU_PREVIOUSLY_APPLIED_TO_AMAZON_OR_ANY_AMAZON_SUBSIDIARY_OR_AFFILIATE', 'YES'); await w(500);
      for (const [k, v] of [['PREVIOUS_AMAZON_EMPLOYMENT', 'NO'], ['NON_COMPETITION_AGREEMENT_STATUS', 'NO'], ['REQUIRE_SPONSORSHIP_IND', 'NO'],
        ['GEF_EXT_GOVERNMENT_EMPLOYEE', 'NEVER'], ['DEEMED_EXPORT_DO_YOU_CURRENTLY_RESIDE_IN', 'NO'], ['DEEMED_EXPORT_PERMANENT_RESIDENT_OTHER_COUNTRY_FIRST_V2', 'NO']]) await set(k, v);
      const tx = page.locator('input[type=text]:visible');
      if (await tx.count() >= 2) { await tx.nth(0).fill('Amazon'); await tx.nth(1).fill('2026-11'); await tx.nth(1).blur(); }
      for (let i = 0; i < n; i++) if (!(await sels.nth(i).inputValue())) await sels.nth(i).selectOption({label: 'India'}).catch(() => {});
      log.push('work eligibility answered');
    } else {
      for (let i = 0; i < n; i++) {
        const s = sels.nth(i);
        const q = await s.evaluate(e => { let p = e; for (let k = 0; k < 4; k++) p = p.parentElement || p; return p.innerText.split('\n')[0]; });
        const opts = await s.evaluate(e => [...e.options].map(o => o.text).filter(Boolean));
        const a = pick(q, opts);
        if (!a) return ['ASK: ' + q + ' opts=' + opts.join('/'), ...log];
        await s.selectOption({label: a}); log.push(q.slice(0, 70) + ' -> ' + a);
      }
    }
    await w(600);
    const cont = page.getByRole('button', {name: /^Continue$/});
    if (!(await cont.count())) break;
    await cont.click(); await w(6000);
  }
  if (!(await page.getByRole('button', {name: /^Submit/}).count())) return ['NOT ON REVIEW: ' + page.url(), ...log];
  await page.locator('input[type=file]').first().setInputFiles(PDF); for (let k = 0; k < 10 && !/Uploaded: Just now/.test(await page.locator('body').innerText()); k++) await w(2500);
  const up = (await page.evaluate(() => document.body.innerText.match(/Uploaded: [^\n]*/)) || ['?'])[0];
  if (!/Just now/.test(up)) return ['RESUME NOT REPLACED: ' + up, ...log];
  await page.getByRole('button', {name: /^Submit/}).first().click(); await w(9000);
  log.push('resume ' + up, 'final: ' + page.url());
  return log;
}
