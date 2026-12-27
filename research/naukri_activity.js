// Naukri recruiter actions (2026-12-07): read-only. Opens Profile performance, clicks only "Load more", returns the raw list.
// Save the result string to a file and run: python3 research/profile_activity.py naukri <file>
// Never click the "Did you get a call from this recruiter? Yes/No" buttons (that writes feedback to Naukri).
async (page) => {
  await page.goto('https://www.naukri.com/mnjuser/performance#recruiterActions', {timeout: 30000}).catch(() => {});
  await page.waitForTimeout(7000);
  for (let i = 0; i < 4; i++) { await page.mouse.wheel(0, 2000); await page.waitForTimeout(1200); }
  for (let i = 0; i < 15; i++) {
    const b = page.getByText('Load more', {exact: true});
    if (!(await b.count())) break;
    await b.first().click().catch(() => {}); await page.waitForTimeout(1500);
  }
  const t = await page.locator('body').innerText();
  const head = (t.match(/(\d+)\s*Search appearances[\s\S]{0,40}?(\d+)\s*Recruiter actions/) || []).slice(1).join('/');
  const week = (t.match(/(\d+)\s*Search appearances in last 7 Days\s*([^\n]*)/) || []).slice(1).join(' ');
  const s = t.indexOf('Profile bookmarked'); const e = t.indexOf('Do you find this information helpful');
  const list = t.slice(s, e).replace(/Did you get a call from this recruiter\?\s*Yes\s*No/g, '').split('\n').map(x => x.trim()).filter(Boolean).slice(1);
  return JSON.stringify({totals: head, week, list});
}
