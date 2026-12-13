for (const [ev, fn] of [['mousedown', dragStart], ['touchstart', dragStart], ['mousemove', dragAt], ['touchmove', dragAt], ['mouseup', dragEnd], ['touchend', dragEnd]]) map.on(ev, fn);

async function ownerBoot() {
  await loadPlans();
  F.scans = await fetch('data/scans.json').then(r => r.ok ? r.json() : { scans: [] }).then(d => d.scans).catch(() => []);
  F.scans.forEach(sc => F.byName[sc.name] = sc);
  A.areas = await fetch('data/amazon/areas.json').then(r => r.ok ? r.json() : { areas: [] }).then(d => d.areas).catch(() => []);
  A.areas.forEach(a => A.byName[a.name] = a);
}

async function ownerDb(db) {
  try {
    const snap = await db.collection('verdicts').get();
    for (const doc of snap.docs) { const v = doc.data(); if (VERDICT[v.v]) F.verdicts[doc.id] = { scan: v.scan, v: v.v }; }
    Object.keys(F.data).forEach(refreshCands);
  } catch (e) { console.warn('ownerDb:', e); }
  try {
    for (const doc of (await db.collection('marks').get()).docs) A.marks[doc.id] = doc.data();
    for (const doc of (await db.collection('surveyseen').get()).docs) A.seen[doc.id] = doc.data();
    refreshMarks();
  } catch (e) { console.warn('ownerDb:', e); }
}

function planBlock(s) {
  return `<div class="group">
      <p class="section-title">Old plans in books</p>
      <p class="fit">${(P.bySite[s.id] || []).length ? `${P.bySite[s.id].length} old plan${P.bySite[s.id].length === 1 ? '' : 's'} may show this site. ` : ''}Pick a plan from ${P.rows.length} in old books and on Wikimedia Commons and pin it to the ground by clicking matching spots.</p>
      <div class="tools"><button class="primary" id="fitgo">Place an old plan</button></div>
    </div>`;
}

function finderHome() {
  return `
    <p class="lede">Looking for earthworks nobody has recorded: the LiDAR is searched for mounds, rings and walls, each candidate is scored by a local vision model, and checked against what was known in 1914 and what is known today.</p>
    ${F.scans.length ? `<ul class="legend-list">${F.scans.map(sc => `
      <li><button class="entry" data-scan="${esc(sc.name)}">
        <span class="swatch hatch"></span>
        <span><span class="name">${esc(sc.label)}</span><span class="desc">${sc.size_km[0]} × ${sc.size_km[1]} km of LiDAR searched; ${sc.n_shown} strongest of ${sc.n_total} candidates to review${reviewedCount(sc.name) ? `, ${reviewedCount(sc.name)} reviewed` : ''}.</span></span>
      </button></li>`).join('')}</ul>`
    : `<p class="status">No search exported yet. The Finder is being rebuilt: a test set of known sites first, then mound and ring detectors, a re-ranking model, and the 1914 Archeological Atlas of Ohio as evidence.</p>`}
    ${A.areas.length ? `<p class="group-title">Amazon forest LiDAR, by eye</p><ul class="legend-list">${A.areas.map(a => `
      <li><button class="entry" data-area="${esc(a.name)}">
        <span class="swatch hatch"></span>
        <span><span class="name">${esc(a.label)}</span><span class="desc">${a.surveys.length} surveys, ${Math.round(a.surveys.reduce((t, v) => t + v.km2, 0))} km² under forest; ${areaSeen(a)} looked at, ${areaMarks(a.name).length} marked.</span></span>
      </button></li>`).join('')}</ul>` : ''}
    <div class="about">
      <p><b>Known</b>: listed today (Wikidata, OpenStreetMap, place names). <b>Lost</b>: marked in the 1914 atlas, in no modern public list. <b>New</b>: no record anywhere.</p>
      <p>Candidates stay on this Mac; they are never pushed to GitHub.</p>
    </div>`;
}

const STEP = { fine: { m: 2, r: 0.25, s: 0.005 }, coarse: { m: 10, r: 1, s: 0.02 } };
function alignBlock(p, a, title) {
  if (PUBLIC) return '';
  const moved = a && (a.dx || a.dy || a.rot || a.scale !== 1), st = STEP[S.alignStep];
  return `<details class="align" ${moved || (S.drag && S.drag.p === p) ? 'open' : ''}>
        <summary>${title}</summary>
        <div style="display:grid;gap:9px;margin-top:9px">
          <div class="seg" role="group" aria-label="Step size">
            <button data-${p}step="fine" aria-pressed="${S.alignStep === 'fine'}">Fine (${STEP.fine.m} m)</button>
            <button data-${p}step="coarse" aria-pressed="${S.alignStep === 'coarse'}">Coarse (${STEP.coarse.m} m)</button>
          </div>
          <div class="row" style="align-items:flex-start;gap:14px">
            <div class="pad" aria-label="Move">
              <span></span><button data-${p}m="0,1" aria-label="Move north">↑</button><span></span>
              <button data-${p}m="-1,0" aria-label="Move west">←</button><span></span><button data-${p}m="1,0" aria-label="Move east">→</button>
              <span></span><button data-${p}m="0,-1" aria-label="Move south">↓</button><span></span>
            </div>
            <div class="tools" style="flex-direction:column">
              <div class="tools"><button data-${p}r="-1" aria-label="Rotate counterclockwise">⟲ ${st.r}°</button><button data-${p}r="1" aria-label="Rotate clockwise">⟳ ${st.r}°</button></div>
              <div class="tools"><button data-${p}s="-1" aria-label="Shrink">− ${+(st.s * 100).toFixed(1)}%</button><button data-${p}s="1" aria-label="Grow">+ ${+(st.s * 100).toFixed(1)}%</button></div>
            </div>
          </div>
          <div class="tools"><button id="${p}drag" aria-pressed="${!!(S.drag && S.drag.p === p)}">${S.drag && S.drag.p === p ? 'Done dragging' : 'Drag it on the map'}</button></div>
          <p class="status" id="${p}alignv">${alignDesc(a)}</p>
          <div class="tools"><button class="primary" id="${p}save">Save position</button><button id="${p}reset">Back to the fit</button></div>
          <p class="status" id="${p}saved"></p>
        </div>
      </details>`;
}
function wireAlign(p, get, set, redraw, docPath, savedMsg) {
  const st = () => STEP[S.alignStep];
  const nudge = fn => { const a = Object.assign({ dx: 0, dy: 0, rot: 0, scale: 1 }, get()); fn(a); set(a); redraw(); $(`#${p}alignv`).textContent = alignDesc(a); $(`#${p}saved`).textContent = ''; };
  $('#body').querySelectorAll(`[data-${p}m]`).forEach(b => b.onclick = () => nudge(a => { const [x, y] = b.dataset[`${p}m`].split(',').map(Number); a.dx = +(a.dx + x * st().m).toFixed(1); a.dy = +(a.dy + y * st().m).toFixed(1); }));
  $('#body').querySelectorAll(`[data-${p}r]`).forEach(b => b.onclick = () => nudge(a => { a.rot = +(a.rot + Number(b.dataset[`${p}r`]) * st().r).toFixed(2); }));
  $('#body').querySelectorAll(`[data-${p}s]`).forEach(b => b.onclick = () => nudge(a => { a.scale = +(a.scale * (1 + Number(b.dataset[`${p}s`]) * st().s)).toFixed(4); }));
  $('#body').querySelectorAll(`[data-${p}step]`).forEach(b => b.onclick = () => { S.alignStep = b.dataset[`${p}step`]; lsSet('aw.alignStep', S.alignStep); renderSite(S.byId[S.sel]); });
  $(`#${p}reset`).onclick = () => nudge(a => Object.assign(a, { dx: 0, dy: 0, rot: 0, scale: 1 }));
  $(`#${p}drag`).onclick = () => { if (S.drag && S.drag.p === p) stopDrag(); else startDrag(p, get, set, redraw); renderSite(S.byId[S.sel]); };
  $(`#${p}save`).onclick = async () => {
    const a = Object.assign({ dx: 0, dy: 0, rot: 0, scale: 1 }, get());
    $(`#${p}saved`).textContent = 'Saving…';
    try { await S.db.doc(docPath).set({ dx: a.dx, dy: a.dy, rot: a.rot, scale: a.scale, savedAt: new Date().toISOString() }); $(`#${p}saved`).textContent = savedMsg; }
    catch (e) { $(`#${p}saved`).textContent = `Could not save (${e && e.code || 'error'}). Try again in a moment.`; }
  };
  if (!S.db) { $(`#${p}save`).disabled = true; $(`#${p}saved`).textContent = 'Saving needs the Resurface server. Changes last until you reload.'; }
}
function startDrag(p, get, set, redraw) {
  stopDrag();
  S.drag = { p, get, set, redraw, from: null };
  map.dragPan.disable(); map.touchZoomRotate.disableRotation(); map.getCanvas().style.cursor = 'move';
}
function stopDrag() { if (!S.drag) return; S.drag = null; map.dragPan.enable(); if (!narrow()) map.touchZoomRotate.enableRotation(); map.getCanvas().style.cursor = ''; }
function dragAt(e) {
  if (!S.drag || !S.drag.from) return;
  const s = S.byId[S.sel], [x0, y0] = merc([S.drag.from.lng, S.drag.from.lat]), [x1, y1] = merc([e.lngLat.lng, e.lngLat.lat]);
  const k = Math.cos(s.lat * Math.PI / 180), a = S.drag.start;
  const b = Object.assign({}, a, { dx: +(a.dx + (x1 - x0) * k).toFixed(1), dy: +(a.dy + (y1 - y0) * k).toFixed(1) });
  S.drag.set(b); S.drag.redraw();
  const v = $(`#${S.drag.p}alignv`); if (v) v.textContent = alignDesc(b);
}
function dragStart(e) {
  if (!S.drag || (e.originalEvent.touches && e.originalEvent.touches.length > 1)) return;
  e.preventDefault();
  S.drag.from = e.lngLat; S.drag.start = Object.assign({ dx: 0, dy: 0, rot: 0, scale: 1 }, S.drag.get());
}
function dragEnd() { if (S.drag && S.drag.from) { S.drag.from = null; const v = $(`#${S.drag.p}saved`); if (v) v.textContent = ''; } }

function alignDesc(a) {
  if (!a || (!a.dx && !a.dy && !a.rot && a.scale === 1)) return 'Showing the fit.';
  const dir = (v, p, n) => v ? `${Math.abs(v)} m ${v > 0 ? p : n}` : null;
  return 'Moved from the fit: ' + [dir(a.dx, 'east', 'west'), dir(a.dy, 'north', 'south'), a.rot ? `${a.rot > 0 ? '+' : ''}${a.rot}°` : null, a.scale !== 1 ? `${((a.scale - 1) * 100).toFixed(1)}% size` : null].filter(Boolean).join(', ') + '.';
}

Object.assign(P, { site: null, plan: null, img: null, crop: null, pairs: [], pending: null,
  view: { x: 0, y: 0, k: 1 }, cropMode: false, cropA: null, marks: [], q: '', inkUrl: null, ink: null, op: 0.85, fit: null, model: 'plan' });
function planKey(r) { return r.sites.length ? r.id + '.' + r.sites[0] : r.id; }
async function loadPlans() {
  try {
    const d = await fetch('data/plans.json').then(r => r.json());
    P.rows = d.rows.map(a => Object.fromEntries(d.cols.map((c, i) => [c, a[i]])));
    for (const r of P.rows) { P.byId[planKey(r)] = r; for (const sid of r.sites) (P.bySite[sid] ||= []).push(r); }
  } catch {}
}
function startFit(s) {
  if (B.open) closeBlock();
  Object.assign(P, { active: true, site: s, plan: null, img: null, pairs: [], pending: null, cropMode: false, cropA: null, q: '', inkUrl: null, fit: null });
  renderFit();
}
function endFit(keepSite = true) {
  P.marks.forEach(m => m.remove()); P.marks = [];
  if (map.getLayer('fit-prev')) map.removeLayer('fit-prev');
  if (map.getSource('fit-prev')) map.removeSource('fit-prev');
  $('#fitpane').hidden = true;
  const s = P.site; P.active = false; P.plan = null; P.img = null;
  if (keepSite && s) { renderSite(s); if (!narrow()) map.easeTo({ center: [s.lon, s.lat], padding: { left: 390, top: 20, right: 20, bottom: 20 }, duration: 900 }); }
}
function planLine(r) { return `${esc(r.title || 'Untitled plan')}<small>${esc([r.book, r.label].filter(Boolean).join(' · '))}</small>`; }
function planMatches() {
  const q = P.q.trim().toLowerCase(), mine = P.bySite[P.site.id] || [];
  if (!q) return mine;
  const out = [];
  for (const r of P.rows) if (`${r.title} ${r.book} ${r.label}`.toLowerCase().includes(q)) { out.push(r); if (out.length >= 60) break; }
  return out;
}
function renderFit() {
  const s = P.site;
  if (!P.plan) {
    const list = planMatches();
    $('#body').innerHTML = `
      <button class="back" id="fitback">← ${esc(s.name)}</button>
      <div><h2 class="site-title">Place an old plan</h2><p class="site-aka">${esc(s.name)}</p></div>
      <p class="fit">The plans come from eight books of 1848 to 1914 (Squier &amp; Davis, Lapham, Whittlesey, Squier, Thomas, Fowke, Allcroft, Mills). Pick one; it opens beside the map.</p>
      <div class="search"><input id="fq" type="search" placeholder="Search ${P.rows.length} plans by title or book" value="${esc(P.q)}" aria-label="Search plans"></div>
      ${list.length ? `<p class="group-title">${P.q ? 'Plans matching your search' : 'May show this site'} <span>${list.length}</span></p>
      <ul class="plans">${list.map(r => `<li><button data-plan="${esc(planKey(r))}">${planLine(r)}</button></li>`).join('')}</ul>`
      : `<p class="status">${P.q ? 'No plan matches.' : 'None of the plans is matched to this site by name. Search for its name, county or the book.'}</p>`}`;
    $('#fitback').onclick = () => endFit();
    const q = $('#fq');
    q.oninput = () => { P.q = q.value; const pos = q.selectionStart; renderFit(); const n = $('#fq'); n.focus(); n.setSelectionRange(pos, pos); };
    $('#body').querySelectorAll('[data-plan]').forEach(b => b.onclick = () => openPlan(P.byId[b.dataset.plan]));
    return;
  }
  const f = P.fit, n = P.pairs.length;
  const step = P.cropMode ? 'Click two opposite corners of the plan drawing on the page.'
    : P.pending ? `Point ${n + 1}: now click the same spot on the map.`
    : !n && P.img && P.crop[0] === 0 && P.crop[1] === 0 && P.crop[2] === P.img.naturalWidth ? 'First, press “Crop to the plan” under the page and click two corners around the drawing, so the page title and border stay off the map. Then click a spot on the plan you can also find on the LiDAR.'
    : n < need() ? `Point ${n + 1} of at least ${need()}: click a spot on the picture you can also find on the LiDAR: a wall corner, a gateway, a mound, a stream bend.${P.model === 'view' ? ' For a view, spread the points out and keep them on the ground (not on tower tops).' : ''}`
    : 'Add more points to check the fit, drag a red marker on the map to correct it, or save.';
  $('#body').innerHTML = `
    <button class="back" id="fitback">← ${esc(s.name)}</button>
    <div><h2 class="site-title">${esc(P.plan.title || 'Old plan')}</h2><p class="site-aka">${esc([P.plan.book, P.plan.label].filter(Boolean).join(' · '))}</p></div>
    <div class="seg" role="group" aria-label="How the picture was drawn">
      <button id="m-plan" aria-pressed="${P.model === 'plan'}">Plan, drawn from above</button>
      <button id="m-view" aria-pressed="${P.model === 'view'}">View, drawn at an angle</button>
    </div>
    <p class="step">${step}</p>
    ${n ? `<ol class="pairs">${P.pairs.map((p, i) => `<li>${f ? `<span class="${f.resid[i] > 15 ? 'bad' : ''}">off by ${f.resid[i].toFixed(1)} m</span>` : 'pinned'}</li>`).join('')}</ol>` : ''}
    ${f ? `<p class="fit">${P.model === 'view' ? `Perspective fit through ${n} points${n > 4 ? `; all within ${Math.ceil(Math.max(...f.resid))} m` : '; four points always fit exactly, a fifth shows whether the view is true'}.` : `Scale ${f.mpx.toFixed(2)} m per page pixel, turned ${f.rot > 0 ? '+' : ''}${f.rot.toFixed(1)}°. ${n >= 3 ? `With ${n} points one rotation and scale fits all within ${Math.ceil(Math.max(...f.resid))} m.` : 'Two points always fit exactly; a third shows whether the plan is true.'}`}</p>
    <div class="row"><label for="fop">Opacity</label><input id="fop" type="range" min="0" max="100" value="${Math.round(P.op * 100)}"><span class="val" id="fopv">${Math.round(P.op * 100)}%</span></div>` : ''}
    <div class="tools">
      <button id="fundo" ${n || P.pending ? '' : 'disabled'}>Undo point</button>
      <button id="fclear" ${n ? '' : 'disabled'}>Clear</button>
      <button id="fother">Another plan</button>
    </div>
    <div class="tools"><button class="primary" id="fsave" ${n >= need() + 1 ? '' : 'disabled'}>Save on the map</button><button id="fcancel">Cancel</button></div>
    <p class="status" id="fitst">${n < need() + 1 ? `Saving needs at least ${need() + 1} points.` : ''}</p>
    <p class="source">${P.plan.ia ? `${esc(P.plan.cite)}${P.plan.cite ? '. ' : ''}Scan: Internet Archive ${esc(P.plan.ia)}.` : `Wikimedia Commons, ${esc(P.plan.cite)}`}</p>`;
  $('#fitback').onclick = () => endFit();
  $('#fcancel').onclick = () => endFit();
  $('#fother').onclick = () => { endFit(false); startFit(s); };
  $('#fundo').onclick = () => { if (P.pending) P.pending = null; else { P.pairs.pop(); P.marks.pop()?.remove(); } refit(); };
  $('#fclear').onclick = () => { P.pairs = []; P.pending = null; P.marks.forEach(m => m.remove()); P.marks = []; refit(); };
  $('#fsave').onclick = saveFit;
  $('#m-plan').onclick = () => { P.model = 'plan'; refit(); };
  $('#m-view').onclick = () => { P.model = 'view'; refit(); };
  if ($('#fop')) $('#fop').oninput = e => { P.op = e.target.value / 100; $('#fopv').textContent = e.target.value + '%'; if (map.getLayer('fit-prev')) map.setPaintProperty('fit-prev', 'raster-opacity', P.op); };
  $('#fithint').textContent = P.cropMode ? 'Click two corners' : 'Drag to move · scroll to zoom';
}
async function openPlan(r) {
  P.plan = r; renderFit();
  $('#fitpane').hidden = false; $('#fitpane').classList.remove('min');
  $('#fitname').textContent = [r.book, r.label, r.title].filter(Boolean).join(' · ');
  $('#fithint').textContent = 'Loading the page…';
  P.model = r.view ? 'view' : 'plan';
  try { P.img = await loadImage(r.url || `books/${r.ia}/${r.file}`); }
  catch { $('#fithint').textContent = 'Could not load the page scan.'; return; }
  const W = P.img.naturalWidth, H = P.img.naturalHeight, b = r.map_box;
  P.crop = b ? [b[0] * W, b[1] * H, b[2] * W, b[3] * H] : [0, 0, W, H];
  fitView(); makeInk(); renderFit();
  const s = P.site, right = $('#fitpane').getBoundingClientRect().right;
  if (!narrow()) map.easeTo({ center: [s.lon, s.lat], padding: { left: right + 10, top: 20, right: 20, bottom: 20 }, duration: 900 });
}
function cvSize() { const c = $('#fitcv'), d = devicePixelRatio || 1; c.width = c.clientWidth * d; c.height = c.clientHeight * d; return c; }
function fitView(box = P.crop) {
  const c = cvSize(), w = c.clientWidth, h = c.clientHeight, [x0, y0, x1, y1] = box;
  const k = Math.min(w / (x1 - x0), h / (y1 - y0)) * 0.94;
  P.view = { k, x: (w - (x1 - x0) * k) / 2 - x0 * k, y: (h - (y1 - y0) * k) / 2 - y0 * k };
  drawPlan();
}
function drawPlan() {
  const c = $('#fitcv'); if (!P.img || $('#fitpane').hidden) return;
  if (c.width !== Math.round(c.clientWidth * (devicePixelRatio || 1))) cvSize();
  const g = c.getContext('2d'), d = devicePixelRatio || 1, { x, y, k } = P.view, W = c.clientWidth, H = c.clientHeight;
  g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, W, H);
  g.drawImage(P.img, x, y, P.img.naturalWidth * k, P.img.naturalHeight * k);
  const [x0, y0, x1, y1] = P.crop.map((v, i) => v * k + (i % 2 ? y : x));
  g.fillStyle = 'rgba(243,237,220,0.72)';
  g.fillRect(0, 0, W, y0); g.fillRect(0, y1, W, H - y1); g.fillRect(0, y0, x0, y1 - y0); g.fillRect(x1, y0, W - x1, y1 - y0);
  g.setLineDash([5, 4]); g.strokeStyle = '#2B2724'; g.lineWidth = 1; g.strokeRect(x0, y0, x1 - x0, y1 - y0); g.setLineDash([]);
  const pin = (u, v, label, hollow) => {
    const px = u * k + x, py = v * k + y;
    g.beginPath(); g.arc(px, py, 10, 0, Math.PI * 2);
    g.fillStyle = hollow ? 'rgba(248,244,232,0.9)' : '#CE2E4E'; g.fill(); g.lineWidth = 1.5; g.strokeStyle = '#2B2724'; g.stroke();
    g.beginPath(); g.moveTo(px - 3, py); g.lineTo(px + 3, py); g.moveTo(px, py - 3); g.lineTo(px, py + 3);
    g.fillStyle = hollow ? '#2B2724' : '#fff'; g.font = '700 11px "Archivo Narrow", sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillText(label, px, py + 0.5);
  };
  const skip = P.placed ? 5 : 0;
  P.pairs.forEach((p, i) => { if (i >= skip) pin(p.u, p.v, String(i + 1 - skip), false); });
  if (P.pending) pin(P.pending.u, P.pending.v, String(P.pairs.length + 1 - skip), true);
  if (P.cropMode && P.cropA) { g.fillStyle = '#2B2724'; g.fillRect(P.cropA[0] * k + x - 3, P.cropA[1] * k + y - 3, 6, 6); }
}
function makeInk() {
  const [x0, y0, x1, y1] = P.crop, f = Math.min(1, 2048 / Math.max(x1 - x0, y1 - y0));
  const w = Math.max(1, Math.round((x1 - x0) * f)), h = Math.max(1, Math.round((y1 - y0) * f));
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  const g = c.getContext('2d'); g.drawImage(P.img, x0, y0, x1 - x0, y1 - y0, 0, 0, w, h);
  const im = g.getImageData(0, 0, w, h), a = im.data, hist = new Uint32Array(256), n = w * h;
  for (let i = 0; i < a.length; i += 4) hist[(a[i] * 0.299 + a[i + 1] * 0.587 + a[i + 2] * 0.114) | 0]++;
  const pct = q => { let t = 0; for (let v = 0; v < 256; v++) { t += hist[v]; if (t >= q * n) return v; } return 255; };
  const paper = pct(0.85), ink = pct(0.02), span = Math.max(paper - ink, 1);
  for (let i = 0; i < a.length; i += 4) {
    const gr = a[i] * 0.299 + a[i + 1] * 0.587 + a[i + 2] * 0.114;
    const al = Math.pow(Math.min(1, Math.max(0, (paper - gr) / span * 1.35 - 0.18)), 0.9);
    a[i] = 206; a[i + 1] = 46; a[i + 2] = 78; a[i + 3] = al * 255;
  }
  g.putImageData(im, 0, 0);
  P.ink = { data: a, w, h, f };
  P.inkUrl = c.toDataURL('image/png');
  if (map.getSource('fit-prev')) map.removeLayer('fit-prev'), map.removeSource('fit-prev');
  refit();
}
function simFit(pairs) {
  const W = pairs.map(p => [p.u, -p.v]), Z = pairs.map(p => merc([p.lon, p.lat])), n = pairs.length;
  const wm = [W.reduce((s, w) => s + w[0], 0) / n, W.reduce((s, w) => s + w[1], 0) / n];
  const zm = [Z.reduce((s, z) => s + z[0], 0) / n, Z.reduce((s, z) => s + z[1], 0) / n];
  let nr = 0, ni = 0, d = 0;
  for (let i = 0; i < n; i++) {
    const wr = W[i][0] - wm[0], wi = W[i][1] - wm[1], zr = Z[i][0] - zm[0], zi = Z[i][1] - zm[1];
    nr += zr * wr + zi * wi; ni += zi * wr - zr * wi; d += wr * wr + wi * wi;
  }
  const a = [nr / d, ni / d], b = [zm[0] - (a[0] * wm[0] - a[1] * wm[1]), zm[1] - (a[0] * wm[1] + a[1] * wm[0])];
  const at = (u, v) => [a[0] * u + a[1] * v + b[0], a[1] * u - a[0] * v + b[1]];
  const k = Math.cos(pairs[0].lat * Math.PI / 180);
  const resid = pairs.map((p, i) => { const q = at(p.u, p.v); return Math.hypot(q[0] - Z[i][0], q[1] - Z[i][1]) * k; });
  return { at, resid, mpx: Math.hypot(...a) * k, rot: Math.atan2(a[1], a[0]) * 180 / Math.PI };
}
const need = () => P.model === 'view' ? 4 : 2;
function solve(A, b) {
  const n = A[0].length, M = Array.from({ length: n }, (_, i) => { const r = new Array(n + 1).fill(0);
    for (let k = 0; k < A.length; k++) { for (let j = 0; j < n; j++) r[j] += A[k][i] * A[k][j]; r[n] += A[k][i] * b[k]; } return r; });
  for (let c = 0; c < n; c++) {
    let p = c; for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
    [M[c], M[p]] = [M[p], M[c]];
    for (let r = 0; r < n; r++) if (r !== c) { const t = M[r][c] / M[c][c]; for (let j = c; j <= n; j++) M[r][j] -= t * M[c][j]; }
  }
  return M.map((r, i) => r[n] / r[i]);
}
function inv3(m) {
  const [a, b, c, d, e, f, g, h, i] = m, A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g, det = a * A + b * B + c * C;
  return [A, -(b * i - c * h), b * f - c * e, B, a * i - c * g, -(a * f - c * d), C, -(a * h - b * g), a * e - b * d].map(v => v / det);
}
function homFit(pairs) {
  const Z = pairs.map(p => merc([p.lon, p.lat])), n = pairs.length;
  const norm = pts => { const mx = pts.reduce((s, p) => s + p[0], 0) / n, my = pts.reduce((s, p) => s + p[1], 0) / n;
    const sc = Math.sqrt(pts.reduce((s, p) => s + (p[0] - mx) ** 2 + (p[1] - my) ** 2, 0) / n) || 1; return [mx, my, sc]; };
  const U = pairs.map(p => [p.u, p.v]), [um, vm, us] = norm(U), [xm, ym, xs] = norm(Z);
  const A = [], b = [];
  pairs.forEach((p, i) => {
    const u = (p.u - um) / us, v = (p.v - vm) / us, X = (Z[i][0] - xm) / xs, Y = (Z[i][1] - ym) / xs;
    A.push([u, v, 1, 0, 0, 0, -u * X, -v * X]); b.push(X);
    A.push([0, 0, 0, u, v, 1, -u * Y, -v * Y]); b.push(Y);
  });
  const h = solve(A, b);
  const Hn = [...h, 1], Tu = [1 / us, 0, -um / us, 0, 1 / us, -vm / us, 0, 0, 1], Tzi = [xs, 0, xm, 0, xs, ym, 0, 0, 1];
  const mul = (P, Q) => [0, 1, 2].flatMap(r => [0, 1, 2].map(c => P[r * 3] * Q[c] + P[r * 3 + 1] * Q[3 + c] + P[r * 3 + 2] * Q[6 + c]));
  const H = mul(Tzi, mul(Hn, Tu)), Hi = inv3(H);
  const at = (u, v) => { const w = H[6] * u + H[7] * v + H[8]; return [(H[0] * u + H[1] * v + H[2]) / w, (H[3] * u + H[4] * v + H[5]) / w, w]; };
  const k = Math.cos(pairs[0].lat * Math.PI / 180);
  const resid = pairs.map((p, i) => { const q = at(p.u, p.v); return Math.hypot(q[0] - Z[i][0], q[1] - Z[i][1]) * k; });
  return { at, H, Hi, resid, k };
}
function warpView() {
  const f = P.fit, [x0, y0, x1, y1] = P.crop, s = P.site, c = merc([s.lon, s.lat]), lim = 3000 / f.k;
  const pts = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([u, v]) => f.at(u, v)).filter(q => q[2] > 0);
  if (pts.length < 4) pts.push([c[0] - lim, c[1] - lim], [c[0] + lim, c[1] + lim]);
  const X0 = Math.max(Math.min(...pts.map(q => q[0])), c[0] - lim), X1 = Math.min(Math.max(...pts.map(q => q[0])), c[0] + lim);
  const Y0 = Math.max(Math.min(...pts.map(q => q[1])), c[1] - lim), Y1 = Math.min(Math.max(...pts.map(q => q[1])), c[1] + lim);
  const sc = 1024 / Math.max(X1 - X0, Y1 - Y0), W = Math.max(2, Math.round((X1 - X0) * sc)), Hh = Math.max(2, Math.round((Y1 - Y0) * sc));
  const cv = document.createElement('canvas'); cv.width = W; cv.height = Hh;
  const g = cv.getContext('2d'), out = g.createImageData(W, Hh), o = out.data, { data, w, h, f: kf } = P.ink, Hi = f.Hi;
  for (let j = 0; j < Hh; j++) for (let i = 0; i < W; i++) {
    const X = X0 + (i + 0.5) / sc, Y = Y1 - (j + 0.5) / sc, ww = Hi[6] * X + Hi[7] * Y + Hi[8];
    if (ww === 0) continue;
    const u = (Hi[0] * X + Hi[1] * Y + Hi[2]) / ww, v = (Hi[3] * X + Hi[4] * Y + Hi[5]) / ww;
    if ((f.at(u, v)[2] <= 0) || u < x0 || u >= x1 || v < y0 || v >= y1) continue;
    const si = ((Math.min(h - 1, ((v - y0) * kf) | 0)) * w + Math.min(w - 1, ((u - x0) * kf) | 0)) * 4, di = (j * W + i) * 4;
    o[di] = data[si]; o[di + 1] = data[si + 1]; o[di + 2] = data[si + 2]; o[di + 3] = data[si + 3];
  }
  g.putImageData(out, 0, 0);
  return { url: cv.toDataURL('image/png'), coordinates: [[X0, Y1], [X1, Y1], [X1, Y0], [X0, Y0]].map(unmerc) };
}
function refit() {
  const view = P.model === 'view';
  P.fit = P.pairs.length >= need() ? (view ? homFit(P.pairs) : simFit(P.pairs)) : null;
  if (P.fit && view && P.ink) {
    const { url, coordinates } = warpView(), src = map.getSource('fit-prev');
    if (src) { map.removeLayer('fit-prev'); map.removeSource('fit-prev'); }
    map.addSource('fit-prev', { type: 'image', url, coordinates });
    map.addLayer({ id: 'fit-prev', type: 'raster', source: 'fit-prev', paint: { 'raster-opacity': P.op, 'raster-fade-duration': 0 } });
    P.viewPrev = true;
  } else if (P.fit && P.inkUrl) {
    if (P.viewPrev && map.getSource('fit-prev')) { map.removeLayer('fit-prev'); map.removeSource('fit-prev'); }
    P.viewPrev = false;
    const [x0, y0, x1, y1] = P.crop;
    const coordinates = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([u, v]) => unmerc(P.fit.at(u, v)));
    const src = map.getSource('fit-prev');
    if (!src) {
      map.addSource('fit-prev', { type: 'image', url: P.inkUrl, coordinates });
      map.addLayer({ id: 'fit-prev', type: 'raster', source: 'fit-prev', paint: { 'raster-opacity': P.op, 'raster-fade-duration': 0 } });
    } else src.setCoordinates(coordinates);
  } else if (map.getLayer('fit-prev')) { map.removeLayer('fit-prev'); map.removeSource('fit-prev'); }
  drawPlan(); renderFit();
}
function addPairMarker(p) {
  const el = document.createElement('div'); el.className = 'gpin'; el.textContent = P.pairs.length;
  const m = new maplibregl.Marker({ element: el, draggable: true, subpixelPositioning: true }).setLngLat([p.lon, p.lat]).addTo(map);
  m.on('dragend', () => { const ll = m.getLngLat(); p.lon = ll.lng; p.lat = ll.lat; refit(); });
  P.marks.push(m);
}
map.on('click', e => {
  if (!P.active || !P.plan || !P.img) return;
  if (!P.pending) { const st = $('#fitst'); if (st) st.textContent = 'Click the spot on the plan first, then the same spot here.'; return; }
  const p = { u: P.pending.u, v: P.pending.v, lon: e.lngLat.lng, lat: e.lngLat.lat };
  P.pairs.push(p); P.pending = null; addPairMarker(p);
  if (narrow()) $('#fitpane').classList.remove('min');
  refit();
});
(() => {
  const c = $('#fitcv'); let down = null;
  const toPage = (ev) => { const r = c.getBoundingClientRect(); return [(ev.clientX - r.left - P.view.x) / P.view.k, (ev.clientY - r.top - P.view.y) / P.view.k]; };
  c.addEventListener('pointerdown', ev => { down = { x: ev.clientX, y: ev.clientY, vx: P.view.x, vy: P.view.y, moved: false }; c.setPointerCapture(ev.pointerId); });
  c.addEventListener('pointermove', ev => {
    if (!down) return;
    const dx = ev.clientX - down.x, dy = ev.clientY - down.y;
    if (Math.hypot(dx, dy) > 4) down.moved = true;
    if (down.moved) { P.view.x = down.vx + dx; P.view.y = down.vy + dy; drawPlan(); }
  });
  c.addEventListener('pointerup', ev => {
    const d = down; down = null;
    if (!d || d.moved || !P.img) return;
    const [u, v] = toPage(ev);
    if (u < 0 || v < 0 || u > P.img.naturalWidth || v > P.img.naturalHeight) return;
    if (P.cropMode) {
      if (!P.cropA) { P.cropA = [u, v]; drawPlan(); return; }
      P.crop = [Math.min(u, P.cropA[0]), Math.min(v, P.cropA[1]), Math.max(u, P.cropA[0]), Math.max(v, P.cropA[1])];
      P.cropMode = false; P.cropA = null; $('#fcrop').setAttribute('aria-pressed', 'false');
      fitView(); makeInk(); return;
    }
    P.pending = { u, v };
    if (narrow()) $('#fitpane').classList.add('min');
    drawPlan(); renderFit();
  });
  const zoom = (f, mx, my) => { const v = P.view, k = v.k * f; v.x = mx - (mx - v.x) * f; v.y = my - (my - v.y) * f; v.k = k; drawPlan(); };
  c.addEventListener('wheel', ev => { ev.preventDefault(); const r = c.getBoundingClientRect(); zoom(Math.exp(-ev.deltaY * 0.0015), ev.clientX - r.left, ev.clientY - r.top); }, { passive: false });
  $('#fz-in').onclick = () => zoom(1.4, c.clientWidth / 2, c.clientHeight / 2);
  $('#fz-out').onclick = () => zoom(1 / 1.4, c.clientWidth / 2, c.clientHeight / 2);
  $('#fz-all').onclick = () => P.img && fitView([0, 0, P.img.naturalWidth, P.img.naturalHeight]);
  $('#fcrop').onclick = () => { P.cropMode = !P.cropMode; P.cropA = null; $('#fcrop').setAttribute('aria-pressed', String(P.cropMode)); if (P.img && P.cropMode) fitView([0, 0, P.img.naturalWidth, P.img.naturalHeight]); renderFit(); };
  $('#fitmin').onclick = () => { const p = $('#fitpane'); p.classList.toggle('min'); $('#fitmin').textContent = p.classList.contains('min') ? 'Show plan' : 'Hide plan'; drawPlan(); };
  addEventListener('resize', () => { if (P.img && !$('#fitpane').hidden) { cvSize(); drawPlan(); } });
  addEventListener('keydown', ev => { if (ev.key === 'Escape' && P.active && P.pending) { P.pending = null; drawPlan(); renderFit(); } });
})();
async function saveFit() {
  const s = P.site, r = P.plan, st = $('#fitst');
  if (!S.db || P.pairs.length < need() + 1) return;
  const at = new Date().toISOString(), id = `${s.id}.${r.id}`;
  const doc = { site: s.id, plan: r.id, ia: r.ia, file: r.file, crop: P.crop.map(v => Math.round(v)), model: P.model === 'view' ? 'homography' : 'similarity',
    src: r.ia ? 'book' : 'commons', url: r.url || null, ref: r.ref || null, size: [P.img.naturalWidth, P.img.naturalHeight],
    pairs: P.pairs.map(p => [Math.round(p.u * 10) / 10, Math.round(p.v * 10) / 10, +p.lon.toFixed(7), +p.lat.toFixed(7)]),
    label: r.label, title: r.title, book: r.book, cite: r.cite, at };
  st.textContent = 'Saving…'; $('#fsave').disabled = true;
  try { await S.db.doc(`platefits/${id}`).set(doc); }
  catch (e) { st.textContent = `Could not save (${e && e.code || 'error'}).`; $('#fsave').disabled = false; return; }
  st.textContent = 'Saved. Making the overlay (a few seconds)…';
  for (let i = 0; i < 60; i++) {
    await new Promise(res => setTimeout(res, 1500));
    try {
      const d = await fetch(`data/sites/${s.id}/depictions.json?t=${Date.now()}`).then(x => x.json());
      const e = (d.depictions || []).find(x => (x.kind === 'plan' || x.kind === 'view') && x.fit && x.fit.at === at);
      if (e) {
        S.dep[s.id] = d.depictions; S.depSel[s.id] = e.file; lsSet('aw.depSel', S.depSel);
        const prevOverlays = s.overlays;
        for (let j = 0; j < 8; j++) {
          try { const e2 = (await fetch(`data/sites.json?t=${Date.now()}`).then(x => x.json())).sites.find(x => x.id === s.id);
                if (e2) for (const k of ['drawings', 'score', 'oldest', 'overlays']) s[k] = e2[k]; } catch {}
          if (prevOverlays == null || s.overlays == null || s.overlays > prevOverlays) break;
          await new Promise(res => setTimeout(res, 250));
        }
        const mk = markers.find(k => k.id === s.id); if (mk && mk.el) mk.el.className = `marker ${tierOf(s)}`;
        if (map.getSource(`dep-${s.id}`)) { map.removeLayer(`dep-${s.id}`); map.removeSource(`dep-${s.id}`); S.depUrl[`dep-${s.id}`] = null; }
        endFit(); applyDep(s); return;
      }
    } catch {}
  }
  st.textContent = 'Saved, but the overlay has not appeared yet. Reload the page in a minute.';
}

const VERDICT = { earthwork: 'Earthwork', natural: 'Natural', modern: 'Modern', unsure: 'Unsure' };
const VCOLOR = ['match', ['get', 'v'], 'earthwork', '#CE2E4E', 'natural', '#6F8F4A', 'modern', '#8A6A88', 'unsure', '#3E9C9C', '#2B2724'];

const reviewedCount = name => Object.values(F.verdicts).filter(v => v.scan === name).length;
function ringCoords(c, r_m = c.r_m, n = 56) {
  const k = 1 / Math.cos(c.lat * Math.PI / 180), [x, y] = merc([c.lon, c.lat]), pts = [];
  for (let i = 0; i <= n; i++) { const t = i / n * 2 * Math.PI; pts.push(unmerc([x + Math.cos(t) * r_m * k, y + Math.sin(t) * r_m * k])); }
  return pts;
}
function candFeatures(name) {
  const d = F.data[name], feats = [];
  for (const c of d.candidates) {
    const v = (F.verdicts[c.id] || {}).v || 'todo';
    feats.push({ type: 'Feature', properties: { id: c.id, v, kind: 'dot' }, geometry: { type: 'Point', coordinates: [c.lon, c.lat] } });
    feats.push({ type: 'Feature', properties: { id: c.id, v, kind: 'ring' }, geometry: { type: 'LineString', coordinates: ringCoords(c) } });
  }
  return { type: 'FeatureCollection', features: feats };
}
function addScanAreas() {
  map.addSource('scan-areas', { type: 'geojson', data: { type: 'FeatureCollection', features: F.scans.map(sc => {
    const [x0, y0, x1, y1] = sc.area;
    return { type: 'Feature', properties: { name: sc.name }, geometry: { type: 'LineString', coordinates: [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]] } };
  }) } });
  map.addLayer({ id: 'scan-areas', type: 'line', source: 'scan-areas', paint: { 'line-color': '#2B2724', 'line-width': 1.2, 'line-dasharray': [4, 3] } });
  for (const sc of F.scans) {
    const el = document.createElement('button');
    el.className = 'marker scan'; el.type = 'button'; el.setAttribute('aria-label', `Open ${sc.label}`);
    el.innerHTML = `<span class="sq"></span><span class="tag">${esc(sc.label)}</span>`;
    el.addEventListener('click', e => { e.stopPropagation(); selectScan(sc.name); });
    const [x0, , , y1] = sc.area;
    markers.push({ el, m: new maplibregl.Marker({ element: el, anchor: 'left', offset: [-6, 0] }).setLngLat([x0, y1]).addTo(map) });
  }
}
async function loadScan(name) {
  if (F.data[name]) return F.data[name];
  const d = await fetch(`data/scan/${name}/candidates.json`).then(r => r.json());
  d.byId = {}; d.candidates.forEach(c => d.byId[c.id] = c);
  F.data[name] = d;
  map.addSource(`cands-${name}`, { type: 'geojson', data: candFeatures(name) });
  map.addLayer({ id: `cand-ring-${name}`, type: 'line', source: `cands-${name}`, minzoom: 12.5,
    filter: ['all', ['==', ['get', 'kind'], 'ring'], ['==', ['get', 'v'], 'todo']],
    paint: { 'line-color': VCOLOR, 'line-width': 1.8, 'line-dasharray': [3, 2] } });
  map.addLayer({ id: `cand-ring-done-${name}`, type: 'line', source: `cands-${name}`, minzoom: 12.5,
    filter: ['all', ['==', ['get', 'kind'], 'ring'], ['!=', ['get', 'v'], 'todo']],
    paint: { 'line-color': VCOLOR, 'line-width': 1.8 } });
  map.addLayer({ id: `cand-dot-${name}`, type: 'circle', source: `cands-${name}`, maxzoom: 12.5, filter: ['==', ['get', 'kind'], 'dot'],
    paint: { 'circle-radius': 4, 'circle-color': ['match', ['get', 'v'], 'todo', '#F8F4E8', VCOLOR], 'circle-stroke-color': '#2B2724', 'circle-stroke-width': 1.2 } });
  for (const id of [`cand-ring-${name}`, `cand-ring-done-${name}`, `cand-dot-${name}`]) {
    map.on('click', id, e => { const f = e.features && e.features[0]; if (f) selectCand(name, f.properties.id); });
    map.on('mouseenter', id, () => map.getCanvas().style.cursor = 'pointer');
    map.on('mouseleave', id, () => map.getCanvas().style.cursor = '');
  }
  return d;
}
function refreshCands(name) { const src = map.getSource(`cands-${name}`); if (src) src.setData(candFeatures(name)); }
function showCrop(name, c) {
  const url = `data/scan/${name}/${c.crop}`;
  const sel = { type: 'FeatureCollection', features: [{ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: ringCoords(c, c.r_m + 12) } }] };
  if (!map.getSource('cand-crop')) {
    map.addSource('cand-crop', { type: 'image', url, coordinates: c.corners });
    map.addLayer({ id: 'cand-crop', type: 'raster', source: 'cand-crop', paint: { 'raster-fade-duration': 0 } }, map.getLayer(`cand-ring-${name}`) ? `cand-ring-${name}` : undefined);
    map.addSource('cand-sel', { type: 'geojson', data: sel });
    map.addLayer({ id: 'cand-sel', type: 'line', source: 'cand-sel', paint: { 'line-color': '#2B2724', 'line-width': 1, 'line-opacity': 0.9 } });
  } else {
    map.getSource('cand-crop').updateImage({ url, coordinates: c.corners });
    map.getSource('cand-sel').setData(sel);
  }
}
async function selectScan(name, candId) {
  const sc = F.byName[name]; if (!sc) return;
  closeBlock(); S.sel = null; syncMarkers(); F.sel = name; A.sel = null;
  const d = await loadScan(name);
  if (candId && d.byId[candId]) return selectCand(name, candId);
  F.cand = null; renderScan(name);
  if (narrow()) sheetOpen(false);
  const [x0, y0, x1, y1] = sc.area;
  map.fitBounds([[x0, y0], [x1, y1]], { padding: narrow() ? sheetPad() : { left: 400, top: 30, right: 30, bottom: 30 }, duration: 3500 });
  try { history.replaceState(null, '', '#scan-' + name); } catch {}
}
function selectCand(name, id) {
  const d = F.data[name], c = d && d.byId[id]; if (!c) return;
  closeBlock(); S.sel = null; syncMarkers(); F.sel = name; F.cand = id;
  showCrop(name, c); renderScan(name);
  const pad = narrow() ? sheetPad() : { left: 390, top: 20, right: 20, bottom: 20 };
  map.flyTo({ center: [c.lon, c.lat], zoom: (narrow() ? 15.3 : 16) - Math.max(0, Math.log2(c.r_m / 60)), duration: 1800, essential: true, padding: pad });
  try { history.replaceState(null, '', `#scan-${name}/${id}`); } catch {}
  const row = $(`.cand[data-c="${id}"]`); if (row) row.scrollIntoView({ block: 'nearest' });
}
function nextCand(name, step = 1, todoOnly = true) {
  const list = F.data[name].candidates, i = list.findIndex(c => c.id === F.cand);
  for (let j = 1; j <= list.length; j++) {
    const c = list[(i + j * step + list.length * 2) % list.length];
    if (!todoOnly || !F.verdicts[c.id]) return selectCand(name, c.id);
  }
}
async function setVerdict(name, id, v) {
  const prev = F.verdicts[id];
  F.verdicts[id] = { scan: name, v }; refreshCands(name); renderScan(name);
  try { await S.db.doc(`verdicts/${id}`).set({ scan: name, v, at: new Date().toISOString() }); $('#vsaved').textContent = 'Saved.'; nextCand(name); }
  catch (e) {
    if (prev) F.verdicts[id] = prev; else delete F.verdicts[id];
    refreshCands(name); renderScan(name);
    $('#vsaved').textContent = e && e.code === 'not_granted' ? 'Saving is off for this view.' : `Could not save (${e && e.code || 'error'}).`;
  }
}
function verdictChip(id) { const v = (F.verdicts[id] || {}).v; return v ? `<span class="chip v-${v}">${VERDICT[v]}</span>` : '<span class="chip todo">To review</span>'; }
function candLine(c) { return `Ring of ${c.r_m} m radius; the crest stands ${c.score_m.toFixed(2)} m above the ground inside and outside it in ${c.sectors} of 8 sectors, on ground that varies by ${c.rough_m.toFixed(2)} m`; }
function renderScan(name) {
  const sc = F.byName[name], d = F.data[name], c = F.cand && d.byId[F.cand];
  const known = sc.known.map(k => {
    const hit = d.candidates.filter(x => x.known === k.name).sort((a, b) => a.rank - b.rank)[0];
    const chip = !k.expected ? '<span class="chip">Control</span>' : hit ? `<button class="chip found" data-c="${hit.id}">Found · #${hit.rank}</button>` : '<span class="chip missed">Not in list</span>';
    return `<li><span>${esc(k.name)}</span>${chip}<i>${esc(k.note)}</i></li>`;
  }).join('');
  const list = d.candidates.filter(x => F.filter === 'all' || (F.filter === 'todo' ? !F.verdicts[x.id] : F.verdicts[x.id]));
  const done = reviewedCount(name);
  $('#body').innerHTML = `
    <button class="back" id="back">← All sites</button>
    <div><h2 class="site-title">${esc(sc.label)}</h2><p class="site-aka">${sc.size_km[0]} × ${sc.size_km[1]} km · LiDAR at ${sc.px_m} m · rings ${sc.radii_m[0]}–${sc.radii_m[sc.radii_m.length - 1]} m radius</p></div>
    ${c ? `<div class="card">
      <p class="section-title">Candidate ${c.rank} of ${d.candidates.length}${c.known ? ` · ${esc(c.known)}` : ''}</p>
      <div class="crop"><img src="data/scan/${esc(name)}/${esc(c.crop)}" alt="LiDAR relief around candidate ${c.rank}">
        <svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="${(c.r_m / (2 * Math.max(150, 3 * c.r_m)) * 100).toFixed(2)}" fill="none" stroke="#CE2E4E" stroke-width="0.5" stroke-dasharray="2 1.5"/></svg></div>
      <p class="stats">${candLine(c)}. Signal to noise ${c.snr}.</p>
      <div class="verdicts" role="group" aria-label="Verdict">${Object.entries(VERDICT).map(([k, l], i) => `<button data-v="${k}" aria-pressed="${(F.verdicts[c.id] || {}).v === k}" ${S.db ? '' : 'disabled'} title="Key ${i + 1}">${l}</button>`).join('')}</div>
      <div class="tools"><button id="c-prev">← Previous</button><button id="c-next">Next to review →</button></div>
      <p class="status" id="vsaved">${S.db ? '' : 'Verdicts need the Resurface server.'}</p>
    </div>` : ''}
    <div class="group">
      <p class="section-title">Known works in the area</p>
      <ul class="known">${known}</ul>
    </div>
    <div class="group">
      <p class="section-title">Candidates</p>
      <div class="seg" role="group" aria-label="Show"><button data-f="todo" aria-pressed="${F.filter === 'todo'}">To review (${d.candidates.length - done})</button><button data-f="all" aria-pressed="${F.filter === 'all'}">All (${d.candidates.length})</button></div>
      <ul class="cands">${list.map(x => `<li><button class="cand" data-c="${x.id}" aria-current="${x.id === F.cand}">
        <img src="data/scan/${esc(name)}/${esc(x.crop)}" alt="" loading="lazy">
        <span><b>#${x.rank}${x.known ? ` · ${esc(x.known)}` : ''}</b><small>${x.r_m} m radius · ${x.score_m.toFixed(2)} m · s/n ${x.snr}</small></span>
        ${verdictChip(x.id)}</button></li>`).join('') || '<li class="status">Nothing left in this list.</li>'}</ul>
    </div>
    <div class="about">
      <p>The scan removes the natural slope from the LiDAR and passes rings of ${sc.radii_m.length} sizes over it, each split into 8 sectors. A first pass keeps rings whose crest is convex nearly all the way round; a second pass removes the local tilt and keeps rings whose crest stands above both the ground inside and outside in at least 6 sectors. Roads, buildings and water are masked. Candidates are ordered by that height over the roughness of the ground around them.</p>
      <p>A candidate is a shape, not a find. Meander scars, sinkholes, farm ponds, tracks and old field edges all make rings. The known works above are the check: a ring that the scan cannot find where one is known to exist says how much it misses elsewhere.</p>
      <p>Private: candidates may mark unrecorded sites. Keep this page and its verdicts to yourself.</p>
    </div>`;
  $('#back').onclick = () => { F.sel = null; F.cand = null; renderList(); zoomOut(); try { history.replaceState(null, '', '#'); } catch {} };
  $('#body').querySelectorAll('[data-c]').forEach(b => b.onclick = () => selectCand(name, b.dataset.c));
  $('#body').querySelectorAll('[data-f]').forEach(b => b.onclick = () => { F.filter = b.dataset.f; renderScan(name); });
  if (c) {
    $('#body').querySelectorAll('[data-v]').forEach(b => b.onclick = () => setVerdict(name, c.id, b.dataset.v));
    $('#c-prev').onclick = () => nextCand(name, -1, false);
    $('#c-next').onclick = () => nextCand(name, 1, true);
  }
}
addEventListener('keydown', e => {
  if (A.sel && A.mark && !B.open && !e.target.closest('input, textarea') && !e.metaKey && !e.ctrlKey && !e.altKey) {
    const v = Object.keys(VERDICT)[+e.key - 1];
    if (v && S.db) { e.preventDefault(); setMark(A.mark, { v }); }
    return;
  }
  if (!F.sel || !F.cand || B.open || e.target.closest('input, textarea') || e.metaKey || e.ctrlKey || e.altKey) return;
  const v = Object.keys(VERDICT)[+e.key - 1];
  if (v && S.db) { e.preventDefault(); setVerdict(F.sel, F.cand, v); }
  else if (e.key === 'j') nextCand(F.sel, 1, false);
  else if (e.key === 'k') nextCand(F.sel, -1, false);
});

A.survey = null;
const seenKey = (area, sid) => `${area}.${sid}`;
const areaSeen = a => a.surveys.filter(v => A.seen[seenKey(a.name, v.id)]).length;
const areaMarks = name => Object.entries(A.marks).filter(([, m]) => m.area === name).map(([id, m]) => ({ id, ...m }));
function markFeatures() {
  return { type: 'FeatureCollection', features: Object.entries(A.marks).map(([id, m]) => ({ type: 'Feature',
    properties: { id, v: m.v, sel: id === A.mark ? 1 : 0 }, geometry: { type: 'Point', coordinates: [m.lon, m.lat] } })) };
}
function refreshMarks() { const src = map.getSource('amazon-marks'); if (src) src.setData(markFeatures()); }
function addArea(a) {
  if (map.getSource(`amazon-${a.name}`)) return;
  const [x0, y0, x1, y1] = a.bounds;
  map.addSource(`amazon-${a.name}`, { type: 'raster', tiles: [a.tiles], tileSize: 256, minzoom: a.minzoom, maxzoom: a.maxzoom, bounds: a.bounds,
    attribution: 'LiDAR: Brazilian Forest Service (SFB), via Fischer et al.' });
  map.addLayer({ id: `amazon-${a.name}`, type: 'raster', source: `amazon-${a.name}`, minzoom: a.minzoom - 0.5, paint: { 'raster-fade-duration': 0 } });
  map.addSource(`amazon-${a.name}-surveys`, { type: 'geojson', data: { type: 'FeatureCollection', features: a.surveys.map(v => ({ type: 'Feature',
    properties: { id: v.id }, geometry: { type: 'LineString', coordinates: v.outline } })) } });
  map.addLayer({ id: `amazon-${a.name}-surveys`, type: 'line', source: `amazon-${a.name}-surveys`,
    paint: { 'line-color': ['case', ['==', ['get', 'id'], A.survey || ''], '#CE2E4E', '#2B2724'], 'line-width': ['interpolate', ['linear'], ['zoom'], 9, 1.2, 15, 2], 'line-dasharray': [3, 2] } });
  if (!map.getSource('amazon-marks')) {
    map.addSource('amazon-marks', { type: 'geojson', data: markFeatures() });
    map.addLayer({ id: 'amazon-marks', type: 'circle', source: 'amazon-marks', paint: {
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 4, 16, 9], 'circle-color': VCOLOR, 'circle-opacity': 0.9,
      'circle-stroke-color': ['case', ['==', ['get', 'sel'], 1], '#F8F4E8', '#2B2724'], 'circle-stroke-width': ['case', ['==', ['get', 'sel'], 1], 3, 1.2] } });
    map.on('mouseenter', 'amazon-marks', () => map.getCanvas().style.cursor = 'pointer');
    map.on('mouseleave', 'amazon-marks', () => map.getCanvas().style.cursor = '');
  }
}
function areaPad() { return narrow() ? sheetPad() : { left: 400, top: 30, right: 30, bottom: 30 }; }
function selectArea(name) {
  const a = A.byName[name]; if (!a) return;
  closeBlock(); S.sel = null; syncMarkers(); F.sel = null; F.cand = null; A.sel = name; A.mark = null;
  addArea(a); renderArea(name);
  if (narrow()) sheetOpen(false);
  const [x0, y0, x1, y1] = a.bounds;
  map.fitBounds([[x0, y0], [x1, y1]], { padding: areaPad(), duration: 3500 });
  try { history.replaceState(null, '', '#amazon-' + name); } catch {}
}
function selectSurvey(name, sid) {
  const v = A.byName[name].surveys.find(x => x.id === sid); if (!v) return;
  A.survey = sid; A.mark = null; refreshMarks();
  map.setPaintProperty(`amazon-${name}-surveys`, 'line-color', ['case', ['==', ['get', 'id'], sid], '#CE2E4E', '#2B2724']);
  const [x0, y0, x1, y1] = v.bounds;
  map.fitBounds([[x0, y0], [x1, y1]], { padding: areaPad(), duration: 1800, maxZoom: 16 });
  renderArea(name);
}
function nextSurvey(name) {
  const list = A.byName[name].surveys, i = list.findIndex(v => v.id === A.survey);
  for (let j = 1; j <= list.length; j++) { const v = list[(i + j + list.length) % list.length]; if (!A.seen[seenKey(name, v.id)]) return selectSurvey(name, v.id); }
}
async function toggleSeen(name, sid) {
  const k = seenKey(name, sid), was = A.seen[k];
  if (was) delete A.seen[k]; else A.seen[k] = { at: new Date().toISOString() };
  renderArea(name);
  try { if (was) await S.db.doc(`surveyseen/${k}`).delete(); else await S.db.doc(`surveyseen/${k}`).set(A.seen[k]); }
  catch (e) { if (was) A.seen[k] = was; else delete A.seen[k]; renderArea(name); $('#asaved').textContent = `Could not save (${e && e.message || 'error'}).`; }
}
async function addMark(name, lngLat) {
  const id = `${name}-${Date.now().toString(36)}`;
  A.marks[id] = { area: name, survey: A.survey, lon: +lngLat.lng.toFixed(6), lat: +lngLat.lat.toFixed(6), v: 'unsure', note: '', at: new Date().toISOString() };
  A.mark = id; refreshMarks(); renderArea(name);
  try { await S.db.doc(`marks/${id}`).set(A.marks[id]); $('#asaved').textContent = 'Marked. Pick a verdict (keys 1-4).'; }
  catch (e) { delete A.marks[id]; A.mark = null; refreshMarks(); renderArea(name); $('#asaved').textContent = `Could not save (${e && e.message || 'error'}).`; }
}
async function setMark(id, patch) {
  const prev = A.marks[id]; if (!prev) return;
  A.marks[id] = { ...prev, ...patch, at: new Date().toISOString() }; refreshMarks(); renderArea(A.sel);
  try { await S.db.doc(`marks/${id}`).set(A.marks[id]); $('#asaved').textContent = 'Saved.'; }
  catch (e) { A.marks[id] = prev; refreshMarks(); renderArea(A.sel); $('#asaved').textContent = `Could not save (${e && e.message || 'error'}).`; }
}
async function dropMark(id) {
  const prev = A.marks[id]; delete A.marks[id]; A.mark = null; refreshMarks(); renderArea(A.sel);
  try { await S.db.doc(`marks/${id}`).delete(); }
  catch (e) { A.marks[id] = prev; refreshMarks(); renderArea(A.sel); $('#asaved').textContent = `Could not delete (${e && e.message || 'error'}).`; }
}
function selectMark(id, fly = false) {
  const m = A.marks[id]; if (!m) return;
  A.mark = id; refreshMarks(); renderArea(A.sel);
  if (fly) map.flyTo({ center: [m.lon, m.lat], zoom: 16, duration: 1500, padding: areaPad() });
}
map.on('click', e => {
  if (!A.sel || P.active || B.open) return;
  const hit = map.getLayer('amazon-marks') && map.queryRenderedFeatures(e.point, { layers: ['amazon-marks'] })[0];
  if (hit) return selectMark(hit.properties.id);
  if (!S.db) { const st = $('#asaved'); if (st) st.textContent = 'Marks need the Resurface server.'; return; }
  if (map.getZoom() < 13) { const st = $('#asaved'); if (st) st.textContent = 'Zoom in to the relief (zoom 13 or closer) to mark a spot.'; return; }
  addMark(A.sel, e.lngLat);
});
function renderArea(name) {
  const a = A.byName[name]; if (!a) return;
  const marks = areaMarks(name).sort((x, y) => x.at < y.at ? 1 : -1), cur = A.mark && A.marks[A.mark];
  const km2 = Math.round(a.surveys.reduce((t, v) => t + v.km2, 0)), seen = areaSeen(a);
  $('#body').innerHTML = `
    <button class="back" id="back">← Finder</button>
    <div><h2 class="site-title">${esc(a.label)}</h2><p class="site-aka">${esc(a.state)}, Brazil · ${a.surveys.length} LiDAR surveys, ${km2} km² · ${seen} looked at</p></div>
    ${cur ? `<div class="card">
      <p class="section-title">Mark · ${cur.lat.toFixed(5)}, ${cur.lon.toFixed(5)}</p>
      <div class="verdicts" role="group" aria-label="Verdict">${Object.entries(VERDICT).map(([k, l], i) => `<button data-mv="${k}" data-v="${k}" aria-pressed="${cur.v === k}" ${S.db ? '' : 'disabled'} title="Key ${i + 1}">${l}</button>`).join('')}</div>
      <textarea id="mnote" rows="2" placeholder="Note (what you see, why)" ${S.db ? '' : 'disabled'}>${esc(cur.note || '')}</textarea>
      <div class="tools"><button id="mdrop">Delete mark</button><button id="mclose">Done</button></div>
    </div>` : ''}
    <p class="status" id="asaved">${S.db ? 'Zoom in and click the relief to mark a spot.' : 'Marks need the Resurface server.'}</p>
    <div class="group">
      <p class="section-title">Surveys</p>
      <div class="tools"><button class="primary" id="anext">Next not looked at →</button>${A.survey ? `<button id="aseen">${A.seen[seenKey(name, A.survey)] ? 'Not looked at' : 'Looked at ✓'}</button>` : ''}</div>
      <ul class="known">${a.surveys.map(v => `<li><button class="linkish" data-sv="${esc(v.id)}" aria-current="${v.id === A.survey}">${esc(v.unit)} · ${v.year} · ${v.km2} km²</button>
        ${A.seen[seenKey(name, v.id)] ? '<span class="chip v-natural">Looked at</span>' : '<span class="chip todo">To look at</span>'}</li>`).join('')}</ul>
    </div>
    <div class="group">
      <p class="section-title">Marks (${marks.length})</p>
      <ul class="known">${marks.map(m => `<li><button class="linkish" data-mk="${esc(m.id)}" aria-current="${m.id === A.mark}">${m.lat.toFixed(4)}, ${m.lon.toFixed(4)}${m.survey ? ` · ${esc(m.survey)}` : ''}</button>
        <span class="chip v-${m.v}">${VERDICT[m.v]}</span>${m.note ? `<i>${esc(m.note)}</i>` : ''}</li>`).join('') || '<li class="status">No marks yet.</li>'}</ul>
    </div>
    <div class="about">
      <p>Bare-earth relief from the Brazilian Forest Service's forest-concession LiDAR, flown before selective logging, one block a year. Ditches and banks a few metres across show; hills are flattened. Logging roads, skid trails and log decks are recent; streams wander. A ring, square or straight bank that ignores the drainage is what to look for.</p>
      <p>${esc(a.credit)}. Private: this layer and its marks stay on this Mac and are never published.</p>
    </div>`;
  $('#back').onclick = () => { A.sel = null; A.mark = null; refreshMarks(); S.tab = 'finder'; renderList(); try { history.replaceState(null, '', '#finder'); } catch {} };
  $('#anext').onclick = () => nextSurvey(name);
  const sb = $('#aseen'); if (sb) sb.onclick = () => toggleSeen(name, A.survey);
  $('#body').querySelectorAll('[data-sv]').forEach(b => b.onclick = () => selectSurvey(name, b.dataset.sv));
  $('#body').querySelectorAll('[data-mk]').forEach(b => b.onclick = () => selectMark(b.dataset.mk, true));
  if (cur) {
    $('#body').querySelectorAll('[data-mv]').forEach(b => b.onclick = () => setMark(A.mark, { v: b.dataset.mv }));
    $('#mnote').onchange = ev => setMark(A.mark, { note: ev.target.value.trim() });
    $('#mdrop').onclick = () => dropMark(A.mark);
    $('#mclose').onclick = () => { A.mark = null; refreshMarks(); renderArea(name); };
  }
}
