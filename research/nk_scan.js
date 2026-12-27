// Generic Naukri search-results scan (any field). Input window.__nk from research/nk_scan_urls.py (data/preferences.json):
//   {urls, maxYears, skipCompanies, skipTitles}
// Returns "posted | exp | company | title | loc | slug" lines for fresh posts (last 3 days), min years <= maxYears,
// company not matching skipCompanies, title not matching skipTitles. Feed to: python3 research/jh_new.py /tmp/jh/nk_scan.out
async (page) => {
  const cfg = await page.evaluate(() => window.__nk || {});
  const SKIP = new RegExp(cfg.skipCompanies || '(?!x)x', 'i'), SKIPT = new RegExp(cfg.skipTitles || '(?!x)x', 'i');
  const out = [];
  for (const url of cfg.urls || []) {
    await page.goto(url, {timeout: 25000}).catch(() => {});
    await page.waitForTimeout(5000 + Math.random() * 3000);
    await page.mouse.wheel(0, 1500); await page.waitForTimeout(1200 + Math.random() * 1200);
    const rows = await page.locator('.srp-jobtuple-wrapper, .cust-job-tuple').evaluateAll(els => els.map(e => {
      const a = e.querySelector('a.title'); const q = s => (e.querySelector(s)?.innerText || '').trim();
      return { title: a?.innerText.trim(), url: a?.href, company: q('.comp-name'), exp: q('.expwdth, .exp'), loc: q('.locWdth, .loc'), posted: q('.job-post-day') };
    })).catch(() => []);
    out.push(...rows);
  }
  const seen = new Set();
  return JSON.stringify(out.filter(r => r.url && !seen.has(r.url) && seen.add(r.url))
    .filter(r => /hour|today|just now|1 day|2 day|3 day/i.test(r.posted) && (+((r.exp.match(/^(\d+)/) || [0, 0])[1])) <= (cfg.maxYears ?? 99))
    .filter(r => !SKIP.test(r.company) && !SKIPT.test(r.title))
    .map(r => [r.posted, r.exp, r.company, r.title, r.loc, r.url.replace('https://www.naukri.com/job-listings-', '')].join(' | ')));
}
