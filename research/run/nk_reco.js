// Naukri "Recommended jobs" page (2026-12-15): every tab, cards -> same "posted | exp | company | title | loc | slug" lines as nk_w_*.js.
async (page) => {
  await page.goto('https://www.naukri.com/mnjuser/recommendedjobs', {timeout: 30000}).catch(() => {});
  await page.waitForTimeout(7000);
  const out = []; const tabs = page.locator('[class*=tab] >> text=/\\(\\d+\\)/');
  const nt = Math.min(await tabs.count(), 8);
  const grab = async () => {
    for (let i = 0; i < 6; i++) { await page.mouse.wheel(0, 2500); await page.waitForTimeout(900); }
    return page.locator('article, [class*=jobTuple], [class*=job-tuple]').evaluateAll(els => els.map(e => {
      const a = e.querySelector('a[href*="job-listings"]') ; const t = e.innerText.split('\n').map(s => s.trim()).filter(Boolean);
      const id = e.getAttribute('data-job-id') || '';
      return { url: a?.href || '', id, text: t.slice(0, 8).join(' ~ ') };
    })).catch(() => []);
  };
  out.push(...await grab());
  for (let i = 0; i < nt; i++) { await tabs.nth(i).click().catch(() => {}); await page.waitForTimeout(4000); out.push(...await grab()); }
  const seen = new Set();
  return JSON.stringify(out.filter(r => (r.url || r.id) && !seen.has(r.url || r.id) && seen.add(r.url || r.id)).map(r => r.text.slice(0, 200) + ' | ' + (r.url ? r.url.split('job-listings-')[1]?.split('?')[0] : r.id)));
}
