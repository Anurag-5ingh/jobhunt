// Final-page dump for research/review_check.py (2026-12-12). Returns the page text plus every field's label = value
// (review pages show text; editable last pages keep answers in inputs). Run by filename; save the result to /tmp/jh/review.txt
// (research/pw.js writes it to /tmp/jh/review_dump.out: copy or pass that path to review_check.py).
async (page) => {
  await page.addScriptTag({path: (/*REPO*/globalThis.REPO/*REPO*/ || '.') + '/jobhunt/browser/form.js'});
  return await page.evaluate(() => {
    const fields = __jh.scan().filter(f => f.kind !== 'hidden')
      .map(f => (f.label || f.name || '').slice(0, 140) + '\n= ' + (f.kind === 'file' ? (f.value || 'file input') : String(f.value || '')).slice(0, 200));
    const main = document.querySelector('main, [role=main], form') || document.body;
    return main.innerText.replace(/\n{3,}/g, '\n\n').slice(0, 15000) + '\n\n--- FIELDS ---\n' + fields.join('\n');
  });
}
