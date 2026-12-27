async (page) => { const V = await page.evaluate(() => window.__lv); const fs = require('fs');
 await page.goto(V.url + '/apply', {waitUntil: 'domcontentloaded', timeout: 60000}); await page.waitForTimeout(5000);
 await page.setInputFiles('input[type=file][name=resume]', V.pdf); await page.waitForTimeout(6000);
 const auto = eval(fs.readFileSync((globalThis.REPO || '.') + '/jobhunt/browser/autofill.gen.js', 'utf8'));
 const r = await auto(page);
 const scan = await page.evaluate(() => __jh.scan().filter(f => f.kind !== 'hidden').map(f => [f.id, f.kind, (f.label||'').slice(0,110), (f.options||[]).slice(0,8).join('/'), f.required, (''+(f.value||'')).slice(0,40)].join(' ~ ')));
 if (V.fill) { const res = await page.evaluate(v => __jh.fill(v), V.fill); scan.push('FILL ' + JSON.stringify(res).slice(0, 200)); }
 if (V.submit) { const miss = await page.evaluate(() => __jh.missingRequired()); scan.push('MISSING ' + JSON.stringify(miss));
   if (!miss.length) { await page.locator('button#btn-submit, button[type=submit]:has-text("Submit")').first().click(); await page.waitForTimeout(10000); scan.push('AFTER ' + page.url() + ' :: ' + (await page.locator('body').innerText()).slice(0, 300)); scan.push('ERRS ' + (await page.evaluate(() => [...document.querySelectorAll('.error-message, .application-error, [class*=error]')].filter(e => e.offsetParent && e.innerText.trim()).map(e => e.innerText.trim().slice(0,100)).join(' / ')))); scan.push('FRAMES ' + page.frames().map(f => f.url().slice(0,60)).join(' , ')); await page.screenshot({path: '/tmp/jh/lever_after.png', fullPage: false}); } }
 return [typeof r === 'string' ? r : JSON.stringify(r).slice(0, 1500), ...scan].join('\n'); }
