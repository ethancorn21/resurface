const RV = { items: [], seen: lsGet('aw.reviewResolved', {}), loaded: false, fetching: false, pending: null };

function rvOpen() { return RV.items.filter(it => !RV.seen[it.site]); }

function rvTabLabel() {
  if (!RV.loaded) return 'Review';
  const n = rvOpen().length;
  return n ? `Review (${n})` : 'Review';
}

async function rvLoad() {
  if (RV.fetching || RV.loaded) return;
  RV.fetching = true;
  let items = [];
  try {
    const r = await fetch('data/review.json');
    if (r.ok) items = ((await r.json()).items) || [];
  } catch {}
  RV.loaded = true; RV.fetching = false;
  RV.items = items.filter(it => it.site && !RV.seen[it.site]);
  if (S.sites.length) {
    if (S.tab === 'review') rvRender();
    else { rvPatchTabs(); rvPatchStats(); }
  }
}

function rvPatchTabs() {
  const tabs = $('#body .tabs');
  if (!tabs || $('#h-review')) return;
  const b = document.createElement('button');
  b.id = 'h-review';
  b.setAttribute('aria-pressed', 'false');
  b.textContent = rvTabLabel();
  b.onclick = () => setTabHome('review');
  tabs.appendChild(b);
}

function rvPatchStats() {
  const p = [...document.querySelectorAll('#body .fit')].find(el => /built in all|laid on today/.test(el.textContent));
  if (!p || !RV.loaded) return;
  const n = rvOpen().length;
  let b = p.querySelector('#rvcount');
  if (!n) { if (b) b.remove(); return; }
  if (!b) {
    const nb = document.createElement('button');
    nb.id = 'rvcount';
    nb.onclick = () => setTabHome('review');
    p.appendChild(nb);
    b = nb;
  }
  b.textContent = `\u00A0\u00B7 ${n} review item${n === 1 ? '' : 's'} open`;
}

function rvItemHtml(it) {
  const cands = it.candidates || [];
  const head = cands.length ? `${cands.length} candidate picture${cands.length === 1 ? '' : 's'}` : 'no picture found';
  const nppf = it.no_picture_found;
  return `
  <p class="group-title"><button class="rv-site" data-item="${esc(it.site)}">${esc(it.name || it.site)}</button><span>${esc(head)}</span></p>
  ${cands.length ? `
  <ul class="plans">${cands.map(c => `
    <li><button data-item="${esc(it.site)}" data-cand="${esc(c.plan)}">${esc(c.title || c.plan)}<small>${esc([c.book, c.label].filter(Boolean).join(' \u00B7 '))}</small>${c.place_reason ? `<small>${esc(c.place_reason)}</small>` : ''}</button></li>`).join('')}
  </ul>` : `
  <p class="fit"><span class="chip missed">No picture found</span>&nbsp; ${esc(nppf ? nppf.searched : 'nothing has been searched yet')}</p>
  <button class="back rv-open" data-item="${esc(it.site)}">Open this site's plan search</button>`}`;
}

function rvRender() {
  const open = rvOpen();
  $('#body').innerHTML = `
    <div class="tabs" role="group" aria-label="Section">
      <button id="h-sites" aria-pressed="false">Sites</button>
      <button id="h-finder" aria-pressed="false">Finder</button>
      <button id="h-review" aria-pressed="true">${esc(rvTabLabel())}</button>
    </div>
    <p class="lede">Fits the machine could not place, and sites with no picture at all. Open one, put its points on today's ground, and save: your drag is the last word. Saved items leave the list.</p>
    ${open.length ? open.map(rvItemHtml).join('') : '<p class="status">Nothing left to review.</p>'}`;
  $('#h-sites').onclick = () => setTabHome('sites');
  $('#h-finder').onclick = () => setTabHome('finder');
  $('#body').querySelectorAll('[data-cand]').forEach(b => b.onclick = () => rvPick(b.dataset.item, b.dataset.cand));
  $('#body').querySelectorAll('.rv-site, .rv-open').forEach(b => b.onclick = () => rvOpenItem(b.dataset.item));
}

function rvResolveRow(siteId, c) {
  const row = P.rows.find(r => r.id === c.plan && (r.sites || []).includes(siteId));
  if (row) return row;
  return {
    id: c.plan, title: c.title || c.plan, url: c.url || null,
    ia: c.ia || null, file: c.file || null, book: c.book || null, label: c.label || null,
    cite: c.cite || null, ref: c.ref || null, map_box: c.map_box || null, view: c.view || false,
    sites: [siteId],
  };
}

async function rvStartFitAt(it, c) {
  const site = S.byId[it.site];
  if (!site) return;
  if (P.active) endFit();
  select(site.id);
  setGround(site.lidar === false ? 'imagery' : 'relief', site);
  await loadDeps(site);
  startFit(site);
  if (!c) return;
  RV.pending = (c.pairs || []).filter(p => Array.isArray(p) && p.length === 4)
    .map(p => ({ u: +p[0], v: +p[1], lon: +p[2], lat: +p[3] }));
  openPlan(rvResolveRow(site.id, c));
}

function rvPick(siteId, planId) {
  const it = RV.items.find(x => x.site === siteId);
  const c = it && (it.candidates || []).find(x => x.plan === planId);
  if (it && c) rvStartFitAt(it, c);
}

function rvOpenItem(siteId) {
  const it = RV.items.find(x => x.site === siteId);
  if (it) rvStartFitAt(it, (it.candidates || [])[0] || null);
}

function rvResolved(siteId, planId) {
  const it = RV.items.find(x => x.site === siteId);
  if (!it) return;
  if (!(it.candidates || []).some(c => c.plan === planId)) return;
  RV.seen[siteId] = { doc: siteId + '.' + planId, at: new Date().toISOString() };
  lsSet('aw.reviewResolved', RV.seen);
  RV.items.splice(RV.items.indexOf(it), 1);
}

const _renderList = renderList;
renderList = function () {
  _renderList();
  if (!S.sites.length) return;
  if (S.tab === 'review') rvRender();
  else { rvPatchTabs(); rvPatchStats(); }
  if (!RV.loaded) rvLoad();
};
const _setTabHome = setTabHome;
setTabHome = function (t) {
  if (t === 'review') {
    S.tab = 'review';
    try { history.replaceState(null, '', location.pathname); } catch {}
    renderList();
    return;
  }
  _setTabHome(t);
};
const _openPlan = openPlan;
openPlan = async function (r) {
  const out = await _openPlan(r);
  if (RV.pending) {
    if (P.img) {
      for (const p of RV.pending) { P.pairs.push(p); addPairMarker(p); }
      refit();
    }
    RV.pending = null;
  }
  return out;
};
const _saveFit = saveFit;
saveFit = async function () {
  const siteId = P.site && P.site.id;
  const planId = P.plan && P.plan.id;
  const out = await _saveFit();
  if (siteId && planId && S.db) {
    try {
      const d = await S.db.doc(`platefits/${siteId}.${planId}`).get();
      if (d && d.exists) rvResolved(siteId, planId);
    } catch {}
  }
  return out;
};
const _loadDeps = loadDeps;
const rvDepFlight = {};
loadDeps = function (s) {
  if (S.dep[s.id]) return Promise.resolve(S.dep[s.id]);
  if (!rvDepFlight[s.id]) rvDepFlight[s.id] = _loadDeps(s);
  return rvDepFlight[s.id];
};

(() => {
  const st = document.createElement('style');
  st.id = 'review-style';
  st.textContent = [
    '#rvcount { background: none; border: 0; padding: 0; margin-left: 2px; font: inherit; color: var(--survey); cursor: pointer; }',
    '#rvcount:hover { text-decoration: underline; }',
    '.rv-site { background: none; border: 0; padding: 0; cursor: pointer; color: inherit; font: inherit; letter-spacing: inherit; text-transform: inherit; }',
    '.rv-site:hover { color: var(--survey); }',
  ].join('\n');
  document.head.appendChild(st);
})();
