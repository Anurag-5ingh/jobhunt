async (page) => { // 2026-12-24 (Micron): the first click can leave the page on Review; wait, then click once more
  const btn = page.locator('[data-automation-id="pageFooterNextButton"]');
  for (let k = 0; k < 2; k++) {
    if (!(await btn.isVisible().catch(() => false))) break;
    if (!/submit/i.test(await btn.innerText().catch(() => ''))) break;
    await btn.click(); await page.waitForTimeout(15000);
    if (/jobTasks\/completed|userHome/.test(page.url())) break;
  }
  const t = (await page.locator('body').innerText()).replace(/\s+/g, ' ');
  const err = await page.locator('[data-automation-id="errorMessage"], [role=alert]').allInnerTexts().catch(() => []);
  return page.url() + ' | ' + t.slice(0, 300) + (err.length ? ' | ERR ' + err.join(' / ').slice(0, 300) : ''); }
