const FQ = { entries: [], loaded: false, fetching: false, done: lsGet('aw.fitQueue.done', {}), skipped: [] };

async function fqLoad() {
  if (FQ.fetching || FQ.loaded) return;
  FQ.fetching = true;
  try {
    const r = await fetch('data/fit_queue.json');
    if (r.ok) {
      FQ.entries = ((await r.json()).entries) || [];
      const ids = new Set(FQ.entries.map(e => e && e.site));
      FQ.done = Object.fromEntries(Object.entries(FQ.done).filter(([id]) => ids.has(id)));
    }
  } catch {}
  FQ.loaded = true; FQ.fetching = false;
  if (S.sites.length) fqPatch();
}

function fqPending() {
  return FQ.entries.filter(e => e && e.site && S.byId[e.site] && !(e.site in FQ.done) && !FQ.skipped.includes(e.site));
}

function fqPatch() {
  const p = [...document.querySelectorAll('#body .fit')].find(el => /built in all|laid on today/.test(el.textContent));
  let card = document.getElementById('fqcard');
  const e = fqPending()[0];
  if (!p || !e || !(e.best && e.best.row)) { if (card) card.remove(); return; }
  if (!card) {
    card = document.createElement('div');
    card.id = 'fqcard';
    p.insertAdjacentElement('afterend', card);
  }
  const row = e.best.row, n = fqPending().length;
  const mid = [row.book, row.label].filter(Boolean).join(' \u00B7 ');
  card.innerHTML = `
    <p class="group-title">Ready to fit <span>${n} to go</span></p>
    <p class="fq-site"><b>${esc(e.name || e.site)}</b></p>
    <p class="fit">${esc(row.title || row.id)}${mid ? ` <small>${esc(mid)}</small>` : ''} \u2014 ${esc(e.best.reason || '')}</p>
    <div class="tools">
      <button class="primary" id="fqplace">Place the drawing</button>
      <button id="fqskip">Skip</button>
      ${FQ.skipped.length ? `<button id="fqreset">Undo ${FQ.skipped.length} skip${FQ.skipped.length === 1 ? '' : 's'}</button>` : ''}
    </div>`;
  $('#fqplace').onclick = fqPlace;
  $('#fqskip').onclick = fqSkip;
  if ($('#fqreset')) $('#fqreset').onclick = fqReset;
}

async function fqPlace() {
  const e = fqPending()[0];
  const site = e && S.byId[e.site];
  if (!site) return;
  if (P.active) endFit();
  select(site.id);
  setGround(site.lidar === false ? 'imagery' : 'relief', site);
  await loadDeps(site);
  startFit(site);
  await openPlan(e.best.row);
}

function fqSkip() {
  const e = fqPending()[0];
  if (e && !FQ.skipped.includes(e.site)) FQ.skipped.push(e.site);
  fqPatch();
}

function fqReset() {
  FQ.skipped = [];
  fqPatch();
}

const _fqRenderList = renderList;
renderList = function () {
  _fqRenderList();
  if (!S.sites.length) return;
  if (FQ.loaded) fqPatch();
  else if (!FQ.fetching) fqLoad();
};

const _fqSaveFit = saveFit;
saveFit = async function () {
  const siteId = P.site && P.site.id;
  const planId = P.plan && P.plan.id;
  const out = await _fqSaveFit();
  if (siteId && planId && S.db && FQ.entries.some(e => e && e.site === siteId)) {
    try {
      const d = await S.db.doc(`platefits/${siteId}.${planId}`).get();
      if (d && d.exists) {
        FQ.done[siteId] = new Date().toISOString();
        lsSet('aw.fitQueue.done', FQ.done);
        fqPatch();
      }
    } catch {}
  }
  return out;
};

(() => {
  const st = document.createElement('style');
  st.id = 'fitqueue-style';
  st.textContent = [
    '#fqcard { margin: 10px 0; padding: 10px 12px; border: 1px solid var(--ink); background: var(--sheet); }',
    '#fqcard .group-title { margin: 0 0 8px; }',
    '#fqcard .fq-site { margin: 0 0 2px; font-size: 16.5px; }',
    '#fqcard .fit { margin: 0 0 8px; }',
    '#fqcard .tools { margin: 0; gap: 8px; }',
    '#fqcard .tools button { background: var(--sheet); border: 1px solid var(--rule); cursor: pointer; }',
    '#fqcard .tools button.primary { background: var(--ink); color: var(--sheet); border-color: var(--ink); }',
  ].join('\n');
  document.head.appendChild(st);
})();
