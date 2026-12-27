// Hirist feed scrape (2026-12-04): run by filename. Newest jobs (posted last day, 2-4 yrs) from the main categories.
// Returns "slug | card text" lines; feed slugs into window.__hrQueue for research/hr_batch.gen.js.
async (page) => {
  const w = ms => page.waitForTimeout(ms);
  const q = 'minexp=2&maxexp=4&sort=date&posting=3';  // posting=1 returned only 2 cards (2026-12-05)
  const urls = ['jobfeed', 'c/backend-development-jobs', 'c/full-stack-development-jobs', 'c/devops-jobs', 'c/ai-ml-jobs']
    .map(p => `https://www.hirist.com/${p}?${q}`);
  const out = new Map();
  for (const u of urls) {
    await page.goto(u, {timeout: 30000}).catch(() => {});
    await w(5000 + Math.random() * 3000);
    for (let i = 0; i < 3; i++) { await page.mouse.wheel(0, 2500); await w(1200 + Math.random() * 800); }
    const rows = await page.locator('a[href*="/j/"]').evaluateAll(as => as.map(a => {
      let card = a; for (let i = 0; i < 5 && card.parentElement && card.innerText.length < 80; i++) card = card.parentElement;
      return [a.href.split('/j/')[1].split('?')[0], card.innerText.replace(/\s+/g, ' ').slice(0, 220)];
    }));
    for (const [slug, txt] of rows) if (slug && !out.has(slug)) out.set(slug, txt);
  }
  return JSON.stringify([...out].map(([s, t]) => s + ' | ' + t));
}
