// Generic form helper. Load once per page, then call it from browser_run_code_unsafe:
//   await page.addScriptTag({path: '<repo>/jobhunt/browser/form.js'});
//   const fields = await page.evaluate(() => __jh.scan());               // every visible field: label, kind, options, value
//   (answer them all at once: python3 -m jobhunt answer --file <fields.json> --company X)
//   const res = await page.evaluate(v => __jh.fill(v), [{id, value}]);  // fills, then reads every field back
// fill() returns [{id, label, ok, got, want, why}]; any ok=false must be fixed before Save/Continue/Submit.
// Combobox-style widgets (react-select, MUI Autocomplete, Workday prompts, [role=combobox]) are typed into and the
// matching [role=option] is clicked; if no option matches, the field is reported, never guessed.
(() => {
  const norm = s => (s || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const visible = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const textOf = el => el ? norm(el.innerText || el.textContent).replace(/\*/g, '').trim() : '';

  function labelFor(el) {
    const byId = id => id && document.getElementById(id);
    if (el.getAttribute('aria-labelledby'))
      return el.getAttribute('aria-labelledby').split(/\s+/).map(i => textOf(byId(i))).join(' ').trim();
    if (el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l && textOf(l)) return textOf(l); }
    if (el.closest('label') && el.type !== 'radio' && el.type !== 'checkbox') return textOf(el.closest('label'));
    if (el.getAttribute('aria-label')) return norm(el.getAttribute('aria-label'));
    const fs = el.closest('fieldset'); if (fs && fs.querySelector('legend')) return textOf(fs.querySelector('legend'));
    // nearest preceding text in the field's container (label-less portals)
    let n = el;
    for (let up = 0; up < 5 && n; up++, n = n.parentElement) {
      let p = n.previousElementSibling;
      while (p) { const t = textOf(p); if (t && t.length < 300) return t; p = p.previousElementSibling; }
    }
    return norm(el.placeholder || el.name || '');
  }

  function kindOf(el) {
    if (el.tagName === 'SELECT') return 'select';
    if (el.tagName === 'TEXTAREA') return 'textarea';
    if (el.isContentEditable) return 'richtext';
    const role = el.getAttribute('role');
    if (role === 'combobox' || el.getAttribute('aria-haspopup') === 'listbox' || el.getAttribute('aria-autocomplete')) return 'combobox';
    if (el.type === 'radio') return 'radio';
    if (el.type === 'checkbox') return 'checkbox';
    if (el.type === 'file') return 'file';
    return 'text';
  }

  function scan() {
    const els = [...document.querySelectorAll('input, select, textarea, [contenteditable="true"], [role="combobox"]')]
      .filter(el => !['hidden', 'submit', 'button', 'image', 'reset'].includes(el.type))
      .filter(el => el.type === 'file' || visible(el) || (el.type === 'radio' || el.type === 'checkbox') && visible(el.parentElement));
    const out = [], radios = {};
    let n = document.querySelectorAll('[data-jh]').length;
    for (const el of els) {
      const kind = kindOf(el);
      if (kind === 'radio') {   // one entry per radio group
        const key = el.name || labelFor(el);
        if (!radios[key]) {
          radios[key] = { id: 'jh' + n++, kind: 'radio', name: el.name,
            label: labelFor(el.closest('fieldset, [role=radiogroup]') || el) , options: [], value: null,
            required: el.required || el.getAttribute('aria-required') === 'true' };
          out.push(radios[key]);
        }
        const optLabel = (el.id && textOf(document.querySelector(`label[for="${CSS.escape(el.id)}"]`))) || textOf(el.closest('label')) || el.value;
        el.dataset.jh = radios[key].id; el.dataset.jhOpt = optLabel;
        radios[key].options.push(optLabel);
        if (el.checked) radios[key].value = optLabel;
        continue;
      }
      if (!el.dataset.jh) el.dataset.jh = 'jh' + n++;
      const f = { id: el.dataset.jh, kind, label: labelFor(el), name: el.name || '',
        required: el.required || el.getAttribute('aria-required') === 'true',
        value: kind === 'checkbox' ? el.checked : kind === 'select' ? textOf(el.selectedOptions[0]) :
               kind === 'richtext' ? el.innerText : (el.value || '') };
      if (kind === 'select') f.options = [...el.options].map(o => textOf(o)).filter(Boolean);
      if (kind === 'checkbox') f.label = textOf(el.closest('label')) || labelFor(el);
      if (kind === 'file') f.accept = el.accept;
      out.push(f);
    }
    return out;
  }

  const setNative = (el, value) => {
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  };
  const click = el => ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']
    .forEach(t => el.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: window })));
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const best = (opts, want) => {
    const w = norm(want);
    return opts.find(o => norm(o.text) === w) || opts.find(o => norm(o.text).startsWith(w)) ||
           opts.find(o => w && norm(o.text).includes(w)) || null;
  };

  async function fillOne(item) {
    const want = item.value;
    if (item.kind === 'radio' || document.querySelector(`[data-jh="${item.id}"][type=radio]`)) {
      const opts = [...document.querySelectorAll(`[data-jh="${item.id}"]`)].map(el => ({ el, text: el.dataset.jhOpt }));
      const hit = best(opts, want);
      if (!hit) return { why: 'no radio option matches' };
      (hit.el.closest('label') || hit.el).click();
      if (!hit.el.checked) click(hit.el);
      return {};
    }
    const el = document.querySelector(`[data-jh="${item.id}"]`);
    if (!el) return { why: 'field gone (page changed?)' };
    const kind = kindOf(el);
    if (kind === 'select') {
      const hit = best([...el.options].map(o => ({ el: o, text: o.textContent })), want);
      if (!hit) return { why: 'no select option matches' };
      el.value = hit.el.value; el.dispatchEvent(new Event('change', { bubbles: true }));
      return {};
    }
    if (kind === 'checkbox') { if (el.checked !== !!want) (el.closest('label') || el).click(); return {}; }
    if (kind === 'file') return { why: 'file inputs: use setInputFiles from Playwright' };
    if (kind === 'richtext') { el.focus(); el.innerText = want; el.dispatchEvent(new InputEvent('input', { bubbles: true })); return {}; }
    el.focus();
    // button-style comboboxes (Phenom, 2026-11-21) have no value to type into: open them with a click instead
    if (/^(INPUT|TEXTAREA)$/.test(el.tagName)) setNative(el, String(want)); else { el.click(); click(el); }
    if (kind === 'combobox') {
      let hit = null;
      for (let t = 0; t < 20 && !hit; t++) {
        await sleep(150);
        const opts = [...document.querySelectorAll('[role=option], .select__option, li[data-automation-id*="promptOption"]')]
          .filter(visible).map(o => ({ el: o, text: o.innerText }));
        hit = best(opts, want);
      }
      if (!hit) return { why: 'typed, but no dropdown option matched; pick by hand' };
      click(hit.el);
      await sleep(200);
    }
    el.blur();
    return {};
  }

  function readOne(item) {
    const radios = [...document.querySelectorAll(`[data-jh="${item.id}"][type=radio]`)];
    if (radios.length) { const c = radios.find(r => r.checked); return c ? c.dataset.jhOpt : ''; }
    const el = document.querySelector(`[data-jh="${item.id}"]`);
    if (!el) return null;
    const kind = kindOf(el);
    if (kind === 'select') return textOf(el.selectedOptions[0]);
    if (kind === 'checkbox') return el.checked;
    if (kind === 'richtext') return el.innerText;
    if (kind === 'combobox') {  // react-select/MUI show the chosen value next to the input, not in it
      const box = el.closest('[class*=container], [class*=Autocomplete], [class*=control], [data-automation-id]') || el.parentElement;
      return (el.value || '') + ' ' + textOf(box);
    }
    return el.value;
  }

  async function fill(items) {
    const out = [];
    for (const item of items) {
      const el = document.querySelector(`[data-jh="${item.id}"]`);
      const r = await fillOne({ ...item, kind: item.kind || (el && kindOf(el)) });
      const lbl = item.label || (el && (kindOf(el) === 'checkbox' ? textOf(el.closest('label')) || labelFor(el) : labelFor(el)));
      out.push({ id: item.id, label: lbl, want: item.value, why: r.why });
    }
    await sleep(300);
    for (const o of out) {   // read back after everything settled: dependent fields may have reset earlier ones
      const got = readOne(o);
      o.got = got;
      o.ok = !o.why && (typeof o.want === 'boolean' ? got === o.want :
        norm(String(got)).includes(norm(String(o.want))) || norm(String(o.want)).includes(norm(String(got))) && norm(String(got)) !== '');
      if (!o.ok && !o.why) o.why = 'read-back differs';
    }
    return out;
  }

  function missingRequired() {
    return scan().filter(f => f.required && (f.value === '' || f.value === null || f.value === false || /select|choose/.test(norm(String(f.value)))))
      .map(f => ({ id: f.id, label: f.label, kind: f.kind }));
  }

  window.__jh = { scan, fill, readOne, missingRequired, labelFor };
})();
