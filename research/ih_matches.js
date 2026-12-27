// Instahyre matches (2026-12-13, low-token): one line per match "id | company | title | locations | skills | url"; filter with jh_new-style DB check
async (page) => { await page.goto('https://www.instahyre.com/candidate/opportunities/?matching=true'); await page.waitForTimeout(5000);
  return await page.evaluate(async () => { const out = [];
    for (const off of [0, 40]) { const j = await (await fetch('/api/v1/candidate_opportunities/candidate_matching?limit=40&offset=' + off)).json();
      for (const o of j.objects || []) { const jb = o.job || {}; out.push([o.id, (o.employer && o.employer.company_name) || '', jb.title, jb.locations, (jb.keywords || []).map(k => k.name || k).join(',').slice(0, 90), (jb.public_url || jb.opportunity_url || o.opportunity_url || '').replace(/^\//, '')].join(' | ')); } }
    return out.join('\n'); }); }
