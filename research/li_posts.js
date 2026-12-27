// READ-ONLY LinkedIn post search (2026-12-20, user: find hiring posts with emails). Opens search result pages for
// window.__kw (list of keywords), last 24h, newest first; scrolls a few times, expands "…more", and returns posts as JSON.
// Never likes, comments, connects, follows or messages.
async (page) => {
  const kws = await page.evaluate(() => window.__kw || []);
  const scrolls = await page.evaluate(() => window.__scrolls || 3);
  const all = [];
  for (const kw of kws) {
    const url = 'https://www.linkedin.com/search/results/content/?keywords=' + encodeURIComponent(kw) + '&datePosted=%22' + (await page.evaluate(() => window.__date || "past-24h")) + '%22&sortBy=%22date_posted%22';
    await page.goto(url).catch(() => {}); await page.waitForTimeout(6000 + Math.random() * 3000);
    for (let s = 0; s < scrolls; s++) { await page.mouse.wheel(0, 2500); await page.waitForTimeout(2500 + Math.random() * 2000); }
    // expand truncated post text (read-only "see more")
    const mores = page.locator('button:has-text("…more"), button:has-text("see more"), button.feed-shared-inline-show-more-text__see-more-less-toggle');
    const nm = Math.min(await mores.count(), 40);
    for (let i = 0; i < nm; i++) await mores.nth(i).click({timeout: 1500}).catch(() => {});
    const posts = await page.evaluate((kw) => {
      // LinkedIn SDUI layout (2026-12-20): each post is div[componentkey^="expanded"]; no data-urn on the page
      const out = [];
      for (const c of document.querySelectorAll('div[componentkey^="expanded"]')) {
        const lines = c.innerText.split('\n').map(x => x.trim()).filter(Boolean);
        const hrefs = [...c.querySelectorAll('a[href]')].map(a => a.href);
        const profile = (hrefs.find(h => /linkedin\.com\/(in|company)\//.test(h)) || '').split('?')[0];
        const mails = hrefs.filter(h => h.startsWith('mailto:')).map(h => h.slice(7));
        const ext = hrefs.filter(h => /safety\/go/.test(h)).map(h => { try { return decodeURIComponent(new URL(h).searchParams.get('url') || ''); } catch (e) { return ''; } }).filter(Boolean);
        let k = lines[0] === 'Feed post' ? 1 : 0;
        const author = lines[k] || '';
        let rest = lines.slice(k + 1); if (/^•/.test(rest[0] || '')) rest = rest.slice(1);
        const headline = rest[0] || ''; const when = (rest[1] || '').replace(/\s*•\s*$/, '');
        const fi = rest.findIndex(x => /^(Follow|Connect|View my newsletter|Visit my website|Book an appointment)$/.test(x));
        const text = rest.slice(fi >= 0 ? fi + 1 : 2).join('\n').replace(/\n(Like|Comment|Repost|Send)(\n|$)[\s\S]*$/, '');
        out.push({kw, author, headline, when, profile, mails, ext, text: text.slice(0, 4000)});
      }
      return out;
    }, kw);
    all.push(...posts);
    await page.waitForTimeout(8000 + Math.random() * 6000);  // human pace between searches
  }
  require('fs').writeFileSync('/tmp/jh/li_posts.json', JSON.stringify(all));
  return 'posts ' + all.length + ' | per kw ' + kws.map(k => all.filter(p => p.kw === k).length).join(',');
}
