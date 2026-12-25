// Every way an element lands somewhere (drag, click-add, duplicate, convert) goes through place().
// Functions mutate the model they are given and throw an Error with a user-facing message on rejection;
// the editor runs them on a copy and only keeps the copy when nothing was thrown.
(root => {
  "use strict";
  const registry = root.SheetRegistry;
  const M = root.SheetModel;
  const label = node => registry.get(node.type).label;
  const fail = message => { throw new Error(message); };

  const overlaps = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
  const others = (container, node) => container.children.filter(child => child !== node && child.id !== node.id);
  const free = (container, node, rect) => rect.x >= 1 && rect.y >= 1 &&
    rect.x + rect.w - 1 <= container.layout.cols &&
    (container.layout.mode === "free" || rect.y + rect.h - 1 <= container.layout.rows) &&
    !others(container, node).some(child => overlaps(rect, child.place));

  function clampSize(node) {
    const p = node.place;
    if (p.width != null) p.width = Math.max(1, Math.min(p.width, p.w));
    if (p.height != null) p.height = Math.max(1, Math.min(p.height, p.h));
  }

  // Switch between the container form and the attached form of the same drawing.
  function convert(node, type) {
    const result = M.create(type);
    result.id = node.id;
    if (registry.get(type).category === "attached") {
      if (M.holdsAnything(node)) fail(`Empty the ${label(node)} before attaching it to an edge.`);
      result.props.label = node.props.title || "";
    } else {
      result.props.title = node.props.label || "";
      if (node.props.value) {
        const text = M.create("text", { text: node.props.value });
        result.children.push(text);
      }
    }
    return result;
  }

  // The four placement rejections, then conversion between attached and container forms.
  function prepare(model, node, target) {
    if (node.type === "page") fail("The page cannot be placed.");
    const onEdge = target.kind === "edge" || target.kind === "corner";
    const host = M.get(model, onEdge ? target.hostId : target.parentId).node;
    if (host.id === node.id || M.contains(node, host.id)) fail("An element cannot be placed inside itself.");
    if (onEdge) {
      if (M.isAttached(host)) fail(`${label(host)} cannot hold other elements.`);
      if (host.type === "page") fail("The page has no edges or corners.");
    } else if (!M.isContainer(host)) fail(`${label(host)} cannot hold other elements.`);
    const converts = registry.get(node.type).converts;
    if (onEdge && !M.isAttached(node)) {
      if (!converts) fail("Only attached content can go on an edge or corner.");
      node = convert(node, converts);
    } else if (!onEdge && M.isAttached(node)) {
      if (!converts) fail("Attached content can only go on an edge or corner.");
      node = convert(node, converts);
    }
    return { host, node };
  }

  function edgeFits(host, side, node, edgeLength) {
    if (!edgeLength) return;
    const length = edgeLength(host.id, side);
    if (length == null) return;
    const items = host.edges[side].items.filter(item => !node || item.id !== node.id);
    if (node) items.push(node);
    if (!items.length) return;
    const need = items.reduce((sum, item) => sum + registry.get(item.type).size, 0) + registry.edge.gap * (items.length - 1);
    // Corner space is only reserved at the ends whose corner holds something.
    const reserved = M.sideCorners[side].filter(corner => host.corners[corner]).length * registry.edge.cornerReserve;
    if (need > length - reserved + 0.01) fail(node ? "That edge is full." : "The edge items next to that corner would no longer fit.");
  }

  // Fixed grid: try the requested span at (x, y), shrinking it only when the full span does not fit.
  function putInCell(host, node, x, y) {
    const { cols, rows } = host.layout;
    const p = node.place;
    const w = Math.min(p.w, cols), h = Math.min(p.h, rows);
    x = Math.max(1, Math.min(x, cols - w + 1));
    y = Math.max(1, Math.min(y, rows - h + 1));
    for (let tw = w; tw >= 1; tw--) for (let th = h; th >= 1; th--) {
      if (free(host, node, { x, y, w: tw, h: th })) {
        Object.assign(p, { x, y, w: tw, h: th });
        clampSize(node);
        host.children.push(node);
        return node;
      }
    }
    fail("That cell is taken.");
  }

  // L7: insert `count` tracks before line `at` on one axis; spans crossing the line grow.
  function insertTracks(host, axis, at, count) {
    const size = axis === "x" ? "cols" : "rows", span = axis === "x" ? "w" : "h";
    const limit = registry.limits[size];
    if (host.layout[size] + count > limit) fail(`A container can have at most ${limit} ${size === "cols" ? "columns" : "rows"}.`);
    for (const child of host.children) {
      const p = child.place;
      if (p[axis] >= at) p[axis] += count;
      else if (p[axis] + p[span] > at) p[span] += count;
    }
    host.layout[size] += count;
  }

  function firstFreeCell(host, node) {
    const { cols, rows } = host.layout;
    for (const size of [[node.place.w, node.place.h], [1, 1]]) {
      const [w, h] = [Math.min(size[0], cols), Math.min(size[1], rows)];
      for (let y = 1; y + h - 1 <= rows; y++) for (let x = 1; x + w - 1 <= cols; x++) {
        if (free(host, node, { x, y, w, h })) return { x, y, w, h };
      }
    }
    fail(`No free cell in the ${label(host)}. Add rows or columns first.`);
  }

  // Free rows: new row above/below a reference, or beside it in the same row.
  function putInRow(host, node, refId, where) {
    const p = node.place;
    const cols = host.layout.cols;
    p.h = 1;
    p.w = Math.min(p.w, cols);
    const ref = refId && host.children.find(child => child.id === refId && child.id !== node.id);
    if (!ref || where === "end") {
      Object.assign(p, { x: 1, y: M.rowCount(host) + 1 });
    } else if (where === "above" || where === "below") {
      const y = ref.place.y + (where === "below" ? 1 : 0);
      for (const child of host.children) if (child.place.y >= y) child.place.y++;
      Object.assign(p, { x: Math.max(1, Math.min(ref.place.x, cols - p.w + 1)), y });
    } else {
      const row = ref.place.y;
      const used = new Set(host.children.filter(child => child.place.y === row && child.id !== node.id)
        .flatMap(child => Array.from({ length: child.place.w }, (_, i) => child.place.x + i)));
      const step = where === "left" ? -1 : 1;
      let column = where === "left" ? ref.place.x - 1 : ref.place.x + ref.place.w;
      const run = [];
      while (run.length < p.w && column >= 1 && column <= cols && !used.has(column)) { run.push(column); column += step; }
      if (!run.length) fail(`No free column beside the ${label(ref)}.`);
      Object.assign(p, { x: Math.min(...run), y: row, w: run.length });
    }
    clampSize(node);
    host.children.push(node);
    M.compactRows(host);
    return node;
  }

  /*
   * target kinds:
   *   { kind: "auto",   parentId }                      click-add / duplicate into a container
   *   { kind: "cell",   parentId, x, y }                fixed grid cell
   *   { kind: "insert", parentId, axis, at, x, y }      fixed grid: insert tracks before line `at` (not on pages)
   *   { kind: "row",    parentId, refId, where }        free rows: above | below | left | right | end
   *   { kind: "edge",   hostId, side, index }           attached content on an edge list
   *   { kind: "corner", hostId, corner }                attached content in a corner slot
   * options.edgeLength(hostId, side) returns the edge length in mm, for the edge-fit rule.
   */
  function place(model, nodeOrId, target, options = {}) {
    const moving = typeof nodeOrId === "string";
    let node = moving ? M.get(model, nodeOrId).node : nodeOrId;
    const prepared = prepare(model, node, target);
    const host = prepared.host;
    if (moving) M.detach(model, node.id);
    node = prepared.node;
    if (target.kind === "edge") {
      edgeFits(host, target.side, node, options.edgeLength);
      const items = host.edges[target.side].items;
      items.splice(target.index == null ? items.length : Math.max(0, Math.min(target.index, items.length)), 0, node);
      return node;
    }
    if (target.kind === "corner") {
      if (host.corners[target.corner]) fail("That corner already has an attachment.");
      host.corners[target.corner] = node;
      try {
        for (const side of M.sides.filter(side => M.sideCorners[side].includes(target.corner))) {
          edgeFits(host, side, null, options.edgeLength);
        }
      } catch (error) {
        host.corners[target.corner] = null;
        throw error;
      }
      return node;
    }
    if (host.layout.mode === "free") {
      if (target.kind === "row") return putInRow(host, node, target.refId, target.where);
      return putInRow(host, node, null, "end");
    }
    if (target.kind === "auto") {
      Object.assign(node.place, firstFreeCell(host, node));
      clampSize(node);
      host.children.push(node);
      return node;
    }
    if (target.kind === "insert") {
      if (host.type === "page") fail("That cell is taken.");
      const span = target.axis === "x" ? Math.max(1, node.place.w) : Math.max(1, node.place.h);
      insertTracks(host, target.axis, target.at, span);
      return putInCell(host, node, target.axis === "x" ? target.at : target.x, target.axis === "y" ? target.at : target.y);
    }
    return putInCell(host, node, target.x, target.y);
  }

  // Attach to the first free corner, then the end of the top edge.
  function attach(model, node, hostId, options = {}) {
    const host = M.get(model, hostId).node;
    if (!M.hasEdges(host)) return place(model, node, { kind: "corner", hostId, corner: "ne" }, options);
    const corner = ["ne", "nw", "se", "sw"].find(name => !host.corners[name]);
    return place(model, node, corner ? { kind: "corner", hostId, corner } : { kind: "edge", hostId, side: "n" }, options);
  }

  // The container that click-add uses for the current selection.
  function addHost(model, selectedId) {
    let current = selectedId && M.find(model, selectedId);
    while (current && !M.isContainer(current.node)) current = current.parent && M.find(model, current.parent.id);
    return current ? current.node : model.pages[0];
  }

  function duplicate(model, nodeId, options = {}) {
    const { node, parent, slot } = M.get(model, nodeId);
    const copy = M.clone(node);
    if (slot.kind === "page") {
      model.pages.splice(slot.index + 1, 0, copy);
      return copy;
    }
    if (slot.kind === "edge" || slot.kind === "corner") return attach(model, copy, parent.id, options);
    if (parent.layout.mode === "free") return place(model, copy, { kind: "row", parentId: parent.id, refId: node.id, where: "below" }, options);
    return place(model, copy, { kind: "auto", parentId: parent.id }, options);
  }

  function remove(model, nodeId) {
    const { slot } = M.get(model, nodeId);
    if (slot.kind === "page" && model.pages.length === 1) fail("A sheet needs at least one page.");
    M.detach(model, nodeId);
  }

  // Proportional rescale of one axis when it shrinks; growing just appends empty tracks.
  function rescale(container, axis, from, to) {
    if (to >= from) return;
    const span = axis === "x" ? "w" : "h";
    for (const child of container.children) {
      const p = child.place;
      const start = Math.floor((p[axis] - 1) * to / from) + 1;
      const end = Math.max(start, Math.ceil((p[axis] - 1 + p[span]) * to / from));
      p[axis] = start;
      p[span] = end - start + 1;
      clampSize(child);
    }
  }

  function checkGrid(container) {
    const kids = container.children;
    kids.forEach((child, index) => {
      const p = child.place;
      if (p.x + p.w - 1 > container.layout.cols || (container.layout.mode === "fixed" && p.y + p.h - 1 > container.layout.rows)) {
        fail(`The ${label(child)} would not fit.`);
      }
      if (kids.slice(index + 1).some(other => overlaps(p, other.place))) fail("Elements would overlap. Move or shrink them first.");
    });
  }

  // Changes mode, columns or rows of a container.
  function setLayout(model, nodeId, changes) {
    const node = M.get(model, nodeId).node;
    if (!M.isContainer(node)) fail(`${label(node)} has no layout.`);
    const layout = node.layout;
    if (changes.mode && changes.mode !== layout.mode) {
      if (!["fixed", "free"].includes(changes.mode)) fail("Choose Fixed grid or Free rows.");
      for (const child of node.children) child.place.h = 1;
      if (changes.mode === "free") {
        // Fixed -> free: every distinct start row becomes one row.
        layout.mode = "free";
        M.compactRows(node);
      } else {
        layout.mode = "fixed";
        layout.rows = Math.max(1, M.rowCount(node));
      }
    }
    for (const [size, axis] of [["cols", "x"], ["rows", "y"]]) {
      if (changes[size] == null || changes[size] === layout[size]) continue;
      const value = Number(changes[size]);
      const limit = registry.limits[size];
      if (!Number.isInteger(value) || value < 1 || value > limit) fail(`${size === "cols" ? "Columns" : "Rows"} must be a whole number from 1 to ${limit}.`);
      if (size === "rows" && layout.mode === "free") continue;
      rescale(node, axis, layout[size], value);
      layout[size] = value;
    }
    checkGrid(node);
  }

  // Position, span, visible size and alignment of an element in a cell.
  function setPlace(model, nodeId, changes) {
    const { node, parent, slot } = M.get(model, nodeId);
    if (slot.kind !== "child") fail("Only elements in a grid have a position.");
    const p = { ...node.place, ...changes };
    // Shrinking a span clamps the visible size; only an explicit Width/Height above the span is an error.
    if (!("width" in changes) && p.width != null) p.width = Math.min(p.width, p.w);
    if (!("height" in changes) && p.height != null) p.height = Math.min(p.height, p.h);
    for (const key of ["x", "y", "w", "h"]) {
      if (!Number.isInteger(p[key]) || p[key] < 1) fail("Positions and spans must be whole numbers of at least 1.");
    }
    for (const key of ["width", "height"]) {
      if (p[key] != null && (!Number.isInteger(p[key]) || p[key] < 1)) fail("Width and Height must be whole numbers of at least 1.");
    }
    if (p.width != null && p.width > p.w) fail("Width cannot be larger than the column span.");
    if (p.height != null && p.height > p.h) fail("Height cannot be larger than the row span.");
    if (!registry.alignments.some(([value]) => value === p.align)) fail("Choose a valid alignment.");
    if (parent.layout.mode === "free") p.h = 1;
    if (!free(parent, node, p)) fail("That area is outside the grid or overlaps another element.");
    Object.assign(node.place, p);
    if (parent.layout.mode === "free") M.compactRows(parent);
  }

  // Arrow buttons. Fixed grids move one cell; free rows move within the row or to a new row.
  function move(model, nodeId, direction) {
    const { node, parent, slot } = M.get(model, nodeId);
    if (slot.kind !== "child") fail("Only elements in a grid can be moved with the arrows.");
    const p = node.place;
    if (direction === "left" || direction === "right") return setPlace(model, nodeId, { x: p.x + (direction === "left" ? -1 : 1) });
    if (parent.layout.mode === "fixed") return setPlace(model, nodeId, { y: p.y + (direction === "up" ? -1 : 1) });
    const sameRow = parent.children.filter(child => child.place.y === p.y);
    const up = direction === "up";
    if (sameRow.length > 1) {
      // Split off into a new row on that side.
      for (const child of parent.children) if (child !== node && child.place.y >= p.y + (up ? 0 : 1)) child.place.y++;
      if (!up) p.y++;
    } else {
      const target = p.y + (up ? -1 : 1);
      if (target < 1 || target > M.rowCount(parent)) fail(`Already at the ${up ? "top" : "bottom"}.`);
      for (const child of parent.children) if (child.place.y === target) child.place.y = p.y;
      p.y = target;
    }
    M.compactRows(parent);
  }

  root.SheetPlacement = {
    overlaps, place, attach, addHost, duplicate, remove, setLayout, setPlace, move, insertTracks, convert, checkGrid
  };
})(typeof window !== "undefined" ? window : globalThis);
