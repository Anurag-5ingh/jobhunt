() => {
  const ITEM = /^\s*(?:[•\-*–·▪●◦]|\d{1,2}[.)])\s+/;
  const DESC = /description|responsibilit|duties|role|experience|achievement|accomplish|project/i;
  const labelOf = (el) => {
    const id = el.id && document.querySelector(`label[for="${el.id}"]`);
    return [el.getAttribute('aria-label'), id && id.innerText, el.name, el.placeholder].filter(Boolean).join(' ');
  };
  const unwrap = (text, items) => {
    const out = [];
    for (const raw of (text || '').replace(/\r\n/g, '\n').split('\n')) {
      const line = raw.trim();
      if (!line) { if (out.length && out[out.length - 1] !== '') out.push(''); continue; }
      const norm = line.replace(/\s+/g, ' ');
      const prev = out[out.length - 1];
      const newItem = items && prev && /[.!?]$/.test(prev) && /^[A-Z]/.test(line);
      if (!out.length || prev === '' || ITEM.test(line) || newItem) out.push(norm);
      else out[out.length - 1] += ' ' + norm;
    }
    while (out.length && out[out.length - 1] === '') out.pop();
    return out.join('\n');
  };
  const setNative = (el, value) => {
    const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);  // React-safe setter
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    el.dispatchEvent(new Event('blur', { bubbles: true }));
  };
  // web-component portals (SmartRecruiters) keep their fields inside shadow roots, which querySelectorAll skips
  const deepAll = (sel, root = document, out = []) => {
    out.push(...root.querySelectorAll(sel));
    for (const el of root.querySelectorAll('*')) if (el.shadowRoot) deepAll(sel, el.shadowRoot, out);
    return out;
  };
  const fixed = [];
  for (const el of deepAll('textarea')) {
    const before = el.value, after = unwrap(before, DESC.test(labelOf(el)));
    if (before && after !== before) { setNative(el, after); fixed.push(el.getAttribute('aria-label') || el.name || el.id || 'textarea'); }
  }
  for (const el of deepAll('[contenteditable="true"]')) {
    const before = el.innerText, after = unwrap(before, DESC.test(labelOf(el)));
    if (before && after !== before) { el.innerText = after; el.dispatchEvent(new Event('input', { bubbles: true })); fixed.push(el.getAttribute('aria-label') || 'rich text'); }
  }
  return { checked: deepAll('textarea,[contenteditable="true"]').length, fixed };
}

