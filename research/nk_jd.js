// Quick Naukri JD screen (2026-12-12 low-token: window.__slugs, one short line per job). Per job: apply label, years phrases, other languages, skills.
async (page) => {
  const SLUGS = await page.evaluate(() => window.__slugs || []);  // set with pw.js --var __slugs=...
  const out = [];
  for (const s of SLUGS) {
    try {
      await page.goto('https://www.naukri.com/job-listings-' + s, {timeout: 25000}).catch(() => {});
      await page.waitForTimeout(4500 + Math.random() * 2500);
      const t = await page.locator('body').innerText({timeout: 8000});
      const btn = (await page.locator('button:has-text("Apply")').first().innerText({timeout: 3000}).catch(() => 'none')).trim();
      const yrs = [...new Set((t.match(/[^.\n]{0,60}\b\d+\s*\+?\s*(?:-|to)?\s*\d*\s*(?:years?|yrs)[^.\n]{0,40}/gi) || []).map(x => x.trim()))].slice(0, 5);
      const lang = [...new Set((t.match(/\b(Golang|Go\b(?= |,|\/)|C\+\+|C#|\.NET|Rust|Kotlin|Scala|Ruby|PHP|Angular|Salesforce|SAP)\b/g) || []))];
      const ks = (t.match(/Key Skills[\s\S]{0,300}/) || [''])[0].replace(/\s+/g, ' ');
      out.push([s.match(/\d+$/)[0], /company/i.test(btn) ? 'EXT' : btn, yrs.slice(0, 2).join('; ').slice(0, 90), lang.join(','), ks.replace('Key Skills ', '').slice(0, 90)].join(' | '));
    } catch (e) { out.push({s, err: String(e).slice(0, 100)}); }
  }
  return out.join('\n');
}
