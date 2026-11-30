(() => {
  "use strict";
  if (window.SheetLayout) return;

  const MAX = 24;
  const TOLERANCE = 0.012;
  const skipped = new Set(["SCRIPT", "TEMPLATE", "STYLE", "LINK", "META", "BR"]);
  // Components keep their internal layout; they are moved and sized as a whole.
  const leaves = [
    ".namebanner", ".statbox", ".skills[data-list-mode]", ".saving_throws[data-list-mode]", ".skill_banner", ".hpbox", ".simplebox", ".levelbox", ".smallbox", ".shieldbox", ".spell_slots", ".attack_list", ".spell_list", ".spellslot_column",
    ".levelup_hp", ".weapon_line", ".weapon_line_headers", ".spell_line", "inventory-section", "inventory-line",
    "table", "dl", "rage-column", "img", "svg", "p", "hr", ".text", ".boxLabelInside", "boxlabel-inside",
    ".boxLabelOutside", ".textbox_stacked_top", ".textbox_stacked_middle", ".textbox_stacked_bottom",
    ".textbox_stacked_lone", ".text_lines", ".name", ".level"
  ].join(",");
  const componentParts = ".spellslot_column, rage-column, .levelup_hp, .text_lines, dt, td, tr, tbody";
  const blocks = [
    ".shadowbox", "shadow-box", ".textbox_big", "textbox-big", ".textbox_paper", "textbox-paper",
    ".textbox_stacked_top", ".textbox_stacked_middle", ".textbox_stacked_bottom", ".textbox_stacked_lone",
    ".statbox", ".skills[data-list-mode]", ".saving_throws[data-list-mode]", ".skill_banner", ".weapon_line", ".spell_line", "inventory-section", "inventory-line",
    ".simplebox", ".levelbox", ".smallbox", ".shieldbox", ".spell_slots", ".attack_list", ".spell_list", ".namebanner", "table", "grid-container", "column-container", ".column", "[data-layout]"
  ].join(",");
  // Stat blocks have a fixed drawing size: in a grid they only get an alignment inside their span, never a cell size.
  const fixedSize = ".statbox";
  // Drawings that keep their normal size when unsized or 1x1; larger sizes cover exactly that many cells.
  const naturalSize = ".levelbox, .smallbox, .shieldbox, .skill_banner, .namebanner, img";
  const alignments = [
    ["center", "Center"], ["top-left", "Top left"], ["top", "Top"], ["top-right", "Top right"],
    ["left", "Left"], ["right", "Right"], ["bottom-left", "Bottom left"], ["bottom", "Bottom"],
    ["bottom-right", "Bottom right"]
  ];
  const placement = ["grid-column", "grid-column-start", "grid-column-end", "grid-row", "grid-row-start", "grid-row-end", "grid-area"];
  const templates = ["grid-template-columns", "grid-template-rows", "grid-template", "grid-auto-flow", "grid-auto-columns", "grid-auto-rows"];

  const isContainer = element => !!element && element.nodeType === 1 && element.hasAttribute("data-layout");
  const mode = container => container.getAttribute("data-layout");
  const sizing = container => mode(container) === "stack" ? null : container.getAttribute("data-track-sizing") || "fixed";
  // A shadowbox title sits above the cells: it is not a grid child and never takes up a row or column.
  const titleSelector = "[data-shadowbox-title], .boxLabelInside, boxlabel-inside";
  const isShadowboxTitle = (child, container) => !!container && container.matches(".shadowbox,shadow-box") &&
    child.parentElement === container && child.matches(titleSelector);
  const hasShadowboxTitle = element => isContainer(element) && element.matches(".shadowbox,shadow-box") &&
    Array.from(element.children).some(child => child.matches(titleSelector));
  const number = (element, name, fallback) => {
    const value = parseInt(element.style.getPropertyValue(name), 10);
    return Number.isFinite(value) && value > 0 ? value : fallback;
  };
  const size = container => ({ cols: number(container, "--cols", 1), rows: number(container, "--rows", 1) });
  const place = element => ({
    x: number(element, "--x", 1), y: number(element, "--y", 1),
    w: number(element, "--w", 1), h: number(element, "--h", 1)
  });

  function items(container) {
    return Array.from(container.children).filter(child => {
      if (skipped.has(child.tagName) || child.hasAttribute("data-sheet-runtime")) return false;
      if (isShadowboxTitle(child, container)) return false;
      const style = getComputedStyle(child);
      return style.display !== "none" && style.position !== "absolute" && style.position !== "fixed";
    });
  }

  // Size in cells inside the span. Without --width/--height an element fills its whole span,
  // except drawings with a natural size, which then show as a single cell.
  const sized = element => element.style.getPropertyValue("--width") !== "";
  const extent = element => {
    const value = place(element);
    const fallback = element.matches(naturalSize) ? { w: 1, h: 1 } : value;
    return {
      width: Math.min(value.w, number(element, "--width", fallback.w)),
      height: Math.min(value.h, number(element, "--height", fallback.h))
    };
  };

  // Converting cells to lengths needs the parent's gaps, which CSS cannot read from a child, so they are copied in.
  function syncGap(element) {
    const parent = element.parentElement;
    if (sized(element) && parent && isContainer(parent) && mode(parent) === "grid") {
      const style = getComputedStyle(parent);
      for (const [name, gap] of [["--cell-gap-x", style.columnGap], ["--cell-gap-y", style.rowGap]]) {
        element.style.setProperty(name, `${+(parseFloat(gap) || 0).toFixed(4)}px`);
      }
    } else {
      element.style.removeProperty("--cell-gap-x");
      element.style.removeProperty("--cell-gap-y");
    }
    if (!element.getAttribute("style")?.trim()) element.removeAttribute("style");
  }

  function syncGaps(root = document) {
    root.querySelectorAll('[style*="--width"], [style*="--cell-gap"]').forEach(syncGap);
  }

  function setExtent(element, value) {
    if (!value) {
      element.style.removeProperty("--width");
      element.style.removeProperty("--height");
    } else {
      const span = place(element);
      element.style.setProperty("--width", String(Math.max(1, Math.min(span.w, value.width))));
      element.style.setProperty("--height", String(Math.max(1, Math.min(span.h, value.height))));
    }
    syncGap(element);
  }

  function setPlace(element, container, value) {
    const size = sized(element) ? extent(element) : null;
    for (const property of placement) element.style.removeProperty(property);
    for (const name of ["--x", "--y", "--w", "--h"]) element.style.removeProperty(name);
    if (mode(container) === "grid") {
      for (const name of ["x", "y", "w", "h"]) element.style.setProperty(`--${name}`, String(value[name]));
    } else if (value.w > 1) {
      element.style.setProperty("--w", String(value.w));
    }
    if (size && mode(container) === "grid") setExtent(element, size);
    else syncGap(element);
    if (!element.getAttribute("style")?.trim()) element.removeAttribute("style");
  }

  function setSize(container, layoutMode, cols, rows) {
    container.setAttribute("data-layout", layoutMode);
    for (const property of templates) container.style.removeProperty(property);
    container.style.setProperty("--cols", String(cols));
    if (layoutMode === "grid") container.style.setProperty("--rows", String(rows));
    else container.style.removeProperty("--rows");
  }

  const overlaps = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

  // True when value fits inside the container's cells without covering another child.
  function fits(container, value, except = []) {
    const { cols, rows } = size(container);
    if (value.w < 1 || value.x < 1 || value.x + value.w - 1 > cols) return false;
    if (mode(container) !== "grid") return true;
    if (value.h < 1 || value.y < 1 || value.y + value.h - 1 > rows) return false;
    return !items(container).some(other => !except.includes(other) && overlaps(value, place(other)));
  }

  // Keep the old area reserved, growing right/down first and then back towards left/up.
  function expand(container, value, w, h, except = []) {
    const { cols, rows } = size(container);
    if (w < value.w || h < value.h || w > cols || h > rows) return null;
    for (let y = Math.min(value.y, rows - h + 1); y >= Math.max(1, value.y + value.h - h); y--) {
      for (let x = Math.min(value.x, cols - w + 1); x >= Math.max(1, value.x + value.w - w); x--) {
        const next = { x, y, w, h };
        if (fits(container, next, except)) return next;
      }
    }
    return null;
  }

  // First free cell in reading order, grown to the requested size where possible.
  function freeSpot(container, w = 1, h = 1, except = [], exact = false) {
    const { cols, rows } = size(container);
    if (exact && (w > cols || h > rows)) return null;
    w = Math.min(w, cols);
    h = Math.min(h, rows);
    for (let y = 1; y <= rows; y++) {
      for (let x = 1; x <= cols; x++) {
        if (exact) {
          const spot = { x, y, w, h };
          if (fits(container, spot, except)) return spot;
          continue;
        }
        if (!fits(container, { x, y, w: 1, h: 1 }, except)) continue;
        let spot = { x, y, w: 1, h: 1 };
        while (spot.w < w && fits(container, { ...spot, w: spot.w + 1 }, except)) spot.w++;
        while (spot.h < h && fits(container, { ...spot, h: spot.h + 1 }, except)) spot.h++;
        return spot;
      }
    }
    return null;
  }

  function contentBox(element) {
    const style = getComputedStyle(element);
    const rect = element.getBoundingClientRect();
    const left = rect.left + element.clientLeft + parseFloat(style.paddingLeft);
    const top = rect.top + element.clientTop + parseFloat(style.paddingTop);
    const width = element.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
    const height = element.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
    return { left, top, width, height, right: left + width, bottom: top + height };
  }

  // Positions of the grid tracks as rendered, in viewport pixels.
  function tracks(element, axis) {
    const style = getComputedStyle(element);
    const box = contentBox(element);
    const sizes = (axis === "x" ? style.gridTemplateColumns : style.gridTemplateRows)
      .split(/\s+/).map(parseFloat).filter(Number.isFinite);
    if (!sizes.length) return null;
    const gap = parseFloat(axis === "x" ? style.columnGap : style.rowGap) || 0;
    const length = axis === "x" ? box.width : box.height;
    const free = Math.max(0, length - sizes.reduce((sum, value) => sum + value, 0) - gap * (sizes.length - 1));
    const distribution = axis === "x" ? style.justifyContent : style.alignContent;
    let offset = 0;
    let extra = 0;
    if (/center/.test(distribution)) offset = free / 2;
    else if (/end/.test(distribution)) offset = free;
    else if (/space-evenly/.test(distribution)) { extra = free / (sizes.length + 1); offset = extra; }
    else if (/space-around/.test(distribution)) { extra = free / sizes.length; offset = extra / 2; }
    else if (/space-between/.test(distribution) && sizes.length > 1) extra = free / (sizes.length - 1);
    let position = (axis === "x" ? box.left : box.top) + offset;
    const result = sizes.map(value => {
      const track = { start: position, end: position + value };
      position += value + gap + extra;
      return track;
    });
    // The title has a separate CSS grid row; cell coordinates start below it.
    if (axis === "y" && hasShadowboxTitle(element)) result.shift();
    return result.length ? result : null;
  }

  // Grid lines of a container in viewport pixels: lines[0] is the start edge, lines[n] the end edge.
  function lines(container, axis) {
    const rendered = mode(container) === "grid" || axis === "x" ? tracks(container, axis) : null;
    const box = contentBox(container);
    if (!rendered) return [axis === "x" ? box.left : box.top, axis === "x" ? box.right : box.bottom];
    const result = [rendered[0].start];
    rendered.forEach((track, index) => {
      const next = rendered[index + 1];
      result.push(next ? (track.end + next.start) / 2 : track.end);
    });
    return result;
  }

  function area(container, value) {
    const columns = tracks(container, "x"), rows = tracks(container, "y");
    const firstColumn = columns?.[value.x - 1], lastColumn = columns?.[value.x + value.w - 2];
    const firstRow = rows?.[value.y - 1], lastRow = rows?.[value.y + value.h - 2];
    if (!firstColumn || !lastColumn || !firstRow || !lastRow) return null;
    const left = firstColumn.start, top = firstRow.start;
    const right = lastColumn.end, bottom = lastRow.end;
    return { left, top, right, bottom, width: right - left, height: bottom - top };
  }

  function nearest(list, value) {
    let best = 0;
    list.forEach((line, index) => { if (Math.abs(line - value) < Math.abs(list[best] - value)) best = index; });
    return best;
  }

  function startTrack(list, value) {
    let index = 0;
    list.forEach((track, i) => { if (track.start <= value + 0.5) index = i; });
    return index;
  }

  function endTrack(list, value, from) {
    const index = list.findIndex((track, i) => i >= from && track.end >= value - 0.5);
    return index < 0 ? list.length - 1 : index;
  }

  // Area each child occupies in its parent, as fractions of the parent's content box.
  function measure(container, children) {
    let box = contentBox(container);
    const display = getComputedStyle(container).display;
    const grid = /grid/.test(display);
    const columns = grid ? tracks(container, "x") : null;
    const rowTracks = grid ? tracks(container, "y") : null;
    if (hasShadowboxTitle(container) && rowTracks?.length) {
      const top = rowTracks[0].start;
      box = { ...box, top, height: box.bottom - top };
    }
    const equal = list => !!list && Math.max(...list.map(t => t.end - t.start)) <=
      1.1 * Math.min(...list.map(t => t.end - t.start)) + 0.5;
    return children.map(child => {
      const rect = child.getBoundingClientRect();
      const style = getComputedStyle(child);
      let left = rect.left - parseFloat(style.marginLeft);
      let right = rect.right + parseFloat(style.marginRight);
      let top = rect.top - parseFloat(style.marginTop);
      let bottom = rect.bottom + parseFloat(style.marginBottom);
      let span = null;
      if (columns && rowTracks) {
        const c0 = startTrack(columns, rect.left);
        const c1 = endTrack(columns, rect.right, c0);
        const r0 = startTrack(rowTracks, rect.top);
        const r1 = endTrack(rowTracks, rect.bottom, r0);
        left = columns[c0].start; right = columns[c1].end;
        top = rowTracks[r0].start;
        span = { c0, c1, r0, r1 };
      }
      return {
        element: child, span, tracks: columns?.length || 1, rowCount: rowTracks?.length || 1,
        equalTracks: equal(columns), equalRows: equal(rowTracks),
        l: (left - box.left) / box.width, r: (right - box.left) / box.width,
        t: (top - box.top) / box.height, b: (bottom - box.top) / box.height,
        top: rect.top, bottom: rect.bottom
      };
    });
  }

  function divisions(edges, valid) {
    let best = null;
    for (let n = 1; n <= MAX; n++) {
      if (!valid(n)) continue;
      const error = Math.max(0, ...edges.map(edge => Math.abs(edge * n - Math.round(edge * n)) / n));
      if (error <= TOLERANCE) return n;
      if (!best || error < best.error) best = { n, error };
    }
    return best?.n || null;
  }

  function candidate(element) {
    if (element.matches(leaves) || element.closest(".hpbox, .namebanner, .statbox, inventory-section, table")) return false;
    const children = items(element);
    // Empty column wrappers stay containers so blocks can be dropped into them later.
    if (!children.length) return element.matches("grid-container, .column") && !decorated(element);
    if (children.some(child => child.matches(componentParts))) return false;
    return children.some(child => child.matches(blocks) || candidate(child));
  }

  function stackPlan(element, measured) {
    let cols;
    let spans;
    if (measured.length && measured[0].span && measured[0].equalTracks && measured[0].tracks <= MAX) {
      cols = measured[0].tracks;
      spans = measured.map(item => ({ x: item.span.c0 + 1, w: item.span.c1 - item.span.c0 + 1 }));
    } else {
      cols = divisions(measured.flatMap(item => [item.l, item.r]), n =>
        measured.every(item => Math.round(item.r * n) > Math.round(item.l * n))) || 1;
      spans = measured.map(item => {
        const x = Math.min(cols - 1, Math.max(0, Math.round(item.l * cols)));
        return { x: x + 1, w: Math.max(1, Math.min(cols - x, Math.round(item.r * cols) - x)) };
      });
    }
    // Stacks place children in document order; only accept this when that reproduces the current layout.
    const flowRows = [];
    let column = 1;
    let row = 0;
    for (const [index, item] of measured.entries()) {
      const { x, w } = spans[index];
      if (column + w - 1 > cols) { row++; column = 1; }
      if (x !== column) return null;
      (flowRows[row] ||= []).push(item);
      column += w;
      if (column > cols) { row++; column = 1; }
    }
    const rowList = flowRows.filter(Boolean);
    for (const [index, list] of rowList.entries()) {
      if (Math.max(...list.map(item => item.top)) > Math.min(...list.map(item => item.bottom))) return null;
      if (index && Math.min(...list.map(item => item.top)) < Math.max(...rowList[index - 1].map(item => item.top)) + 1) return null;
    }
    return { mode: "stack", cols, rows: 1, places: spans.map(span => ({ ...span, y: 1, h: 1 })) };
  }

  const boxes = ".shadowbox, shadow-box, .textbox_big, textbox-big, .textbox_paper, textbox-paper, " +
    ".textbox_stacked_top, .textbox_stacked_middle, .textbox_stacked_bottom, .textbox_stacked_lone";

  function decorated(element) {
    if (element.matches(boxes)) return true;
    return [null, "::before", "::after"].some(pseudo => {
      const style = getComputedStyle(element, pseudo);
      if (pseudo && style.content === "none") return false;
      return style.backgroundImage !== "none" || style.boxShadow !== "none" ||
        !/rgba\(0, 0, 0, 0\)|transparent/.test(style.backgroundColor) ||
        ["Top", "Right", "Bottom", "Left"].some(side => parseFloat(style[`border${side}Width`]) > 0 && style[`border${side}Style`] !== "none");
    });
  }

  function gridPlan(element, measured) {
    // A CSS grid with near-equal tracks keeps its own cells, which is simpler to edit than a fine fraction grid.
    const first = measured[0];
    if (first?.span && first.equalTracks && first.equalRows && first.tracks <= MAX && first.rowCount <= MAX) {
      const cells = measured.map(({ span }) => ({ x: span.c0 + 1, w: span.c1 - span.c0 + 1, y: span.r0 + 1, h: span.r1 - span.r0 + 1 }));
      if (!cells.some((a, i) => cells.some((b, j) => j > i && overlaps(a, b)))) {
        return { mode: "grid", cols: first.tracks, rows: first.rowCount, places: cells };
      }
    }
    const columnEdges = measured.flatMap(item => [item.l, item.r]);
    const cols = divisions(columnEdges, n => measured.every(item => Math.round(item.r * n) > Math.round(item.l * n))) || 1;
    // Plain wrappers (columns) are extended down to the next obstacle, so only their top edge has to be matched.
    const fill = measured.map(item => candidate(item.element) && !decorated(item.element));
    const xs = measured.map(item => {
      const x = Math.max(0, Math.min(cols - 1, Math.round(item.l * cols)));
      return { x: x + 1, w: Math.max(1, Math.min(cols - x, Math.round(item.r * cols) - x)) };
    });
    // Containers are extended down to the next obstacle, so only their top edge has to be matched.
    const rowEdges = measured.flatMap((item, index) => fill[index] ? [item.t] : [item.t, item.b]);
    let placed = null;
    const attempt = rows => {
      const result = measured.map((item, index) => {
        const y = Math.max(0, Math.min(rows - 1, Math.round(item.t * rows)));
        const bottom = Math.max(y + 1, Math.min(rows, Math.round(Math.min(1, item.b) * rows)));
        return { ...xs[index], y: y + 1, h: bottom - y };
      });
      for (let i = 0; i < result.length; i++) {
        for (let j = i + 1; j < result.length; j++) if (overlaps(result[i], result[j])) return null;
      }
      return result;
    };
    const rows = divisions(rowEdges, n => !!attempt(n) &&
      measured.every((item, index) => !fill[index] || Math.round(item.t * n) <= item.t * n + 0.05)) ||
      divisions(rowEdges, n => !!attempt(n));
    if (!rows) return null;
    placed = attempt(rows);
    // Grow column-like containers into the free space below them, and give clipped boxes their last row back.
    placed.forEach((value, index) => {
      const free = next => !placed.some((other, otherIndex) => otherIndex !== index && overlaps(next, other));
      if (!fill[index]) {
        const next = { ...value, h: value.h + 1 };
        if (measured[index].b * rows > value.y - 1 + value.h + 0.05 && value.y + value.h <= rows && free(next)) value.h++;
        return;
      }
      while (value.y + value.h <= rows && free({ ...value, h: value.h + 1 })) value.h++;
    });
    return { mode: "grid", cols, rows, places: placed };
  }

  function planTree(element, forceGrid, problems) {
    const children = items(element);
    const measured = measure(element, children);
    let plan = !forceGrid && stackPlan(element, measured);
    if (!plan) plan = gridPlan(element, measured);
    if (!plan) {
      problems.push(element);
      return null;
    }
    return {
      element, ...plan, children,
      nested: children.filter(candidate).map(child => planTree(child, false, problems)).filter(Boolean)
    };
  }

  function applyTree(plan) {
    setSize(plan.element, plan.mode, plan.cols, plan.rows);
    plan.children.forEach((child, index) => setPlace(child, plan.element, plan.places[index]));
    plan.nested.forEach(applyTree);
  }

  // Measure the current rendered page first, then rewrite it in one pass so measurements stay consistent.
  function convertPage(page) {
    const root = page.matches(".page_cutout") ? page : page.querySelector(".page_cutout") || page;
    const problems = [];
    const plan = planTree(root, true, problems);
    if (plan) applyTree(plan);
    for (const element of root.querySelectorAll("[data-sheet-zone]")) element.removeAttribute("data-sheet-zone");
    return { root, problems };
  }

  // Convert one block inside an already converted page, e.g. a hand-made grid of boxes.
  function convertElement(element) {
    const problems = [];
    const plan = planTree(element, true, problems);
    if (plan) applyTree(plan);
    return problems;
  }

  // Old flowing columns become positioned grids without changing their reading order or column spans.
  function upgradeStack(container) {
    const { cols } = size(container);
    const kids = items(container);
    let x = 1, y = 1;
    const values = kids.map(kid => {
      const w = Math.min(cols, place(kid).w);
      if (x + w - 1 > cols) { x = 1; y++; }
      const value = { x, y, w, h: 1 };
      x += w;
      return value;
    });
    setSize(container, "grid", cols, y);
    container.setAttribute("data-track-sizing", "rows");
    kids.forEach((kid, index) => setPlace(kid, container, values[index]));
  }

  function setSizing(container, value) {
    if (!["fixed", "rows", "columns"].includes(value)) throw new Error("Choose a valid layout mode.");
    if (mode(container) === "stack") upgradeStack(container);
    if (value === "fixed") container.removeAttribute("data-track-sizing");
    else container.setAttribute("data-track-sizing", value);
  }

  // Keep fractional placement when changing divisions, but recalculate minimum stat footprints.
  // Added rows are appended empty at the bottom, leaving existing row placement untouched.
  function rescale(container, cols, rows) {
    const old = size(container);
    const grid = mode(container) === "grid";
    const appendRows = grid && rows > old.rows;
    const scale = (start, span, from, to) => {
      const first = Math.min(to - 1, Math.round((start - 1) * to / from));
      const last = Math.max(first + 1, Math.min(to, Math.round((start - 1 + span) * to / from)));
      return [first + 1, last - first];
    };
    const kids = items(container);
    const original = kids.map(place);
    const extents = kids.map(kid => sized(kid) ? extent(kid) : null);
    const values = original.map(previous => {
      const value = { ...previous };
      [value.x, value.w] = scale(value.x, value.w, old.cols, cols);
      if (grid && !appendRows) [value.y, value.h] = scale(value.y, value.h, old.rows, rows);
      return value;
    });
    if (grid && kids.some(kid => kid.matches(".statbox"))) {
      const statBlocks = window.SheetStatBlocks;
      const minimum = statBlocks.requiredCells(container);
      const elements = [container, ...kids];
      const styles = elements.map(element => element.getAttribute("style"));
      // Measure the proposed tracks without leaving changes behind if validation fails.
      try {
        setSize(container, "grid", cols, rows);
        kids.forEach((kid, index) => setPlace(kid, container, values[index]));
        const nextMinimum = statBlocks.requiredCells(container);
        if (!nextMinimum) throw new Error(statBlocks.fitError);
        kids.forEach((kid, index) => {
          if (!kid.matches(".statbox")) return;
          const value = values[index], previous = original[index];
          value.w = !minimum || previous.w <= minimum.w ? nextMinimum.w : Math.max(value.w, nextMinimum.w);
          value.h = !minimum || previous.h <= minimum.h ? nextMinimum.h : Math.max(value.h, nextMinimum.h);
          value.x = Math.min(value.x, cols - value.w + 1);
          value.y = Math.min(value.y, rows - value.h + 1);
        });
      } finally {
        elements.forEach((element, index) => {
          if (styles[index] === null) element.removeAttribute("style");
          else element.setAttribute("style", styles[index]);
        });
      }
    }
    if (grid && values.some((a, i) => values.some((b, j) => j > i && overlaps(a, b)))) {
      throw new Error(`With ${cols} × ${rows} divisions some blocks would overlap. Pick a multiple of the current divisions or move blocks first.`);
    }
    setSize(container, mode(container), cols, grid ? rows : 1);
    kids.forEach((kid, index) => {
      setPlace(kid, container, values[index]);
      const size = extents[index];
      if (size && grid) setExtent(kid, {
        width: Math.round(size.width * cols / old.cols),
        height: appendRows ? size.height : Math.round(size.height * rows / old.rows)
      });
    });
  }

  // Fixed rows: measure where the children are now and give them matching cells.
  function toGrid(container) {
    const kids = items(container);
    const plan = kids.length ? gridPlan(container, measure(container, kids)) : { cols: size(container).cols, rows: 1, places: [] };
    if (!plan) throw new Error("Could not find fixed rows that match the current content.");
    setSize(container, "grid", plan.cols, plan.rows);
    kids.forEach((kid, index) => setPlace(kid, container, plan.places[index]));
  }

  // Fit content: children flow in reading order of their current cells.
  function toStack(container) {
    const kids = items(container).map(kid => ({ kid, value: place(kid) }))
      .sort((a, b) => a.value.y - b.value.y || a.value.x - b.value.x);
    setSize(container, "stack", size(container).cols, 1);
    for (const { kid, value } of kids) {
      container.appendChild(kid);
      setPlace(kid, container, value);
    }
  }

  // The cell (1-based) under a viewport position.
  function cellAt(container, clientX, clientY) {
    const pick = (list, value) => {
      for (let i = 0; i < list.length - 1; i++) if (value < list[i + 1]) return i + 1;
      return list.length - 1;
    };
    return { x: pick(lines(container, "x"), clientX), y: pick(lines(container, "y"), clientY) };
  }

  const trackLimit = { x: 24, y: 48 };

  // Insert `count` empty columns (x) or rows (y) before track `at`; later children move along,
  // children crossing that line stretch over the new tracks.
  function insertTracks(container, axis, at, count = 1, except = []) {
    const { cols, rows } = size(container);
    const total = (axis === "x" ? cols : rows) + count;
    if (total > trackLimit[axis]) {
      throw new Error(`A container can have at most ${trackLimit[axis]} ${axis === "x" ? "columns" : "rows"}.`);
    }
    const kids = items(container).filter(kid => !except.includes(kid));
    const values = kids.map(place);
    setSize(container, "grid", axis === "x" ? total : cols, axis === "y" ? total : rows);
    const [start, span] = axis === "x" ? ["x", "w"] : ["y", "h"];
    kids.forEach((kid, index) => {
      const value = { ...values[index] };
      if (value[start] >= at) value[start] += count;
      else if (value[start] + value[span] > at) value[span] += count;
      setPlace(kid, container, value);
    });
  }

  window.SheetLayout = {
    isContainer, mode, sizing, setSizing, size, place, items, setPlace, setSize, fits, expand, freeSpot, lines, area, nearest,
    candidate, convertPage, convertElement, overlaps, contentBox, rescale, toGrid, toStack, cellAt, insertTracks, trackLimit,
    fixedSize, naturalSize, alignments, sized, extent, setExtent, syncGaps
  };
})();
