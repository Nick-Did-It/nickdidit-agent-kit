// A zero-dependency slider panel for web animations, shaders, and interactive prototypes.
// Backtick (`) or the bottom-right corner button opens it.
//   const k = Knobs({ speed: [1, 0, 3], glow: '#ff8800', trails: true }, values => redraw());
// Read k.speed wherever the constant was. A numeric knob is [start, min, max, step?].
// Appears only on localhost, 127.0.0.1, [::1], file://, or when ?knobs is in the URL.
(() => {
  const dev =
    location.protocol === 'file:' ||
    /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname) ||
    new URLSearchParams(location.search).has('knobs');
  const start = {}, values = {};
  window.Knobs = (spec, onChange = () => {}) => {
    for (const [name, v] of Object.entries(spec)) values[name] = start[name] = Array.isArray(v) ? v[0] : v;
    if (!dev) return values;
    const key = 'knobs:' + location.pathname;
    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(key)) || {}; } catch {}
    for (const name in saved) if (name in values) values[name] = saved[name];
    const panel = document.createElement('div'), button = document.createElement('button'), inputs = {};
    panel.id = 'knobs'; panel.hidden = true; button.textContent = '`'; button.title = 'Knobs';
    panel.style.cssText = 'position:fixed;right:8px;bottom:60px;z-index:2147483647;width:min(300px,92vw);max-height:60vh;overflow:auto;background:#181818ee;color:#eee;font:13px system-ui;padding:10px;border-radius:10px';
    button.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:2147483647;width:40px;height:40px;border:0;border-radius:20px;background:#181818cc;color:#eee;font:20px system-ui';
    const set = (name, value) => { values[name] = value; localStorage.setItem(key, JSON.stringify(values)); onChange(values); };
    for (const [name, v] of Object.entries(spec)) {
      const row = document.createElement('label'), input = document.createElement('input'), out = document.createElement('span');
      row.style.cssText = 'display:grid;grid-template-columns:7em 1fr 3.5em;gap:8px;align-items:center;min-height:36px';
      if (Array.isArray(v)) Object.assign(input, { type: 'range', min: v[1], max: v[2], step: v[3] ?? (v[2] - v[1]) / 100 });
      else input.type = typeof v === 'boolean' ? 'checkbox' : 'color';
      const show = () => { input[input.type === 'checkbox' ? 'checked' : 'value'] = values[name]; out.textContent = input.type === 'range' ? +(+values[name]).toFixed(3) : ''; };
      input.oninput = () => { set(name, input.type === 'checkbox' ? input.checked : input.type === 'range' ? +input.value : input.value); show(); };
      inputs[name] = show; show();
      row.append(name, input, out); panel.append(row);
    }
    const add = (text, run) => { const b = document.createElement('button'); b.textContent = text; b.style.cssText = 'margin:8px 8px 0 0;min-height:32px'; b.onclick = run; panel.append(b); };
    add('Copy changes', e => navigator.clipboard.writeText(window.Knobs.changes() || 'No changes.').then(() => { e.target.textContent = 'Copied'; }));
    add('Reset', () => { for (const name in start) { set(name, start[name]); inputs[name](); } });
    const flip = () => { panel.hidden = !panel.hidden; };
    button.onclick = flip;
    addEventListener('keydown', e => { if (e.key === '`' && !e.target.matches('input[type=text], textarea')) { e.preventDefault(); flip(); } });
    const mount = () => document.body.append(panel, button);
    document.body ? mount() : addEventListener('DOMContentLoaded', mount);
    queueMicrotask(() => onChange(values));
    return values;
  };
  window.Knobs.changes = () => Object.keys(start).filter(n => values[n] !== start[n]).map(n => `${n}: ${start[n]} -> ${values[n]}`).join('\n');
})();
