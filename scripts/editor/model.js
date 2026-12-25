// The sheet is plain JSON: { version, pages: [pageNode] }. These helpers never touch the DOM.
(root => {
  "use strict";
  const registry = root.SheetRegistry;
  const sides = ["n", "e", "s", "w"];
  const corners = ["nw", "ne", "se", "sw"];
  // The corners at the start and end of each edge.
  const sideCorners = { n: ["nw", "ne"], e: ["ne", "se"], s: ["sw", "se"], w: ["nw", "sw"] };
  const copy = value => JSON.parse(JSON.stringify(value));
  const id = () => "e" + Math.random().toString(36).slice(2, 10);

  const isContainer = node => registry.get(node.type).category === "container";
  const isAttached = node => registry.get(node.type).category === "attached";
  const hasEdges = node => !isAttached(node) && node.type !== "page";

  // A node with all default parts for its type. `props` overrides the registry defaults.
  function create(type, props = {}) {
    const entry = registry.get(type);
    const node = { id: id(), type, props: { ...copy(entry.props), ...copy(props) } };
    if (entry.category === "container") {
      node.layout = { mode: entry.mode, cols: entry.cols, rows: entry.rows };
      node.children = [];
    }
    if (type !== "page" && entry.category !== "attached") {
      node.place = { x: 1, y: 1, w: 1, h: 1, width: null, height: null, align: "center" };
      node.edges = Object.fromEntries(sides.map(side => [side, { align: "center", items: [] }]));
      node.corners = Object.fromEntries(corners.map(corner => [corner, null]));
    }
    // Default children stack in free rows (e.g. a Stat block's saving throws above its skills).
    (entry.children ? entry.children() : []).forEach((child, index) => {
      const made = create(child.type, child.props);
      made.place.y = index + 1;
      node.children.push(made);
    });
    return node;
  }

  function blank() {
    return { version: 1, pages: [create("page")] };
  }

  // Calls fn(node, info) for every node, depth first. info = { parent, slot, page }.
  function walk(model, fn) {
    const visit = (node, parent, slot, page) => {
      if (fn(node, { parent, slot, page }) === false) return false;
      for (const child of node.children || []) if (visit(child, node, { kind: "child" }, page) === false) return false;
      for (const side of sides) for (const item of node.edges?.[side].items || []) {
        if (visit(item, node, { kind: "edge", side }, page) === false) return false;
      }
      for (const corner of corners) {
        const item = node.corners?.[corner];
        if (item && visit(item, node, { kind: "corner", corner }, page) === false) return false;
      }
    };
    model.pages.some((page, index) => visit(page, null, { kind: "page", index }, page) === false);
  }

  function find(model, nodeId) {
    let found = null;
    walk(model, (node, info) => {
      if (node.id !== nodeId) return;
      found = { node, ...info };
      return false;
    });
    return found;
  }

  function get(model, nodeId) {
    const found = find(model, nodeId);
    if (!found) throw new Error("That element no longer exists.");
    return found;
  }

  // Ancestors from the direct parent up to the page.
  function ancestors(model, nodeId) {
    const chain = [];
    let current = find(model, nodeId);
    while (current?.parent) {
      chain.push(current.parent);
      current = find(model, current.parent.id);
    }
    return chain;
  }

  function contains(node, nodeId) {
    let result = false;
    walk({ pages: [node] }, item => {
      if (item.id === nodeId) { result = true; return false; }
    });
    return result;
  }

  // Anything inside a container: children, edge items or corner items.
  function holdsAnything(node) {
    return !!(node.children?.length || sides.some(side => node.edges?.[side].items.length) ||
      corners.some(corner => node.corners?.[corner]));
  }

  // Free-rows containers number their rows 1..n with no gaps.
  function compactRows(container) {
    if (container.layout?.mode !== "free") return;
    const rows = [...new Set(container.children.map(child => child.place.y))].sort((a, b) => a - b);
    for (const child of container.children) child.place.y = rows.indexOf(child.place.y) + 1;
  }

  function rowCount(container) {
    return container.children.reduce((max, child) => Math.max(max, child.place.y), 0);
  }

  // Removes a node from wherever it is and returns it.
  function detach(model, nodeId) {
    const { node, parent, slot } = get(model, nodeId);
    if (slot.kind === "page") model.pages.splice(slot.index, 1);
    else if (slot.kind === "child") {
      parent.children.splice(parent.children.indexOf(node), 1);
      compactRows(parent);
    } else if (slot.kind === "edge") {
      const items = parent.edges[slot.side].items;
      items.splice(items.indexOf(node), 1);
    } else parent.corners[slot.corner] = null;
    return node;
  }

  // Deep copy with new ids for the node and everything inside it.
  function clone(node) {
    const result = copy(node);
    walk({ pages: [result] }, item => { item.id = id(); });
    return result;
  }

  // Fill in anything a saved file is missing, so older or hand-edited JSON still renders.
  function normalize(model) {
    if (!model || !Array.isArray(model.pages) || !model.pages.length) throw new Error("The sheet data has no pages.");
    const fix = (node, inCell) => {
      // Grid container, Shadowbox and Feature box became one Box type.
      const border = { grid: "none", shadowbox: "shadow", feature: node.props?.style || "stacked" }[node.type];
      if (border) {
        node.type = "box";
        node.props = { title: node.props?.title || "", border };
      }
      const fresh = create(node.type);
      node.id = node.id || fresh.id;
      node.props = { ...fresh.props, ...(node.props || {}) };
      if (fresh.layout) {
        node.layout = { ...fresh.layout, ...(node.layout || {}) };
        node.children = (node.children || []).map(child => fix(child, true));
      } else {
        delete node.layout;
        delete node.children;
      }
      if (inCell) {
        node.place = { ...fresh.place, ...(node.place || {}) };
        node.edges = Object.fromEntries(sides.map(side => [side, {
          align: node.edges?.[side]?.align || "center",
          items: (node.edges?.[side]?.items || []).map(item => fix(item, false))
        }]));
        node.corners = Object.fromEntries(corners.map(corner => [corner, node.corners?.[corner] ? fix(node.corners[corner], false) : null]));
      } else {
        delete node.place;
        delete node.edges;
        delete node.corners;
      }
      return node;
    };
    model.version = 1;
    model.pages = model.pages.map(page => {
      if (page.type !== "page") throw new Error("Every top-level element must be a page.");
      return fix(page, false);
    });
    return model;
  }

  root.SheetModel = {
    sides, corners, sideCorners, copy, create, blank, walk, find, get, ancestors, contains, holdsAnything,
    compactRows, rowCount, detach, clone, normalize, isContainer, isAttached, hasEdges
  };
})(typeof window !== "undefined" ? window : globalThis);
