/* Building Loot Editor modal: Category -> Subtype -> Item Table Editor.
   Reads real Project Zomboid ProceduralDistributions.lua via /api/loot/catalog
   and writes a sparse JSON diff into settings.loot_overrides. */
(function () {
  'use strict';

  let catalog = null;
  let selectedCatId = null;
  let selectedSubId = null;
  let filterMode = 'all'; // 'all' | 'added' | 'modified'
  let outputTab = 'json'; // 'json' | 'lua'
  let overrides = {};     // { [distId]: { [itemId]: weight } }
  let itemNameMap = {};   // { [itemId]: label }
  let itemLookup = {};    // { [distId]: { [itemId]: vanillaWeight } }

  const $ = id => document.getElementById(id);

  function parseOverrides(raw) {
    if (!raw) return {};
    if (typeof raw === 'object') return raw;
    try {
      const parsed = JSON.parse(String(raw));
      return parsed && typeof parsed === 'object' ? parsed : {};
    } catch {
      return {};
    }
  }

  function writeBack() {
    const input = $('lootOverridesInput');
    if (!input) return;
    const cleaned = {};
    for (const [distId, map] of Object.entries(overrides)) {
      if (map && Object.keys(map).length) cleaned[distId] = map;
    }
    input.value = Object.keys(cleaned).length ? JSON.stringify(cleaned) : '';
    input.dispatchEvent(new Event('change', { bubbles: true }));
    updateTriggerBadge();
  }

  function totalOverrides() {
    return Object.values(overrides).reduce((s, m) => s + Object.keys(m || {}).length, 0);
  }

  function updateTriggerBadge() {
    const n = totalOverrides();
    const badge = $('lootEditorCount');
    if (badge) {
      badge.textContent = n ? `${n} override${n === 1 ? '' : 's'}` : 'Vanilla';
    }
    const totalEl = $('leTotalBadge');
    if (totalEl) {
      totalEl.textContent = `${n} override${n === 1 ? '' : 's'}`;
    }
    const resetAll = $('leResetAll');
    if (resetAll) resetAll.disabled = n === 0;
  }

  function indexCatalog(data) {
    itemNameMap = {};
    itemLookup = {};
    for (const it of data.all_items || []) {
      itemNameMap[it.id] = it.name;
    }
    for (const cat of data.categories || []) {
      for (const sub of cat.subtypes || []) {
        const m = {};
        for (const it of sub.items || []) m[it.id] = it.weight;
        itemLookup[sub.id] = m;
      }
    }
  }

  function currentCat() {
    if (!catalog || !catalog.categories.length) return null;
    return catalog.categories.find(c => c.id === selectedCatId) || catalog.categories[0];
  }

  function currentSub() {
    const cat = currentCat();
    if (!cat || !cat.subtypes.length) return null;
    return cat.subtypes.find(s => s.id === selectedSubId) || cat.subtypes[0];
  }

  function countSubOverrides(subId) {
    return Object.keys(overrides[subId] || {}).length;
  }

  function countCatOverrides(cat) {
    return (cat.subtypes || []).reduce((s, sub) => s + countSubOverrides(sub.id), 0);
  }

  function humanizeId(itemId) {
    if (itemNameMap[itemId]) return itemNameMap[itemId];
    return String(itemId).split('.').pop().replace(/_/g, ' ').replace(/([a-z0-9])([A-Z])/g, '$1 $2');
  }

  function setOverride(subId, itemId, vanillaWeight, newVal) {
    const w = Math.max(0, Math.min(20, Math.round((Number(newVal) || 0) * 100) / 100));
    if (!overrides[subId]) overrides[subId] = {};
    if (vanillaWeight !== null && Math.abs(w - vanillaWeight) < 1e-6) {
      delete overrides[subId][itemId];
      if (!Object.keys(overrides[subId]).length) delete overrides[subId];
    } else {
      overrides[subId][itemId] = w;
    }
    writeBack();
    renderAll();
  }

  function removeOrReset(subId, itemId) {
    if (overrides[subId]) {
      delete overrides[subId][itemId];
      if (!Object.keys(overrides[subId]).length) delete overrides[subId];
    }
    writeBack();
    renderAll();
  }

  function addItemToSub(subId, rawId, initialWeight) {
    const trimmed = String(rawId || '').trim();
    if (!trimmed) return;
    const match = (catalog?.all_items || []).find(
      it => it.id.toLowerCase() === trimmed.toLowerCase() || it.name.toLowerCase() === trimmed.toLowerCase(),
    );
    const id = match ? match.id : (trimmed.includes('.') ? trimmed : `Base.${trimmed}`);
    const w = Math.max(0.1, Math.min(20, Math.round((Number(initialWeight) || 2.0) * 100) / 100));
    if (!overrides[subId]) overrides[subId] = {};
    overrides[subId][id] = w;
    const input = $('leGlobalSearch');
    if (input) input.value = '';
    writeBack();
    renderAll();
  }

  function renderCategories() {
    const el = $('leCategories');
    if (!el || !catalog) return;
    el.innerHTML = '';
    for (const cat of catalog.categories) {
      const active = cat.id === selectedCatId;
      const n = countCatOverrides(cat);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `le-list-btn${active ? ' is-on' : ''}`;
      btn.innerHTML = `<span>${escapeHtml(cat.label)}</span>`
        + (n > 0 ? `<span class="le-pill">${n}</span>` : '');
      btn.addEventListener('click', () => {
        selectedCatId = cat.id;
        selectedSubId = cat.subtypes[0]?.id || null;
        renderAll();
      });
      el.appendChild(btn);
    }
  }

  function renderSubtypes() {
    const cat = currentCat();
    const el = $('leSubtypes');
    if (!el || !cat) return;
    el.innerHTML = '';
    for (const sub of cat.subtypes) {
      const active = sub.id === selectedSubId;
      const n = countSubOverrides(sub.id);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `le-list-btn${active ? ' is-on' : ''}`;
      btn.innerHTML = `<span class="le-sub-meta"><strong>${escapeHtml(sub.label)}</strong>`
        + `<code>${escapeHtml(sub.id)}</code></span>`
        + (n > 0 ? `<span class="le-pill">${n}</span>` : '');
      btn.addEventListener('click', () => {
        selectedSubId = sub.id;
        renderAll();
      });
      el.appendChild(btn);
    }
  }

  function renderGlobalAdd() {
    const sub = currentSub();
    if (!sub || !catalog) return;
    $('leAddTarget').textContent = sub.id;
    const raw = ($('leGlobalSearch')?.value || '').trim();
    const q = raw.toLowerCase();
    const sortMode = $('leGlobalSort')?.value || 'az';
    const existing = new Set([
      ...(sub.items || []).map(i => i.id),
      ...Object.keys(overrides[sub.id] || {}),
    ]);

    const addBtn = $('leAddCustomBtn');
    if (addBtn) addBtn.disabled = !raw;

    const matches = (catalog.all_items || [])
      .filter(it => {
        if (existing.has(it.id)) return false;
        if (!q) return true;
        return it.name.toLowerCase().includes(q) || it.id.toLowerCase().includes(q);
      })
      .sort((a, b) => {
        if (sortMode === 'za') return b.name.localeCompare(a.name);
        if (sortMode === 'id') return a.id.localeCompare(b.id);
        return a.name.localeCompare(b.name);
      })
      .slice(0, 60);

    const grid = $('leGlobalResults');
    if (!grid) return;
    grid.innerHTML = '';
    if (!matches.length) {
      grid.innerHTML = raw
        ? `<div class="hint">No catalog match — click <b>+ Add to Location</b> to inject <code>${escapeHtml(raw)}</code> as a custom/mod item.</div>`
        : '<div class="hint">All listed items are already in this location. Type any custom <code>Base.ItemId</code> above.</div>';
      return;
    }
    for (const it of matches) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'le-add-chip';
      btn.innerHTML = `<span class="le-chip-text"><strong>${escapeHtml(it.name)}</strong><code>${escapeHtml(it.id)}</code></span>`
        + '<span class="le-chip-plus">+ Add</span>';
      btn.addEventListener('click', () => addItemToSub(sub.id, it.id, $('leAddWeight')?.value));
      grid.appendChild(btn);
    }
  }

  function renderItems() {
    const cat = currentCat();
    const sub = currentSub();
    if (!cat || !sub) return;
    $('leCrumb').textContent = `${cat.label} › ${sub.label} (${sub.id})`;
    $('leResetSub').disabled = countSubOverrides(sub.id) === 0;

    const subOv = overrides[sub.id] || {};
    const baseIds = new Set((sub.items || []).map(i => i.id));
    const addedRows = Object.keys(subOv)
      .filter(id => !baseIds.has(id))
      .sort((a, b) => humanizeId(a).localeCompare(humanizeId(b)))
      .map(id => ({ id, name: humanizeId(id), vanilla: null }));
    const baseRows = (sub.items || []).map(i => ({ id: i.id, name: i.name, vanilla: i.weight }));

    const q = ($('leItemSearch')?.value || '').trim().toLowerCase();
    const rows = [...addedRows, ...baseRows].filter(r => {
      const isMod = Object.prototype.hasOwnProperty.call(subOv, r.id);
      const isAdded = r.vanilla === null;
      if (filterMode === 'added' && !isAdded) return false;
      if (filterMode === 'modified' && !isMod) return false;
      if (!q) return true;
      return r.name.toLowerCase().includes(q) || r.id.toLowerCase().includes(q);
    });

    $('leItemCount').textContent = `${rows.length} shown`;
    document.querySelectorAll('#lootEditor .le-filter-btn').forEach(btn => {
      btn.classList.toggle('is-on', btn.dataset.filter === filterMode);
    });

    const tbody = $('leItemRows');
    tbody.innerHTML = '';
    $('leEmpty').hidden = rows.length > 0;
    for (const r of rows) {
      const isMod = Object.prototype.hasOwnProperty.call(subOv, r.id);
      const isAdded = r.vanilla === null;
      const val = isMod ? subOv[r.id] : r.vanilla;
      let badge = '';
      if (isMod) {
        if (val === 0) badge = '<span class="le-badge is-removed">Removed</span>';
        else if (isAdded) badge = '<span class="le-badge is-added">Added</span>';
        else if (val > r.vanilla) badge = '<span class="le-badge is-boosted">Boosted</span>';
        else badge = '<span class="le-badge is-reduced">Reduced</span>';
      }
      const tr = document.createElement('tr');
      if (isMod) tr.className = 'is-mod';
      tr.innerHTML = `
        <td>
          <div class="le-item-title"><strong>${escapeHtml(r.name)}</strong>${badge}</div>
          <code class="le-item-id">${escapeHtml(r.id)}</code>
        </td>
        <td class="le-num">${isAdded ? '—' : Number(r.vanilla).toFixed(2)}</td>
        <td>
          <div class="le-weight-ctrl">
            <input type="range" min="0" max="10" step="0.25" value="${Math.min(10, val)}" />
            <input type="number" min="0" max="20" step="0.25" value="${val}" />
          </div>
        </td>
        <td class="le-actions">
          <button type="button" class="btn btn-small" data-act="ban" title="Remove from this location (weight 0)">0</button>
          <button type="button" class="btn btn-small" data-act="reset" title="Reset to vanilla" ${isMod ? '' : 'disabled'}>↺</button>
        </td>`;
      const [rangeEl, numEl] = tr.querySelectorAll('input');
      rangeEl.addEventListener('change', e => setOverride(sub.id, r.id, r.vanilla, e.target.value));
      numEl.addEventListener('change', e => setOverride(sub.id, r.id, r.vanilla, e.target.value));
      tr.querySelector('[data-act="ban"]').addEventListener('click', () => setOverride(sub.id, r.id, r.vanilla, 0));
      tr.querySelector('[data-act="reset"]').addEventListener('click', () => removeOrReset(sub.id, r.id));
      tbody.appendChild(tr);
    }
  }

  function buildLuaPreview() {
    const subs = Object.keys(overrides).sort();
    if (!subs.length) return '-- No subtype item overrides configured yet.';
    const lines = ['local SUBTYPE_OVERRIDES = {'];
    for (const subId of subs) {
      lines.push(`    ["${subId}"] = {`);
      for (const [itemId, w] of Object.entries(overrides[subId]).sort()) {
        const isNew = !itemLookup[subId] || !(itemId in itemLookup[subId]);
        lines.push(`        ["${itemId}"] = ${Number(w).toFixed(4)},${isNew ? '  -- injected' : ''}`);
      }
      lines.push('    },');
    }
    lines.push('}');
    return lines.join('\n');
  }

  function renderOutput() {
    const code = $('leOutputCode');
    if (!code) return;
    code.textContent = outputTab === 'json'
      ? JSON.stringify({ loot_overrides: overrides }, null, 2)
      : buildLuaPreview();
    document.querySelectorAll('#lootEditor .le-out-tab').forEach(btn => {
      btn.classList.toggle('is-on', btn.dataset.tab === outputTab);
    });
  }

  function renderAll() {
    updateTriggerBadge();
    renderCategories();
    renderSubtypes();
    renderGlobalAdd();
    renderItems();
    renderOutput();
  }

  async function ensureCatalog(refresh = false) {
    if (catalog && !refresh) return;
    $('leSourceNote').textContent = 'Loading Project Zomboid loot tables…';
    const res = await fetch(`/api/loot/catalog${refresh ? '?refresh=1' : ''}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    catalog = await res.json();
    indexCatalog(catalog);
    const src = catalog.source === 'builtin-fallback'
      ? 'Built-in fallback catalog (Project Zomboid folder not found)'
      : `${catalog.distribution_count} tables · ${catalog.item_count} unique items from PZ`;
    $('leSourceNote').textContent = src;
    if (!selectedCatId && catalog.categories.length) {
      selectedCatId = catalog.categories[0].id;
      selectedSubId = catalog.categories[0].subtypes[0]?.id || null;
    }
  }

  async function openLootEditor() {
    const modal = $('lootEditor');
    if (!modal) return;
    overrides = parseOverrides($('lootOverridesInput')?.value);
    modal.hidden = false;
    try {
      await ensureCatalog(false);
      renderAll();
    } catch (err) {
      $('leSourceNote').textContent = `Could not load loot catalog: ${err.message}`;
    }
  }

  function closeLootEditor() {
    const modal = $('lootEditor');
    if (modal) modal.hidden = true;
  }

  function wire() {
    const modal = $('lootEditor');
    if (!modal) return;
    $('leClose')?.addEventListener('click', closeLootEditor);
    $('leRefresh')?.addEventListener('click', async () => {
      try {
        await ensureCatalog(true);
        renderAll();
      } catch (err) {
        $('leSourceNote').textContent = `Could not refresh loot catalog: ${err.message}`;
      }
    });
    $('leGlobalSearch')?.addEventListener('input', renderGlobalAdd);
    $('leGlobalSearch')?.addEventListener('keydown', e => {
      if (e.key === 'Enter' && !$('leAddCustomBtn')?.disabled) {
        $('leAddCustomBtn').click();
      }
    });
    $('leGlobalSort')?.addEventListener('change', renderGlobalAdd);
    $('leAddCustomBtn')?.addEventListener('click', () => {
      const sub = currentSub();
      if (sub) addItemToSub(sub.id, $('leGlobalSearch')?.value, $('leAddWeight')?.value);
    });
    $('leItemSearch')?.addEventListener('input', renderItems);
    document.querySelectorAll('#lootEditor .le-filter-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        filterMode = btn.dataset.filter;
        renderItems();
      });
    });
    $('leResetSub')?.addEventListener('click', () => {
      const sub = currentSub();
      if (!sub) return;
      delete overrides[sub.id];
      writeBack();
      renderAll();
    });
    $('leResetAll')?.addEventListener('click', () => {
      overrides = {};
      writeBack();
      renderAll();
    });
    $('leToggleOut')?.addEventListener('click', () => {
      const panel = $('leOutputPanel');
      panel.hidden = !panel.hidden;
      $('leToggleOut').textContent = panel.hidden ? 'View Diff' : 'Hide Diff';
    });
    document.querySelectorAll('#lootEditor .le-out-tab').forEach(btn => {
      btn.addEventListener('click', () => {
        outputTab = btn.dataset.tab;
        renderOutput();
      });
    });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && !modal.hidden) closeLootEditor();
    });
  }

  window.KnoxLootEditor = {
    open: openLootEditor,
    sync(raw) {
      overrides = parseOverrides(raw);
      updateTriggerBadge();
    },
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', wire);
  } else {
    wire();
  }
})();
