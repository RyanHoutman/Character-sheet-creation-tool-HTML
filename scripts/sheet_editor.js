(() => {
  "use strict";
  if (document.getElementById("sheet-editor") || !document.querySelector(".page")) return;

  const layout = window.SheetLayout;
  const blockSelector = [
    ".shadowbox", "shadow-box", ".textbox_big", "textbox-big", ".textbox_paper", "textbox-paper",
    ".textbox_stacked_top", ".textbox_stacked_middle", ".textbox_stacked_bottom", ".textbox_stacked_lone",
    ".statbox", ".skills[data-list-mode]", ".saving_throws[data-list-mode]", ".skill_banner", ".weapon_line", ".spell_line", "inventory-section", "inventory-line",
    ".simplebox", ".levelbox", ".smallbox", ".shieldbox", ".spell_slots", ".attack_list", ".namebanner", "[data-layout]"
  ].join(",");
  const textSelector = [
    ".text", ".name", ".level", ".boxLabelInside", ".boxLabelOutside", "boxlabel-inside", "boxlabel-outside",
    ".leveltag_text", ".text_lines", ".text_notchedbox", ".text_underscore", "text-underscore",
    ".shaded_text", "shaded-text", ".banner p", ".skills dt", ".saving_throws dt", ".spellslot_column .header"
  ].join(",");
  const stacked = ["textbox_stacked_top", "textbox_stacked_middle", "textbox_stacked_bottom", "textbox_stacked_lone"];
  const inventory = window.SheetInventory;
  const spellSlots = window.SheetSpellSlots;
  const statBlocks = window.SheetStatBlocks;
  const pages = () => Array.from(document.querySelectorAll(".page"));
  const roots = () => pages().map(page => page.querySelector(".page_cutout")).filter(Boolean);
  let editing = false;
  let selected = null;
  let drag = null;
  let drop = null;
  let resize = null;
  let textBefore = null;
  let fileHandle = null;
  let saving = false;
  const undo = [];
  const redo = [];

  const ui = document.createElement("aside");
  ui.id = "sheet-editor";
  ui.dataset.sheetRuntime = "";
  ui.innerHTML = `
    <div class="se-toolbar">
      <button data-action="toggle">Edit sheet</button>
      <button data-action="save" title="Save to this sheet's HTML file. The first time, pick the file you opened.">Save HTML</button>
      <button data-action="saveas">Save as…</button>
      <button data-action="download">Download HTML</button>
      <button data-action="undo" disabled>Undo</button>
      <button data-action="redo" disabled>Redo</button>
      <span class="se-status" role="status" aria-live="polite">Viewing sheet</span>
    </div>
    <div class="se-sidebar" hidden>
      <section class="se-panel se-selection-panel" aria-labelledby="se-controls-heading">
        <h2 id="se-controls-heading">Selection controls</h2>
        <div class="se-convert" hidden>
          <p>This sheet does not use the fraction layout yet.</p>
          <button data-action="convert">Convert layout</button>
        </div>
        <div class="se-actions">
          <button data-action="parent">Select parent</button>
          <button data-action="duplicate">Duplicate</button>
          <button data-action="remove">Remove</button>
        </div>
        <div class="se-actions">
          <button data-action="up" title="Earlier in a fit-content container, or one row up">Up</button>
          <button data-action="down" title="Later in a fit-content container, or one row down">Down</button>
          <button data-action="left" title="Earlier in a fit-content container, or one column left">Left</button>
          <button data-action="right" title="Later in a fit-content container, or one column right">Right</button>
        </div>
      </section>
      <section class="se-panel se-options-panel" aria-labelledby="se-selection-heading">
        <h2 id="se-selection-heading">Selected</h2>
        <div class="se-selection">Click a block or container to select it.</div>
        <p class="se-overflow-warning" role="status" aria-live="polite" hidden></p>
        <div class="se-layout"></div>
        <div class="se-inventory" hidden></div>
      </section>
      <section class="se-panel se-add-panel" aria-labelledby="se-add-heading">
        <h2 id="se-add-heading">Add</h2><div class="se-palette"></div>
        <p>New blocks go into the selected container (or the selected block's container). Drag a palette entry or the selected block's blue handle onto the page. Blue edge halves resize the element; green halves resize its span.</p>
      </section>
    </div>
    <button class="se-handle" draggable="true" hidden aria-label="Drag selected block">Drag block</button>
    <div class="se-marker" hidden></div>
    <div class="se-preview" hidden></div>
    ${["n", "e", "s", "w"].map(edge => ["size", "span"].map(kind =>
      `<div class="se-edge ${kind === "span" ? `se-edge-${edge} se-span-edge` : `se-size-edge-${edge}`}" data-edge="${edge}" data-kind="${kind}" title="Resize ${kind}" aria-label="Resize ${kind} ${edge}" hidden></div>`
    ).join("")).join("")}`;
  document.body.appendChild(ui);
  document.body.classList.add("se-ready");
  const status = ui.querySelector(".se-status");
  const sidebar = ui.querySelector(".se-sidebar");
  const handle = ui.querySelector(".se-handle");
  const marker = ui.querySelector(".se-marker");
  const preview = ui.querySelector(".se-preview");
  const edges = Array.from(ui.querySelectorAll(".se-edge"));
  const inventoryPanel = ui.querySelector(".se-inventory");
  const layoutPanel = ui.querySelector(".se-layout");

  function notify(message, error = false) {
    status.textContent = message;
    status.classList.toggle("se-error", error);
    if (error) console.error("Sheet editor:", message);
  }

  function guarded(action) {
    try { action(); } catch (error) { notify(error.message, true); }
  }

  function clean(element) {
    for (const node of [element, ...element.querySelectorAll("*")]) {
      node.classList.remove("se-selected", "se-destination", "se-empty", "se-editing", "se-ready");
      if (node.hasAttribute("data-se-text")) node.removeAttribute("contenteditable");
      for (const attribute of Array.from(node.attributes)) {
        if (attribute.name.startsWith("data-se-")) node.removeAttribute(attribute.name);
      }
      if (!node.getAttribute("class")) node.removeAttribute("class");
    }
    for (const node of element.querySelectorAll("[data-sheet-runtime]")) node.remove();
    return element;
  }

  function snapshot() {
    return pages().map(page => clean(page.cloneNode(true)).outerHTML);
  }
  // Older banners draw their box as a bare image; turn it into an attached small box so it can be edited.
  for (const image of document.querySelectorAll(".page .skill_banner > img:is(.tag1,.tag2,.tag3)")) {
    const box = document.createElement("div");
    box.className = "smallbox";
    box.setAttribute("data-corner", "left");
    const level = document.createElement("div");
    level.className = "level";
    image.replaceWith(box);
    image.removeAttribute("class");
    box.append(image, level);
  }
  // Older sheets lay attack headers and rows out loose; group them into one attack list component.
  for (const headers of document.querySelectorAll(".page .weapon_line_headers:not(.attack_list > *)")) {
    const parent = headers.parentElement;
    const list = document.createElement("div");
    list.className = "attack_list";
    const parts = [headers];
    for (let next = headers.nextElementSibling; next?.matches(".weapon_line"); next = next.nextElementSibling) parts.push(next);
    const wrapper = parent.matches("div:not([class])") && Array.from(parent.children).every(child => parts.includes(child));
    if (wrapper) {
      for (const name of ["--x", "--y", "--w", "--h"]) {
        const value = parent.style.getPropertyValue(name);
        if (value) list.style.setProperty(name, value);
      }
      parent.replaceWith(list);
    } else {
      headers.before(list);
      if (layout.isContainer(parent)) list.style.setProperty("--w", String(layout.place(headers).w));
    }
    list.append(...parts);
    for (const part of parts) for (const name of ["--x", "--y", "--w", "--h"]) part.style.removeProperty(name);
    for (const part of parts) if (!part.getAttribute("style")) part.removeAttribute("style");
  }
  // Older sheets lay prepared spell rows out loose; group them into one prepared spells list component.
  for (const parent of new Set(Array.from(document.querySelectorAll(".page .spell_line:not(.spell_list > *, .spell_slots *)"), row => row.parentElement))) {
    const rows = Array.from(parent.children).filter(child => child.matches(".spell_line"));
    const list = document.createElement("div");
    list.className = "spell_list";
    const columns = layout.isContainer(parent) ? layout.size(parent).cols : 1;
    list.style.setProperty("--columns", String(columns));
    rows[0].before(list);
    list.append(...rows);
    for (const row of rows) for (const name of ["--x", "--y", "--w", "--h"]) row.style.removeProperty(name);
    for (const row of rows) if (!row.getAttribute("style")) row.removeAttribute("style");
    if (columns > 1) {
      // The list now arranges its own columns; give the remaining feature box content the full width.
      const others = layout.items(parent).filter(item => item !== list);
      if (others.length) list.style.setProperty("--w", String(columns));
      else parent.style.setProperty("--cols", "1");
    }
  }
  statBlocks.upgrade(document);
  layout.syncGaps(document);
  let saved = JSON.stringify(snapshot());
  const dirty = () => JSON.stringify(snapshot()) !== saved;

  const container = element => element?.parentElement && layout.isContainer(element.parentElement) ? element.parentElement : null;
  const isRoot = element => !!element?.matches(".page_cutout");
  const featureSelector = window.SheetEditorTemplates.filter(entry => entry.group === "Feature box")
    .map(entry => entry.selector).join(",");
  const isFeature = element => !!element?.matches(featureSelector);
  // Small boxes snapped into a corner of a feature box or a side of a banner rather than laid out by a container.
  const badgeSelector = ".levelbox,.smallbox,.simplebox,.shieldbox";
  const isBanner = element => !!element?.matches(".skill_banner");
  const attached = element => !!element?.matches(badgeSelector) &&
    (element.matches(".levelbox") || element.hasAttribute("data-corner")) &&
    (isFeature(element.parentElement) || isBanner(element.parentElement));
  // Components can sit inside a feature box; skill and saving-throw lists can also sit inside a stat.
  const componentSelectors = [".spell_slots", ".attack_list", ".spell_list", ".statbox",
    ".skills[data-list-mode]", ".saving_throws[data-list-mode]"];
  const componentSelector = componentSelectors.join(",");
  const canEmbed = (block, host) => !!block?.matches(componentSelector) &&
    (isFeature(host) || (!!host?.matches(".statbox") && block.matches(statBlocks.listSelector)));
  const embedded = element => canEmbed(element, element?.parentElement);
  const isMaxUses = element => !!element?.matches(".simplebox > .simplebox");
  const isMaxUsesHost = element => !!element?.matches(".simplebox") && !isMaxUses(element);
  const maxUsesError = "Max uses can only be attached to a simple box.";
  // Simple boxes and shields can also be laid out by a container; the other small boxes only attach.
  const attachOnlySelector = ".levelbox,.smallbox";
  const attachOnlyError = "This box can only be attached: drop it on a feature box or banner, or select one first.";

  function freeSide(host) {
    const used = Array.from(host.children).filter(attached).map(child => child.getAttribute("data-corner") || "right");
    return (isBanner(host) ? ["left", "right"] : ["right", "left"]).find(side => !used.includes(side)) || "right";
  }

  function embedComponent(block, host) {
    if (layout.isContainer(host)) {
      move(block, host);
      return;
    }
    const oldParent = block.parentElement;
    layout.setPlace(block, host, { x: 1, y: 1, w: 1, h: 1 });
    host.appendChild(block);
    if (oldParent && oldParent !== host) reconcile(oldParent);
    select(block);
  }

  function attach(block, target, corner) {
    if (!["left", "right"].includes(corner)) throw new Error("Choose the left or right side.");
    const taken = Array.from(target.children).find(child => child !== block && attached(child) &&
      (child.getAttribute("data-corner") || "right") === corner);
    if (taken) throw new Error(isBanner(target) ? `The ${corner} side of the banner already has a box.` :
      `The top ${corner} corner already has a box.`);
    const oldParent = block.parentElement;
    layout.setPlace(block, target, { x: 1, y: 1, w: 1, h: 1 });
    block.setAttribute("data-corner", corner);
    target.appendChild(block);
    if (oldParent && oldParent !== target) reconcile(oldParent);
    select(block);
  }

  function attachMaxUses(block, target) {
    if (!isMaxUsesHost(target) || block.contains(target)) throw new Error(maxUsesError);
    if (Array.from(target.children).some(child => child !== block && child.matches(".simplebox"))) {
      throw new Error("This simple box already has a Max uses box.");
    }
    layout.setPlace(block, target, { x: 1, y: 1, w: 1, h: 1 });
    target.appendChild(block);
    select(block);
  }

  function controls() {
    ui.querySelector('[data-action="undo"]').disabled = !undo.length;
    ui.querySelector('[data-action="redo"]').disabled = !redo.length;
    ui.querySelector('[data-action="save"]').disabled = saving;
    ui.querySelector('[data-action="saveas"]').disabled = saving;
    ui.querySelector('[data-action="download"]').disabled = saving;
    const movable = !!container(selected) && !isMaxUses(selected);
    const corner = attached(selected);
    for (const action of ["up", "down"]) {
      ui.querySelector(`[data-action="${action}"]`).disabled = !movable;
    }
    for (const action of ["left", "right"]) {
      ui.querySelector(`[data-action="${action}"]`).disabled = !movable && !corner;
    }
    ui.querySelector('[data-action="duplicate"]').disabled = !movable && !embedded(selected);
    ui.querySelector('[data-action="remove"]').disabled = !movable && !corner && !embedded(selected) && !isMaxUses(selected);
    ui.querySelector('[data-action="parent"]').disabled = !movable && !corner && !embedded(selected) && !isMaxUses(selected);
    ui.querySelector(".se-convert").hidden = !roots().some(root => !layout.isContainer(root));
    positionHandle();
  }

  function record(before) {
    if (JSON.stringify(before) === JSON.stringify(snapshot())) return;
    undo.push(before);
    redo.length = 0;
    notify("Unsaved changes");
    refresh();
  }

  function change(action) {
    finishText();
    const before = snapshot();
    try {
      action();
      statBlocks.refresh(document);
      layout.syncGaps(document);
    } catch (error) {
      restore(before, selected);
      throw error;
    }
    record(before);
  }

  // Path of child indexes, so the selection survives undo/redo and failed changes.
  function path(element) {
    const steps = [];
    for (let node = element; node && !node.matches(".page"); node = node.parentElement) {
      steps.unshift(Array.from(node.parentElement.children).indexOf(node));
    }
    return [pages().indexOf(element.closest(".page")), ...steps];
  }

  function find(steps) {
    let node = pages()[steps[0]];
    for (const step of steps.slice(1)) node = node?.children[step];
    return node || null;
  }

  function restore(state, keep = null) {
    const where = keep?.isConnected ? path(keep) : null;
    select(null);
    pages().forEach((page, index) => {
      const template = document.createElement("template");
      template.innerHTML = state[index];
      page.replaceWith(template.content.firstElementChild);
    });
    statBlocks.refresh(document);
    if (where) select(find(where));
    refresh();
    notify(dirty() ? "Unsaved changes" : "No unsaved changes");
  }

  // The innermost element that is laid out by a container, or the page itself.
  function selectable(node) {
    for (let element = node; element && !element.matches(".page"); element = element.parentElement) {
      if (isRoot(element) || attached(element) || embedded(element) || isMaxUses(element)) return element;
      if (container(element) && layout.items(element.parentElement).includes(element)) return element;
    }
    return node?.closest(".page")?.querySelector(".page_cutout") || null;
  }

  function name(block) {
    if (isRoot(block)) return `Page ${pages().indexOf(block.closest(".page")) + 1}`;
    let heading = block.querySelector(".boxLabelInside,boxlabel-inside,.banner,.header");
    if (!heading && block.matches("inventory-section,inventory-line")) {
      heading = block.parentElement?.querySelector(":scope > .boxLabelInside, :scope > boxlabel-inside");
      if (heading) return `Inventory: ${heading.textContent.trim()}`.slice(0, 65);
      return `Inventory: ${(block.getAttribute("header") || "section").replaceAll("_", " ")}`.slice(0, 65);
    }
    const classes = Array.from(block.classList).filter(cls => !cls.startsWith("se-")).join(" ");
    const kind = layout.isContainer(block) ? (layout.mode(block) === "grid" ? "Grid: " : "Column: ") : "";
    return (kind + (heading?.textContent.trim() || classes || block.tagName.toLowerCase())).slice(0, 65);
  }

  function selectionName(block) {
    const templates = window.SheetEditorTemplates;
    const template = templates.find(entry => entry.selector && block.matches(entry.selector)) ||
      (layout.isContainer(block) && templates.find(entry => entry.layout === "grid"));
    if (template) return template.name;
    const type = Array.from(block.classList).find(cls => !cls.startsWith("se-") && cls !== "textbox_paper") ||
      block.tagName.toLowerCase();
    return `${type.replaceAll("_", " ").replaceAll("-", " ")} (not in Add list)`;
  }

  function refresh() {
    document.querySelectorAll(".se-empty").forEach(node => node.classList.remove("se-empty"));
    document.querySelectorAll(".page [data-layout]").forEach(zone => {
      if (editing && !layout.items(zone).length) zone.classList.add("se-empty");
    });
    if (selected && !selected.isConnected) select(null);
    controls();
    showLayout();
    scheduleLayoutWarnings();
  }

  function positionHandle() {
    const nested = editing && (attached(selected) || embedded(selected) || isMaxUses(selected)) && !resize;
    const movable = editing && !!container(selected) && !isMaxUses(selected) && !resize;
    handle.hidden = !movable && !nested;
    edges.forEach(edge => {
      const parent = container(selected) || document.body;
      const stack = layout.mode(parent) === "stack";
      const autoSize = layout.sizing(parent) === (["e", "w"].includes(edge.dataset.edge) ? "columns" : "rows");
      edge.hidden = !movable || (selected.matches(".statbox") && stack) || (stack && edge.dataset.edge !== "e") ||
        (edge.dataset.kind === "size" && (stack || autoSize || selected.matches(layout.fixedSize)));
    });
    if (!movable && !nested) return;
    const rect = selected.getBoundingClientRect();
    handle.style.left = `${Math.max(0, rect.left)}px`;
    handle.style.top = `${Math.max(58, rect.top - 27)}px`;
    const parent = container(selected);
    const edgeRect = parent && layout.mode(parent) === "grid"
      ? layout.area(parent, layout.place(selected)) || rect : rect;
    for (const edge of edges) {
      const vertical = ["e", "w"].includes(edge.dataset.edge);
      const split = layout.mode(parent || document.body) === "grid" && !selected.matches(layout.fixedSize) &&
        layout.sizing(parent) !== (vertical ? "columns" : "rows");
      const secondHalfKind = ["n", "w"].includes(edge.dataset.edge) ? "size" : "span";
      const offset = split && edge.dataset.kind === secondHalfKind ? 0.5 : 0;
      edge.style.left = `${vertical ? (edge.dataset.edge === "e" ? edgeRect.right - 4 : edgeRect.left - 4) : edgeRect.left + edgeRect.width * offset}px`;
      edge.style.top = `${vertical ? edgeRect.top + edgeRect.height * offset : (edge.dataset.edge === "s" ? edgeRect.bottom - 4 : edgeRect.top - 4)}px`;
      edge.style.width = vertical ? "8px" : `${edgeRect.width / (split ? 2 : 1)}px`;
      edge.style.height = vertical ? `${edgeRect.height / (split ? 2 : 1)}px` : "8px";
    }
  }

  function select(block) {
    selected?.classList.remove("se-selected");
    selected = block;
    if (selected && editing) selected.classList.add("se-selected");
    ui.querySelector(".se-selection").textContent = selected ? selectionName(selected) : "Click a block or container to select it.";
    controls();
    showLayout();
    showInventory();
  }

  function reconcile(zone) {
    if (!zone) return;
    let run = [];
    const apply = () => {
      run.forEach((block, i) => {
        const explicit = block.getAttribute("data-feature-position");
        block.classList.remove(...stacked);
        block.classList.add(stacked.includes(explicit) ? explicit :
          run.length === 1 ? stacked[3] : i === 0 ? stacked[0] : i === run.length - 1 ? stacked[2] : stacked[1]);
      });
      run = [];
    };
    const children = Array.from(zone.children);
    if (layout.mode(zone) === "grid") {
      children.sort((a, b) => {
        const first = layout.place(a), second = layout.place(b);
        return first.y - second.y || first.x - second.x;
      });
    }
    for (const block of children) {
      const explicit = block.getAttribute("data-feature-position");
      const standalone = explicit === "textbox_stacked_lone";
      if (standalone || explicit === "textbox_stacked_top") apply();
      if (stacked.some(cls => block.classList.contains(cls))) run.push(block);
      else apply();
      if (standalone || explicit === "textbox_stacked_bottom") apply();
    }
    apply();
  }

  // Size of a block in the target container's cells, keeping its current rendered size where possible.
  function cellsFor(block, zone) {
    const { cols, rows } = layout.size(zone);
    if (block.matches(".statbox") && layout.mode(zone) === "grid") {
      const minimum = statBlocks.requiredCells(zone);
      if (!minimum) throw new Error(statBlocks.fitError);
      const previous = block.parentElement === zone ? layout.place(block) : minimum;
      return { w: Math.max(minimum.w, previous.w), h: Math.max(minimum.h, previous.h) };
    }
    // New blocks start in a single cell; moving within the same grid keeps the span.
    if (!block.isConnected) return { w: 1, h: 1 };
    if (block.parentElement === zone && layout.mode(zone) === "grid") {
      const { w, h } = layout.place(block);
      return { w: Math.min(w, cols), h: Math.min(h, rows) };
    }
    const xs = layout.lines(zone, "x");
    const ys = layout.lines(zone, "y");
    const rect = block.getBoundingClientRect();
    const w = layout.sizing(zone) === "columns" ? 1 : Math.round(rect.width / ((xs[xs.length - 1] - xs[0]) / cols)) || 1;
    const h = layout.mode(zone) === "grid" && layout.sizing(zone) !== "rows" ?
      Math.round(rect.height / ((ys[ys.length - 1] - ys[0]) / rows)) || 1 : 1;
    return { w: Math.max(1, Math.min(cols, w)), h: Math.max(1, Math.min(rows, h)) };
  }

  // Largest area of at most the wanted size that starts in the given cell and is free.
  function spotAt(zone, cell, want, except) {
    if (!layout.fits(zone, { ...cell, w: 1, h: 1 }, except)) return null;
    const spot = { ...cell, w: 1, h: 1 };
    while (spot.w < want.w && layout.fits(zone, { ...spot, w: spot.w + 1 }, except)) spot.w++;
    while (spot.h < want.h && layout.fits(zone, { ...spot, h: spot.h + 1 }, except)) spot.h++;
    return spot;
  }

  // Inside a container (not a page), dropping on a division line, outside the cells or on an occupied
  // cell inserts enough new rows/columns at the nearest line for the block to fit there.
  function insertionAt(zone, event, cell, want, free) {
    if (isRoot(zone)) return null;
    const xs = layout.lines(zone, "x"), ys = layout.lines(zone, "y");
    const height = ys[cell.y] - ys[cell.y - 1], width = xs[cell.x] - xs[cell.x - 1];
    const sides = [
      ["y", cell.y, event.clientY - ys[cell.y - 1], height],
      ["y", cell.y + 1, ys[cell.y] - event.clientY, height],
      ["x", cell.x, event.clientX - xs[cell.x - 1], width],
      ["x", cell.x + 1, xs[cell.x] - event.clientX, width]
    ];
    const relative = side => side[2] / Math.max(1, side[3]);
    const [axis, at, distance, length] = sides.reduce((best, side) => relative(side) < relative(best) ? side : best);
    const { cols, rows } = layout.size(zone);
    const outer = at === 1 || at === (axis === "x" ? cols : rows) + 1;
    // Free cells only insert on inner division lines; the outer border inserts once the pointer is outside the cells.
    if (free && (outer ? distance >= 0 : distance > Math.min(8, length / 4))) return null;
    const count = axis === "x" ? want.w : want.h;
    const spot = axis === "x" ?
      { x: at, y: Math.max(1, Math.min(cell.y, rows - want.h + 1)), ...want } :
      { x: Math.max(1, Math.min(cell.x, cols - want.w + 1)), y: at, ...want };
    const limit = layout.trackLimit[axis];
    const error = (axis === "x" ? cols : rows) + count > limit ?
      `A container can have at most ${limit} ${axis === "x" ? "columns" : "rows"}.` : null;
    return { insert: { axis, at, count }, spot, error };
  }

  function fitsPlace(block, zone, value, except = []) {
    return layout.fits(zone, value, except) &&
      (!block.matches(".statbox") || layout.mode(zone) !== "grid" || statBlocks.fits(zone, value));
  }

  // Pixels by which children's content, or free rows, reach below the space the container gives them.
  function overflowDown(zone) {
    const ys = layout.lines(zone, "y");
    let amount = ys[ys.length - 1] - layout.contentBox(zone).bottom;
    for (const child of layout.items(zone)) {
      const area = layout.area(zone, layout.place(child));
      if (!area) continue;
      const rect = child.getBoundingClientRect();
      amount = Math.max(amount, Math.max(rect.bottom, rect.top + child.clientTop + child.scrollHeight) - area.bottom);
    }
    return amount;
  }

  // Only to avoid overflow, the container takes more of its parent's rows one at a time:
  // downwards into free cells, otherwise upwards. It stops once a step no longer helps.
  function growInParent(zone) {
    const parent = container(zone);
    if (!parent || layout.mode(parent) !== "grid") return;
    let grown = false;
    for (let amount = overflowDown(zone); amount > 1;) {
      const value = layout.place(zone);
      const next = layout.expand(parent, value, value.w, value.h + 1, [zone]);
      if (!next) break;
      const size = layout.sized(zone) ? layout.extent(zone) : null;
      layout.setPlace(zone, parent, next);
      if (size) layout.setExtent(zone, { width: size.width, height: size.height + 1 });
      const after = overflowDown(zone);
      if (after > amount - 0.5) {
        layout.setPlace(zone, parent, value);
        if (size) layout.setExtent(zone, size);
        break;
      }
      amount = after;
      grown = true;
    }
    if (grown) reconcile(parent);
  }

  // Put a block into a container: in a grid at a free cell, in a stack before another child.
  function move(block, zone, target = {}) {
    if (!zone || !layout.isContainer(zone) || block.contains(zone)) throw new Error("Choose a container that is not inside this block.");
    const oldParent = block.parentElement;
    const except = [block];
    block.removeAttribute("data-corner");
    if (layout.mode(zone) === "grid") {
      const want = target.size || cellsFor(block, zone);
      const stat = block.matches(".statbox");
      let spot = target.cell ? (stat ? { ...target.cell, ...want } : spotAt(zone, target.cell, want, except)) :
        layout.freeSpot(zone, want.w, want.h, except, stat);
      const noRoom = "There is no free cell there. Resize or remove blocks, or give the container more divisions.";
      // A full container gets new rows at the bottom instead of refusing the block.
      if (!spot && !target.cell && !isRoot(zone)) {
        layout.insertTracks(zone, "y", layout.size(zone).rows + 1, want.h, except);
        spot = layout.freeSpot(zone, want.w, want.h, except, stat);
        if (!spot || !fitsPlace(block, zone, spot, except)) throw new Error(noRoom);
      }
      if (!spot) throw new Error(noRoom);
      if (!fitsPlace(block, zone, spot, except)) throw new Error(stat ? statBlocks.fitError : "That place overlaps another block.");
      zone.appendChild(block);
      layout.setPlace(block, zone, spot);
      // Initial placement: centred, and a single cell in size unless it is a stat block's fixed drawing.
      if (!oldParent) {
        block.setAttribute("data-align", "center");
        if (!block.matches(layout.fixedSize)) layout.setExtent(block, { width: 1, height: 1 });
      }
    } else {
      if (target.before === block) return;
      zone.insertBefore(block, target.before || null);
      layout.setPlace(block, zone, { x: 1, y: 1, w: target.size?.w || cellsFor(block, zone).w, h: 1 });
    }
    if (oldParent && oldParent !== zone) reconcile(oldParent);
    reconcile(zone);
    if (layout.mode(zone) === "grid") growInParent(zone);
    select(block);
  }

  function boxLabel(box) {
    return box.querySelector(":scope > .boxLabelInside, :scope > boxlabel-inside") ||
      box.querySelector(":scope > .boxLabelOutside, :scope > boxlabel-outside");
  }

  function createBoxLabel(box) {
    const label = document.createElement("div");
    label.className = "boxLabelInside";
    label.appendChild(document.createElement("b"));
    box.prepend(label);
    return label;
  }

  function setLabelText(label, value) {
    const walker = document.createTreeWalker(label, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    const first = nodes.find(node => node.nodeValue.trim()) || nodes[0];
    if (first) {
      first.nodeValue = value;
      nodes.filter(node => node !== first).forEach(node => { node.nodeValue = ""; });
    } else {
      (label.querySelector("b, strong") || label).prepend(document.createTextNode(value));
    }
  }

  // Controls for the selected block's properties and layout.
  function showLayout() {
    layoutPanel.replaceChildren();
    if (!editing || !selected) return;
    const feature = isFeature(selected);
    const shadowbox = selected.matches(".shadowbox,shadow-box");
    if (selected.matches(".statbox")) {
      const box = selected;
      const label = document.createElement("label");
      label.append("Stat");
      const stat = document.createElement("select");
      stat.setAttribute("aria-label", "Stat");
      for (const [value, text] of [...statBlocks.stats, ["custom", "Custom"]]) {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = text;
        stat.appendChild(option);
      }
      stat.value = box.getAttribute("data-stat");
      label.appendChild(stat);
      layoutPanel.appendChild(label);
      stat.addEventListener("change", () => guarded(() => change(() => {
        const oldName = statBlocks.name(box);
        box.setAttribute("data-stat", stat.value);
        if (stat.value === "custom") box.setAttribute("data-stat-name", oldName);
        else box.removeAttribute("data-stat-name");
        setLabelText(boxLabel(box) || createBoxLabel(box), statBlocks.name(box));
      })));
      if (stat.value === "custom") {
        const custom = input("Custom stat name", statBlocks.name(box), layoutPanel);
        custom.addEventListener("change", () => guarded(() => change(() => {
          box.setAttribute("data-stat-name", custom.value.trim());
          setLabelText(boxLabel(box) || createBoxLabel(box), statBlocks.name(box));
        })));
      }
    }
    if (selected.matches(statBlocks.listSelector)) {
      const list = selected;
      const label = document.createElement("label");
      label.append("List mode");
      const mode = document.createElement("select");
      mode.setAttribute("aria-label", "List mode");
      for (const [value, text] of [["automatic", "Automatic"], ["custom", "Custom"]]) {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = text;
        mode.appendChild(option);
      }
      mode.value = list.getAttribute("data-list-mode");
      label.appendChild(mode);
      layoutPanel.appendChild(label);
      mode.addEventListener("change", () => guarded(() => change(() => {
        list.setAttribute("data-list-mode", mode.value);
      })));
      if (mode.value === "custom") {
        const entriesLabel = document.createElement("label");
        entriesLabel.append("List entries (one per line)");
        const entries = document.createElement("textarea");
        entries.setAttribute("aria-label", "List entries");
        entries.rows = 6;
        entries.value = statBlocks.rows(list).map(row => row.textContent).join("\n");
        entriesLabel.appendChild(entries);
        layoutPanel.appendChild(entriesLabel);
        entries.addEventListener("change", () => guarded(() => change(() => {
          statBlocks.setCustom(list, entries.value);
        })));
      } else {
        const note = document.createElement("p");
        note.textContent = "Automatic lists follow their enclosing stat, or show all entries outside a stat. Use Custom to edit entries.";
        layoutPanel.appendChild(note);
      }
    }
    if (feature) {
      const box = selected;
      const label = document.createElement("label");
      label.append("Type");
      const type = document.createElement("select");
      type.setAttribute("aria-label", "Type");
      type.replaceChildren(...[["", "Automatic"], ...stacked.map((cls, index) =>
        [cls, ["Top", "Middle", "Bottom", "Standalone"][index]]), ["textbox_big", "Standalone fancy"]].map(([value, text]) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = text;
        return option;
      }));
      type.value = box.matches(".textbox_big, textbox-big") && !stacked.some(cls => box.classList.contains(cls))
        ? "textbox_big" : box.getAttribute("data-feature-position") || "";
      type.addEventListener("change", () => guarded(() => change(() => {
        if (type.value && type.value !== "textbox_big" && !stacked.includes(type.value)) throw new Error("Choose a valid feature box type.");
        if (type.value === "textbox_big") {
          box.classList.remove(...stacked);
          if (!box.matches("textbox-big")) box.classList.add("textbox_big");
        } else {
          box.classList.remove("textbox_big");
          if (!stacked.some(cls => box.classList.contains(cls))) box.classList.add("textbox_stacked_lone");
        }
        if (stacked.includes(type.value)) box.setAttribute("data-feature-position", type.value);
        else box.removeAttribute("data-feature-position");
        reconcile(box.parentElement);
      })));
      label.appendChild(type);
      layoutPanel.appendChild(label);
    }
    if (shadowbox || feature) {
      const box = selected;
      const title = box.querySelector(":scope > .boxLabelInside, :scope > boxlabel-inside");
      const field = input("Title", title?.textContent.trim() || "", layoutPanel);
      field.addEventListener("change", () => guarded(() => change(() => {
        const value = field.value.trim();
        if (value === (title?.textContent.trim() || "")) return;
        if (!value) {
          title.remove();
          return;
        }
        const label = title || document.createElement(box.matches("shadow-box, textbox-big") ? "boxlabel-inside" : "div");
        if (!title) {
          if (!box.matches("shadow-box, textbox-big")) label.className = "boxLabelInside";
          if (feature) {
            const bold = document.createElement("b");
            bold.appendChild(document.createTextNode(""));
            label.append(bold, document.createElement("hr"));
          }
          box.prepend(label);
        }
        setLabelText(label, value);
        if (shadowbox && layout.isContainer(box)) label.setAttribute("data-shadowbox-title", "");
      })));
    }
    if (selected.matches(".levelbox,.smallbox")) {
      const box = selected;
      let level = box.querySelector(":scope > .level");
      const field = input("Text", level?.textContent.trim() || "", layoutPanel);
      field.addEventListener("change", () => guarded(() => change(() => {
        if (!level) {
          level = document.createElement("div");
          level.className = "level";
          box.appendChild(level);
        }
        level.textContent = field.value.trim();
      })));
    }
    if (selected.matches(".simplebox,.shieldbox")) {
      const box = selected;
      let label = boxLabel(box);
      const field = input("Text", label?.textContent.trim() || "", layoutPanel);
      field.addEventListener("change", () => guarded(() => change(() => {
        const value = field.value.trim();
        if (value === (label?.textContent.trim() || "")) return;
        if (!label) label = createBoxLabel(box);
        setLabelText(label, value);
      })));
    }
    if (selected.matches(".spell_slots")) {
      const block = selected;
      const label = document.createElement("label");
      label.append("Caster type");
      const caster = document.createElement("select");
      caster.setAttribute("aria-label", "Caster type");
      for (const [value, text] of spellSlots.casters) {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = text;
        caster.appendChild(option);
      }
      caster.value = block.getAttribute("data-caster") === "artificer" ? "half" : block.getAttribute("data-caster");
      label.appendChild(caster);
      layoutPanel.appendChild(label);
      const level = input("Class level", block.getAttribute("data-level"), layoutPanel);
      level.type = "number";
      level.min = "1";
      level.max = "20";
      const update = () => guarded(() => change(() => {
        spellSlots.counts(caster.value, Number(level.value));
        block.setAttribute("data-caster", caster.value);
        block.setAttribute("data-level", level.value);
        spellSlots.render(block);
      }));
      caster.addEventListener("change", update);
      level.addEventListener("change", update);
      const note = document.createElement("p");
      note.textContent = caster.value === "warlock" ? "2024 Pact Magic slots and Mystic Arcanum spell rows." :
        "2024 single-class spell slots. Class level is not a multiclass caster level.";
      layoutPanel.appendChild(note);
    }
    if (selected.matches(".attack_list,.spell_list")) {
      const list = selected;
      const spells = list.matches(".spell_list");
      const rowSelector = spells ? ":scope > .spell_line" : ":scope > .weapon_line";
      const numberInput = (text, value, max) => {
        const field = input(text, String(value), layoutPanel);
        field.type = "number";
        field.min = "1";
        field.max = String(max);
        return field;
      };
      const rows = numberInput("Rows", list.querySelectorAll(rowSelector).length, spells ? 60 : 30);
      rows.addEventListener("change", () => guarded(() => change(() => {
        const count = Number(rows.value);
        if (!Number.isInteger(count) || count < 1 || count > Number(rows.max)) throw new Error(`Use 1 to ${rows.max} rows.`);
        const current = Array.from(list.querySelectorAll(rowSelector));
        current.slice(count).forEach(row => row.remove());
        const template = document.createElement("template");
        template.innerHTML = spells ? window.SheetEditorSpellRow : window.SheetEditorWeaponRow;
        for (let index = current.length; index < count; index++) list.appendChild(template.content.firstElementChild.cloneNode(true));
      })));
      if (spells) {
        const columns = numberInput("Columns", Number(list.style.getPropertyValue("--columns")) || 1, 6);
        columns.addEventListener("change", () => guarded(() => change(() => {
          const count = Number(columns.value);
          if (!Number.isInteger(count) || count < 1 || count > 6) throw new Error("Use 1 to 6 columns.");
          list.style.setProperty("--columns", String(count));
        })));
      }
    }
    const parent = isMaxUses(selected) ? null : container(selected);
    const grid = parent && layout.mode(parent) === "grid";
    const field = (text, value, max) => {
      const label = document.createElement("label");
      label.className = "se-number";
      label.append(text);
      const input = document.createElement("input");
      input.type = "number";
      input.min = "1";
      input.max = String(max);
      input.value = value;
      label.appendChild(input);
      return [label, input];
    };
    if (parent) {
      const { cols, rows } = layout.size(parent);
      const value = layout.place(selected);
      if (grid) {
        const heading = document.createElement("h2");
        heading.textContent = `Place in its grid (${cols} × ${rows})`;
        layoutPanel.appendChild(heading);
      }
      const row = document.createElement("div");
      row.className = "se-fields";
      const inputs = {};
      const labels = {};
      const names = grid
        ? [["x", "Column", cols], ["w", "C. Span", cols], ["y", "Row", rows], ["h", "R. Span", rows]]
        : [["w", "C. Span", cols]];
      const stat = selected.matches(".statbox");
      const placement = stat && !grid ? [] : names;
      for (const [key, text, max] of placement) {
        const [label, input] = field(text, value[key], max);
        inputs[key] = input;
        labels[key] = label;
        row.appendChild(label);
        input.addEventListener("change", () => guarded(() => change(() => {
          let next = { ...value, ...Object.fromEntries(Object.entries(inputs).map(([k, i]) => [k, Number(i.value)])) };
          const size = grid && !selected.matches(layout.fixedSize) ? layout.extent(selected) : null;
          if (grid && (key === "w" || key === "h") && next[key] > value[key]) {
            next = layout.expand(parent, value, next.w, next.h, [selected]);
          }
          if (!next) throw new Error("That span would leave the container or overlap another block.");
          if (!Object.values(next).every(Number.isInteger) || !layout.fits(parent, next, [selected])) {
            throw new Error("That place is outside the container or overlaps another block.");
          }
          if (!fitsPlace(selected, parent, next, [selected])) throw new Error(statBlocks.fitError);
          layout.setPlace(selected, parent, next);
          if (size) layout.setExtent(selected, size);
          reconcile(parent);
        })));
      }
      if (placement.length) layoutPanel.appendChild(row);
      if (grid) {
        const fixed = selected.matches(layout.fixedSize);
        if (!fixed) {
          // Column, C. Span, Width on the first line; Row, R. Span, Height below.
          row.classList.add("se-fields-3");
          const extent = layout.extent(selected);
          const autoDimension = layout.sizing(parent) === "rows" ? "height" :
            layout.sizing(parent) === "columns" ? "width" : null;
          const sizeInputs = {};
          for (const [key, text, max, after] of [["width", "Width", cols, "w"], ["height", "Height", rows, "h"]]) {
            const [label, input] = field(text, extent[key], max);
            if (key === autoDimension) {
              input.disabled = true;
              input.value = "";
              input.placeholder = "Auto";
              input.title = "Automatically sized from content in this layout mode.";
            }
            sizeInputs[key] = input;
            labels[after].after(label);
            input.addEventListener("change", () => guarded(() => change(() => {
              const next = {
                width: autoDimension === "width" ? extent.width : Number(sizeInputs.width.value),
                height: autoDimension === "height" ? extent.height : Number(sizeInputs.height.value)
              };
              if (!Number.isInteger(next.width) || !Number.isInteger(next.height) ||
                  next.width < 1 || next.height < 1 || next.width > cols || next.height > rows) {
                throw new Error(`The size must be whole cells within the container (at most ${cols} × ${rows}).`);
              }
              const span = layout.expand(parent, value, Math.max(value.w, next.width), Math.max(value.h, next.height), [selected]);
              if (!span) throw new Error("That size would leave the container or cover another block.");
              layout.setPlace(selected, parent, span);
              layout.setExtent(selected, next);
              if (!selected.hasAttribute("data-align")) selected.setAttribute("data-align", "center");
            })));
          }
        }
        const alignmentLabel = document.createElement("label");
        alignmentLabel.append("Alignment");
        const alignment = document.createElement("select");
        alignment.setAttribute("aria-label", "Alignment");
        for (const [optionValue, text] of layout.alignments) {
          const option = document.createElement("option");
          option.value = optionValue;
          option.textContent = text;
          alignment.appendChild(option);
        }
        alignment.value = selected.getAttribute("data-align") || "center";
        alignmentLabel.appendChild(alignment);
        layoutPanel.appendChild(alignmentLabel);
        alignment.addEventListener("change", () => guarded(() => change(() => {
          if (!layout.alignments.some(([option]) => option === alignment.value)) throw new Error("Choose a valid alignment.");
          if (stat && !statBlocks.fits(parent, layout.place(selected))) throw new Error(statBlocks.fitError);
          // Without an explicit size a block fills its span (drawings show their normal 1x1 size); keep that look.
          if (!fixed && !layout.sized(selected)) layout.setExtent(selected, layout.extent(selected));
          selected.setAttribute("data-align", alignment.value);
        })));
      }
    }
    if (layout.isContainer(selected)) {
      const { cols, rows } = layout.size(selected);
      const heading = document.createElement("h2");
      heading.textContent = "Divisions of this container";
      const row = document.createElement("div");
      row.className = "se-fields";
      const [colLabel, colInput] = field("Columns", cols, 24);
      const [rowLabel, rowInput] = field("Rows", rows, 48);
      rowInput.disabled = layout.mode(selected) === "stack";
      const modeLabel = document.createElement("label");
      modeLabel.append("Layout mode");
      const modeInput = document.createElement("select");
      modeInput.setAttribute("aria-label", "Layout mode");
      for (const [value, text] of [["fixed", "Fixed grid"], ["rows", "Free rows"], ["columns", "Free columns"]]) {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = text;
        modeInput.appendChild(option);
      }
      modeInput.value = layout.sizing(selected) || "";
      modeLabel.appendChild(modeInput);
      row.append(colLabel, rowLabel);
      const apply = () => guarded(() => change(() => {
        const nextCols = Number(colInput.value);
        const nextRows = Number(rowInput.value);
        if (!Number.isInteger(nextCols) || nextCols < 1 || nextCols > 24 || !Number.isInteger(nextRows) || nextRows < 1 || nextRows > 48) {
          throw new Error("Use 1 to 24 columns and 1 to 48 rows.");
        }
        layout.rescale(selected, nextCols, nextRows);
        reconcile(selected);
      }));
      colInput.addEventListener("change", apply);
      rowInput.addEventListener("change", apply);
      modeInput.addEventListener("change", () => guarded(() => change(() => {
        layout.setSizing(selected, modeInput.value);
        reconcile(selected);
      })));
      const note = document.createElement("p");
      note.textContent = layout.mode(selected) === "stack" ?
        "Legacy fit-content layout. Choose a mode to convert its current child positions into editable grid cells." :
        "Free tracks take the space their content needs; overflow goes below or to the right. Placement stays fixed.";
      layoutPanel.append(heading, modeLabel, row, note);
    }
  }

  // Edge dragging snaps to the parent's division lines; the change is applied on release.
  edges.forEach(edge => edge.addEventListener("pointerdown", event => {
    const parent = container(selected);
    if (!parent || event.button !== 0) return;
    event.preventDefault();
    finishText();
    edge.setPointerCapture(event.pointerId);
    const axis = ["e", "w"].includes(edge.dataset.edge) ? "x" : "y";
    resize = {
      edge: edge.dataset.edge, kind: edge.dataset.kind, parent,
      start: layout.place(selected), value: layout.place(selected),
      size: layout.extent(selected), startSize: layout.extent(selected),
      pointer: axis === "x" ? event.clientX : event.clientY,
      valid: true
    };
    positionHandle();
    showPreview();
  }));
  ui.addEventListener("pointermove", event => {
    if (!resize) return;
    const { edge, kind, parent, start, startSize } = resize;
    if (kind === "size") {
      const horizontal = edge === "e" || edge === "w";
      const lines = layout.lines(parent, horizontal ? "x" : "y");
      const step = (lines[lines.length - 1] - lines[0]) / (lines.length - 1);
      const delta = Math.round(((horizontal ? event.clientX : event.clientY) - resize.pointer) / step) *
        (edge === "w" || edge === "n" ? -1 : 1);
      const size = { ...startSize };
      size[horizontal ? "width" : "height"] += delta;
      const span = size.width > 0 && size.height > 0 ?
        layout.expand(parent, start, Math.max(start.w, size.width), Math.max(start.h, size.height), [selected]) : null;
      resize.size = size;
      resize.value = span || { ...start, w: Math.max(start.w, size.width), h: Math.max(start.h, size.height) };
      resize.valid = !!span;
      showPreview();
      return;
    }
    const value = { ...start };
    if (edge === "e" || edge === "w") {
      const line = layout.nearest(layout.lines(parent, "x"), event.clientX);
      if (edge === "e") value.w = line - start.x + 1;
      else { value.x = line + 1; value.w = start.x + start.w - value.x; }
    } else {
      const line = layout.nearest(layout.lines(parent, "y"), event.clientY);
      if (edge === "s") value.h = line - start.y + 1;
      else { value.y = line + 1; value.h = start.y + start.h - value.y; }
    }
    resize.value = value;
    resize.valid = fitsPlace(selected, parent, value, [selected]);
    showPreview();
  });
  ui.addEventListener("pointerup", () => {
    if (!resize) return;
    const { parent, value, start, kind, size, startSize, valid } = resize;
    resize = null;
    preview.hidden = true;
    preview.classList.remove("se-span-preview");
    guarded(() => {
      if (["x", "y", "w", "h"].every(key => value[key] === start[key]) &&
          (kind !== "size" || (size.width === startSize.width && size.height === startSize.height))) return;
      if (!valid || !layout.fits(parent, value, [selected])) throw new Error("That size would leave the container or cover another block.");
      if (!fitsPlace(selected, parent, value, [selected])) throw new Error(statBlocks.fitError);
      change(() => {
        layout.setPlace(selected, parent, value);
        if (layout.mode(parent) === "grid" && !selected.matches(layout.fixedSize)) {
          layout.setExtent(selected, kind === "size" ? size : startSize);
        }
        reconcile(parent);
      });
    });
    positionHandle();
  });
  ui.addEventListener("pointercancel", () => {
    if (!resize) return;
    resize = null;
    preview.hidden = true;
    preview.classList.remove("se-span-preview");
    positionHandle();
  });

  function showPreview() {
    const { parent, value, kind, size } = resize;
    const xs = layout.lines(parent, "x");
    const ys = layout.lines(parent, "y");
    const rect = selected.getBoundingClientRect();
    const valid = resize.valid && fitsPlace(selected, parent, value, [selected]);
    const left = xs[Math.max(0, Math.min(xs.length - 1, value.x - 1))];
    const right = xs[Math.max(0, Math.min(xs.length - 1, value.x - 1 + value.w))];
    const grid = layout.mode(parent) === "grid";
    const top = grid ? ys[Math.max(0, Math.min(ys.length - 1, value.y - 1))] : rect.top;
    const bottom = grid ? ys[Math.max(0, Math.min(ys.length - 1, value.y - 1 + value.h))] : rect.bottom;
    let area = grid && valid ? layout.area(parent, value) : null;
    if (area && kind === "size") {
      const style = getComputedStyle(parent);
      const gapX = parseFloat(style.columnGap) || 0, gapY = parseFloat(style.rowGap) || 0;
      const width = layout.sizing(parent) === "columns" ? rect.width : (area.width + gapX) * size.width / value.w - gapX;
      const height = layout.sizing(parent) === "rows" ? rect.height : (area.height + gapY) * size.height / value.h - gapY;
      const alignment = selected.getAttribute("data-align") || "center";
      area = {
        left: area.left + (area.width - width) * (alignment.includes("left") ? 0 : alignment.includes("right") ? 1 : 0.5),
        top: area.top + (area.height - height) * (alignment.includes("top") ? 0 : alignment.includes("bottom") ? 1 : 0.5),
        width, height
      };
    }
    Object.assign(preview.style, area ? {
      left: `${area.left}px`, top: `${area.top}px`, width: `${area.width}px`, height: `${area.height}px`
    } : {
      left: `${Math.min(left, right)}px`, top: `${Math.min(top, bottom)}px`,
      width: `${Math.abs(right - left)}px`, height: `${Math.abs(bottom - top)}px`
    });
    preview.classList.toggle("se-invalid", !valid);
    preview.classList.toggle("se-span-preview", kind === "span");
    const dimensions = kind === "size" ? `${size.width} × ${size.height}` : `${value.w} × ${value.h}`;
    preview.textContent = grid ? dimensions : `${value.w} / ${layout.size(parent).cols}`;
    preview.hidden = false;
  }

  function scriptType(script) {
    const src = script.getAttribute("src");
    if (src) {
      if (/\/inventory_(sections|line)\.js$/.test(src.replaceAll("\\", "/"))) return "inventory";
      if (src.replaceAll("\\", "/").endsWith("/styles.js")) return "styles";
      if (new URL(src, document.baseURI).pathname.endsWith("/README.md")) return "probe";
      return "unknown";
    }
    if (script.type && !["text/javascript", "application/javascript", "module"].includes(script.type)) return "data";
    const code = script.textContent.trim();
    if (code.includes("function tryRoot()") && code.includes("function nextRoot()") && code.includes("README.md")) return "root";
    if (code.includes('getElementsByTagName("inventory-section")') && code.includes("content_tokenized")) return "inventory";
    const executable = code.replace(/\/\/[^\r\n]*|\/\*[\s\S]*?\*\//g, "").trim();
    if (/^for\s*\(\s*let\s+i\s*=\s*0\s*;\s*i\s*<\s*\d+\s*;\s*i\+\+\s*\)\s*\{\s*document\.getElementById\(['"][^'"]+['"]\)\.appendChild\(document\.getElementById\(['"][^'"]+['"]\)\.content\.cloneNode\(true\)\)\s*;\s*\}$/.test(executable)) return "repeat";
    return "unknown";
  }

  function duplicate(block) {
    const clone = clean(block.cloneNode(true));
    for (const script of clone.querySelectorAll("script")) {
      if (!["repeat", "inventory"].includes(scriptType(script))) throw new Error("This block contains a script that cannot safely be duplicated.");
      script.remove();
    }
    const ids = new Map();
    for (const node of [clone, ...clone.querySelectorAll("[id]")]) {
      if (node.id) {
        const next = `${node.id}-${crypto.randomUUID()}`;
        ids.set(node.id, next);
        node.id = next;
      }
    }
    for (const node of [clone, ...clone.querySelectorAll("*")]) {
      for (const attribute of ["for", "aria-labelledby", "aria-describedby", "headers"]) {
        if (node.hasAttribute(attribute)) node.setAttribute(attribute, node.getAttribute(attribute).split(" ").map(id => ids.get(id) || id).join(" "));
      }
      const href = node.getAttribute("href");
      if (href?.startsWith("#") && ids.has(href.slice(1))) node.setAttribute("href", "#" + ids.get(href.slice(1)));
    }
    return clone;
  }

  function newBlock(index) {
    const template = document.createElement("template");
    template.innerHTML = window.SheetEditorTemplates[index].html;
    const block = template.content.firstElementChild;
    if (block.matches(".spell_slots")) spellSlots.render(block);
    if (block.matches(statBlocks.listSelector)) statBlocks.render(block);
    for (const section of block.querySelectorAll("inventory-section")) inventory.renderSection(section);
    return block;
  }

  // Where clicked palette entries go: the selected container, or the container of the selected block.
  function insertionTarget() {
    if (layout.isContainer(selected)) return { zone: selected };
    let block = selected;
    while (isMaxUses(block) || ((embedded(block) || attached(block)) && !container(block))) block = block.parentElement;
    const zone = container(block);
    if (zone) return { zone, before: block.nextElementSibling };
    const root = roots().find(layout.isContainer);
    if (!root) throw new Error("Convert the layout first.");
    return { zone: root };
  }

  function paletteButton(index, template) {
    const button = document.createElement("button");
    button.textContent = template.name;
    button.draggable = true;
    button.addEventListener("click", () => guarded(() => change(() => {
      const block = newBlock(index);
      if (template.maxUses) {
        attachMaxUses(block, isMaxUses(selected) ? selected.parentElement : selected);
        return;
      }
      if (block.matches(attachOnlySelector)) {
        const host = isFeature(selected) || isBanner(selected) ? selected :
          attached(selected) || embedded(selected) ? selected.parentElement : null;
        if (!host) throw new Error(attachOnlyError);
        attach(block, host, freeSide(host));
        return;
      }
      let host = selected;
      while (embedded(host) && !canEmbed(block, host)) host = host.parentElement;
      if (canEmbed(block, host)) {
        embedComponent(block, host);
        return;
      }
      const { zone, before } = insertionTarget();
      move(block, zone, { before });
    })));
    button.addEventListener("dragstart", event => {
      finishText();
      drag = { palette: index };
      event.dataTransfer.setData("text/plain", template.name);
      event.dataTransfer.effectAllowed = "copy";
    });
    return button;
  }

  // Grouped entries open as a list beside the sidebar instead of filling the Add panel.
  const groups = new Map();
  function placeFlyout(group) {
    const top = group.tab.getBoundingClientRect().top;
    group.list.style.top = `${Math.max(58, Math.min(top, window.innerHeight - group.list.offsetHeight - 8))}px`;
  }
  function closeFlyouts(except) {
    for (const group of groups.values()) {
      if (group === except) continue;
      group.list.hidden = true;
      group.tab.setAttribute("aria-expanded", "false");
    }
  }
  for (const [index, template] of window.SheetEditorTemplates.entries()) {
    if (!template.group) {
      ui.querySelector(".se-palette").appendChild(paletteButton(index, template));
      continue;
    }
    if (!groups.has(template.group)) {
      const id = `se-group-${groups.size}`;
      const tab = document.createElement("button");
      tab.className = "se-tab";
      tab.textContent = template.group;
      tab.setAttribute("aria-expanded", "false");
      tab.setAttribute("aria-controls", id);
      const list = document.createElement("section");
      list.className = "se-panel se-flyout";
      list.id = id;
      list.hidden = true;
      list.setAttribute("aria-label", template.group);
      list.innerHTML = `<h2>${template.group}</h2><div class="se-palette"></div>`;
      const group = { tab, list };
      tab.addEventListener("click", () => {
        closeFlyouts(group);
        list.hidden = !list.hidden;
        tab.setAttribute("aria-expanded", String(!list.hidden));
        if (!list.hidden) placeFlyout(group);
      });
      groups.set(template.group, group);
      ui.querySelector(".se-palette").appendChild(tab);
      sidebar.appendChild(list);
    }
    groups.get(template.group).list.querySelector(".se-palette").appendChild(paletteButton(index, template));
  }
  sidebar.addEventListener("scroll", () => {
    for (const group of groups.values()) if (!group.list.hidden) placeFlyout(group);
  });

  handle.addEventListener("dragstart", event => {
    finishText();
    drag = { block: selected, size: null };
    event.dataTransfer.setData("text/plain", name(selected));
    event.dataTransfer.effectAllowed = "move";
  });

  // Selection edges sit above the page; drops on them go to the sheet element underneath.
  function dropTarget(event, block) {
    const target = event.target.closest?.(".se-edge") ?
      document.elementsFromPoint(event.clientX, event.clientY).find(element => !ui.contains(element)) : event.target;
    if (!target) return null;
    const template = block ? null : window.SheetEditorTemplates[drag.palette];
    if (block ? isMaxUses(block) : template.maxUses) {
      let host = target.closest?.(".simplebox");
      if (isMaxUses(host)) host = host.parentElement;
      return isMaxUsesHost(host) && host.closest(".page") && !block?.contains(host) ? { maxUses: host } : null;
    }
    const badge = block ? block.matches(badgeSelector) : !!template.badge;
    const slots = block ? block.matches(componentSelector) : componentSelectors.includes(template.selector);
    const statList = block ? block.matches(statBlocks.listSelector) :
      [".skills[data-list-mode]", ".saving_throws[data-list-mode]"].includes(template.selector);
    const host = (badge && target.closest?.(`${featureSelector},.skill_banner`)) ||
      (statList && target.closest?.(".statbox")) ||
      (slots && target.closest?.(featureSelector));
    if (host && host.closest(".page") && !block?.contains(host)) {
      if (slots) return { feature: host, content: true };
      const rect = host.getBoundingClientRect();
      return { feature: host, corner: event.clientX < rect.left + rect.width / 2 ? "left" : "right" };
    }
    if (block ? block.matches(attachOnlySelector) : template.attachOnly) return null;
    let zone = target.closest?.(".page [data-layout]");
    while (zone && block?.contains(zone)) zone = zone.parentElement.closest(".page [data-layout]");
    if (!zone) return null;
    if (layout.mode(zone) === "grid") {
      const stat = block ? block.matches(".statbox") : template.selector === ".statbox";
      const except = block ? [block] : [];
      if (stat) {
        const cell = layout.cellAt(zone, event.clientX, event.clientY);
        const minimum = statBlocks.requiredCells(zone);
        if (!minimum) return { zone, cell, spot: null, error: statBlocks.fitError };
        const want = block ? cellsFor(block, zone) : minimum;
        const { cols, rows } = layout.size(zone);
        const clamped = {
          x: Math.max(1, Math.min(cell.x, cols - want.w + 1)), y: Math.max(1, Math.min(cell.y, rows - want.h + 1))
        };
        const spot = { ...clamped, ...want };
        const fits = layout.fits(zone, spot, except) && statBlocks.fits(zone, spot);
        const insert = insertionAt(zone, event, cell, want, fits);
        if (insert) return { zone, cell, size: want, ...insert };
        return { zone, cell: clamped, size: want, spot: fits ? spot : null };
      }
      const want = block ? cellsFor(block, zone) : { w: 1, h: 1 };
      const cell = layout.cellAt(zone, event.clientX, event.clientY);
      const spot = spotAt(zone, cell, want, except);
      const insert = insertionAt(zone, event, cell, want, !!spot);
      if (insert) return { zone, cell, size: want, ...insert };
      return { zone, cell, size: want, spot };
    }
    const before = layout.items(zone).filter(child => child !== block).find(child => {
      const rect = child.getBoundingClientRect();
      return event.clientY < rect.top || (event.clientY < rect.bottom && event.clientX < rect.left + rect.width / 2);
    }) || null;
    return { zone, before, size: block ? cellsFor(block, zone) : null };
  }

  document.addEventListener("dragover", event => {
    if (!editing || !drag) return;
    clearDrop();
    const target = dropTarget(event, drag.block);
    if (!target) return;
    event.preventDefault();
    drop = target;
    if (target.maxUses) {
      const rect = target.maxUses.getBoundingClientRect();
      const occupied = Array.from(target.maxUses.children).some(child => child !== drag.block && child.matches(".simplebox"));
      Object.assign(preview.style, {
        left: `${rect.left}px`, top: `${rect.top}px`, width: `${rect.width}px`, height: `${rect.height}px`
      });
      preview.classList.toggle("se-invalid", occupied);
      preview.textContent = occupied ? "Occupied" : "Max uses";
      preview.hidden = false;
      return;
    }
    if (target.feature) {
      const rect = target.feature.getBoundingClientRect();
      if (target.content) {
        Object.assign(preview.style, {
          left: `${rect.left}px`, top: `${rect.top}px`, width: `${rect.width}px`, height: `${rect.height}px`
        });
        preview.classList.remove("se-invalid");
        preview.textContent = drag.block ? selectionName(drag.block) : window.SheetEditorTemplates[drag.palette].name;
        preview.hidden = false;
        return;
      }
      const banner = isBanner(target.feature);
      const size = banner ? rect.height : 8 * 96 / 25.4;
      Object.assign(preview.style, {
        left: `${target.corner === "left" ? rect.left : rect.right - size}px`,
        top: `${banner ? rect.top : rect.top - 2 * 96 / 25.4}px`,
        width: `${size}px`, height: `${size}px`
      });
      preview.classList.remove("se-invalid");
      preview.textContent = "";
      preview.hidden = false;
      return;
    }
    target.zone.classList.add("se-destination");
    preview.classList.remove("se-insert-preview");
    if (target.insert) {
      const xs = layout.lines(target.zone, "x");
      const ys = layout.lines(target.zone, "y");
      const { axis, at, count } = target.insert;
      const line = (axis === "x" ? xs : ys)[at - 1];
      const thickness = 18;
      Object.assign(preview.style, axis === "x" ? {
        left: `${line - thickness / 2}px`, top: `${ys[0]}px`, width: `${thickness}px`, height: `${ys[ys.length - 1] - ys[0]}px`
      } : {
        left: `${xs[0]}px`, top: `${line - thickness / 2}px`, width: `${xs[xs.length - 1] - xs[0]}px`, height: `${thickness}px`
      });
      preview.classList.add("se-insert-preview");
      preview.classList.toggle("se-invalid", !!target.error);
      preview.textContent = target.error ? "Too many" : `+${count} ${axis === "x" ? "col" : "row"}`;
      preview.hidden = false;
      return;
    }
    if (layout.mode(target.zone) === "grid") {
      const xs = layout.lines(target.zone, "x");
      const ys = layout.lines(target.zone, "y");
      const spot = target.spot || { ...target.cell, w: 1, h: 1 };
      Object.assign(preview.style, {
        left: `${xs[spot.x - 1]}px`, top: `${ys[spot.y - 1]}px`,
        width: `${xs[spot.x - 1 + spot.w] - xs[spot.x - 1]}px`, height: `${ys[spot.y - 1 + spot.h] - ys[spot.y - 1]}px`
      });
      preview.classList.toggle("se-invalid", !target.spot);
      preview.textContent = target.spot ? `${spot.w} × ${spot.h}` : target.error ? "Does not fit" : "Occupied";
      preview.hidden = false;
      return;
    }
    const rect = (target.before || target.zone).getBoundingClientRect();
    marker.hidden = false;
    marker.style.left = `${rect.left}px`;
    marker.style.top = `${target.before ? rect.top : rect.bottom}px`;
    marker.style.width = `${rect.width}px`;
  });
  document.addEventListener("drop", event => {
    if (event.target.closest("[data-se-text]")) {
      event.preventDefault();
      drag = null;
      clearDrop();
      notify("Paste plain text to edit this field; drop blocks onto a container instead.", true);
      return;
    }
    if (!editing || !drag) return;
    event.preventDefault();
    const target = drop;
    const block = drag.block;
    const palette = drag.palette;
    drag = null;
    clearDrop();
    if (!target) {
      const template = palette !== undefined ? window.SheetEditorTemplates[palette] : null;
      const maxUses = block ? isMaxUses(block) : template?.maxUses;
      const only = block ? block.matches(attachOnlySelector) : template?.attachOnly;
      notify(maxUses ? maxUsesError : only ? attachOnlyError : "Drop on a page or container.", true);
      return;
    }
    guarded(() => {
      if (target.error) throw new Error(target.error);
      if (target.maxUses) {
        change(() => attachMaxUses(block || newBlock(palette), target.maxUses));
        return;
      }
      if (target.feature) {
        change(() => target.content ? embedComponent(block || newBlock(palette), target.feature) :
          attach(block || newBlock(palette), target.feature, target.corner));
        return;
      }
      if (target.insert) {
        const { axis, at, count } = target.insert;
        change(() => {
          const item = block || newBlock(palette);
          layout.insertTracks(target.zone, axis, at, count, block ? [block] : []);
          move(item, target.zone, { cell: { x: target.spot.x, y: target.spot.y }, size: target.size });
        });
        return;
      }
      if (layout.mode(target.zone) === "grid" && !target.spot) throw new Error("That cell is already used. Drop on an empty cell.");
      change(() => move(block || newBlock(palette), target.zone, {
        cell: target.spot && { x: target.spot.x, y: target.spot.y },
        size: target.spot ? { w: target.spot.w, h: target.spot.h } : target.size,
        before: target.before
      }));
    });
  });
  function clearDrop() {
    document.querySelectorAll(".se-destination").forEach(zone => zone.classList.remove("se-destination"));
    marker.hidden = true;
    preview.classList.remove("se-insert-preview");
    if (!resize) preview.hidden = true;
    drop = null;
  }
  document.addEventListener("dragend", () => {
    if (drag && !drop && (drag.block ? isMaxUses(drag.block) : window.SheetEditorTemplates[drag.palette]?.maxUses)) {
      notify(maxUsesError, true);
    }
    drag = null;
    clearDrop();
  });

  function finishText() {
    const text = document.querySelector("[data-se-text]");
    if (!text) return;
    text.removeAttribute("contenteditable");
    text.removeAttribute("data-se-text");
    const before = textBefore;
    textBefore = null;
    if (before) record(before);
  }
  document.addEventListener("click", event => {
    if (!editing || event.composedPath().includes(ui)) return;
    if (!event.target.closest("[data-se-text]")) finishText();
    if (event.target.closest("[data-se-text]")) return;
    select(event.target.closest(".page") ? selectable(event.target) : null);
  });
  document.addEventListener("dblclick", event => {
    if (!editing || event.composedPath().includes(ui)) return;
    let text = event.target.closest(textSelector);
    const box = event.target.matches(".simplebox,.shieldbox") ? event.target : null;
    if (!text && box) text = boxLabel(box) || box;
    if (!text || !text.closest(".page")) return;
    if (text.closest("inventory-section,inventory-line")) {
      select(text.closest("inventory-section,inventory-line"));
      notify("Edit generated inventory through the inventory panel.");
      return;
    }
    if (text.matches(".boxLabelInside,boxlabel-inside") && text.parentElement.matches(".statbox")) {
      select(text.parentElement);
      notify("Edit stat names through Stat and Custom stat name in Selected.");
      return;
    }
    const statList = text.closest(statBlocks.listSelector);
    if (statList?.getAttribute("data-list-mode") === "automatic") {
      select(statList);
      notify("Switch the list to Custom mode to edit its entries.");
      return;
    }
    if (text.closest(".spell_slots") && !text.matches(".mystic_arcanum .text_underscore")) {
      select(text.closest(".spell_slots"));
      notify("Edit spell slots through Caster type and Class level in Selected.");
      return;
    }
    if (text !== box && text.querySelector(blockSelector + ",img,script")) return;
    finishText();
    textBefore = snapshot();
    if (text === box) {
      text = createBoxLabel(box);
    }
    if (text.matches(".boxLabelInside,boxlabel-inside") && isFeature(text.parentElement)) {
      let title = text.querySelector(":scope > b, :scope > strong");
      if (!title) {
        title = document.createElement("b");
        for (const node of Array.from(text.childNodes)) if (node.nodeName !== "HR") title.appendChild(node);
        text.prepend(title);
      }
      text = title;
    } else {
      // Keep typed text inside an existing empty bold label.
      const bold = text.parentElement?.matches(".simplebox,.shieldbox") && !text.textContent.trim() &&
        text.matches(".boxLabelInside,boxlabel-inside,.boxLabelOutside,boxlabel-outside") && text.querySelector(":scope > b:only-child");
      if (bold) text = bold;
    }
    text.setAttribute("data-se-text", "");
    text.contentEditable = "true";
    text.focus();
  });
  document.addEventListener("focusout", event => {
    if (event.target.hasAttribute("data-se-text")) finishText();
  });
  document.addEventListener("paste", event => {
    if (!event.target.closest("[data-se-text]")) return;
    event.preventDefault();
    const selection = window.getSelection();
    if (!selection.rangeCount) return;
    const range = selection.getRangeAt(0);
    range.deleteContents();
    const fragment = document.createDocumentFragment();
    event.clipboardData.getData("text/plain").split(/\r?\n/).forEach((line, index) => {
      if (index) fragment.appendChild(document.createElement("br"));
      fragment.appendChild(document.createTextNode(line));
    });
    const last = fragment.lastChild;
    range.insertNode(fragment);
    if (last) range.setStartAfter(last);
    range.collapse(true);
    selection.removeAllRanges();
    selection.addRange(range);
  });
  document.addEventListener("keydown", event => {
    if (!editing || event.target.closest("input,select,textarea,[contenteditable]")) return;
    if ((event.ctrlKey || event.metaKey) && ["z", "y"].includes(event.key.toLowerCase())) {
      event.preventDefault();
      ui.querySelector(`[data-action="${event.key.toLowerCase() === "y" || event.shiftKey ? "redo" : "undo"}"]`).click();
    }
    if (event.key === "Escape") { finishText(); select(null); closeFlyouts(); }
  });

  function selectedInventory() {
    return selected?.matches("inventory-section,inventory-line") ? selected : selected?.querySelector("inventory-section,inventory-line");
  }

  function input(labelText, value, parent = inventoryPanel) {
    const label = document.createElement("label");
    label.appendChild(document.createTextNode(labelText));
    const field = document.createElement("input");
    field.value = value;
    label.appendChild(field);
    parent.appendChild(label);
    return field;
  }

  function panelButton(text, action, parent = inventoryPanel) {
    const button = document.createElement("button");
    button.textContent = text;
    button.addEventListener("click", () => guarded(action));
    parent.appendChild(button);
    return button;
  }

  function showInventory() {
    const section = selectedInventory();
    inventoryPanel.hidden = !editing || !section;
    inventoryPanel.replaceChildren();
    if (!section) return;
    const heading = document.createElement("h2");
    heading.textContent = "Inventory";
    inventoryPanel.appendChild(heading);
    if (section.matches("inventory-line")) {
      const field = input("Line data (underscore-separated)", section.getAttribute("content") || "");
      panelButton("Apply line", () => change(() => {
        const tokens = field.value.split("_");
        if (![3, 4, 5, 6].includes(tokens.length)) throw new Error("Enter 3, 4, 5, or 6 underscore-separated values.");
        section.setAttribute("content", field.value);
        inventory.renderLine(section);
        showInventory();
      }));
      return;
    }
    let model;
    try { model = inventory.read(section); } catch (error) { notify(error.message, true); return; }
    const update = (action, redraw = true) => change(() => {
      action(model);
      inventory.write(section, model);
      inventory.renderSection(section);
      if (redraw) showInventory();
    });
    const search = input("Search section items", "");
    const list = document.createElement("div");
    const draw = () => {
      list.replaceChildren();
      model.rows.forEach((row, index) => {
        const itemName = row.ITEM || row.PLACE || `Row ${index + 1}`;
        if (!Object.values(row).join(" ").toLowerCase().includes(search.value.toLowerCase())) return;
        const label = document.createElement("label");
        label.className = "se-item";
        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.checked = !model.excluded.includes(row.ITEM);
        checkbox.disabled = !row.ITEM;
        checkbox.addEventListener("change", () => guarded(() => update(data => {
          data.excluded = data.excluded.filter(name => name !== row.ITEM);
          if (!checkbox.checked) data.excluded.push(row.ITEM);
        }, false)));
        const text = document.createElement("span");
        text.textContent = itemName;
        const details = document.createElement("small");
        details.className = "se-details";
        details.textContent = [row.COST, row.WEIGHT, row.SOURCE].filter(Boolean).join(" / ");
        text.appendChild(details);
        label.append(checkbox, text);
        list.appendChild(label);
        panelButton("Edit item", () => editRow(section, model, index), list);
      });
    };
    search.addEventListener("input", draw);
    const actions = document.createElement("div");
    actions.className = "se-actions";
    panelButton("Show all", () => { update(data => { data.excluded = []; }, false); draw(); }, actions);
    panelButton("Hide all", () => { update(data => { data.excluded = data.rows.map(row => row.ITEM).filter(Boolean); }, false); draw(); }, actions);
    inventoryPanel.append(actions, list);
    draw();
    const blank = input("Blank rows (0-1000)", model.emptyrows);
    blank.type = "number";
    blank.min = "0";
    blank.max = "1000";
    panelButton("Apply blank rows", () => {
      if (!/^\d+$/.test(blank.value) || Number(blank.value) > 1000) throw new Error("Enter a whole number between 0 and 1000.");
      update(data => { data.emptyrows = Number(blank.value); });
    });
    const catalogSearch = input("Search repository catalog", "");
    const catalogList = document.createElement("select");
    catalogList.setAttribute("aria-label", "Catalog item");
    const catalog = window.SheetInventoryCatalog;
    const drawCatalog = () => {
      catalogList.replaceChildren(...catalog.flatMap((row, index) => {
        if (!Object.values(row).join(" ").toLowerCase().includes(catalogSearch.value.toLowerCase())) return [];
        const option = document.createElement("option");
        option.value = index;
        option.textContent = [row.ITEM, row.COST, row.WEIGHT, row.SOURCE].filter(Boolean).join(" / ");
        return [option];
      }));
    };
    catalogSearch.addEventListener("input", drawCatalog);
    drawCatalog();
    inventoryPanel.appendChild(catalogList);
    panelButton("Add catalog item", () => {
      if (!catalogList.value) throw new Error("Choose an item from the repository catalog.");
      const { origin, ...row } = catalog[Number(catalogList.value)];
      update(data => {
        if (data.rows.some(existing => Object.keys({ ...existing, ...row }).every(field =>
          (existing[field] || "") === (row[field] || "")
        ))) throw new Error("This exact item is already in the section.");
        data.fields = [...new Set([...data.fields, ...Object.keys(row)])];
        data.rows.push(row);
        data.excluded = data.excluded.filter(name => name !== row.ITEM);
      });
    });
    panelButton("Add custom item", () => editRow(section, model, -1));
    const note = document.createElement("p");
    note.textContent = "Catalog comes from existing repository sheets, not a verified complete 5e/2024 list. Visibility follows item names, including variants with the same name.";
    inventoryPanel.appendChild(note);
  }

  function editRow(section, model, index) {
    inventoryPanel.replaceChildren();
    const row = index < 0 ? {} : model.rows[index];
    const fields = [...new Set([...model.fields, "ITEM", "COST", "WEIGHT"])];
    const inputs = Object.fromEntries(fields.map(field => [field, input(field, row[field] || "")]));
    panelButton("Apply item", () => {
      const next = Object.fromEntries(fields.map(field => [field, inputs[field].value.trim()]));
      if (!next.ITEM) throw new Error("An item name is required.");
      if (Object.values(next).some(value => /[\r\n]/.test(value))) throw new Error("Item fields must be single-line values.");
      change(() => {
        const hidden = model.excluded.includes(row.ITEM);
        model.fields = fields;
        if (index < 0) model.rows.push(next);
        else model.rows[index] = next;
        if (hidden && row.ITEM !== next.ITEM) {
          if (!model.rows.some(other => other.ITEM === row.ITEM)) model.excluded = model.excluded.filter(name => name !== row.ITEM);
          model.excluded.push(next.ITEM);
        }
        inventory.write(section, model);
        inventory.renderSection(section);
        showInventory();
      });
    });
    panelButton("Cancel item edit", showInventory);
  }

  function serialize() {
    finishText();
    const clone = clean(document.documentElement.cloneNode(true));
    const scripts = Array.from(clone.querySelectorAll("script"));
    let hasInventory = false;
    for (const script of scripts) {
      const type = scriptType(script);
      if (type === "unknown") throw new Error("Cannot safely save a sheet with an unrecognized script. Preserve it manually or adapt the script before using Save/Download.");
      if (["repeat", "probe", "inventory"].includes(type)) {
        if (type === "inventory") hasInventory = true;
        script.remove();
      }
    }
    clone.querySelector("base")?.setAttribute("href", "about:blank");
    for (const section of clone.querySelectorAll("inventory-section")) {
      inventory.read(section);
      section.replaceChildren();
      hasInventory = true;
    }
    for (const line of clone.querySelectorAll("inventory-line[content]")) {
      line.replaceChildren();
      hasInventory = true;
    }
    if (hasInventory) {
      const script = document.createElement("script");
      script.setAttribute("src", "scripts/inventory_sections.js");
      clone.querySelector("body").appendChild(script);
    }
    return "<!DOCTYPE html>\n" + clone.outerHTML + "\n";
  }

  const sheetFileName = decodeURIComponent(location.pathname.split("/").pop()) || "character.html";

  // Remember the file chosen for this sheet so later sessions save straight back to it.
  function handleStore(mode, action) {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open("sheet-editor", 1);
      request.onupgradeneeded = () => request.result.createObjectStore("handles");
      request.onerror = () => reject(request.error);
      request.onsuccess = () => {
        try {
          const transaction = request.result.transaction("handles", mode);
          const result = action(transaction.objectStore("handles"));
          transaction.oncomplete = () => { request.result.close(); resolve(result.result); };
          transaction.onerror = () => { request.result.close(); reject(transaction.error); };
        } catch (error) {
          request.result.close();
          reject(error);
        }
      };
    });
  }
  const rememberHandle = handle => handleStore("readwrite", store => store.put(handle, location.href)).catch(() => {});
  const storedHandle = () => handleStore("readonly", store => store.get(location.href)).catch(() => null);

  async function writable(handle) {
    const options = { mode: "readwrite" };
    if (handle.queryPermission && await handle.queryPermission(options) !== "granted" &&
        await handle.requestPermission(options) !== "granted") {
      throw new DOMException(`Write permission for ${handle.name} was not granted.`, "NotAllowedError");
    }
    return handle.createWritable();
  }

  async function saveFile(pickNew = false) {
    if (saving) return;
    if (!window.showSaveFilePicker) {
      notify("Direct file writing is unavailable here (use desktop Chrome or Edge). Use Download HTML and place it inside the repository.", true);
      return;
    }
    saving = true;
    controls();
    let stream = null;
    try {
      const html = serialize();
      const state = JSON.stringify(snapshot());
      if (pickNew) fileHandle = null;
      if (!fileHandle && !pickNew) fileHandle = await storedHandle() || null;
      if (!fileHandle) {
        fileHandle = await window.showSaveFilePicker({
          id: "sheet-editor",
          suggestedName: sheetFileName,
          types: [{ description: "HTML character sheet", accept: { "text/html": [".html"] } }]
        });
        await rememberHandle(fileHandle);
      }
      stream = await writable(fileHandle);
      await stream.write(html);
      await stream.close();
      stream = null;
      saved = state;
      const other = fileHandle.name !== sheetFileName ? ` (this page was opened from ${sheetFileName}; reopen ${fileHandle.name} to see the saved copy)` : "";
      notify(dirty() ? `Saved ${fileHandle.name}${other}; newer edits remain unsaved.` : `Saved ${fileHandle.name}${other}.`);
    } catch (error) {
      if (stream) {
        try { await stream.abort(); } catch (abortError) {
          notify(`Save failed: ${error.message}. Closing the failed write also failed: ${abortError.message}`, true);
          return;
        }
      }
      if (error.name === "NotFoundError") fileHandle = null;
      if (error.name === "AbortError") notify("Save cancelled. Your edits are still here.");
      else notify(`Save failed: ${error.message}. Your edits are still here; use Save as… or Download HTML instead.`, true);
    } finally {
      saving = false;
      controls();
    }
  }

  function download() {
    const html = serialize();
    const url = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = sheetFileName;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    notify("HTML downloaded, not overwritten. Place it inside the repository; the original file is unchanged.");
  }

  ui.addEventListener("click", event => {
    const action = event.target.closest("[data-action]")?.dataset.action;
    if (!action) return;
    guarded(() => {
      finishText();
      switch (action) {
        case "toggle":
          editing = !editing;
          document.body.classList.toggle("se-editing", editing);
          sidebar.hidden = !editing;
          closeFlyouts();
          selected?.classList.toggle("se-selected", editing);
          event.target.textContent = editing ? "Preview sheet" : "Edit sheet";
          refresh();
          showInventory();
          notify(editing ? "Editing sheet. Changes are not saved automatically." : dirty() ? "Preview: unsaved changes" : "Viewing sheet");
          break;
        case "save": void saveFile(); break;
        case "saveas": void saveFile(true); break;
        case "download": download(); break;
        case "undo": if (undo.length) { redo.push(snapshot()); restore(undo.pop(), selected); } break;
        case "redo": if (redo.length) { undo.push(snapshot()); restore(redo.pop(), selected); } break;
        case "convert": change(() => {
          const problems = roots().filter(root => !layout.isContainer(root))
            .flatMap(root => layout.convertPage(root).problems);
          select(null);
          if (problems.length) notify(`Converted; ${problems.length} container(s) kept their old layout.`, true);
        }); break;
        case "parent": select(attached(selected) || embedded(selected) || isMaxUses(selected) ? selected.parentElement : selectable(container(selected)) || null); break;
        case "remove": if (container(selected) || attached(selected) || embedded(selected) || isMaxUses(selected)) change(() => {
          const parent = selected.parentElement;
          selected.remove();
          reconcile(parent);
          select(parent);
        }); break;
        case "duplicate": if (!isMaxUses(selected) && (container(selected) || embedded(selected))) change(() => {
          const parent = container(selected) || selected.parentElement;
          const value = layout.place(selected);
          const copy = duplicate(selected);
          if (layout.mode(parent) === "grid") {
            const stat = selected.matches(".statbox");
            const want = stat ? cellsFor(selected, parent) : value;
            const spot = layout.freeSpot(parent, want.w, want.h, [], stat);
            if (!spot) throw new Error("There is no free cell for a copy. Make room or add divisions first.");
            parent.appendChild(copy);
            layout.setPlace(copy, parent, spot);
          } else {
            parent.insertBefore(copy, selected.nextElementSibling);
            layout.setPlace(copy, parent, value);
          }
          reconcile(parent);
          select(copy);
        }); break;
        case "left": case "right": if (attached(selected)) { change(() => attach(selected, selected.parentElement, action)); break; }
        // falls through
        case "up": case "down": if (!isMaxUses(selected) && container(selected)) change(() => {
          const parent = container(selected);
          const forward = action === "down" || action === "right";
          if (layout.mode(parent) === "grid") {
            const value = layout.place(selected);
            const key = action === "up" || action === "down" ? "y" : "x";
            value[key] += forward ? 1 : -1;
            if (!fitsPlace(selected, parent, value, [selected])) throw new Error("No free cell in that direction.");
            layout.setPlace(selected, parent, value);
            reconcile(parent);
            return;
          }
          const siblings = layout.items(parent);
          const index = siblings.indexOf(selected);
          if (!forward && index > 0) parent.insertBefore(selected, siblings[index - 1]);
          if (forward && index < siblings.length - 1) parent.insertBefore(selected, siblings[index + 1].nextElementSibling);
          reconcile(parent);
        }); break;
      }
    });
  });
  window.addEventListener("scroll", positionHandle, true);
  window.addEventListener("resize", positionHandle);
  const observedLayout = new Set();
  let warningFrame = null;
  const layoutObserver = new ResizeObserver(scheduleLayoutWarnings);

  function scheduleLayoutWarnings() {
    if (warningFrame !== null) return;
    warningFrame = requestAnimationFrame(updateLayoutWarnings);
  }

  function updateLayoutWarnings() {
    warningFrame = null;
    const containers = Array.from(document.querySelectorAll('.page [data-track-sizing]'));
    const targets = new Set(containers.flatMap(zone => [zone, ...layout.items(zone)]));
    for (const target of observedLayout) {
      if (!targets.has(target)) { layoutObserver.unobserve(target); observedLayout.delete(target); }
    }
    for (const target of targets) {
      if (!observedLayout.has(target)) { layoutObserver.observe(target); observedLayout.add(target); }
    }
    document.querySelectorAll("[data-se-overflow]").forEach(zone => {
      if (!containers.includes(zone)) zone.removeAttribute("data-se-overflow");
    });
    let count = 0;
    for (const zone of containers) {
      const overflow = zone.scrollWidth > zone.clientWidth + 1 || zone.scrollHeight > zone.clientHeight + 1 ||
        layout.items(zone).some(child => {
          const area = layout.area(zone, layout.place(child));
          if (!area) return false;
          const rect = child.getBoundingClientRect();
          return rect.left < area.left - 1 || rect.top < area.top - 1 ||
            Math.max(rect.right, rect.left + child.clientLeft + child.scrollWidth) > area.right + 1 ||
            Math.max(rect.bottom, rect.top + child.clientTop + child.scrollHeight) > area.bottom + 1;
        });
      zone.toggleAttribute("data-se-overflow", overflow);
      if (overflow) count++;
    }
    const warning = ui.querySelector(".se-overflow-warning");
    warning.hidden = !editing || !count;
    warning.textContent = count ? `Content overflows ${count} container(s). Increase their space or reduce content; overflow remains visible.` : "";
    positionHandle();
  }

  new MutationObserver(records => {
    if (records.some(record => {
      const target = record.target.nodeType === Node.ELEMENT_NODE ? record.target : record.target.parentElement;
      return target?.closest(".page") || Array.from(record.addedNodes).some(node => node.matches?.(".page"));
    })) scheduleLayoutWarnings();
  }).observe(document.body, {
    subtree: true, childList: true, characterData: true,
    attributes: true, attributeFilter: ["style", "data-layout", "data-track-sizing"]
  });
  document.addEventListener("load", scheduleLayoutWarnings, true);
  document.fonts.ready.then(scheduleLayoutWarnings);
  window.addEventListener("beforeunload", event => {
    finishText();
    if (dirty()) { event.preventDefault(); event.returnValue = ""; }
  });
  window.SheetEditor = { serialize };
  refresh();
})();
