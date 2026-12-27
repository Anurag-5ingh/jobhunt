// Instahyre apply (2026-12-13, low-token): window.__ihQueue = ['job-...-slug/', ...]. Clicks "Apply now", dismisses the premium upsell
// (Cancel), and reports a questionnaire URL if one opens (fill it with form.js). One line per job.
async (page) => { const q = await page.evaluate(() => window.__ihQueue || []); const out = [];
  for (const u of q) {
    await page.goto('https://www.instahyre.com/' + u); await page.waitForTimeout(4500);
    const body = await page.locator('body').innerText();
    if (/\bApplied\b/.test(body) && !(await page.getByRole('button', {name: /apply now/i}).count())) { out.push(u.slice(4, 45) + ' :: ALREADY'); continue; }
    const b = page.getByRole('button', {name: /apply now/i}).or(page.locator('button:has-text("Apply now"), a:has-text("Apply now")')).first();
    if (!(await b.count())) { out.push(u.slice(4, 45) + ' :: NO BUTTON'); continue; }
    await b.click(); await page.waitForTimeout(3500);
    const cancel = page.locator('button:has-text("Cancel"), a:has-text("Cancel")').first(); if (await cancel.isVisible().catch(() => false)) { await cancel.click(); await page.waitForTimeout(1500); }
    const t2 = await page.locator('body').innerText();
    out.push(u.slice(4, 45) + ' :: ' + (/questionnaire/.test(page.url()) ? 'QUESTIONNAIRE ' + page.url() : /applied|application (sent|submitted)/i.test(t2) ? 'APPLIED' : 'CHECK ' + page.url().slice(-50)));
  }
  return out.join('\n'); }
