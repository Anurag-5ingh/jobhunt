// Instahyre JD check (2026-12-13, low-token): window.__ihQueue = ['job-...-slug/', ...]. One line per job:
// "slug | years phrases | other languages named | senior words". Full JD text saved to /tmp/jh/ih_jd/<jobid>.txt by the caller? No: kept in the .out.
async (page) => { const q = await page.evaluate(() => window.__ihQueue || []); const out = [];
  for (const u of q) {
    await page.goto('https://www.instahyre.com/' + u); await page.waitForTimeout(4000);
    const t = (await page.locator('body').innerText()).replace(/\s+/g, ' ');
    const yrs = [...new Set((t.match(/[^.]{0,40}\b\d{1,2}\s*(\+|-|–|to)?\s*\d{0,2}\s*\+?\s*(years|yrs)[^.]{0,30}/gi) || []).map(s => s.trim().slice(0, 90)))].slice(0, 3).join(' ; ');
    const langs = [...new Set((t.match(/\b(Golang|Go\b(?= |,|\/)|C\+\+|C#|\.NET|Rust|Kotlin|Scala|Ruby|PHP|Elixir|Erlang|Swift)/g) || []))].join(',');
    out.push(`${u.slice(4, 60)} | ${yrs || 'no years'} | ${langs} | len ${t.length}`);
  }
  return out.join('\n'); }
