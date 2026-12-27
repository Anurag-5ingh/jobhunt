// For each Naukri slug in window.__extSlugs: open, click "Apply on company site", capture the popup URL, close it.
async (page) => {
  const slugs = await page.evaluate(() => window.__extSlugs || []);
  const out = {};
  for (const s of slugs) {
    await page.goto('https://www.naukri.com/job-listings-' + s).catch(() => {});
    await page.waitForTimeout(5000);
    const btn = page.locator('button:has-text("Apply on company site")').first();
    if (!(await btn.count())) { out[s.slice(-12)] = 'no ext button'; continue; }
    const pop = page.context().waitForEvent('page', {timeout: 15000}).catch(() => null);
    await btn.click();
    const p = await pop;
    if (p) { await p.waitForLoadState('domcontentloaded').catch(() => {}); await p.waitForTimeout(4000); out[s.slice(-12)] = p.url(); await p.close(); }
    else { await page.waitForTimeout(3000); out[s.slice(-12)] = 'same tab: ' + page.url(); }
  }
  return JSON.stringify(out, null, 1);
}
