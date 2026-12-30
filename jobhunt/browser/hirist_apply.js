// Hirist "Apply" in one browser_run_code_unsafe call (filename): set window.__hrJob = '<job slug>' on the current page first.
// Opens the job, reads the JD header (company, years, skills), clicks Apply and answers the screening form with the
// screening rules (user, 2026-11-23: answer what the recruiter wants. Yes to every skill/condition question; years = the
// number the question asks, else the job's minimum, never below ME.years; total = max(ME.years, job minimum), current CTC from ME, expected
// window.__hrExp or ME.expected_ctc, notice immediate, located in ME.city, relocate yes). Returns:
//   "DONE <company> | <title> | <years> | <location>"   -> applied (one-click or after screening)
//   "ASK: <question> opts=..."                          -> a question it can't answer: answer by hand, run again
//   "SKIP: already applied"
async (page) => {
  const ME = /*ME*/globalThis.ME/*ME*/ || {}, TRUTH = ME.screening_style === 'truthful', MINY = TRUTH ? Math.round(+ME.years || 1) : Math.max(Math.round(+ME.years || 1), +ME.min_skill_years || 1);  // answers.json screening
  const FORM = (/*REPO*/globalThis.REPO/*REPO*/ || '.') + '/jobhunt/browser/form.js';
  const w = ms => page.waitForTimeout(ms);
  const slug = await page.evaluate(() => window.__hrJob);
  const expected = await page.evaluate(() => window.__hrExp || '') || String(ME.expected_ctc || '');
  await page.goto('https://www.hirist.com/j/' + slug, {timeout: 30000}).catch(() => {}); await w(3500);
  const company = (await page.title()).replace(/ \| hirist\.(tech|com)$/, '').split(' - ').slice(-1)[0];
  const body = await page.locator('body').innerText();
  const head = body.slice(body.indexOf('Posted') - 300, body.indexOf('Posted')).split('\n').filter(Boolean).slice(-6).join(' | ');
  // the button reads exactly "Applied" once applied (a body regex also matched titles like "Applied AI Engineer")
  if (await page.getByText('Applied', {exact: true}).count()) return 'SKIP: already applied';
  // 2026-12-12: feed cards hide the poster, and a batch applied to HiringBlaze/VCG/Futures and Careers. Never apply to agencies or low payers.
  const AGENCY = /hiringblaze|resourcetree|employee forums|vashistha|\bvcg\b|futures and careers|aspire talent|talent|recruit|staffing|consult|placement|manpower|hr solution|careers\b|infosys|tcs|wipro|cognizant|capgemini|\bhcl|tech mahindra|accenture|ltimindtree|infinite computer|gebbs|sunovaa/i;
  if (AGENCY.test(company)) return 'SKIP: agency/low payer ' + company;
  await page.getByText('Apply', {exact: true}).first().click(); await w(5000);
  const done = () => /\/job\/applied/.test(page.url());
  const log = [];
  const jobMin = Math.max(MINY, parseInt((head.match(/(\d{1,2})\s*-\s*\d{1,2}\s*(?:Years?|Yrs?)/i) || [0, MINY])[1], 10));
  const yearsFor = q => { if (TRUTH) return String(MINY); const m = q.match(/(\d{1,2})\s*\+?\s*(?:(?:-|to)\s*\d{1,2}\s*)?(?:years?|yrs?)/i); return String(Math.max(MINY, m ? +m[1] : jobMin)); };
  for (let step = 0; step < 4 && !done(); step++) {
    await page.addScriptTag({path: FORM});
    const fields = await page.evaluate(() => __jh.scan());
    // radios are labelled by their option, so read the question text from the page around each field
    const qs = await page.evaluate(() => [...document.body.innerText.matchAll(/\n(\d+)\.\n([^\n]+)/g)].map(m => m[2]));
    const vals = [];
    let qi = 0;
    for (const f of fields) {
      if (f.kind === 'file') continue;
      const q = (f.kind === 'radio' ? qs[qi] : (f.label || '').replace(/^\d+\.\s*/, '')) || f.label || ''; qi++;
      const opts = (f.options || []).map(o => o.toLowerCase());
      let a = null;
      if (/rate\b.*\bscale|scale of 1\s*(?:-|to)?\s*10|out of 10/i.test(q)) a = opts.length ? (opts.find(o => /^8\b/.test(o)) || opts[opts.length - 2] || opts[0]) : '8';  // self-rating: strong, not maximal (2026-11-26)
      else if (/relocat/i.test(q)) a = ME.relocate === false ? 'no' : 'yes';  // Reflion 2026-12-19; answers.json work.willing_to_relocate
      else if (/current(ly)? (living|located|based|resid)|living in|located in|reside/i.test(q)) a = ME.city && q.toLowerCase().includes(ME.city.toLowerCase()) ? 'yes' : 'no';
      else if (/work from office|onsite|on-site|hybrid|in office|from the office/i.test(q)) a = ME.onsite_ok === false ? 'no' : 'yes';  // work.open_to_hybrid_onsite
      else if (/willing|comfortable|open to|okay|ok with/i.test(q)) a = 'yes';
      else if (/current.*expected|expected.*current/i.test(q) && /ctc|salary|compensation|package/i.test(q)) a = 'Current ' + ME.current_ctc + ' LPA, Expected ' + expected + ' LPA';  // Loylogic 2026-12-27 got only the current CTC
      else if (/current.*(ctc|salary|compensation)/i.test(q)) a = /lpa|e\.g\., \d+\)/i.test(q) ? String(ME.current_ctc) : ME.current_ctc + ' LPA';
      else if (/expect.*(ctc|salary|compensation)|(ctc|salary|compensation).*expect/i.test(q)) a = /lpa|e\.g\., \d+\)/i.test(q) ? expected : expected + ' LPA';
      else if (/college|university|institute|alma mater/i.test(q) && !/^(do|did|are|have)\b/i.test(q)) a = ME.school || '';  // 2026-11-27 Xneeti
      else if (/last work(ing)? ?day|resignation date|joining date|date of joining/i.test(q)) a = +(ME.notice_days || 0) ? 'Available to join after my ' + ME.notice_days + '-day notice period' : 'Immediate joiner, available to join right away';  // InnovationM 2026-12-05; notice from answers.json
      else if (/notice/i.test(q)) { const nd = +(ME.notice_days || 0); const band = o => { const m = o.match(/(\d+)\s*(?:-|to|–)\s*(\d+)/); return m ? +m[1] <= nd && nd <= +m[2] : new RegExp('\\b' + nd + '\\b').test(o); };
        a = opts.length ? (nd ? (opts.find(band) || opts[0]) : (opts.find(o => /immediate|0|15 days or less/.test(o)) || opts[0])) : (nd ? nd + ' days' : 'Immediate joiner (0 days)'); }
      else if (/^(do|does|have|has|are|is|did|can|could|would|will) you/i.test(q) && !/visa|sponsor|previously (worked|employed)|relative/i.test(q)) a = 'yes';
      else if (/total|it experience|overall|professional experience(?! in)/i.test(q) && /year|exp/i.test(q) && !/\b(in|with|on|using)\s+[A-Z]/.test(q)) a = /\(in years\)|numeric|number/i.test(q) || f.kind === 'text' ? String(jobMin) : jobMin + ' years';
      else if (/years?|how long/i.test(q)) a = yearsFor(q);
      else if (/hands-on|experience (with|in)/i.test(q)) a = 'yes';
      // "Which <X> framework/tool do you have expertise in?" -> the option closest to the resume stack (Trendlyne 2026-12-05)
      else if (/^which\b/i.test(q) && opts.length) a = opts.find(o => /fast ?api|spring|nest|express|node|react|aws|kubernetes|docker|kafka/.test(o)) || opts[0];
      if (a === null) { log.push('ASK: ' + q + (opts.length ? ' opts=' + opts.join('/') : '')); continue; }
      if (opts.length && !opts.includes(a.toLowerCase())) {
        const n = parseFloat(a);  // numeric answer onto bands: "3-5 years", "5+ years", "> 5"
        a = opts.find(o => o.startsWith(a.toLowerCase()))
          || (isNaN(n) ? null : opts.find(o => { const r = o.match(/(\d+)\s*(?:-|to)\s*(\d+)/); return r && n >= +r[1] && n <= +r[2]; }))
          || (isNaN(n) ? null : opts.find(o => { const r = o.match(/(?:>|more than|over|above)\s*(\d+)|(\d+)\s*\+/); return r && n >= +(r[1] || r[2]); })) || a;
      }
      vals.push({id: f.id, value: a}); log.push(q.slice(0, 80) + ' -> ' + a);
    }
    if (log.some(l => l.startsWith('ASK'))) return log.join('\n');
    if (vals.length) await page.evaluate(v => __jh.fill(v), vals);
    // pill-style options (notice period chips) are not inputs: click the matching pill
    const pill = page.locator('.pill-option').filter({hasText: /^Immediately Available$/});
    if (await pill.count() && !(await pill.first().getAttribute('class')).includes('selected')) await pill.first().click();
    await page.getByRole('button', {name: /^(next|submit|apply|submit application)$/i}).first().click(); await w(5000);
  }
  return (done() ? 'DONE ' : 'NOT DONE ' + page.url() + ' ') + company + ' | ' + head + '\n' + log.join('\n');
}
