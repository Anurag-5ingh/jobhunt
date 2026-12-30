// Workday apply for a tenant where an account exists (2026-12-02). Generic version of workday_repeat.js that follows the
// screening rules (legal answers real, everything else the recruiter-expected answer) instead of defaulting to "No".
// Usage: python3 research/mk_wd.py <name> <job_url> <workspace> [exp_inr] writes research/run/wd_<name>.js (fills URL/PDF/EXP/DESC); copy the portal password to the clipboard
// (security find-generic-password ... -w | tr -d '\n' | pbcopy) and run by filename. It signs in by pasting (Meta+V),
// uses "Use My Last Application", swaps in the tailored PDF, answers dropdown questions, ticks terms/consent, fills the
// self-identify name/date and STOPS on the Review page (log lists every answer). Submit with one click afterwards:
//   page.locator('[data-automation-id="pageFooterNextButton"]').click()   (button text "Submit")
// Returns early with the log on: not signed in, a page with errors, or a required field it can't answer (ASK).
async (page) => {
  const JOB = '__JOB_URL__', PDF = '__PDF__', EXP = '__EXP__';  // EXP: expected CTC in INR (1800000; 2200000 big tech)
  // DESC: role descriptions [current job, previous job] from the workspace form_fields.json (research/mk_wd.py fills it; [] keeps the portal's)
  const DESC = __DESC__;
  // ME: the user's profile (data/me.json via `python3 -m jobhunt build`; research/pw.js also sets it globally). REPO: repo root.
  const ME = /*ME*/globalThis.ME/*ME*/ || {}, REPO = /*REPO*/globalThis.REPO/*REPO*/ || '.';
  const J0 = (ME.jobs || [])[0] || {}, J1 = (ME.jobs || [])[1] || {};
  const reCo = c => new RegExp((c || '\u0000').split(/\s+/)[0].replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i');
  const PHOTO = REPO + '/resume/original/passport_photo.jpg';
  const w = ms => page.waitForTimeout(ms); const log = [];
  const step = () => page.evaluate(() => (document.body.innerText.match(/current step \d+ of \d+\n[^\n]+/) || ['none'])[0].replace('\n', ' '));
  // errors: the field messages, or the page banner ("Errors Found" / "Errors and Alerts Found", JLL uses only the banner)
  const errors = async () => { const e = (await page.locator('[data-automation-id="errorMessage"], [data-automation-id="inlineErrorMessage"]').allInnerTexts()).filter(s => s.trim());
    if (e.length) return e; const b = await page.locator('body').innerText(); const i = b.search(/Errors (and Alerts )?Found/); return i >= 0 ? [b.slice(i, i + 400).replace(/\n+/g, ' ')] : []; };
  // Northern Trust 2026-12-14: a slow Review page read as step 'none' and next() clicked Submit. Never click a footer button labelled Submit here.
  const next = async () => { const nb = page.locator('[data-automation-id="pageFooterNextButton"]'); await nb.waitFor({timeout: 8000});
    if (/submit/i.test(await nb.innerText())) throw new Error('STOP: footer button is Submit (Review page); not submitting from the script');
    await nb.click({timeout: 8000}); await w(5000);
    const e = await errors(); log.push(await step() + (e.length ? ' ERRS: ' + e.join(' / ').slice(0, 300) : '')); return e.length === 0; };
  const label = b => b.evaluate(b => { let p = b; for (let k = 0; k < 9 && p; k++) { p = p.parentElement; const l = p && (p.querySelector('[id^="label-"]') || p.querySelector('label, legend')); if (l && l.innerText.trim()) return l.innerText.replace(/\*/g, '').trim(); } return ''; });  // Lowe's 2026-12-03: questionnaire labels are div#label-*
  // screening rules from answers.json (ME.screening_style, ME.min_skill_years, ME.notice_days); legal + ex-employee + relatives stay real
  const choose = (q, opts) => {
    const IN = /india/i.test((ME.nationality || '') + ' ' + (ME.country || ''));
    const o = opts.filter(x => x && !/^select one$/i.test(x));
    const f = re => o.find(x => re.test(x));
    // "experience related to this position" is a years question, not a relatives one (Cisco 2026-12-02)
    // Barclays 2026-12-02: these long questions contain "criminal"/"agreement", which the rules below misread
    // Expedia 2026-12-11: background-check consent got No (the 'criminal' rule) and the no-AI acknowledgement got No (the 'accommodation' rule)
    if (/background (check|verification)/i.test(q) && /willing|authori[sz]e|consent|agree/i.test(q)) { const r = f(/^yes\b/i); if (r) return r; }
    if (/enter .?yes.? if you acknowledge|you acknowledge and agree/i.test(q)) { const r = f(/^yes\b/i); if (r) return r; }
    if (/happy to (continue|proceed)|willing to (continue|proceed)|wish to (continue|proceed)/i.test(q)) { const r = f(/^yes\b/i); if (r) return r; }
    if (/adjustment|accommodation/i.test(q)) { const r = f(/^no\b/i); if (r) return r; }
    // MSD 2026-12-03: long consent options; marketing email -> decline, AI/privacy consent -> the option without "opt out"
    if (/marketing communication/i.test(q)) { const r = f(/^I do not consent/i); if (r) return r; }
    if (o.some(x => /^By checking this box/i.test(x))) { const r = o.find(x => /^By checking this box/i.test(x) && !/opt out/i.test(x)); if (r) return r; }
    // Visa 2026-12-03: AI-assisted review / matching consent has Opt-In/Opt-Out options (Opt-In keeps the resume in matching)
    if (/automated tools|\bAI\b|artificial intelligence|machine learning/i.test(q)) { const r = f(/^opt-?in$/i) || f(/^(yes|i consent|i agree)/i); if (r) return r; }
    // HPE 2026-12-02: export-control country list (Iran, North Korea...) got YES via the citizenship rule; non-competition got Yes via "agree"
    if (/countries listed|dual citizenship|refugee or asylum|North Korea|Cuba|Iran\b/i.test(q)) { const r = f(/^no$/i) || f(/^no\b/i); if (r) return r; }
    if (/non-?competition|non-?compete|non-?disclosure|non-?solicitation|restrictions on competition/i.test(q)) { const r = f(/^no\b/i); if (r) return r; }
    // PayPal 2026-12-08: board/advisory role or business interest in a competitor got Yes from the fallback (must stay true: No)
    if (/role on a board|advisory (group|board)|business interest|outside (business|employment) activit/i.test(q)) { const r = f(/^no\b/i); if (r) return r; }
    if (/prevent you|conflict of interest|restriction in a contract/i.test(q)) { const r = f(/^no\b/i); if (r) return r; }
    // Northern Trust 2026-12-14: "agreement/obligation ... which restricts your ability" hit the agree->Yes rule; OCI/PIO card got Yes (Indian citizen: No)
    if (/(agreement|obligation)[^?]*restrict|restricts your ability/i.test(q)) { const r = f(/^no\b/i); if (r) return r; }
    if (IN && /\bOCI\b|\bPIO\b|overseas citizen/i.test(q)) { const r = f(/^no\b/i); if (r) return r; }
    if (/sponsor|visa/i.test(q)) { const r = ME.needs_sponsorship ? f(/^yes\b/i) : f(/^no\b/i); if (r) return r; }  // answers.json eligibility
    if (/authori[sz]ed|eligible to work|legally|right to work/i.test(q)) { const r = ME.authorized === false ? f(/^no\b/i) : f(/^yes\b/i); if (r) return r; }
    // S&P Global 2026-12-23: 'What types of schedules you are willing to work?' (Onsite/In-Office/Hybrid/Fully Remote) -> Hybrid (works with any office policy)
    if (/schedules? (you are|are you) willing|work schedule|work arrangement|work model/i.test(q)) { const r = f(/^hybrid/i) || f(/in-?office|onsite/i); if (r) return r; }
    // Micron 2026-12-24: 'When would you be available if an offer was accepted?' -> Immediately (notice 0 per answers.json)
    if (/when would you be available|available to (start|join)|earliest (start|joining)|start date availability/i.test(q)) { const r = +(ME.notice_days || 0) > 30 ? null : (+(ME.notice_days || 0) ? f(/within 1 month|within 30|less than 30/i) : (f(/^immediate/i) || f(/within 1 month|within 30|less than 30/i))); if (r) return r; }
    // Micron 2026-12-24: board-of-directors questions got Yes from the fallback (must stay true: No)
    if (/board of directors|serv(e|ing) on (a|the|any) board/i.test(q)) { const r = f(/^no\b/i); if (r) return r; }
    // Nike 2026-12-08: age bracket got "under the age of 16" (first option); close-relationship got "Yes" from the fallback
    if (/age bracket|your age|years of age|age of 18/i.test(q)) { const r = f(/18 or over|18 years (of age )?or (older|over)|over 18|^yes\b/i); if (r) return r; }
    if (/close personal relationship/i.test(q) && /situations apply|following situations/i.test(q)) { const r = f(/do not know|none of|not applicable|^no\b/i); if (r) return r; }
    if (/close personal relationship/i.test(q)) { const r = f(/^not to my knowledge|^no\b/i); if (r) return r; }
    // Clearwater 2026-12-07: "Were you referred by an employee?" got Yes from the fallback; nobody referred us (must stay true)
    if (/referred|referral/i.test(q)) { const r = f(/^no\b/i); if (r) return r; }
    // Carelon 2026-12-07: "Declaration: I agree that I am a citizen of the country (other than India and not holding Indian Passport)" must be No
    if (IN && /other than India|not holding (an )?Indian passport/i.test(q)) { const r = f(/^no\b/i); if (r) return r; }
    // true for an Indian citizen applying in India (JLL 2026-12-02)
    if (IN && /where you are a national|citizen of (the|this) country|national of the country/i.test(q)) { const r = f(/^yes\b/i); if (r) return r; }
    // Expedia 2026-12-11: 'Would you be open to relocation? (National / International)' stopped the run; open to relocating within India
    if (/relocat/i.test(q)) { const r = ME.relocate === false ? f(/^no\b/i) : (f(/^nationally$/i) || f(/^yes\b/i) || f(/within (india|country)/i)); if (r) return r; }  // answers.json work.willing_to_relocate
    // Gartner 2026-12-10: 'Has Gartner employed you in the past?', 'license user', 'procuring/negotiating contracts' got Yes from the fallback (must stay true: No)
    if (/employed you|license user|procur|negotiat|influenc\w* contracts|approving .{0,40}expenditure/i.test(q)) { const r = f(/^no\b/i); if (r) return r; }
    // Vanguard 2026-12-04: these got Yes (must stay true: never worked/interviewed there, no agency, no political donations)
    if (/previous(ly)? (been )?(worked|employed)|contractual restriction|(do you )?currently work (for|with)|temporary work for|search agency|agency submitted|ever interviewed|interviewed (for|with|at) |political contribution|former (employee|contractor)|ever (worked|been employed)|currently (employed|working) (by|at|for)|have you ever (been|accepted|held|worked|served)|redundan|dismiss|employment (was )?terminated|misconduct|have you been (made|employed|engaged)|accepted an offer|employee (for|of|at)|audit firm|Deloitte|PwC|KPMG|Ernst|worked on the [\w' ]{0,20}account|current [\w&.' ]{0,30}employee|are you an? (current )?employee|relative|related to (a |an |any )?(current |existing )?(\w+ )?(employee|staff|member|person|anyone|someone|individual)|family|government|public official|convicted|criminal|non-?compete|restrictive|bond\b|debarred|terminated/i.test(q)) { const r = f(/^no\b/i); if (r) return r; }
    // TransUnion 2026-12-02: "Do you need to provide a notice period?" got the first option (Yes); immediate joiner = No
    if (/need to (provide|serve|give)|currently serving|on notice/i.test(q) && /notice/i.test(q)) { const r = +(ME.notice_days || 0) ? f(/^yes\b/i) : f(/^no\b/i); if (r) return r; }
    if (/notice/i.test(q)) { const nd = +(ME.notice_days || 0); if (!nd) return f(/immediate|^0|less than|15 days|within 15|^1[05] days/i) || o[0];
      return f({test: x => { const m = x.match(/(\d+)\s*(?:-|to|–)\s*(\d+)/); return m ? +m[1] <= nd && nd <= +m[2] : new RegExp('\\b' + nd + '\\b').test(x); }}) || o[0]; }  // answers.json notice
    // Itron 2026-12-13: gender dropdown labelled only 'Personal Information'
    // gender/pronoun/race/disability/veteran from answers.json personal.gender, personal.pronouns and eeo (never hardcoded)
    const G = String(ME.gender || (ME.eeo || {}).gender || ''), dec = () => f(/prefer not|do not wish|decline|not to (say|disclose)/i);
    const gpick = () => /^female|woman/i.test(G) ? (f(/^female$/i) || f(/^(woman|female)/i)) : /^male|man$/i.test(G) ? (f(/^male$/i) || f(/^(man|male)/i)) : dec();
    if (o.some(x => /^male$/i.test(x)) && o.some(x => /^female$/i.test(x))) { const r = gpick(); if (r) return r; }
    if (/gender|sex\b/i.test(q)) { const r = gpick(); if (r) return r; }
    if (/sexual orientation|religio|caste|transgender|gender identity differ/i.test(q)) { const r = f(/prefer not|do not wish|decline/i); if (r) return r; }
    if (/pronoun/i.test(q)) { const pr = String(ME.pronouns || (/^female|woman/i.test(G) ? 'she' : /^male|man$/i.test(G) ? 'he' : '')); const r = pr ? f(new RegExp('^' + pr.split(/\W/)[0], 'i')) : dec(); if (r) return r; }
    if (/race|ethnic/i.test(q)) { const re_ = String((ME.eeo || {}).race_ethnicity || ''); const r = /asian.*india|indian/i.test(re_) ? (f(/^asian \(india\)/i) || f(/^indian\b/i) || f(/^asian/i)) : (re_ && !/prefer not/i.test(re_) ? f(new RegExp('^' + re_.split(/[ (]/)[0], 'i')) : null) || dec(); if (r) return r; }  // Micron 2026-12-24: 'Indian (India)'
    if (/disab/i.test(q)) { const d = String((ME.eeo || {}).disability || ''); const r = /^no\b|not have|don.t/i.test(d) ? f(/^no\b|not have|don.t have/i) : /^yes/i.test(d) ? f(/^yes\b/i) : dec(); if (r) return r; }
    if (/veteran/i.test(q)) { const v = String((ME.eeo || {}).veteran || ''); const r = /not|^no\b/i.test(v) ? f(/not a (protected )?veteran|^no\b|i am not/i) : dec(); if (r) return r; }
    // Lowe's 2026-12-08: "Full Time/Part Time" stopped the run; brand-awareness source fell back to "At an Industry Event"
    if (/full time\s*\/\s*part time|employment type|full.time or part.time/i.test(q)) { const r = f(/^full[ -]?time/i); if (r) return r; }
    if (/hear about .*\(the brand\)/i.test(q)) { const r = f(/social media|online|website/i); if (r) return r; }
    if (/hear about|source|how did you/i.test(q)) return f(/career|website|company site|job board|linkedin/i) || o[0];
    if (/country|nationality|citizenship/i.test(q)) { const c = String(ME.country || ''); const r = c ? f(new RegExp('^' + c.split(/[ ,]/)[0], 'i')) : null; if (r) return r; }
    if (/years|experience/i.test(q)) { const Y = ME.screening_style === 'truthful' ? Math.round(+ME.years || 1) : Math.max(Math.round(+ME.years || 1), +ME.min_skill_years || 1); const n = x => { const m = x.match(/(\d+)\s*(?:-|to|–)\s*(\d+)/); if (m) return Y >= +m[1] && Y <= +m[2]; const p = x.match(/(\d+)\s*\+/); return p ? +p[1] === Y : new RegExp('^' + Y + '\\b').test(x); };
      return f({test: x => { const m = x.match(/(\d+)\s*(?:-|to|–)\s*(\d+)/); return !!m && +m[1] === Y; }}) || f({test: n}) || f(/^yes\b/i) || o[o.length - 1]; }  // Cisco 2026-12-29: prefer '3-5' over '2-3'
    if (/agree|acknowledge|consent|confirm|certify|accept/i.test(q)) { const r = f(/^(yes|i agree|i accept|agree|i acknowledge|i confirm)/i) || f(/^yes/i); if (r) return r; }
    // consent-style options with no keyword in the question (NatWest background checks 2026-12-02)
    return f(/^yes\b/i) || f(/^(i acknowledge|i agree|i accept|i consent|i confirm)/i) || null;
  };

  const last = page.getByRole('button', {name: 'Use My Last Application'});
  // resume an application already open in this tab (re-run after fixing a page) instead of starting over
  const jobKey = JOB.split('/').pop();
  if (!(page.url().includes(jobKey) && /\/apply/.test(page.url()))) {
    await page.goto(JOB, {waitUntil: 'domcontentloaded', timeout: 60000}); await w(6000);  // 2026-12-23: 'load' hung on PayPal/S&P
    // a saved draft shows "Continue Application" instead of Apply (Fidelity 2026-12-02)
    await page.getByRole('button', {name: /^(Apply|Continue Application)$/}).or(page.getByRole('link', {name: /^Continue Application$/})).first().click({timeout: 10000}); await w(3000);
    if (await last.count()) { await last.click(); await w(6000); }
  }
  // guest-apply tenants (JLL 2026-12-02) show a blank form with "Sign In" in the header: open it so the saved profile loads
  // social-login tenants (Stryker 2026-12-02) show Google/LinkedIn/"Sign in with email" buttons first: never the social ones
  // BlackRock 2026-12-24: a cookie banner layer intercepts clicks on the sign-in form -> Decline it (changes nothing outside this visit)
  const ck = page.getByRole('button', {name: /^(Decline|Reject All|Decline All)$/i}).first(); if (await ck.isVisible().catch(() => false)) { await ck.click().catch(() => {}); await w(1500); }
  const byEmail = page.locator('[data-automation-id="SignInWithEmailButton"]').first();
  await byEmail.waitFor({state: 'visible', timeout: 8000}).catch(() => {});  // State Street 2026-12-26: renders late
  if (await byEmail.isVisible().catch(() => false)) { await byEmail.click(); await w(2500); }  // a hidden password input sits under this popup
  const hdr = page.locator('[data-automation-id="utilityButtonSignIn"], header button:has-text("Sign In")').first();
  if (!(await page.locator('input[type=password]').count()) && await hdr.isVisible().catch(() => false)) { await hdr.click(); await w(2500); }
  if (await byEmail.isVisible().catch(() => false)) { await byEmail.click(); await w(2500); }
  // sign in (password pasted from the clipboard; never typed into a script)
  if (await page.locator('input[type=password]').count()) {
    // the page often opens on Create Account with the Sign In form in a dialog / second panel: open it and use ITS inputs
    if ((!(await page.getByRole("dialog").locator("input[type=password]").count()) && !(await page.locator("input[type=password]:visible").count())) || await page.locator('[data-automation-id="createAccountSubmitButton"]:visible').count()) {  // Cisco 2026-12-29: Create Account form shown first -> open Sign In
      await page.getByRole('button', {name: 'Sign In'}).last().click().catch(() => {}); await w(2500); }  // State Street 2026-12-26: not when the form is already shown (the click opened a social-login layer over it)
    // 2026-12-24 BlackRock: a stray click opened appleid.apple.com; never type credentials anywhere but the Workday tenant
    if (!/myworkdayjobs\.com|myworkdaysite\.com|myworkday\.com/.test(new URL(page.url()).host)) return ['ABORT: left Workday before sign-in: ' + page.url().slice(0, 80)];
    // State Street 2026-12-26: the sign-in form sits in a non-dialog popup layer that covers the page's own (hidden) form
    const layer = page.locator('[data-behavior-click-outside-close="topmost"]').filter({has: page.locator('input[type=password]')}).last();
    const box = (await page.getByRole('dialog').locator('input[type=password]').count()) ? page.getByRole('dialog') : (await layer.count()) ? layer : page.locator('body');
    await box.locator('input[data-automation-id="email"], input[type=email]').last().fill(ME.email);
    const pw = box.locator('input[data-automation-id="password"], input[type=password]').last(); await pw.click(); await pw.fill('');
    // headless runs (2026-12-18): JH_PW comes from Keychain via the shell env (never a file); else paste the clipboard
    const envPw = (typeof process !== 'undefined' && process.env && process.env.JH_PW) || ''; if (envPw) await pw.fill(envPw); else await page.keyboard.press('Meta+V'); await w(500);
    await box.locator('[data-automation-id="signInSubmitButton"]').last().click({force: true}); await w(8000);
    if (await page.locator('input[type=password]:visible').count()) return ['NOT SIGNED IN: ' + (await page.getByRole('alert').allInnerTexts().catch(() => [])).join(' / ')];
    log.push('signed in');
    if (await last.count()) { await last.click(); await w(6000); }
  }
  for (let guard = 0; guard < 9; guard++) {
    const s = await step(); const body = await page.locator('body').innerText();
    // only the CURRENT step text: the step list in the body always contains "Review" (Lowe's 2026-12-02 stopped on step 3)
    if (/\bReview$/i.test(s.trim())) { log.push('REVIEW (not submitted): ' + s); break; }
    if (/My Information/i.test(s)) {
      const src = page.locator('#source--source');
      // the field's own formField container only (the phone-country chip is also a selectedItem: Lowe's/JLL 2026-12-02)
      const srcSet = await src.evaluate(e => !!e.closest('[data-automation-id^="formField"]')?.querySelector('[data-automation-id="selectedItem"]')).catch(() => true);
      if (await src.count() && !srcSet) {
        // options only load when the field is on screen (JLL 2026-12-02); nested prompts: Company Website > JLL Careers
        await src.evaluate(e => e.scrollIntoView({block: 'center'})); await w(500); await src.click(); await w(2000);
        // Vanguard/MSD 2026-12-04: a click can leave the list closed; focus + Enter opens it
        if (!(await page.locator('[data-automation-id="promptOption"]:visible').count())) { await page.keyboard.press('Escape'); await src.focus(); await w(300); await page.keyboard.press('Enter'); await w(2500); }
        // level 1: a website/careers entry, else "Job Boards" (Fidelity hides "Fidelity Careers site" under it); level 2: careers/website/LinkedIn only
        const opt = re => page.locator('[data-automation-id="promptOption"]:visible').filter({hasNotText: /\(\+\d+\)|University|Universit|Prior|Previous|Intern|Agency|Headhunter/i}).filter({hasText: re}).first();  // Vanguard: not "University Careers Site"
        for (const re of [/Company Website|Career|Website|Company Site/i, /^Direct Source/i, /^Job Boards?$/i]) { if (await opt(re).isVisible().catch(() => false)) { await opt(re).click(); await w(1500); break; } }
        for (const re of [/Career|Website|Job Site/i, /LinkedIn/i]) { if (await opt(re).isVisible().catch(() => false)) { await opt(re).click(); await w(1500); break; } }
        await page.keyboard.press('Escape'); await w(400);
      }
      // some tenants (Cisco 2026-12-02) use a plain "Select One" dropdown for the source instead of the prompt
      for (const b of await page.locator('button[aria-haspopup=listbox]:visible').all()) {
        if (!/^select one$/i.test((await b.innerText()).trim()) || !/hear about|source/i.test(await label(b))) continue;
        await b.click(); await w(800); const opts = (await page.locator('[role=listbox] [role=option]').allInnerTexts()).map(x => x.trim());
        const a = opts.find(o => /career site|careers site|company website|website/i.test(o)) || opts.find(o => /naukri/i.test(o)) || opts.find(o => /linked ?in/i.test(o));  // NatWest: Naukri
        if (a) { await page.locator('[role=listbox] [role=option]').filter({hasText: a}).first().click(); await w(600); log.push('source -> ' + a); } else await page.keyboard.press('Escape'); }
      log.push('source: ' + (await src.evaluate(e => e.closest('[data-automation-id^="formField"]')?.innerText.replace(/\s+/g, ' ').slice(0, 80)).catch(() => '')));
      // Expedia/Clearwater 2026-12-11: old profiles carry a stale Bengaluru address; answers.json: permanent address when a full one is needed
      const a1 = page.locator('#address--addressLine1');
      if (await a1.count() && /neeladari|bengaluru|bangalore/i.test((await a1.inputValue()) + ' ' + (await page.locator('#address--city').inputValue().catch(() => '')))) {
        for (const [id, v] of [['address--addressLine1', ME.perm_line1], ['address--city', ME.perm_city], ['address--postalCode', ME.perm_postal]]) { const e = page.locator('#' + id); if (await e.count()) { await e.fill(v); await e.blur(); await w(300); } }
        log.push('address -> permanent address'); }
      // Equifax 2026-12-30: saved profile with a city but a blank State/Region dropdown (required)
      for (const b of await page.locator('#address--countryRegion:visible').all()) { if (!/^select one$/i.test((await b.innerText()).trim())) continue;
        const cityNow = (await page.locator('#address--city').inputValue().catch(() => '')).trim().toLowerCase(); const st = ME.city && cityNow === String(ME.city).toLowerCase() ? ME.state : ME.perm_state;  // state of whichever address the city field holds
        await b.click(); await w(800); const fold = x => x.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();  // Equifax lists 'Telangāna'
        const ot = await page.locator('[role=listbox] [role=option]').allInnerTexts(); const k = ot.findIndex(x => fold(x) === fold(st || '\u0000'));
        if (k >= 0) { await page.locator('[role=listbox] [role=option]').nth(k).click(); log.push('state -> ' + ot[k].trim()); } else { log.push('state: no option for ' + st); await page.keyboard.press('Escape'); } await w(400); }
      // new accounts (Itron 2026-12-13): My Information is blank. Common info via the page-side autofill, then address/phone/radios.
      if (!(await page.locator('#name--legalName--firstName').inputValue().catch(() => 'x')).trim() || !(await page.locator('#address--city').inputValue().catch(() => 'x')).trim()) {
        await page.addScriptTag({path: REPO + '/jobhunt/browser/form.js'}); await page.addScriptTag({path: REPO + '/jobhunt/browser/autofill_page.js'});
        await page.evaluate(() => __jhAuto()).catch(() => {});
        for (const [id, v] of [['name--legalName--firstName', ME.first_name], ['name--legalName--lastName', ME.last_name], ['address--addressLine1', ME.perm_line1], ['address--city', ME.perm_city], ['address--postalCode', ME.perm_postal], ['phoneNumber--phoneNumber', ME.phone], ['phoneNumber--extension', '']]) {
          const e = page.locator('#' + id); if (await e.count() && (await e.inputValue()) !== v) { await e.fill(v); await e.blur(); await w(300); } }
        // state/region dropdown for the permanent address (ME.perm_state)
        for (const b of await page.locator('button[aria-haspopup=listbox]:visible').all()) { if (!/region|state|province/i.test(await label(b)) || !/^select one$/i.test((await b.innerText()).trim())) continue;
          await b.click(); await w(800); const o = page.locator('[role=listbox] [role=option]').filter({hasText: new RegExp('^\\s*' + (ME.perm_state || '\u0000') + '\\s*$')}).first(); if (await o.count()) await o.click(); else await page.keyboard.press('Escape'); await w(400); }
        const pc = page.locator('#phoneNumber--countryPhoneCode');
        if (await pc.count() && !/\+91|India/.test(await pc.evaluate(e => e.closest('[data-automation-id^="formField"]')?.innerText || ''))) { await pc.click(); await pc.fill('India'); await page.keyboard.press('Enter'); await w(2000);
          await page.locator('[data-automation-id="promptOption"]').filter({hasText: /India \(\+91\)/}).first().click().catch(() => {}); await w(800); await page.keyboard.press('Escape'); }
        for (const g of await page.locator('fieldset:visible').all()) { if (await g.locator('input[type=radio]:checked').count() || !(await g.locator('input[type=radio]').count())) continue;
          const q = ((await g.locator('legend').first().innerText().catch(() => '')) || '').replace(/\*/g, '').trim(); const a = choose(q, (await g.locator('label').allInnerTexts()).map(x => x.trim()));
          if (a) { await g.locator('label').filter({hasText: a}).first().click(); log.push(q.slice(0, 60) + ' -> ' + a); } }
        log.push('new-account My Information filled (permanent address)');
      }
    } else if (/Experience/i.test(s)) {
      for (let i = 0; i < 3; i++) { const del = page.locator('[data-automation-id="delete-file"]').first(); if (!(await del.isVisible().catch(() => false))) break; await del.click(); await w(900); }
      await page.locator('input[type=file]').first().setInputFiles(PDF); await w(5000);
      // Lowe's 2026-12-08: when this step ran twice the re-upload left Resume/CV empty on Review; retry until the PDF is listed
      for (let k = 0; k < 2 && !/\.pdf/i.test((await page.locator('[data-automation-id="file-upload-item-name"], [data-automation-id="file-upload-item"]').allInnerTexts()).join(',')); k++) { await page.locator('input[type=file]').first().setInputFiles(PDF); await w(6000); }
      log.push('resume: ' + (await page.locator('[data-automation-id="file-upload-item-name"], [data-automation-id="file-upload-item"]').allInnerTexts()).join(',').slice(0, 80));
      // MSD 2026-12-09: "Use My Last Application" carried an old job title and old bullets into every application after a resume
      // change. ME.title_fixes (answers.json "title_fixes": {"old title regex": "new title"}) pins the title; descriptions are pasted below.
      const titles = page.locator('input[id$="--jobTitle"]');
      for (const [oldT, newT] of Object.entries(ME.title_fixes || {}))
        for (let i = 0; i < await titles.count(); i++) { const t = titles.nth(i); if (new RegExp(oldT, 'i').test(await t.inputValue())) { await t.fill(newT); await t.blur(); log.push('title -> ' + newT); } }
      // Expedia/Clearwater 2026-12-11: profiles saved before the current job have no entry for it, so the previous job got the
      // current job's bullets. Pin master.json history: ME.jobs[0] (current) and ME.jobs[1] (previous).
      const wx = async () => page.locator('input[id$="--companyName"]').evaluateAll(es => es.map(e => ({p: e.id.replace(/--companyName$/, ''), c: e.value})));
      const typeDate = async (id, mmyyyy) => { const e = page.locator('#' + id); if (!(await e.count())) return; await e.focus(); await w(150); await page.keyboard.type(mmyyyy, {delay: 70}); await w(250); };
      const setV = async (id, v) => { const e = page.locator('#' + id); if (await e.count() && (await e.inputValue()) !== v) { await e.fill(v); await e.blur(); await w(250); } };
      // Itron 2026-12-13: a new account has NO work/education entries. Add them (sections are found by their group label).
      const addBtn = async re => { const info = await page.locator('[data-automation-id="add-button"]:visible').evaluateAll(bs => bs.map(b => { const g = b.closest('[role=group]'); const l = g && g.getAttribute('aria-labelledby'); return (l && document.getElementById(l.split(' ')[0])?.innerText) || ''; }));
        const i = info.findIndex(x => re.test(x)); if (i < 0) return false; await page.locator('[data-automation-id="add-button"]:visible').nth(i).click(); await w(2000); return true; };
      if (!(await page.locator('input[id$="--companyName"]').count())) { await addBtn(/work experience/i); log.push('work history was empty: added an entry'); }
      const schoolEmpty = async () => { const sc = page.locator('input[id$="--school"]').first(); return (await sc.count()) && !(await sc.evaluate(e => !!e.closest('[data-automation-id^="formField"]')?.querySelector('[data-automation-id="selectedItem"]'))); };
      const degreeEmpty = async () => { const d = page.locator('button[id$="--degree"]').first(); return (await d.count()) && /select one|in progress|pursuing/i.test(await d.innerText()); };  // Hartford 2026-12-25: saved 'Bachelors In Progress' is wrong
      // Northern Trust 2026-12-14: school is a plain text input (--schoolName): treat it as an existing entry, never add a blank one
      const hasTextSchool = await page.locator('input[id$="--schoolName"]').count();
      if ((!hasTextSchool && ((!(await page.locator('input[id$="--school"]').count()) && await addBtn(/^education/i)) || await schoolEmpty())) || await degreeEmpty()) {
        // school is a search prompt (Itron): search the school name (first two words, then its most distinctive word), else 'Other'
        const sc = page.locator('input[id$="--school"]').first(); let schoolPick = '';
        const sw = (ME.school || '').split(/\s+/).filter(Boolean), key = sw.slice().sort((a, b) => b.length - a.length).find(x => !/institute|university|college|technology|engineering|school|management/i.test(x)) || sw[0] || 'Other';
        if (await schoolEmpty()) for (const q of [sw.slice(0, 2).join(' '), key, 'Other', 'Others', 'Not Listed'].filter(Boolean)) { await page.locator('body').click({position: {x: 5, y: 5}}).catch(() => {}); await w(300); await sc.click({force: true}).catch(() => {}); await sc.fill(q); await page.keyboard.press('Enter'); await w(2500);
          const o = page.locator('[data-automation-id="promptOption"]:visible').filter({hasText: /^(Other|Others|Not Listed)$/.test(q) ? /^\s*(Other|Not Listed)/i : /^(AKTU|Abdul Kalam)$/.test(q) ? /Abdul Kalam|AKTU/i : new RegExp(key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i')}).first();
          if (await o.isVisible().catch(() => false)) { schoolPick = (await o.innerText()).trim(); await o.click(); await w(800); break; } log.push('school opts [' + q + ']: ' + (await page.locator('[data-automation-id="promptOption"]:visible').allInnerTexts()).slice(0, 6).join(' | ')); await page.keyboard.press('Escape'); await w(300); }
        log.push('school -> ' + (schoolPick || 'NOOPT'));
        const dg = page.locator('button[id$="--degree"]').first();
        if (await dg.count() && /select one|in progress|pursuing/i.test(await dg.innerText())) { await dg.scrollIntoViewIfNeeded().catch(() => {}); await dg.click({timeout: 8000}).catch(async () => { await dg.focus(); await page.keyboard.press('Enter'); }); await w(800); const opts = (await page.locator('[role=listbox] [role=option]').allInnerTexts()).map(x => x.trim()).filter(x => !/in progress|pursuing|incomplete/i.test(x));
          const degRe = new RegExp((ME.degree || 'B.Tech').replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\\\./g, '\\.?\\s?'), 'i');
          const pick = opts.find(x => degRe.test(x)) || opts.find(x => /B\.?\s?Tech|Bachelor of Technology/i.test(x)) || opts.find(x => /bachelor.{0,20}engineer/i.test(x)) || opts.find(x => /bachelor/i.test(x)) || opts.find(x => /graduat|undergrad|degree/i.test(x)) || opts.find(x => /^others?$/i.test(x));  // Itron: only 'Others'
          if (pick) await page.locator('[role=listbox] [role=option]').filter({hasText: new RegExp('^\\s*' + pick.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\s*$')}).first().click(); else await page.keyboard.press('Escape');
          await w(800);
          // Itron 2026-12-13: virtualised list (only 'Others' rendered, clicks don't stick): walk it with the keyboard to B.Tech/Bachelor
          if (/select one|^others$/i.test((await dg.innerText()).trim())) { await dg.focus(); await page.keyboard.press('Enter'); await w(800); let hit = '';
            for (let k = 0; k < 40 && !hit; k++) { await page.keyboard.press('ArrowDown'); await w(150); const a = await page.evaluate(() => { const id = document.activeElement?.getAttribute('aria-activedescendant'); const el = id && document.getElementById(id); return (el || document.activeElement)?.innerText?.trim() || ''; });
              if (/Bachelor of Technology|B\.?\s?Tech/i.test(a)) { hit = a; await page.keyboard.press('Enter'); } }
            if (!hit) await page.keyboard.press('Escape'); await w(800); }
          log.push('degree -> ' + (await dg.innerText()).trim()); await w(500); }
        const ga = page.locator('input[id$="--gradeAverage"]').first(); if (await ga.count()) { await ga.fill(ME.grade || ''); await ga.blur(); }
        for (const [suf, y] of [['--firstYearAttended-dateSectionYear-input', ME.edu_start_year], ['--lastYearAttended-dateSectionYear-input', ME.edu_end_year]]) { const e = page.locator(`input[id$="${suf}"]`).first(); if (await e.count() && !(await e.inputValue())) { await e.focus(); await page.keyboard.type(y, {delay: 70}); await w(300); } }
        log.push('education was empty: added ' + ME.degree + ' ' + ME.edu_start_year + '-' + ME.edu_end_year);
      }
      { const urls = [ME.linkedin, ME.github].filter(Boolean); let k = 0;
        for (const u of await page.locator('input[id$="--url"]').all()) { if ((await u.inputValue()).trim()) continue; await u.fill(urls[Math.min(k++, urls.length - 1)] || ''); await u.blur(); } }
      let ents = await wx();
      if (J0.company && ents.length && !ents.some(x => reCo(J0.company).test(x.c))) {
        const p = ents[0].p;  // the first entry is the current job
        await setV(p + '--jobTitle', J0.title); await setV(p + '--companyName', J0.company);
        const cur = page.locator('#' + p + '--currentlyWorkHere'); if (await cur.count() && !(await cur.isChecked())) { await cur.check({force: true}); await w(500); }
        await typeDate(p + '--startDate-dateSectionMonth-input', J0.start_mmyyyy); log.push('work history: first entry -> ' + J0.company);
        ents = await wx();
        if (J1.company && !ents.some((x, i) => i > 0 && reCo(J1.company).test(x.c))) {
          const add = page.locator('[data-automation-id="add-button"]').filter({hasText: /add/i}).first();
          await add.click().catch(() => {}); await w(2500); ents = await wx();
          const q = ents[ents.length - 1].p; await setV(q + '--companyName', J1.company); log.push('work history: added ' + J1.company + ' entry');
        }
      }
      for (const x of await wx()) {
        if (!J1.company || !reCo(J1.company).test(x.c)) continue;
        await setV(x.p + '--jobTitle', J1.title);
        const cur = page.locator('#' + x.p + '--currentlyWorkHere'); if (await cur.count() && await cur.isChecked()) { await cur.uncheck({force: true}); await w(600); }
        const sm = page.locator('#' + x.p + '--startDate-dateSectionMonth-input');
        if (await sm.count() && !(await sm.inputValue())) await typeDate(x.p + '--startDate-dateSectionMonth-input', J1.start_mmyyyy);
        if (J1.end_mmyyyy) await typeDate(x.p + '--endDate-dateSectionMonth-input', J1.end_mmyyyy);
      }
      // descriptions by company (current job -> DESC[0], previous job -> DESC[1]); other entries keep theirs
      let pasted = 0;
      for (const x of await wx()) { const d = J0.company && reCo(J0.company).test(x.c) ? DESC[0] : J1.company && reCo(J1.company).test(x.c) ? DESC[1] : null; const t = page.locator('#' + x.p + '--roleDescription');
        if (d && await t.count()) { await t.fill(d); await t.blur(); pasted++; } }
      if (DESC.length) log.push('descriptions pasted: ' + pasted + ' | entries: ' + (await wx()).map(x => x.c).join(' / '));
      // field of study: "Use My Last Application" can carry a wrong major over. Keep a pick matching answers.json
      // education.field_of_study_search, never one matching field_of_study_avoid; else search the list in order.
      const FS = (ME.field_search && ME.field_search.length ? ME.field_search : [ME.major, 'Computer Science'].filter(Boolean));
      const OKF = new RegExp(FS.map(x => String(x).split(' ')[0].replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') || 'computer', 'i'), BADF = new RegExp(ME.field_avoid || '(?!x)x', 'i');
      for (const fos of await page.locator('input[id$="--fieldOfStudy"]').all()) {
        const box = fos.locator('xpath=ancestor::*[starts-with(@data-automation-id,"formField")][1]');
        const cur = (await box.locator('[data-automation-id="selectedItem"]').allInnerTexts()).join('|');
        if (OKF.test(cur) && !BADF.test(cur) && !/business|management|college start/i.test(cur)) continue;
        for (let k = 0; k < 3; k++) { const x = box.locator('[data-automation-id="DELETE_charm"], [data-automation-id="selectedItem"] [role=button], [data-automation-id="selectedItem"] button').first(); if (!(await x.count())) break; await x.click({force: true}).catch(() => {}); await w(500); }
        let done = '';
        for (const q of FS) {  // answers.json education.field_of_study_search
          await fos.click({force: true}); await fos.fill(q); await page.keyboard.press('Enter'); await w(2500);
          const sel = (await box.locator('[data-automation-id="selectedItem"]').allInnerTexts()).find(t => OKF.test(t) && !BADF.test(t) && !/business|management|college start/i.test(t));
          if (sel) { done = sel; break; }
          // exact names only (Lowe's 2026-12-03: a loose match picked "Business Information Technology")
          const EX = new RegExp('^\\s*' + String(q).replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '( engineering)?\\s*$', 'i');  // the searched name, exactly
          const o = page.locator('[data-automation-id="promptOption"]:visible').filter({hasText: EX}).first();
          if (await o.isVisible().catch(() => false)) { done = (await o.innerText()).trim(); await o.click(); await w(800); break; }
          await page.keyboard.press('Escape'); await w(300);
        }
        await page.keyboard.press('Escape');
        log.push('field of study: ' + cur + ' -> ' + (done || 'NOOPT') + ' now=' + (await box.locator('[data-automation-id="selectedItem"]').allInnerTexts()).join('|'));
      }
    } else {
      // dropdown questions (Carelon/Clearwater 2026-12-07: they render a few seconds after the step loads)
      await page.locator('button[aria-haspopup=listbox]:visible, fieldset:visible, textarea:visible').first().waitFor({timeout: 8000}).catch(() => {}); await w(1500);
      const btns = page.locator('button[aria-haspopup=listbox]:visible');
      const n = await btns.count();
      for (let i = 0; i < n; i++) {
        const b = btns.nth(i); const cur = (await b.innerText()).trim(); if (cur && !/^select one$/i.test(cur) && !(/^\s*[0-2]\s*(-|to|–)/.test(cur) && /years|experience/i.test(await label(b)))) continue;  // re-answer a saved years band below 3 (Cisco 2026-12-29)
        const q = await label(b); await b.click({timeout: 5000}); await w(700);
        const opts = (await page.locator('[role=listbox] [role=option]').allInnerTexts()).map(x => x.trim());
        const a = choose(q, opts);
        if (!a) { await page.keyboard.press('Escape'); log.push('ASK: ' + q.slice(0, 120) + ' opts=' + opts.join('/')); return log; }
        // exact match: a substring filter picked "Female" for "Male" (Fidelity/JLL 2026-12-02)
        const exact = new RegExp('^\\s*' + a.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\s*$');
        await page.locator('[role=listbox] [role=option]').filter({hasText: exact}).first().click(); await w(500);
        log.push(q.slice(0, 70) + ' -> ' + (await b.innerText()).trim());
      }
      // radios (yes/no groups)
      for (const g of await page.locator('fieldset:visible').all()) {
        if (await g.locator('input[type=radio]:checked').count() || !(await g.locator('input[type=radio]').count())) continue;
        const q = ((await g.locator('legend').first().innerText().catch(() => '')) || '').replace(/\*/g, '').trim();
        const opts = await g.locator('label').allInnerTexts(); const a = choose(q, opts.map(x => x.trim()));
        if (!a) { log.push('ASK radio: ' + q.slice(0, 120) + ' opts=' + opts.join('/')); return log; }
        await g.locator('label').filter({hasText: a}).first().click(); log.push(q.slice(0, 70) + ' -> ' + a);
      }
      // terms / consent checkboxes
      // the input is often visually hidden (Lowe's): fall back to clicking its label
      for (const c of await page.locator('input[type=checkbox]').all()) { if (await c.isChecked() || !(await c.evaluate(e => !!e.closest('[data-automation-id*="formField"], fieldset')?.offsetParent))) continue;
        await c.check({force: true, timeout: 3000}).catch(async () => { const id = await c.getAttribute('id'); if (id) await page.locator(`label[for="${id}"]`).click().catch(() => {}); });
        log.push('checked a box: ' + await c.isChecked()); }
      // self-identify name / date
      const nm = page.locator('input[id*="name" i]:visible').first();
      if (/self.?identif|disability/i.test(s) && await nm.count() && !(await nm.inputValue())) await nm.fill(ME.name);
      const today = page.locator('[data-automation-id="dateIcon"]:visible').first();
      if (/self.?identif|disability/i.test(s) && await today.count()) { await today.click(); await w(800); await page.locator('[data-automation-id="datePickerSelectedToday"], button:has-text("Today")').first().click().catch(() => {}); await w(500); }
      // free-text questions (Lowe's 2026-12-02): answers.json values; legal/ID numbers (PAN, Aadhaar) are left for the user
      // Workday questionnaire labels are <div id="label-<suffix>"> (JLL 2026-12-02), not <label>
      const qOf = e => e.evaluate(e => { const l = document.getElementById('label-' + e.id.split('--').pop()); if (l && l.innerText.trim()) return l.innerText; let p = e; for (let k = 0; k < 10 && p; k++) { p = p.parentElement; const l = p && p.querySelector('label'); if (l && l.innerText.trim()) return l.innerText; const t = p && p.innerText.trim(); if (t && t.length > 12) return t; } return ''; });
      const text = q => { q = q.replace(/^Error:?\s*(The field )?/i, '');
        if (/permanent address|address with (postal|pin)/i.test(q)) return ME.perm_address + ' - ' + ME.perm_postal;
        // Guidewire 2026-12-07: combined questions need a sentence, not a bare number
        if (/notice/i.test(q) && /salary|ctc|compensation/i.test(q)) return (+(ME.notice_days || 0) ? 'Notice period: ' + ME.notice_days + ' days. Current CTC: ' : 'Immediate joiner (0 days notice). Current CTC: ') + ME.current_ctc + ' LPA (INR ' + Math.round(ME.current_ctc * 100000).toLocaleString('en-IN') + ' per annum). Expected CTC: ' + (+EXP / 100000) + ' LPA.';
        if (/work authori[sz]ation|sponsorship required|outline any sponsorship/i.test(q)) return 'I am an Indian citizen authorized to work in India. No sponsorship is required.';
        if (/desired|expect/i.test(q) && /salary|ctc|compensation/i.test(q)) return EXP;  // "Current Salary Expectations" (JLL) = expected
        if (/preferred (first )?name/i.test(q)) return ME.first_name;
        if (/salary|ctc|compensation/i.test(q)) return '1150000';
        if (/who (were you|referred)|referr(er|al) name|employee who referred/i.test(q)) return 'N/A';
        if (/gap in employment|not mentioned in the employment history|other company/i.test(q)) return 'NA';
        if (/notice/i.test(q)) return String(+(ME.notice_days || 0));
        if (/require sponsorship|sponsorship for employment/i.test(q)) return 'N/A';  // HPE: list countries needing sponsorship
        if (/current (city|location)/i.test(q)) return ME.city;
        // Micron 2026-12-24: bond / non-compete detail boxes and pay breakdown (all fixed pay, no variable or stock)
        if (/bonded|bond value|service (bond|agreement)/i.test(q)) return 'No';
        if (/non-?compete|non-?solicitation/i.test(q)) return 'Not Applicable';
        if (/variable|bonus payout|incentive/i.test(q)) return '0';
        if (/RSU|stock option|ESOP|equity/i.test(q)) return '0';
        // The Hartford 2026-12-25: "What is your desired start date?" free text
        if (/start date|available to start|date of joining|joining date/i.test(q)) return 'Immediately';
        // Equifax 2026-12-30: free-text total experience (screening rule: max(3, JD minimum))
        if (/how many years|years of (total |relevant |professional )?experience/i.test(q)) return String(ME.screening_style === 'truthful' ? Math.round(+ME.years || 1) : Math.max(Math.round(+ME.years || 1), +ME.min_skill_years || 1));
        return null; };
      for (const e of await page.locator('input[type=text]:not([readonly]):visible, textarea:visible').all()) {
        if ((await e.inputValue()).trim()) continue; const q = await qOf(e); const a = text(q);
        if (a !== null) { await e.fill(a); await e.blur(); log.push(q.replace(/\s+/g, ' ').slice(0, 60) + ' -> ' + a); } }
      // required photo upload (Lowe's): the passport photo, never skip
      if (/photo/i.test(body) && await page.locator('input[type=file]').count() && !/Experience/i.test(s)) { await page.locator('input[type=file]').last().setInputFiles(PHOTO).catch(() => {}); await w(4000); log.push('photo uploaded'); }
      // date of birth (answers.json personal.date_of_birth, typed MMDDYYYY) and citizenship: type, then click the exact "Citizen (India)" (Enter adds a 2nd pick)
      const dob = page.locator('[id*="dateOfBirth"][data-automation-id="dateSectionMonth-input"]');
      if (await dob.count() && !(await dob.first().inputValue())) { await dob.first().focus(); await page.keyboard.type(ME.dob_mmddyyyy || '', {delay: 80}); await w(500); log.push('dob'); }
      // PayPal 2026-12-08: declaration "Please enter today's date on your acknowledgement" = an empty required questionnaire date
      for (const m of await page.locator('[id^="primaryQuestionnaire"][data-automation-id="dateSectionMonth-input"], [id^="secondaryQuestionnaire"][data-automation-id="dateSectionMonth-input"]').all()) {
        if ((await m.inputValue()) || (await m.getAttribute('aria-required')) !== 'true') continue;
        const d = new Date(); await m.focus(); await page.keyboard.type(String(d.getMonth() + 1).padStart(2, '0') + String(d.getDate()).padStart(2, '0') + d.getFullYear(), {delay: 80}); await page.keyboard.press('Tab'); await w(400); log.push('questionnaire date -> today'); }
      const cit = page.locator('#personalInfoPerson--citizenshipStatus');
      if (await cit.count() && !/India/.test(await cit.evaluate(e => e.closest('[data-automation-id*="formField"]')?.innerText || ''))) {
        // typing alone doesn't filter the country list; Enter runs the search (Lowe's 2026-12-03)
        await cit.click(); await w(600); await cit.fill('India'); await page.keyboard.press('Enter'); await w(2500);
        await page.locator('[data-automation-id="promptOption"]').filter({hasText: /^Citizen \(India\)$|^India$/}).first().click().catch(() => {}); await w(1000); await page.keyboard.press('Escape'); log.push('citizenship India'); }
      // any required empty text field: stop and ask
      const empty = await page.evaluate(() => [...document.querySelectorAll('input[type=text]:not([readonly]), textarea')].filter(e => e.offsetParent && (e.required || e.getAttribute('aria-required') === 'true') && !e.value.trim())
        .map(e => { let p = e; for (let k = 0; k < 8 && p; k++) { p = p.parentElement; const l = p && p.querySelector('label'); if (l) return l.innerText.trim(); } const c = e.closest('[data-automation-id*="formField"]') || e.parentElement?.parentElement?.parentElement; return (c && c.innerText.trim().slice(0, 200)) || e.id; }));  // Equifax: questionnaire text inputs have no <label>
      if (empty.length) { log.push('ASK text: ' + empty.join(' | ').slice(0, 300)); return log; }
    }
    if (!(await next())) return log;
  }
  return log;
}
