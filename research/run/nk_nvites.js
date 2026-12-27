// Naukri NVites inbox (recruiter invitations to apply), 2026-12-15. Lists every invite card: title | company | exp | posted | Applied? | link.
async (page) => { await page.goto('https://www.naukri.com/mnjuser/inbox', {timeout: 30000}).catch(() => {}); await page.waitForTimeout(7000);
  for (let i = 0; i < 10; i++) { await page.mouse.wheel(0, 3000); await page.waitForTimeout(900); const m = page.getByText(/^(load|view|show) more$/i).first(); if (await m.isVisible().catch(() => false)) { await m.click().catch(() => {}); await page.waitForTimeout(2000); } }
  const cards = await page.evaluate(() => { const seen = new Set(); return [...document.querySelectorAll('article, [class*=tuple], [class*=Tuple], [class*=card], li')].filter(e => /Applied|Apply|Interested/.test(e.innerText) && e.innerText.length < 900 && e.innerText.length > 40)
    .map(e => { const a = e.querySelector('a[href*="job-listings"], a[href]'); return {t: e.innerText.split('\n').map(s => s.trim()).filter(Boolean).slice(0, 9).join(' ~ '), href: a ? a.href : ''}; })
    .filter(c => !seen.has(c.t) && seen.add(c.t)); });
  return cards.map(c => c.t.slice(0, 260) + ' | ' + c.href.slice(0, 160)).join('\n'); }
