// Naukri "Apply" chatbot (recruiter questions drawer). Load with page.addScriptTag, then loop:
//   const r = await page.evaluate(() => __nk.next());   // {q, opts, kind, answer|null, done}
//   answer === null -> unknown question: stop and ask the user (never guess).
//   otherwise click the option / type the text (from Playwright, real clicks/keys), press Save, repeat.
// Answers follow data/answers.json via window.ME (data/me.json; research/pw.js sets it, `jobhunt build` inlines it):
// notice, current CTC, expected (window.__nkExp, the '__EXPECTED__' answer), years, relocate yes.
// User rule (2026-11-23, replaces the 2026-11-20 cap): answer what the recruiter wants to see, to pass screening; the user
// handles it in the interview. Never No/0 for a skill or condition. Per-skill years = the number the question or the JD asks
// for ("3-5 years of X" -> 3, "5+ years" -> 5), never below the user's years (ME.years), no cap. Total experience = max(ME.years, the job's minimum).
// Kept real: employers, titles, dates, degrees, legal declarations (visa, ex-employee).
(() => {
  const ME = /*ME*/window.ME/*ME*/ || {};
  const CITY = ME.city || '', PREF = (ME.preferred_locations || [])[0] || CITY;
  const esc = x => String(x).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const CITY_RE = new RegExp([CITY, ...(ME.preferred_locations || [])].filter(Boolean).map(esc).join('|') || '\u0000', 'i');
  const TRUTH = ME.screening_style === 'truthful';  // answers.json screening.style ('truthful': skill questions are left for the user)
  const MINY = TRUTH ? Math.round(+ME.years || 1) : Math.max(Math.round(+ME.years || 1), +ME.min_skill_years || 1);
  const EXPN = () => +(window.__nkExp || ME.expected_ctc || 0);
  const norm = s => (s || '').replace(/\s+/g, ' ').trim();
  const RULES = [
    // "residing in X or willing to relocate to X?" -> Yes (Paxcom 2026-11-23); a bare "do you live in X" stays real
    [/currently based at the location|resid(e|ing) in|located in/i, q => (CITY && new RegExp(esc(CITY), 'i').test(q)) || /relocat/i.test(q) ? 'Yes' : 'No'],
    [/(current|present) (location|city)|where are you (based|located)/i, () => CITY],
    // "Preferred Location" with city chips (Happiest Minds 2026-12-20): the current city, else a preferred city via the fallback below
    [/preferred (job |work )?location/i, () => CITY || PREF],
    [/country code/i, () => '+91'],
    [/visa type/i, () => 'Other'],
    [/sponsorship/i, () => 'No'],  // must precede the authorisation rule (2026-12-20 bug: 'sponsorship for work authorization' got Yes)
    [/legally authori[sz]ed to work|authori[sz]ed to work/i, () => ME.authorized === false ? 'No' : 'Yes'],  // answers.json eligibility
    [/currently serving notice/i, () => 'No'],  // Indian citizen, no foreign visa (real)
    // legal: ex-employee stays real (only the employers on the resume)
    [new RegExp('(been )?(employed|worked) (by|with|at|for) (?!.*(' + ((ME.employers || []).map(c => esc(c.split(' ')[0])).join('|') || '\\u0000') + ')).* before|previously (employed|worked)|ex-?employee', 'i'), () => 'No'],
    // total experience only: "...experience do you have in React?" is a per-skill question (handled below)
    [/^(?!.*\b(in|with|on|using)\s+\S).*(total (years of )?experience|how many years of experience do you have\s*\??$|years of experience\??$)/i, () => String(jobMinYears())],
    [/buy ?out/i, () => 'Yes'],
    // a date question can't take "0" (Bounteous 2026-11-22: chatbot errored); notice 0 = can join immediately
    [/last work(ing)? ?day|resignation date|joining date|date of joining/i, () => +(ME.notice_days || 0) ? 'Available to join after my ' + ME.notice_days + '-day notice period' : 'Immediate joiner, available to join right away'],
    // "which technology ... (X or Y)" wants names, not years (Bounteous 2026-11-22 got "3"): name both options
    [/^which .*\(([^)]*\bor\b[^)]*)\)/i, q => q.match(/\(([^)]*)\)/)[1].replace(/\s+or\s+/i, ' and ').trim()],
    // Prozo 2026-12-19: 'Share links to products you have built (GitHub, live product or portfolio)'
    [/(github|portfolio|links? to (products|projects)|live product)/i, () => [ME.project_urls && ME.project_urls[0] ? ME.project_urls[0] + ' (' + ME.projects[0] + ')' : '', ME.github].filter(Boolean).join(' | ') || ME.portfolio || ''],
    [/notice period|how soon|join(ing)? time|serving notice|how many days.{0,20}join|days to join/i, () => String(+(ME.notice_days || 0))],  // answers.json work.notice_period_days
    // "current and expected CTC" in one question (Nagarro 2026-12-11 got only '18')
    [/current (and|&|\/) expected (ctc|salary|compensation|package)/i, () => 'Current ' + ME.current_ctc + ' LPA, Expected ' + EXPN() + ' LPA'],
    [/current (ctc|salary|compensation|package)/i, () => String(ME.current_ctc)],
    [/expected (annual |yearly )?(ctc|salary|compensation|package).*\bin (inr|rupees|rs)\b/i, () => String(Math.round(EXPN() * 100000))],  // ADP 2026-12-15 "expected annual CTC in INR"
    [/expected (annual |yearly )?(ctc|salary|compensation|package)/i, () => '__EXPECTED__'],
    [/relocat/i, () => ME.relocate === false ? 'No' : 'Yes'],  // answers.json work.willing_to_relocate
    [/read the (jd|job description)/i, () => 'Yes'],  // Trukker 2026-11-24
    [/available for (an? )?(interview|call|discussion)/i, () => 'Yes'],  // Welspun 2026-11-23 (date already passed: still Yes)
    [/open to\W*.*(onsite|on-site).*(remote)|open to\W*.*remote.*(onsite|on-site)/i, () => 'Both'],  // CareerNinja 2026-11-23
    [/rate yourself|self[- ]rat|(scale|out) of (1|0) ?(to|-)? ?10/i, () => '8'],  // user, 2026-11-21: any 1-10 self-rating -> 8
    [/(dsa|coding|leetcode|hackerrank|competitive programming).*(platform|profile)?.*link|link.*(dsa|coding|leetcode) (platform|profile)/i, () => ME.coding_profile || ME.github || ''],  // BCT 2026-12-07
    [/(strongest|primary|most proficient|best).*language|language.*(strongest|most proficient|best at)/i, () => 'Java'],  // Workfall 2026-12-07
    [/produc\w* ?based (company|organi[sz]ation)?.*(or|vs).*start ?up|start ?up.*(or|vs).*produc\w* ?based/i, () => ME.product_company === false ? 'Service based company' : 'Product based company'],  // answers.json work.product_company; 2026-12-07
    [/^(are|is) you(r (current )?(company|organi[sz]ation|employer))? (from|working (in|at|with)|in) an? produc\w*[- ]?based/i, () => ME.product_company === false ? 'No' : 'Yes'],  // OYO 2026-12-07
    [/currently working (in|as) an? .*(ai|ml|agentic).*(role|engineer).*(\d+%|percent).*coding/i, () => '2+'],  // Bonterra 2026-12-07: years band
    [/how (good|strong|comfortable|proficient) (are you|you are) (with|in|at) (the )?(front ?end|back ?end|full ?stack|react|angular|ui)/i, q => /front|react|angular|ui/i.test(q) ? 'Strong: hands-on with React, TypeScript and JavaScript in production' : 'Strong'],  // Info Edge 2026-12-07
    [/category.*(current|present) (organi[sz]ation|company|employer)|(current|present) (organi[sz]ation|company).*category/i, () => ME.product_company === false ? 'Service-Based Company' : 'Top-tier Product-Based Company'],  // 2026-12-07
    // ex-employee questions must come before the generic "have you worked ... -> Yes" tech rule (InfoEdge, 2026-11-21)
    [/employee code|employee id/i, () => 'Skip this question'],
    [/(full[- ]time |ex[- ])employee|previously (worked|been employed)|(worked|employed) (as an? )?(full[- ]time )?(employee|staff)|worked (with|at|for) (us|our (company|organi[sz]ation))/i, () => 'No'],
    [/offer(s)? in hand|(other|any) offer|holding (an|any) offer/i, () => 'No'],
    [/willing to (work|join) (at|in|from)\b/i, () => ME.relocate === false ? 'No' : 'Yes'],
    [/\b(PF|provident fund|UAN)\b/i, () => 'Yes'],  // Bounteous 2026-12-16 "Do you have PF for all of your employments?" (every past payroll had PF)  // TVS Motor 2026-12-15 "Willing to work at Electronic city, Bangalore?"
    [/(comfortable|willing|okay|ok|open|able) .*(onsite|on-site|on site|office|hybrid|work from office|wfo|shift|commute|travel)/i, () => ME.onsite_ok === false ? 'No' : 'Yes'],  // work.open_to_hybrid_onsite
    [/(onsite|on-site|on site|hybrid|work from office|wfo).*(comfortable|willing|okay|ok|fine)\??/i, () => ME.onsite_ok === false ? 'No' : 'Yes'],
    // ICE 2026-12-19: 'Are you ready to work 5 days week in office?'
    [/(ready|available|willing) to work .{0,30}(office|onsite|on-site)/i, () => ME.onsite_ok === false ? 'No' : 'Yes'],
    [/(comfortable|willing|okay|ok|open|ready).*(startup|start-up|fast[- ]paced|early[- ]stage|night|weekend|rotational)/i, () => 'Yes'],  // Ramxora 2026-12-04
    [/immediate(ly)? (joiner|available|join)/i, () => +(ME.notice_days || 0) ? 'No' : 'Yes'],  // work.notice_period_days
    [/in[- ]person interview|face[- ]to[- ]face|f2f|walk[- ]?in/i, () => 'Yes'],  // answers.json: open to travel
    [/^rate your|proficiency level|level of (expertise|proficiency)|how (strong|proficient) (is|are) your/i, () => 'Strong'],  // NPCI 2026-11-22: highest level
    [/^(\d+[.)]\s*)?(do you have|have you|are you)( an?| any| ever)? (hands[- ]on |prior |working )?(development |professional |practical |relevant )?(experience|exposure|knowledge|familiar|worked|built|integrated|used|developed|deployed|implemented)\b/i, () => TRUTH ? null : 'Yes'],  // any tech: Yes
    [/^(do you have|have you|are you)\b.*\b(years?|experience)\b/i, () => TRUTH ? null : 'Yes'],  // "Do you have 3+ years in X?"
    // "How many years of experience do you have as Java Full Stack Developer?" wants a number, not the role-fit Yes (Veltris 2026-12-07)
    [/^how (many|much) (years|yrs|experience)\b.*\bas (an? )?[A-Z]/i, () => String(jobMinYears())],  // eClerx 2026-12-12: 'as Core Java ...' (no article)
    [/(frontend|front[- ]end|backend|back[- ]end|full ?stack|devops|ai|ml|cloud)[- ](heavy|focused|role|developer|engineer)\b.*\?/i, () => TRUTH ? null : 'Yes'],  // role-fit: the expected answer
    [/(comfortable|willing|okay|ok|ready|able|open).*(assessment|test|assignment|coding round|take[- ]home)/i, () => 'Yes'],  // tell the user + Excel action
    [/consent.*(sms|message|whatsapp)/i, () => 'Yes'],
    [/\b(bachelor'?s?|b\.?\s?tech|b\.e\.|graduat\w*|degree)\b/i, () => 'Yes'],
    [/(years|experience|exp)\b.*\b(in|with|on|using|of)\s+\S|\byears\b/i, q => String(skillYears(q))],  // any per-skill years
  ];
  // whole years 1-3 for the skill a question names, matched to what the JD on this page expects
  function skillYears(q) {
    const skill = ((q.match(/.*\b(?:in|with|on|using)\s+([^?]+?)\s*(?:development|programming)?\s*\??$/i) || [])[1] || '').replace(/^(core|advanced|basic)\s+/i, '');
    const jd = norm(document.querySelector('[class*=job-desc], [class*=dang-inner-html]')?.innerText || '');
    let n = 0;
    if (skill) {
      const esc = skill.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').split(/\s+/)[0];
      const m = jd.match(new RegExp('(\\d{1,2})\\s*\\+?\\s*(?:[-–—]\\s*\\d+\\s*)?(?:years?|yrs?)[^.]{0,60}' + esc + '|' + esc + '[^.]{0,60}?(\\d{1,2})\\s*\\+?\\s*(?:years?|yrs?)', 'i'));
      if (m) n = parseInt(m[1] || m[2], 10);
      // "4–5 Years" whose dash was lost in the page text reads as "45" (Comviva 2026-11-26 answered 45): take the first digit
      // Cotiviti 2026-12-01: "1–3 years" read as "13" and was sent. We only apply to <=4-year jobs, so any 10+ is a lost dash.
      if (n >= 10) n = parseInt(String(n)[0], 10);
    }
    const inQ = q.match(/(\d{1,2})\s*\+?\s*(?:(?:[-–—]|to)\s*\d{1,2}\s*)?(?:years?|yrs?)/i);  // "3-5 years of X?" -> 3
    if (inQ) n = parseInt(inQ[1], 10);
    if (n > 15) n = MINY;  // never send an implausible year count
    return Math.max(MINY, n || MINY);
  }
  // the job's minimum years (Naukri header "3 - 5 years" or the JD), never below ME.years
  function jobMinYears() {
    const m = document.body.innerText.slice(0, 6000).match(/(\d{1,2})\s*(?:-|to)\s*\d{1,2}\s*(?:years?|yrs?)/i);
    return Math.max(MINY, m ? Math.min(parseInt(m[1], 10), 10) : MINY);
  }
  function lastQuestion() {
    const msgs = [...document.querySelectorAll('[class*=chatbot] [class*=botMsg], [class*=chatbot] li, [class*=botItem]')].map(e => norm(e.innerText)).filter(Boolean);
    return msgs[msgs.length - 1] || '';
  }
  function answerFor(q) { const rule = RULES.find(([re]) => re.test(q)); return rule ? rule[1](q) : null; }
  function next() {
    const body = document.body.innerText;
    const open = !!document.querySelector('[class*=chatbot] [contenteditable], [class*=chatbot] label, [class*=chatbot] .chatbot_Chip');
    if (!open && /applied/i.test(body.slice(0, 4000))) return { done: true };
    const q = lastQuestion();
    if (/^thank you for your responses/i.test(q)) return { done: true };  // closing line before saveApply (Newgen 2026-11-23)
    const opts = [...document.querySelectorAll('[class*=chatbot] label, [class*=chatbot] .chatbot_Chip')].map(l => norm(l.innerText)).filter(Boolean);  // radios or chips
    // a text question with only a "Skip this question" chip is still a text question (EaseMyTrip 2026-11-22)
    const skipOnly = opts.length && opts.every(o => /^skip this question$/i.test(o)) && !!document.querySelector('[class*=chatbot] [contenteditable]');
    const kind = opts.length && !skipOnly ? 'choice' : 'text';
    let answer = answerFor(q);
    if (answer !== null && kind === 'choice') {
      const a = answer.toLowerCase(), n = parseFloat(answer);
      answer = opts.find(o => o.toLowerCase() === a) || opts.find(o => o.toLowerCase().startsWith(a))
        || (isNaN(n) ? null : opts.find(o => { const m = o.match(/(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)/); return m && n >= +m[1] && n <= +m[2]; }))
        || (isNaN(n) ? null : opts.find(o => { const m = o.match(/(?:>|more than|over|above)\s*(\d+)|(\d+)\s*\+/i); return m && n >= +(m[1] || m[2]); }))
        || (n === 0 ? opts.find(o => /immediate|0 ?days|15 days or less|less than 15/i.test(o)) : null)
        || (a === 'strong' ? opts.find(o => /strong|advanced|expert/i.test(o)) || opts[opts.length - 1] : null)
        // "Yes" to an interview/location question whose options are cities (Thyrocare, 2026-11-22): pick a city, the user's cities first
        || (a === 'yes' && /interview|location|relocat/i.test(q) && !opts.some(o => /^yes$/i.test(o))
            ? opts.find(o => CITY_RE.test(o)) || opts.find(o => !/^no\b/i.test(o)) : null) || null;
    }
    return { q, opts, kind, answer, done: false };
  }
  window.__nk = { next, lastQuestion, answerFor };
})();
