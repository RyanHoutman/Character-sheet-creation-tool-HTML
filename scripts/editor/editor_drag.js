// Drag and drop (move elements, drag new ones from the Add menu) and span resize handles.
// The DOM only translates the pointer into a placement target; SheetPlacement decides what is allowed.
(() => {
  "use strict";
  const E = window.SheetEditor;
  const registry = window.SheetRegistry;
  const M = window.SheetModel;
  const P = window.SheetPlacement;
  const mm = 96 / 25.4;
  const gap = 1 * mm;
  let drag = null, preview = null;

  const elFor = id => E.root.querySelector(`.el[data-id="${id}"]`);
  const bodyOf = el => el.querySelector(":scope > .el-body, :scope > .el-inner > .el-body");
  const parentEl = el => el.parentElement?.closest(".el[data-id]");

  // Screen rectangle of grid cells (x, y, w, h) in a fixed body.
  function cellRect(body, layout, x, y, w, h) {
    const box = body.getBoundingClientRect();
    const cw = (box.width - (layout.cols - 1) * gap) / layout.cols;
    const ch = (box.height - (layout.rows - 1) * gap) / layout.rows;
    return { left: box.left + (x - 1) * (cw + gap), top: box.top + (y - 1) * (ch + gap), width: w * cw + (w - 1) * gap, height: h * ch + (h - 1) * gap };
  }

  function cellAt(body, layout, px, py) {
    const box = body.getBoundingClientRect();
    const clamp = (value, max) => Math.max(1, Math.min(max, value));
    return {
      x: clamp(Math.floor((px - box.left) / (box.width / layout.cols)) + 1, layout.cols),
      y: clamp(Math.floor((py - box.top) / (box.height / layout.rows)) + 1, layout.rows)
    };
  }

  function edgeTarget(host, node, px, py) {
    const box = host.getBoundingClientRect();
    const zone = 8 * mm;
    const near = { n: py - box.top, s: box.bottom - py, w: px - box.left, e: box.right - px };
    const vertical = near.n < near.s ? "n" : "s", horizontal = near.w < near.e ? "w" : "e";
    const hostId = host.dataset.id;
    if (near[vertical] < zone && near[horizontal] < zone) {
      const corner = vertical + horizontal;
      return { target: { kind: "corner", hostId, corner }, rect: cornerRect(box, corner) };
    }
    const side = Object.entries(near).sort((a, b) => a[1] - b[1])[0][0];
    const strip = host.querySelector(`:scope > .el-edge[data-side="${side}"]`);
    const along = side === "n" || side === "s" ? px : py;
    const items = strip ? Array.from(strip.children).filter(item => item.dataset.id !== node.id) : [];
    const index = items.filter(item => {
      const r = item.getBoundingClientRect();
      return (side === "n" || side === "s" ? r.left + r.width / 2 : r.top + r.height / 2) < along;
    }).length;
    return { target: { kind: "edge", hostId, side, index }, rect: sideRect(box, side, host) };
  }

  const cornerRect = (box, corner) => ({
    left: corner.endsWith("w") ? box.left - 2 : box.right - zoneSize() + 2,
    top: corner.startsWith("n") ? box.top - 2 : box.bottom - zoneSize() + 2, width: zoneSize(), height: zoneSize()
  });
  const zoneSize = () => 8 * mm;
  // The strip an edge item would land in; its ends only shrink for occupied corners.
  const sideRect = (box, side, host) => {
    const [a, b] = M.sideCorners[side].map(corner => host.querySelector(`:scope > .el-corner[data-corner="${corner}"]`) ? zoneSize() : 0);
    return side === "n" || side === "s"
      ? { left: box.left + a, width: box.width - a - b, top: side === "n" ? box.top - 4 : box.bottom - 4, height: 8 }
      : { top: box.top + a, height: box.height - a - b, left: side === "w" ? box.left - 4 : box.right - 4, width: 8 };
  };

  function freeTarget(container, body, node, px, py) {
    const areas = Array.from(body.children).filter(area => area.firstElementChild?.dataset.id !== node.id);
    const box = body.getBoundingClientRect();
    if (!areas.length) {
      return { target: { kind: "row", parentId: container.id, where: "end" }, rect: { left: box.left, top: box.top, width: box.width, height: Math.max(box.height, 4) } };
    }
    let best = null;
    for (const area of areas) {
      const r = area.getBoundingClientRect();
      const inside = px >= r.left && px <= r.right && py >= r.top && py <= r.bottom;
      const distance = inside ? -1 : Math.hypot(Math.max(r.left - px, 0, px - r.right), Math.max(r.top - py, 0, py - r.bottom));
      if (!best || distance < best.distance) best = { area, r, distance, inside };
    }
    const { area, r } = best;
    const refId = area.firstElementChild.dataset.id;
    const relX = (px - r.left) / r.width;
    let where;
    if (best.inside && relX < 0.2) where = "left";
    else if (best.inside && relX > 0.8) where = "right";
    else where = py < r.top + r.height / 2 ? "above" : "below";
    const line = where === "above" ? { left: box.left, width: box.width, top: r.top - gap / 2 - 2, height: 4 }
      : where === "below" ? { left: box.left, width: box.width, top: r.bottom + gap / 2 - 2, height: 4 }
        : { top: r.top, height: r.height, left: (where === "left" ? r.left - gap / 2 : r.right + gap / 2) - 2, width: 4 };
    return { target: { kind: "row", parentId: container.id, refId, where }, rect: line, line: true };
  }

  function fixedTarget(container, body, node, px, py) {
    const layout = container.layout;
    const { x, y } = cellAt(body, layout, px, py);
    const occupant = container.children.find(child => child.id !== node.id &&
      x >= child.place.x && x < child.place.x + child.place.w && y >= child.place.y && y < child.place.y + child.place.h);
    if (occupant && container.type !== "page") {
      // Dropping on an element inserts tracks at its nearest border (L7).
      const r = elFor(occupant.id).parentElement.getBoundingClientRect();
      const distances = [["x", occupant.place.x, px - r.left], ["x", occupant.place.x + occupant.place.w, r.right - px],
        ["y", occupant.place.y, py - r.top], ["y", occupant.place.y + occupant.place.h, r.bottom - py]];
      const [axis, at] = distances.sort((a, b) => a[2] - b[2])[0];
      const box = body.getBoundingClientRect();
      const lineAt = cellRect(body, layout, axis === "x" ? at : 1, axis === "y" ? at : 1, 1, 1);
      const rect = axis === "x"
        ? { left: (at > layout.cols ? box.right + gap / 2 : lineAt.left - gap / 2) - 2, width: 4, top: box.top, height: box.height }
        : { top: (at > layout.rows ? box.bottom + gap / 2 : lineAt.top - gap / 2) - 2, height: 4, left: box.left, width: box.width };
      return { target: { kind: "insert", parentId: container.id, axis, at, x, y }, rect, line: true, note: `Insert ${axis === "x" ? "columns" : "rows"}` };
    }
    const w = Math.min(node.place?.w || 1, layout.cols), h = Math.min(node.place?.h || 1, layout.rows);
    const cx = Math.min(x, layout.cols - w + 1), cy = Math.min(y, layout.rows - h + 1);
    return { target: { kind: "cell", parentId: container.id, x: cx, y: cy }, rect: cellRect(body, layout, cx, cy, w, h) };
  }

  function targetAt(px, py) {
    const node = drag.node;
    const hit = document.elementFromPoint(px, py)?.closest(".el[data-id]");
    if (!hit || !E.root.contains(hit)) return null;
    const attached = M.isAttached(node);
    const converts = !!registry.get(node.type).converts;
    if (attached || converts) {
      let host = hit;
      while (host && (host.dataset.category === "attached" || host.dataset.id === node.id)) host = parentEl(host);
      // Attached content snaps to the nearest edge; if it can convert, dropping well inside an element (or on a page)
      // places it in a cell instead. Containers that can convert attach only when dropped right on a border.
      const box = host?.getBoundingClientRect();
      const border = box ? Math.min(px - box.left, box.right - px, py - box.top, box.bottom - py) : Infinity;
      const band = attached ? (converts ? zoneSize() : Infinity) : 3 * mm;
      if (host && (host.dataset.type !== "page" || !converts) && border <= band) return edgeTarget(host, node, px, py);
      if (attached && !converts) return null;
    }
    let el = hit.dataset.id === node.id ? parentEl(hit) : hit;
    while (el && el.dataset.category !== "container") el = parentEl(el);
    if (!el) return null;
    const container = M.get(E.model, el.dataset.id).node;
    const body = bodyOf(el);
    return container.layout.mode === "free" ? freeTarget(container, body, node, px, py) : fixedTarget(container, body, node, px, py);
  }

  function tryPlace(model, source, target) {
    return P.place(model, source.id || M.copy(source.node), target, { edgeLength: E.edgeLength });
  }

  function showPreview(found) {
    if (!found) {
      preview.hidden = true;
      E.notify("Drop on a container, or on an element's edge for attached content.");
      return;
    }
    let error = null;
    try { tryPlace(M.copy(E.model), drag, found.target); } catch (problem) { error = problem.message; }
    Object.assign(preview.style, { left: `${found.rect.left}px`, top: `${found.rect.top}px`, width: `${found.rect.width}px`, height: `${found.rect.height}px` });
    preview.hidden = false;
    preview.classList.toggle("ui-invalid", !!error);
    preview.textContent = found.line ? "" : found.note || "";
    E.notify(error || found.note || `Drop to place the ${registry.get(drag.node.type).label}.`, !!error);
  }

  function onMove(event) {
    if (!drag) return;
    if (!drag.active) {
      if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 6) return;
      drag.active = true;
      document.body.classList.add("ui-dragging");
      E.finishText();
    }
    event.preventDefault();
    drag.found = targetAt(event.clientX, event.clientY);
    showPreview(drag.found);
  }

  function onUp() {
    removeEventListener("pointermove", onMove);
    removeEventListener("pointerup", onUp);
    removeEventListener("pointercancel", onUp);
    const current = drag;
    drag = null;
    preview.hidden = true;
    document.body.classList.remove("ui-dragging");
    if (!current?.active) return;
    // The pointerup also produces a click; ignore it so it does not add or reselect.
    E.suppressClick = true;
    setTimeout(() => { E.suppressClick = false; }, 0);
    if (!current.found) {
      E.notify("Nothing there to drop on.", true);
      return;
    }
    E.guarded(() => {
      const placed = E.change(model => tryPlace(model, current, current.found.target));
      E.selectedId = placed.id;
      E.refresh(false);
      E.notify(`Placed the ${registry.get(placed.type).label}.`);
    });
  }

  // source: { type } for a new element from the Add menu, or { id } to move an existing one.
  E.startDrag = (event, source) => {
    if (event.button !== 0 || !E.editing) return;
    const node = source.id ? M.get(E.model, source.id).node : M.create(source.type);
    drag = { ...source, node, x: event.clientX, y: event.clientY, active: false, found: null };
    addEventListener("pointermove", onMove);
    addEventListener("pointerup", onUp);
    addEventListener("pointercancel", onUp);
  };

  // ---- Span resize handles ------------------------------------------------------------------------------
  let handles = [];
  function placeHandles() {
    for (const handle of handles) handle.remove();
    handles = [];
    const found = E.editing && E.selected();
    if (!found || found.slot.kind !== "child") return;
    const el = elFor(found.node.id);
    if (!el) return;
    const area = el.parentElement.getBoundingClientRect();
    const free = found.parent.layout.mode === "free";
    for (const side of free ? ["e"] : ["e", "s"]) {
      const handle = document.createElement("div");
      handle.className = "ui-handle";
      handle.dataset.side = side;
      handle.title = side === "e" ? "Drag to change the column span" : "Drag to change the row span";
      Object.assign(handle.style, side === "e"
        ? { left: `${area.right - 4}px`, top: `${area.top + area.height / 2 - 12}px`, width: "8px", height: "24px" }
        : { left: `${area.left + area.width / 2 - 12}px`, top: `${area.bottom - 4}px`, width: "24px", height: "8px" });
      handle.addEventListener("pointerdown", event => startResize(event, found.node.id, side));
      E.ui.appendChild(handle);
      handles.push(handle);
    }
  }

  function startResize(event, nodeId, side) {
    event.preventDefault();
    event.stopPropagation();
    const { node, parent } = M.get(E.model, nodeId);
    const start = M.copy(E.model);
    let last = null;
    const move = moveEvent => {
      // Each refresh re-renders the sheet, so measure the current parent body every time.
      const box = bodyOf(elFor(parent.id)).getBoundingClientRect();
      const p = node.place;
      const changes = side === "e"
        ? { w: Math.max(1, Math.min(parent.layout.cols, Math.round((moveEvent.clientX - box.left) / (box.width / parent.layout.cols))) - p.x + 1) }
        : { h: Math.max(1, Math.min(parent.layout.rows, Math.round((moveEvent.clientY - box.top) / (box.height / parent.layout.rows))) - p.y + 1) };
      const key = JSON.stringify(changes);
      if (key === last) return;
      last = key;
      try {
        const next = M.copy(start);
        P.setPlace(next, nodeId, changes);
        E.model = next;
        E.refresh();
        E.notify(side === "e" ? `Column span ${changes.w}.` : `Row span ${changes.h}.`);
      } catch (error) { E.notify(error.message, true); }
    };
    const up = () => {
      removeEventListener("pointermove", move);
      removeEventListener("pointerup", up);
      if (JSON.stringify(E.model) === JSON.stringify(start)) return;
      E.history.push(JSON.stringify(start));
      E.future = [];
      E.refresh(false);
    };
    addEventListener("pointermove", move);
    addEventListener("pointerup", up);
  }

  E.handles = placeHandles;
  E.initDrag = () => {
    preview = document.createElement("div");
    preview.className = "ui-preview";
    preview.hidden = true;
    E.ui.appendChild(preview);
    E.root.addEventListener("pointerdown", event => {
      if (!E.editing || E.textEdit || event.target.closest("[contenteditable]")) return;
      const el = event.target.closest(".el[data-id]");
      if (!el || el.dataset.type === "page") return;
      E.startDrag(event, { id: el.dataset.id });
    });
    addEventListener("scroll", placeHandles, { passive: true });
    addEventListener("resize", placeHandles);
  };
})();
