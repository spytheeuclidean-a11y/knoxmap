// The one drawing editor behind every place KnoxMap lets you draw shapes by
// hand: the sketch palette over the world map and the drawing board. It owns
// what used to be copied into each of them - arming a Leaflet draw handler,
// picking, removing, duplicating, dragging corners, snapping - and adds what
// neither had: undo and redo of anything (not just the last shape added),
// a rectangle tool, nudging with the arrow keys, and one toolbar.
//
//   const ed = KnoxDraw.create(map, { group, style, label, ... });
//   KnoxDraw.toolbar(container, ed);
//   ed.start('house', 'area');
//
// Every shape carries `layer.kdKind`, the palette id the server knows it by.
// Undo works by snapshot: the whole set of shapes is cheap to copy (a drawn
// map is hundreds of shapes, not millions), and one mechanism covers adding,
// removing, reshaping, nudging, duplicating and clearing alike.
(function () {
  const PICKED = { color: '#ff5f5f', weight: 4 };
  const NUDGE_PX = 4;

  const ringOf = layer => {
    const ll = layer.getLatLngs();
    return Array.isArray(ll[0]) ? ll[0] : ll;
  };
  const typeOf = layer => (layer instanceof L.Polygon ? 'area'
    : layer instanceof L.Polyline ? 'line' : 'point');

  function create(map, opts) {
    const o = Object.assign({
      group: null,          // the FeatureGroup shapes live in
      style: () => ({}),    // kind -> Leaflet path style
      label: k => k,        // kind -> words
      note: () => {},       // status line
      onChange: () => {},   // called with {count, canUndo, canRedo, picked, editing}
      onPick: null,         // called with the picked layer or null
      pickedBox: null,      // element the picked shape's details go in
      emptyPicked: null,    // what that box says with nothing picked; null hides it
      active: () => true,   // whether the keyboard belongs to this editor now
      snapOn: () => false,  // whether finished shapes snap
      snapDist: 14,         // in map units (metres on the drawing board)
      snapExtra: () => [],  // more points to snap to: [[lat, lng], ...]
      listen: true,         // false when the owner forwards CREATED to claim()
      palette: null,        // element whose .sketch-pick buttons start tools
      pickedStyle: PICKED,  // how the picked shape looks
      tooltip: null,        // layer -> tooltip html; default is the label
      tooltipOptions: { sticky: true },
      newMeta: null,        // kind -> data a new shape carries (kept by undo)
      cloneMeta: m => m,    // data -> the data a duplicate carries
      onAttach: null,       // called with each shape put on the map
      onClaimed: null,      // called with a shape the user has just drawn
      onStart: null,        // called when a tool is armed
    }, opts);
    const group = o.group || new L.FeatureGroup().addTo(map);
    const crsSimple = map.options.crs === L.CRS.Simple;

    let kind = null, handler = null, picked = null, editing = false;
    let starting = false;     // true while our own handler fires DRAWSTART
    let rect = false, geometry = null;
    let history = [], at = -1, rev = 0;
    let clipboard = null, pasteCount = 0;

    // ---- measuring ---------------------------------------------------------
    const dist = (a, b) => (crsSimple ? Math.hypot(a.lat - b.lat, a.lng - b.lng)
                                       : map.distance(a, b));
    function measure(layer) {
      if (layer.getLatLng) return '';
      const ring = ringOf(layer);
      if (ring.length < 2) return '';
      if (layer instanceof L.Polygon) {
        // Local flat projection: exact on the sheet, close enough on the world
        // map for shapes of a town's size.
        const lat0 = ring[0].lat;
        const kx = crsSimple ? 1 : 111320 * Math.cos(lat0 * Math.PI / 180);
        const ky = crsSimple ? 1 : 110540;
        let twice = 0;
        for (let i = 0; i < ring.length; i += 1) {
          const a = ring[i], b = ring[(i + 1) % ring.length];
          twice += (a.lng * kx) * (b.lat * ky) - (b.lng * kx) * (a.lat * ky);
        }
        const area = Math.abs(twice) / 2;
        return area >= 10000 ? `${(area / 10000).toFixed(2)} ha`
                             : `${Math.round(area)} m²`;
      }
      let run = 0;
      for (let i = 1; i < ring.length; i += 1) run += dist(ring[i], ring[i - 1]);
      return `${Math.round(run)} m long`;
    }

    // ---- history -----------------------------------------------------------
    const snapshot = () => {
      const out = [];
      group.eachLayer(l => {
        if (!l.kdKind) return;
        const type = typeOf(l);
        out.push({ kind: l.kdKind, type, meta: l.kdMeta,
                   pts: type === 'point' ? [[l.getLatLng().lat, l.getLatLng().lng]]
                                         : ringOf(l).map(p => [p.lat, p.lng]) });
      });
      return JSON.stringify(out);
    };

    function state() {
      return { count: group.getLayers().length, rev, canUndo: at > 0,
               canRedo: at < history.length - 1, picked, editing };
    }
    const changed = () => o.onChange(state());

    function commit() {
      const snap = snapshot();
      if (snap === history[at]) return;
      rev += 1;
      history = history.slice(0, at + 1);
      history.push(snap);
      if (history.length > 200) history.shift();
      at = history.length - 1;
      changed();
    }

    function build(item) {
      const pts = item.pts;
      if (item.type === 'area' && pts.length >= 3) return L.polygon(pts);
      if (item.type === 'line' && pts.length >= 2) return L.polyline(pts);
      if (item.type === 'point' && pts.length) return L.marker(pts[0]);
      return null;
    }

    function restore(snap) {
      pick(null);
      group.clearLayers();
      for (const item of JSON.parse(snap)) {
        const layer = build(item);
        if (layer) attach(item.kind, layer, item.meta);
      }
      rev += 1;
      changed();
    }

    function undo() {
      if (at <= 0) return;
      at -= 1;
      restore(history[at]);
      o.note('Undone.');
    }
    function redo() {
      if (at >= history.length - 1) return;
      at += 1;
      restore(history[at]);
      o.note('Redone.');
    }

    // ---- shapes ------------------------------------------------------------
    function drag(layer, on) {
      const h = layer.editing || layer.dragging;
      if (!h) return;
      if (on) h.enable(); else h.disable();
    }

    function snapPoints(skip) {
      const out = o.snapExtra().slice();
      group.eachLayer(l => {
        if (l === skip || !l.kdKind) return;
        if (l.getLatLng) { const p = l.getLatLng(); out.push([p.lat, p.lng]); }
        else for (const p of ringOf(l)) out.push([p.lat, p.lng]);
      });
      return out;
    }

    // Move the ends of a shape onto whatever they were aimed at.
    function snap(layer) {
      if (!o.snapOn() || layer.getLatLng) return 0;
      const targets = snapPoints(layer);
      if (!targets.length) return 0;
      const lls = layer.getLatLngs();
      const ring = Array.isArray(lls[0]) ? lls[0] : lls;
      let moved = 0;
      for (const p of ring) {
        let best = null, far = o.snapDist;
        for (const [lat, lng] of targets) {
          const d = Math.hypot(p.lat - lat, p.lng - lng);
          if (d > 0 && d <= far) { far = d; best = [lat, lng]; }
        }
        if (best) { p.lat = best[0]; p.lng = best[1]; moved += 1; }
      }
      if (moved) layer.setLatLngs(lls);
      return moved;
    }

    // Tag a layer and put it on the map, without touching history.
    function attach(k, layer, meta) {
      layer.kdKind = k;
      if (meta !== undefined) layer.kdMeta = meta;
      if (layer.setStyle) layer.setStyle(o.style(k));
      layer.bindTooltip(o.tooltip ? o.tooltip(layer) : o.label(k), o.tooltipOptions);
      layer.on('click', ev => {
        if (handler) return;               // a click while drawing is a vertex
        L.DomEvent.stop(ev);
        pick(layer);
      });
      // Corner dragged, or a marker let go: that is one undoable step, and
      // snapping applies to it as it does to a new shape.
      layer.on('edit dragend', () => {
        if (editing && layer.editing && o.snapOn()) {
          layer.editing.disable();
          snap(layer);
          layer.editing.enable();
        }
        commit();
      });
      group.addLayer(layer);
      if (editing) drag(layer, true);
      if (o.onAttach) o.onAttach(layer);
      return layer;
    }

    function add(k, layer, silent, meta) {
      attach(k, layer, meta);
      commit();
      if (!silent) o.note(`${o.label(k)} added.`);
      return layer;
    }

    function remove(layer) {
      if (!layer) return;
      if (picked === layer) pick(null);
      group.removeLayer(layer);
      commit();
      o.note('Removed.');
    }

    function clear() {
      if (!group.getLayers().length) return;
      pick(null);
      group.clearLayers();
      commit();
      o.note('Cleared. Undo brings it back.');
    }

    // Replace everything, as when a saved map opens; undo does not reach back
    // past it.
    function replace(items) {
      pick(null);
      group.clearLayers();
      for (const { kind: k, layer, meta } of items) attach(k, layer, meta);
      history = [snapshot()];
      at = 0;
      rev += 1;
      changed();
    }

    function each(fn) {
      group.eachLayer(l => { if (l.kdKind) fn(l, l.kdKind); });
    }

    const offsetPts = (pts, dx, dy) => pts.map(([lat, lng]) => {
      // A fixed few pixels, so it lands visibly beside the original at any
      // zoom, in the world's degrees or the sheet's metres alike.
      const pt = map.latLngToLayerPoint([lat, lng]).add([dx, dy]);
      const q = map.layerPointToLatLng(pt);
      return [q.lat, q.lng];
    });

    function spawnCopy(entry, step) {
      const copyLayer = build({
        type: entry.type,
        pts: offsetPts(entry.pts, 20 * step, 20 * step),
      });
      if (!copyLayer) return null;
      const meta = entry.meta === undefined ? undefined
        : o.cloneMeta(JSON.parse(JSON.stringify(entry.meta)));
      add(entry.kind, copyLayer, true, meta);
      pick(copyLayer);
      return copyLayer;
    }

    function copy() {
      if (!picked) return false;
      clipboard = {
        kind: picked.kdKind,
        type: typeOf(picked),
        pts: (picked.getLatLng ? [picked.getLatLng()] : ringOf(picked))
          .map(p => [p.lat, p.lng]),
        meta: picked.kdMeta === undefined ? undefined
          : JSON.parse(JSON.stringify(picked.kdMeta)),
      };
      pasteCount = 0;
      o.note(`${o.label(clipboard.kind)} copied. Press Ctrl+V to paste.`);
      return true;
    }

    function paste() {
      if (!clipboard) return false;
      pasteCount += 1;
      if (!spawnCopy(clipboard, pasteCount)) return false;
      o.note(`${o.label(clipboard.kind)} pasted. Drag it by its corners, or nudge with the arrow keys.`);
      return true;
    }

    function duplicate() {
      if (!picked) return;
      const entry = {
        kind: picked.kdKind,
        type: typeOf(picked),
        pts: (picked.getLatLng ? [picked.getLatLng()] : ringOf(picked))
          .map(p => [p.lat, p.lng]),
        meta: picked.kdMeta,
      };
      if (spawnCopy(entry, 1)) {
        o.note(`${o.label(entry.kind)} copied. Drag it by its corners, or nudge with the arrow keys.`);
      }
    }

    // ---- picking -----------------------------------------------------------
    function renderPicked() {
      const box = o.pickedBox;
      if (!box) return;
      box.classList.toggle('is-empty', !picked);
      if (!picked) {
        box.innerHTML = '';
        box.hidden = !o.emptyPicked;
        if (o.emptyPicked) {
          const none = document.createElement('span');
          none.className = 'hint';
          none.textContent = o.emptyPicked;
          box.append(none);
        }
        return;
      }
      const size = measure(picked);
      box.hidden = false;
      box.innerHTML = '';
      const text = document.createElement('span');
      text.className = 'hint';
      text.textContent = o.label(picked.kdKind) + (size ? ` · ${size}` : '');
      const del = document.createElement('button');
      del.type = 'button'; del.className = 'btn'; del.textContent = 'Remove';
      del.addEventListener('click', () => remove(picked));
      box.append(text, del);
    }

    function pick(layer) {
      if (picked && picked.setStyle && picked.kdKind) picked.setStyle(o.style(picked.kdKind));
      picked = layer || null;
      if (picked && picked.setStyle) picked.setStyle(o.pickedStyle);
      renderPicked();
      if (o.onPick) o.onPick(picked);
      changed();
    }

    // ---- tools -------------------------------------------------------------
    function stop() {
      if (handler) { handler.disable(); handler = null; }
      kind = null;
      if (o.palette) {
        for (const b of o.palette.querySelectorAll('.sketch-pick')) b.classList.remove('on');
      }
      changed();
    }

    function start(k, geom) {
      if (o.onStart) o.onStart();
      stop();
      pick(null);
      if (editing) setEditing(false);
      kind = k;
      geometry = geom;
      const shapeOptions = o.style(k);
      if (geom === 'line') handler = new L.Draw.Polyline(map, { shapeOptions });
      else if (geom === 'area' && rect) handler = new L.Draw.Rectangle(map, { shapeOptions });
      else if (geom === 'area') {
        handler = new L.Draw.Polygon(map, { allowIntersection: false, shapeOptions });
      } else handler = new L.Draw.Marker(map, {});
      starting = true;
      try { handler.enable(); } finally { starting = false; }
      if (o.palette) {
        for (const b of o.palette.querySelectorAll('.sketch-pick')) {
          b.classList.toggle('on', b.dataset.kind === k);
        }
      }
      o.note(`Drawing ${o.label(k)}. ${geom === 'point' ? 'Click to place it.'
        : rect && geom === 'area' ? 'Drag a rectangle.'
        : 'Click each corner; double-click or click the last point to finish.'}`);
      changed();
    }

    function setRect(on) {
      rect = !!on;
      if (kind && geometry === 'area') start(kind, geometry);
      changed();
    }

    // A finished draw handler's layer. Returns true if it was ours.
    function claim(layer) {
      if (!kind) return false;
      const k = kind;
      const geom = geometry;
      stop();
      // A rectangle comes back as L.Rectangle; the server wants plain corners.
      const shape = layer instanceof L.Rectangle
        ? L.polygon(layer.getLatLngs()[0]) : layer;
      const joined = snap(shape);
      add(k, shape, true, o.newMeta ? o.newMeta(k) : undefined);
      o.note(`${o.label(k)} added${joined ? `, ${joined} end${joined === 1 ? '' : 's'} joined up` : ''}.`
        + (geom ? ' Pick another tool to keep going.' : ''));
      if (o.onClaimed) o.onClaimed(shape);
      return true;
    }

    function setEditing(on) {
      editing = !!on;
      if (on) { stop(); pick(null); }
      group.eachLayer(l => drag(l, on));
      o.note(on ? 'Drag a corner to move it, or the middle of a line to add one. '
                  + 'Press Move and reshape again to stop.'
                : 'Back to drawing.');
      changed();
    }

    function nudge(dx, dy) {
      if (!picked) return;
      const shift = p => {
        const q = map.layerPointToLatLng(map.latLngToLayerPoint(p).add([dx, dy]));
        return q;
      };
      const wasEditing = editing && picked.editing;
      if (wasEditing) picked.editing.disable();
      if (picked.getLatLng) picked.setLatLng(shift(picked.getLatLng()));
      else {
        const lls = picked.getLatLngs();
        const ring = Array.isArray(lls[0]) ? lls[0] : lls;
        picked.setLatLngs(Array.isArray(lls[0]) ? [ring.map(shift)] : ring.map(shift));
      }
      if (wasEditing) picked.editing.enable();
      renderPicked();
    }

    // ---- keyboard ----------------------------------------------------------
    document.addEventListener('keydown', ev => {
      if (!o.active()) return;
      if (/^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName || '')) return;
      const mod = ev.ctrlKey || ev.metaKey;
      const key = ev.key.toLowerCase();
      if (mod && key === 'z') {
        ev.preventDefault();
        if (ev.shiftKey) redo(); else undo();
      } else if (mod && key === 'y') {
        ev.preventDefault();
        redo();
      } else if (mod && key === 'c' && picked && !window.getSelection?.().toString()) {
        ev.preventDefault();
        copy();
      } else if (mod && key === 'v' && clipboard) {
        ev.preventDefault();
        paste();
      } else if (mod && key === 'd' && picked) {
        ev.preventDefault();
        duplicate();
      } else if (ev.key === 'Escape') {
        if (kind) { stop(); o.note('Drawing cancelled.'); }
        else if (picked) pick(null);
      } else if ((ev.key === 'Delete' || ev.key === 'Backspace') && picked) {
        ev.preventDefault();
        remove(picked);
      } else if (picked && ev.key.startsWith('Arrow')) {
        ev.preventDefault();
        const n = ev.shiftKey ? NUDGE_PX * 5 : NUDGE_PX;
        nudge(ev.key === 'ArrowLeft' ? -n : ev.key === 'ArrowRight' ? n : 0,
              ev.key === 'ArrowUp' ? -n : ev.key === 'ArrowDown' ? n : 0);
      }
    });
    document.addEventListener('keyup', ev => {
      if (o.active() && picked && ev.key.startsWith('Arrow')) commit();
    });

    if (o.listen) {
      map.on(L.Draw.Event.CREATED, ev => { claim(ev.layer); });
    }
    if (o.palette) {
      o.palette.addEventListener('click', ev => {
        const btn = ev.target.closest('.sketch-pick');
        if (btn) start(btn.dataset.kind, btn.dataset.geometry);
      });
    }

    history = [snapshot()];
    at = 0;

    return {
      starting: () => starting,
      group, start, stop, claim, commit, add, remove, clear, replace, each, copy, paste, duplicate,
      undo, redo, pick, setEditing, setRect, nudge, measure,
      get kind() { return kind; },
      get picked() { return picked; },
      get editing() { return editing; },
      get rect() { return rect; },
      get count() { return group.getLayers().length; },
      state,
    };
  }

  // The same row of buttons everywhere. They follow the editor's state, so
  // Undo is dimmed when there is nothing to undo and Duplicate when nothing is
  // picked, wherever the row happens to be.
  // Line icons for editing buttons and workspace tabs, drawn in the text's colour.
  const ICONS = {
    undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    redo: '<path d="m15 14 5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>',
    rect: '<rect x="4" y="6" width="16" height="12" rx="1.5"/>',
    move: '<path d="M12 2v20M2 12h20"/><path d="m9 5 3-3 3 3M9 19l3 3 3-3M5 9l-3 3 3 3M19 9l3 3-3 3"/>',
    copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    trash: '<path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14"/><path d="M10 11v6M14 11v6"/>',
    load: '<path d="M12 3v12M7 10l5 5 5-5M4 21h16"/>',
    save: '<path d="M5 3h11l3 3v15H5z"/><path d="M8 3v5h7V3M8 21v-7h8v7"/>',
    reset: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
    extent: '<path d="M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5"/>',
    features: '<rect x="3" y="3" width="9" height="9" rx="1"/><circle cx="16" cy="16" r="5"/>',
    zones: '<path d="M4 5h16v14H4zM4 12h16m-9-7v7m4 0v7"/>',
    edit: '<path d="m4 16 12-12 4 4L8 20H4zm10-10 4 4"/>',
    hammer: '<path d="m13 10-9 9 2 2 9-9m2 2 4-4-7-7-5 1 3 3-2 2z"/>',
    map: '<path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3zm6-3v15m6-12v15"/>',
    gameplay: '<path d="M8 7h8a4 4 0 0 1 4 3l1 4a3 3 0 0 1-5 3l-2-2h-4l-2 2a3 3 0 0 1-5-3l1-4a4 4 0 0 1 4-3z"/><path d="M8 10v4m-2-2h4m6 0h.1m2-2h.1"/>',
    roads: '<path d="M7 3 4 21M17 3l3 18M12 4v3m0 3v3m0 3v3"/>',
    buildings: '<path d="M4 21V7h8v14m0-10h8v10H4m3-10h2m-2 4h2m6 0h2"/>',
    land: '<path d="m3 19 6-12 4 7 3-5 5 10zm4-8 2 2 2-2"/>',
    forest: '<path d="m12 3-5 7h3l-5 7h14l-5-7h3zm0 14v4"/>',
    other: '<path d="M4 7h6m4 0h6M4 17h10m4 0h2"/><circle cx="12" cy="7" r="2"/><circle cx="16" cy="17" r="2"/>',
  };
  function icon(name) {
    return `<svg class="kd-ico" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ''}</svg>`;
  }

  // In groups: what was done (Undo, Redo), the shape (Rectangle, Move and
  // reshape, Duplicate), and Clear on its own at the end, out of the way.
  // With { rect: false } the row leaves out Rectangle, for a page that offers
  // it as a switch of its own (the Add tab's Draw areas as boxes).
  function toolbar(container, ed, { rect = true } = {}) {
    const groups = [
      ['history', [
        ['undo', 'undo', 'Undo', 'Undo (Ctrl+Z)', () => ed.undo(), true],
        ['redo', 'redo', 'Redo', 'Redo (Ctrl+Shift+Z)', () => ed.redo(), true],
      ]],
      ['shape', [
        ...(rect ? [['rect', 'rect', 'Box', 'Draw areas as a rectangle by dragging',
          () => ed.setRect(!ed.rect)]] : []),
        ['edit', 'move', 'Reshape', 'Move and reshape: drag corners; arrow keys nudge a picked shape',
          () => ed.setEditing(!ed.editing)],
        ['dupe', 'copy', 'Duplicate', 'Duplicate the picked shape (Ctrl+D, or Ctrl+C / Ctrl+V)', () => ed.duplicate()],
      ]],
      ['clear', [
        ['clear', 'trash', 'Clear', 'Remove everything (Undo brings it back)', () => ed.clear()],
      ]],
    ];
    container.classList.add('kd-bar');
    const buttons = {};
    for (const [group, defs] of groups) {
      const box = document.createElement('span');
      box.className = 'kd-group kd-group-' + group;
      box.setAttribute('role', 'group');
      for (const [id, ico, text, title, run, iconOnly] of defs) {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'btn kd-' + id + (iconOnly ? ' kd-icon-only' : '');
        b.innerHTML = icon(ico) + (iconOnly ? '' : '<span class="ws-clip"></span>');
        if (iconOnly) b.setAttribute('aria-label', text);
        else b.querySelector('span').textContent = text;
        b.title = title;
        b.addEventListener('click', run);
        box.appendChild(b);
        buttons[id] = b;
      }
      container.appendChild(box);
    }
    function refresh() {
      const s = ed.state();
      buttons.undo.disabled = !s.canUndo;
      buttons.redo.disabled = !s.canRedo;
      buttons.dupe.disabled = !s.picked;
      buttons.clear.disabled = !s.count;
      buttons.edit.classList.toggle('on', s.editing);
      if (buttons.rect) buttons.rect.classList.toggle('on', ed.rect);
    }
    return refresh;
  }

  window.KnoxDraw = { create, toolbar, icon };
})();
