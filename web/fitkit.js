const _fkOpenPlan = openPlan;
const _fkEndFit = endFit;
const _fkRefit = refit;
let _fkLastN = 0;
let _fkDrag = null;
let _fkRaf = 0;

function _fkFrameScale() {
  const rec = P.plan && P.plan.size;
  if (!rec || !(rec[0] > 0) || !(rec[1] > 0)) return 1;
  const sx = P.img.naturalWidth / rec[0], sy = P.img.naturalHeight / rec[1];
  return sx > 0 && sy > 0 && Math.abs(sx - sy) <= 0.02 * Math.max(sx, sy) ? sx : 0;
}

function _fkReemit(anchor) {
  const s = _fkFrameScale();
  const rec = P.plan && P.plan.size;
  const bw = rec && rec[0] > 0 ? rec[0] : P.img.naturalWidth;
  const bh = rec && rec[1] > 0 ? rec[1] : P.img.naturalHeight;
  let x0 = 0, y0 = 0, x1 = 1, y1 = 1;
  const b = P.plan && P.plan.map_box;
  if (b) [x0, y0, x1, y1] = b;
  if ((x1 - x0) * bw * s < 2 || (y1 - y0) * bh * s < 2) [x0, y0, x1, y1] = [0, 0, 1, 1];
  const pts = [[x0 * bw * s, y0 * bh * s], [x1 * bw * s, y0 * bh * s], [x1 * bw * s, y1 * bh * s],
               [x0 * bw * s, y1 * bh * s], [anchor.u0, anchor.v0]];
  const [zx0, zy0] = merc([anchor.lon, anchor.lat]);
  const k = Math.cos(anchor.lat * Math.PI / 180);
  const t = anchor.rot * Math.PI / 180;
  const ar = anchor.mpx / k * Math.cos(t), ai = anchor.mpx / k * Math.sin(t);
  return pts.map(([u, v]) => {
    const dr = u - anchor.u0, di = anchor.v0 - v;
    const z = [zx0 + ar * dr - ai * di, zy0 + ai * dr + ar * di];
    const [lon, lat] = unmerc(z);
    return { u: Math.round(u * 10) / 10, v: Math.round(v * 10) / 10,
             lon: +lon.toFixed(7), lat: +lat.toFixed(7) };
  });
}

function _fkSetGestures(on) {
  for (const h of [map.doubleClickZoom, map.boxZoom]) on ? h.enable() : h.disable();
  map.dragPan.enable(); map.scrollZoom.enable();
  map.getCanvas().style.cursor = '';
}

function _fkInside(x, y) {
  if (P.pairs.length < 4) return false;
  const q = P.pairs.slice(0, 4).map(p => map.project([p.lon, p.lat]));
  let inside = false;
  for (let i = 0, j = 3; i < 4; j = i++) {
    const a = q[i], b = q[j];
    if ((a.y > y) !== (b.y > y) && x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x) inside = !inside;
  }
  return inside;
}

function _fkDeactivate() {
  if (!P.placed) return;
  P.placed = false; P.anchor = null; P.anchorStack = []; P.hist = [];
  _fkLastN = P.pairs.length;
  _fkDragStop();
  _fkSetGestures(true);
  _fkSpace(false);
  _fkBarOff();
}

function _fkAbsorb() {
  if (!P.anchor || P.pairs.length < 2) return;
  const f = simFit(P.pairs);
  const [lon, lat] = unmerc(f.at(P.anchor.u0, P.anchor.v0));
  P.anchor = { u0: P.anchor.u0, v0: P.anchor.v0, lon, lat, mpx: f.mpx, rot: f.rot };
}

function _fkReemitLive() {
  if (P.pairs.length < 5) return;
  const re = _fkReemit(P.anchor);
  for (let i = 0; i < 5; i++) {
    P.pairs[i].lon = re[i].lon; P.pairs[i].lat = re[i].lat;
    if (P.marks[i]) P.marks[i].setLngLat([re[i].lon, re[i].lat]);
  }
}

function _fkApply() {
  const pins = P.pairs.length > 5 ? P.pairs.slice(5) : [];
  P.marks.forEach(m => m.remove()); P.marks = [];
  P.pairs = [];
  for (const p of _fkReemit(P.anchor).concat(pins)) { P.pairs.push(p); addPairMarker(p); }
  _fkLastN = P.pairs.length;
  _fkStyleMarks();
}

function _fkStyleMarks() {
  P.marks.forEach((m, i) => {
    const el = m.getElement();
    if (i < 5) { el.classList.add('fk-handle'); el.textContent = ''; el.style.display = i === 4 ? 'none' : ''; }
    else { el.classList.remove('fk-handle'); el.textContent = String(i - 4); el.style.display = ''; }
  });
}

function _fkAt(a, u, v) {
  const [zx0, zy0] = merc([a.lon, a.lat]), k = Math.cos(a.lat * Math.PI / 180), t = a.rot * Math.PI / 180;
  const ar = a.mpx / k * Math.cos(t), ai = a.mpx / k * Math.sin(t), dr = u - a.u0, di = a.v0 - v;
  return [zx0 + ar * dr - ai * di, zy0 + ai * dr + ar * di];
}

function _fkFromPins() {
  const pins = P.pairs.slice(5);
  if (!pins.length || !P.anchor) return;
  if (pins.length === 1) {
    const p = pins[0], now = _fkAt(P.anchor, p.u, p.v), want = merc([p.lon, p.lat]), c = merc([P.anchor.lon, P.anchor.lat]);
    [P.anchor.lon, P.anchor.lat] = unmerc([c[0] + want[0] - now[0], c[1] + want[1] - now[1]]);
    return;
  }
  const f = simFit(pins);
  const [lon, lat] = unmerc(f.at(P.anchor.u0, P.anchor.v0));
  P.anchor = { u0: P.anchor.u0, v0: P.anchor.v0, lon, lat, mpx: f.mpx, rot: f.rot };
}

let _fkWheelAt = 0;
function _fkPush(pin) { (P.hist ||= []).push({ anchor: { ...P.anchor }, pin }); }
function _fkUndo() {
  if (P.pending) { P.pending = null; refit(); return; }
  const e = (P.hist || []).pop();
  if (!e) return;
  if (e.pin && P.pairs.length > 5) { P.pairs.pop(); P.marks.pop()?.remove(); }
  P.anchor = { ...e.anchor };
  _fkApply();
  refit();
}

function _fkSync() {
  const n = P.pairs.length;
  if (n > _fkLastN) {
    _fkPush(true);
    _fkFromPins();
    _fkApply();
  } else if (n < _fkLastN) {
    P.hist = (P.hist || []).filter(e => !e.pin);
    _fkApply();
  }
}

function _fkHint() {
  if (!P.placed || !P.anchor) return;
  $('#fithint').textContent =
    `${P.anchor.mpx.toFixed(2)} m per page pixel, turned ${P.anchor.rot > 0 ? '+' : ''}${P.anchor.rot.toFixed(1)}°`;
  _fkBarSync();
}

function _fkQueued() { return typeof FQ !== 'undefined' && !!fqPending()[0] && fqPending()[0].site === (P.site && P.site.id); }
function _fkBarEl() {
  let b = $('#fkbar');
  if (b) return b;
  b = document.createElement('div'); b.id = 'fkbar'; b.setAttribute('role', 'toolbar'); b.setAttribute('aria-label', 'Place the drawing');
  b.innerHTML = `
    <div class="fkrow">
      <span class="grp"><b>Move</b><span class="how">drag the drawing</span></span>
      <span class="grp"><b>Scale</b><button data-a="s-" title="Smaller (shift+wheel down)">&minus;</button><button data-a="s+" title="Bigger (shift+wheel up)">+</button><kbd>&#8679; wheel</kbd></span>
      <span class="grp"><b>Turn</b><button data-a="r-" title="Turn left 1&deg; (shift-click 5&deg;)">&#8634;</button><button data-a="r+" title="Turn right 1&deg; (shift-click 5&deg;)">&#8635;</button><kbd>&#8997; wheel</kbd></span>
      <span class="grp"><button data-a="undo" id="fkundo">Undo</button><kbd>&#8984;Z</kbd></span>
      <span class="grp map"><b>Map</b><span class="how">drag off it &middot; wheel zooms &middot; right-drag turns</span></span>
      <span class="sp"></span>
      <span class="grp acts">
        <button data-a="skip" id="fkbskip">Skip site</button>
        <button data-a="not" id="fkbnot" title="The picture does not show this site (a detail, a building, another place)">Not this structure</button>
        <button data-a="cancel">Cancel</button>
        <button data-a="save" class="primary" id="fkbsave">Save on the map</button>
      </span>
    </div>
    <div class="fkread"><span id="fkread"></span><span id="fkst"></span></div>`;
  document.body.appendChild(b);
  const step = (fn, e) => { if (!P.placed || !P.anchor) return; _fkPush(false); fn(e && e.shiftKey ? 5 : 1); _fkReemitLive(); _fkScheduleApply(); };
  const act = {
    's-': e => step(() => { P.anchor.mpx /= 1.05; }, e), 's+': e => step(() => { P.anchor.mpx *= 1.05; }, e),
    'r-': e => step(n => { P.anchor.rot += n; }, e), 'r+': e => step(n => { P.anchor.rot -= n; }, e),
    undo: () => _fkUndo(), skip: () => { fqSkip(); _fkNext(); }, not: () => _fkNotThis(),
    cancel: () => endFit(), save: () => saveFit(),
  };
  b.addEventListener('click', e => { const t = e.target.closest('button[data-a]'); if (t && !t.disabled) act[t.dataset.a](e); });
  return b;
}
function _fkBarSync() {
  const b = _fkBarEl(), pins = P.pairs.slice(5);
  $('#fkundo').disabled = !(P.hist && P.hist.length) && !P.pending;
  $('#fkbskip').hidden = !_fkQueued();
  $('#fkbsave').disabled = !S.db;
  let t = `${P.anchor.mpx.toFixed(2)} m per page pixel, turned ${P.anchor.rot > 0 ? '+' : ''}${P.anchor.rot.toFixed(1)}°. `;
  if (P.pending) t += '<b>Now click the same spot on the map.</b>';
  else if (!pins.length) t += 'For an exact spot: click it on the page (Bigger), then on the map.';
  else if (pins.length < 3) t += `${pins.length} pin${pins.length > 1 ? 's' : ''}: ${pins.length === 1 ? 'the drawing slides onto it' : 'they set place, scale and turn'}; a third shows whether the drawing is true.`;
  else {
    const k = Math.cos(P.anchor.lat * Math.PI / 180);
    const r = pins.map(p => { const a = _fkAt(P.anchor, p.u, p.v), q = merc([p.lon, p.lat]); return Math.hypot(a[0] - q[0], a[1] - q[1]) * k; });
    t += `Pins off the drawing: ` + r.map((m, i) => `<span class="${m > 15 ? 'bad' : ''}">${i + 1}: ${m.toFixed(0)} m</span>`).join(' · ') +
      (Math.max(...r) > 15 ? ' &mdash; a pin far off is on the wrong spot, or the drawing is not true there: Undo it.' : '');
  }
  $('#fkread').innerHTML = t;
  const st = $('#fitst'); $('#fkst').textContent = st ? st.textContent : '';
}
function _fkBarOff() { const b = $('#fkbar'); if (b) b.remove(); }
new MutationObserver(() => { const b = $('#fkst'), st = $('#fitst'); if (b) b.textContent = st ? st.textContent : ''; })
  .observe($('#body'), { subtree: true, childList: true, characterData: true });

function _fkTools() {
  if (!P.active || !P.plan || !P.site || $('#fknot')) return;
  const save = $('#fsave'); if (!save) return;
  const queued = typeof FQ !== 'undefined' && fqPending()[0] && fqPending()[0].site === P.site.id;
  const row = document.createElement('div');
  row.className = 'tools';
  row.innerHTML = `${queued ? '<button id="fkskip">Skip this site</button>' : ''}<button id="fknot" title="The picture does not show this site (a detail, a building, another place)">Not this structure</button>`;
  save.parentElement.before(row);
  if ($('#fkskip')) $('#fkskip').onclick = () => { fqSkip(); _fkNext(); };
  $('#fknot').onclick = _fkNotThis;
}
async function _fkNotThis() {
  const s = P.site, r = P.plan, st = $('#fitst');
  if (!S.db) { if (st) st.textContent = 'The page is not connected to its server; nothing was recorded.'; return; }
  const id = `${s.id}.${r.id}`;
  const fromQueue = _fkQueued(), btns = ['#fknot', '#fkbnot'].map(q => $(q)).filter(Boolean);
  btns.forEach(x => { x.disabled = true; }); if (st) st.textContent = 'Recording…'; if ($('#fkst')) $('#fkst').textContent = 'Recording…';
  try { await S.db.doc(`notthis/${id}`).set({ site: s.id, plan: r.id, title: r.title || '', at: new Date().toISOString() }); }
  catch (e) { if (st) st.textContent = `Could not record it (${e.message}).`; if ($('#fkst')) $('#fkst').textContent = st ? st.textContent : ''; btns.forEach(x => { x.disabled = false; }); return; }
  _fkNotSet.add(id); lsSet('aw.notThis.last', { id, title: r.title || '' });
  if (typeof FQ !== 'undefined') { FQ.loaded = false; await fqLoad(); }
  if (fromQueue && fqPending()[0]) { endFit(false); await fqPlace(); return; }
  endFit(false); startFit(s);
}
function _fkNext() {
  if (fqPending()[0]) { endFit(false); fqPlace(); }
  else endFit();
}

const _fkNotSet = new Set();
(async () => {
  try { const r = await fetch('api/db/notthis'); if (r.ok) for (const d of (await r.json()).docs || []) _fkNotSet.add(d.id); } catch {}
})();
const _fkPending = fqPending;
fqPending = function () { return _fkPending().filter(e => !(e.best && _fkNotSet.has(`${e.site}.${e.best.plan}`))); };
const _fkPatch = fqPatch;
fqPatch = function () {
  _fkPatch();
  const last = lsGet('aw.notThis.last', null), card = document.getElementById('fqcard');
  if (!last || !card || !_fkNotSet.has(last.id) || $('#fknotundo')) return;
  const b = document.createElement('button'); b.id = 'fknotundo';
  b.textContent = `Undo "not this" (${(last.title || last.id).slice(0, 40)})`;
  b.onclick = async () => {
    b.disabled = true;
    try { await S.db.doc(`notthis/${last.id}`).delete(); } catch { b.disabled = false; return; }
    _fkNotSet.delete(last.id); lsSet('aw.notThis.last', null);
    FQ.loaded = false; await fqLoad();
  };
  (card.querySelector('.tools') || card).appendChild(b);
};
const _fkPlanMatches = planMatches;
planMatches = function () {
  const out = _fkPlanMatches();
  return P.site ? out.filter(r => !_fkNotSet.has(`${P.site.id}.${r.id}`)) : out;
};

const _fkRenderFit = renderFit;
renderFit = function () {
  const out = _fkRenderFit();
  _fkTools();
  _fkHint();
  return out;
};

addEventListener('keydown', e => {
  if (!P.placed || !(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== 'z' || e.shiftKey) return;
  if (e.target.closest && e.target.closest('input, textarea')) return;
  e.preventDefault(); _fkUndo();
});

function _fkScheduleApply() {
  if (_fkRaf) return;
  _fkRaf = requestAnimationFrame(() => {
    _fkRaf = 0;
    if (P.placed && P.anchor) { _fkRefit(); _fkHint(); }
  });
}

function _fkOnWheel(e) {
  if (!P.placed || !P.active || !P.plan || !P.img || !P.anchor) return;
  if (!e.shiftKey && !e.altKey) return;
  e.preventDefault(); e.stopPropagation();
  const dy = e.deltaY || e.deltaX;
  if (!dy) return;
  if (performance.now() - _fkWheelAt > 600) _fkPush(false);
  _fkWheelAt = performance.now();
  if (P.pairs.length <= 5) _fkAbsorb();
  if (e.altKey) P.anchor.rot -= dy * 0.01;
  else P.anchor.mpx *= Math.exp(-dy * 0.0015);
  _fkReemitLive();
  _fkScheduleApply();
}
function _fkOnDown(e) {
  if (e.button !== 0 || !P.placed || !P.active || !P.plan || !P.img || !P.anchor) return;
  if (e.target.closest('.maplibregl-marker')) return;
  const r = map.getCanvas().getBoundingClientRect();
  if (!_fkInside(e.clientX - r.left, e.clientY - r.top)) return;
  map.dragPan.disable();
  const u = map.unproject([e.clientX - r.left, e.clientY - r.top]);
  _fkDrag = { x: e.clientX - r.left, y: e.clientY - r.top,
              ll: [u.lng, u.lat], lon: P.anchor.lon, lat: P.anchor.lat, moved: false };
  addEventListener('mousemove', _fkOnMove);
  addEventListener('mouseup', _fkOnUp);
  map.getCanvas().style.cursor = 'grabbing';
}
function _fkOnMove(e) {
  if (!_fkDrag || !P.placed || !P.anchor) return;
  const r = map.getCanvas().getBoundingClientRect();
  const x = e.clientX - r.left, y = e.clientY - r.top;
  if (!_fkDrag.moved) {
    if (Math.hypot(x - _fkDrag.x, y - _fkDrag.y) < 4) return;
    _fkDrag.moved = true;
    if (P.pending) P.pending = null;
    P.anchor.lon = _fkDrag.lon; P.anchor.lat = _fkDrag.lat; _fkPush(false);
  }
  const u = map.unproject([x, y]);
  const a = merc(_fkDrag.ll), b = merc([u.lng, u.lat]), h = merc([_fkDrag.lon, _fkDrag.lat]);
  [P.anchor.lon, P.anchor.lat] = unmerc([h[0] + b[0] - a[0], h[1] + b[1] - a[1]]);
  _fkReemitLive();
  _fkScheduleApply();
}
function _fkOnUp() {
  _fkDragStop();
}
function _fkDragStop() {
  if (_fkDrag) { _fkDrag = null; map.dragPan.enable(); }
  removeEventListener('mousemove', _fkOnMove);
  removeEventListener('mouseup', _fkOnUp);
  map.getCanvas().style.cursor = '';
}
function _fkHover(e) {
  if (!P.placed || _fkDrag || !P.anchor) return;
  const r = map.getCanvas().getBoundingClientRect();
  map.getCanvas().style.cursor = _fkInside(e.clientX - r.left, e.clientY - r.top) ? 'move' : '';
}

function _fkActivate() {
  if (!P.active || !P.site || !P.plan || !P.img) return;
  if (typeof FQ === 'undefined') return;
  const e = FQ.entries.find(x => x && x.site === P.site.id && x.best && x.best.plan === P.plan.id && x.propose);
  if (!e) return;
  const s = _fkFrameScale();
  if (!s) return;
  const pr = e.propose, c = (pr.pairs || [])[pr.pairs.length - 1];
  if (!c || pr.scale_m_px == null) return;
  P.placed = true;
  P.anchor = { u0: c[0] * s, v0: c[1] * s, lon: c[2], lat: c[3],
               mpx: pr.scale_m_px / s, rot: pr.rot_deg || 0 };
  P.anchorStack = [];
  const site = P.site;
  const cs = site.corners && site.corners.length ? site.corners : [[site.lon, site.lat]];
  const ws = cs.map(c => c[0]), ns = cs.map(c => c[1]);
  _fkSpace(true);
  const pad = narrow() ? { top: innerHeight * 0.26 + 16, right: 20, bottom: innerHeight * 0.5, left: 20 }
                       : { left: 390, top: 20, right: 330, bottom: 20 };
  map.setPadding({ top: 0, right: 0, bottom: 0, left: 0 });
  map.fitBounds([[Math.min(...ws), Math.min(...ns)], [Math.max(...ws), Math.max(...ns)]],
                { padding: pad, duration: 900, essential: true });
  if (map.getLayer('dep-' + site.id)) map.setLayoutProperty('dep-' + site.id, 'visibility', 'none');
  P.pairs = []; P.pending = null; P.marks.forEach(m => m.remove()); P.marks = []; P.hist = [];
  for (const p of _fkReemit(P.anchor)) { P.pairs.push(p); addPairMarker(p); }
  _fkLastN = P.pairs.length;
  _fkStyleMarks();
  _fkSetGestures(false);
  refit();
}

openPlan = async function (r) {
  _fkDeactivate();
  const out = await _fkOpenPlan(r);
  _fkActivate();
  return out;
};

endFit = function (keepSite) {
  const wasPlaced = !!P.placed;
  const site = P.site;
  const out = _fkEndFit(keepSite);
  if (wasPlaced && site) applyDep(site);
  _fkDeactivate();
  return out;
};

refit = function () {
  const out = _fkRefit();
  if (P.placed && P.anchor) {
    if (P.pairs.length !== _fkLastN) { _fkSync(); _fkRefit(); }
    _fkHint();
  }
  return out;
};

const _fkContainer = map.getCanvasContainer();
_fkContainer.addEventListener('wheel', _fkOnWheel, { passive: false, capture: true });
_fkContainer.addEventListener('mousedown', _fkOnDown, { capture: true });
_fkContainer.addEventListener('mousemove', _fkHover);

const _fkStyle = document.createElement('style');
_fkStyle.textContent = `
  #fitbig { display: none; }
  body.placing #body .step, body.placing #body .tools, body.placing #body p.fit:not(.source) { display: none; }
  #fkbar { position: fixed; top: 12px; left: 400px; right: 60px; z-index: 30; background: var(--sheet); border: 1.5px solid var(--ink);
    box-shadow: 0 2px 10px rgba(43,39,36,.18); font: 600 12px var(--label); letter-spacing: .02em; color: var(--ink); }
  #fkbar .fkrow { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; padding: 7px 10px; }
  #fkbar .grp { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
  #fkbar .grp b { text-transform: uppercase; letter-spacing: .08em; font-size: 11px; }
  #fkbar .how { font: italic 12.5px var(--title); color: var(--ink-2); }
  #fkbar .grp.map { color: var(--ink-2); }
  #fkbar .sp { flex: 1; }
  #fkbar .grp.acts { gap: 6px; margin-left: auto; }
  #fkbar .grp.acts button { font-size: 11.5px; padding: 4px 9px; min-width: 0; line-height: normal; }
  #fkbar kbd { font: 600 10.5px var(--label); border: 1px solid var(--rule, #bbb); border-bottom-width: 2px; border-radius: 3px; padding: 1px 5px; background: var(--paper, #fff); color: var(--ink-2); }
  #fkbar button { font: 600 11.5px var(--label); text-transform: uppercase; letter-spacing: .06em; background: var(--sheet); color: var(--ink);
    border: 1px solid var(--ink); padding: 4px 9px; cursor: pointer; }
  #fkbar .grp button { min-width: 26px; padding: 3px 6px; font-size: 14px; line-height: 1; }
  #fkbar button:hover:not(:disabled) { background: var(--paper-2, #eee); }
  #fkbar button:disabled { opacity: .4; cursor: default; }
  #fkbar button.primary { background: var(--ink); color: var(--sheet); }
  #fkbar button[hidden] { display: none; }
  #fkbar .fkread { display: flex; gap: 14px; justify-content: space-between; border-top: 1px solid var(--rule, #ccc); padding: 5px 10px;
    font: 13px var(--title); font-style: italic; text-transform: none; letter-spacing: 0; color: var(--ink-2); }
  #fkbar .fkread b { font-style: normal; color: var(--ink); }
  #fkbar .fkread .bad { color: var(--survey); font-weight: 700; font-style: normal; }
  #fkst { white-space: nowrap; }
  .gpin.fk-handle { width: 9px; height: 9px; border-radius: 0; background: var(--sheet, #fff); border: 1.5px solid var(--survey); }
  #body p.fit span.bad { color: var(--survey); font-weight: 700; }
  body.placing #fitbig { display: inline-block; }
  body.placing .fitpane:not(.big) { top: auto; left: auto; right: 12px; bottom: 36px; width: 300px; height: 240px; }
  body.placing .fitpane.min:not(.big) { height: auto; }
  body.placing .fitpane:not(.big) .fit-tools { display: none; }
  body.placing #body .seg, body.placing #body ol.pairs, body.placing #fother { display: none; }
  @media (max-width: 760px) {
    #fkbar { top: auto; bottom: 8px; left: 8px; right: 8px; }
    #fkbar .grp.map, #fkbar kbd { display: none; }
    body.placing .fitpane:not(.big) { top: 8px; left: 8px; right: auto; bottom: auto; width: 46vw; height: 26vh; }
  }`;
document.head.appendChild(_fkStyle);
const _fkBig = document.createElement('button');
_fkBig.id = 'fitbig';
_fkBig.textContent = 'Bigger';
$('#fitmin').before(_fkBig);
_fkBig.onclick = () => {
  const big = $('#fitpane').classList.toggle('big');
  _fkBig.textContent = big ? 'Smaller' : 'Bigger';
  if (P.img) { cvSize(); fitView(); drawPlan(); }
};

function _fkSpace(on) {
  document.body.classList.toggle('placing', on);
  $('#fitpane').classList.remove('big');
  _fkBig.textContent = 'Bigger';
  if (P.img && !$('#fitpane').hidden) { cvSize(); fitView(); drawPlan(); }
}
