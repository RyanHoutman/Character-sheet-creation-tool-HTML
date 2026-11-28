(() => {
  "use strict";
  if (document.getElementById("sheet-editor") || !document.querySelector(".page")) return;

  const blockSelector = [
    ".shadowbox", "shadow-box", ".textbox_big", "textbox-big", ".textbox_paper", "textbox-paper",
    ".textbox_stacked_top", ".textbox_stacked_middle", ".textbox_stacked_bottom", ".textbox_stacked_lone",
    ".statbox", ".skill_banner", ".weapon_line", ".spell_line", "inventory-section", "inventory-line",
    ".simplebox", ".shieldbox", ".namebanner"
  ].join(",");
  const textSelector = [
    ".text", ".name", ".level", ".boxLabelInside", ".boxLabelOutside", "boxlabel-inside", "boxlabel-outside",
    ".leveltag_text", ".text_lines", ".text_notchedbox", ".text_underscore", "text-underscore",
    ".shaded_text", "shaded-text", ".banner p", ".skills dt", ".spellslot_column .header"
  ].join(",");
  const layoutSelector = [
    "grid-container", "column-container", ".column", ".shadowbox", "shadow-box",
    ".textbox_big", "textbox-big", ".textbox_stacked_top", ".textbox_stacked_middle",
    ".textbox_stacked_bottom", ".textbox_stacked_lone", "[data-sheet-zone]"
  ].join(",");
  const stacked = ["textbox_stacked_top", "textbox_stacked_middle", "textbox_stacked_bottom", "textbox_stacked_lone"];
  const inventory = window.SheetInventory;
  const pages = () => Array.from(document.querySelectorAll(".page"));
  let editing = false;
  let selected = null;
  let zones = [];
  let drag = null;
  let drop = null;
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
      <h2>Selected block</h2><div class="se-selection">Click a block to select it.</div>
      <div class="se-actions">
        <button data-action="parent">Select parent</button>
        <button data-action="duplicate">Duplicate</button>
        <button data-action="remove">Remove</button>
        <button data-action="up">Move up</button><button data-action="down">Move down</button>
      </div>
      <label>Destination <select class="se-target"></select></label>
      <button data-action="move">Move to destination</button>
      <h2>Add a block</h2><div class="se-palette"></div>
      <p>Drag a palette block or the selected block's blue handle. Double-click text to edit it; click elsewhere to finish.</p>
      <div class="se-inventory" hidden></div>
      <h2>Print area</h2><div class="se-overflow"></div>
    </div>
    <button class="se-handle" draggable="true" hidden aria-label="Drag selected block">Drag block</button>
    <div class="se-marker" hidden></div>`;
  document.body.appendChild(ui);
  document.body.classList.add("se-ready");
  const status = ui.querySelector(".se-status");
  const sidebar = ui.querySelector(".se-sidebar");
  const handle = ui.querySelector(".se-handle");
  const marker = ui.querySelector(".se-marker");
  const destination = ui.querySelector(".se-target");
  const inventoryPanel = ui.querySelector(".se-inventory");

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
  let saved = JSON.stringify(snapshot());
  const dirty = () => JSON.stringify(snapshot()) !== saved;

  function controls() {
    ui.querySelector('[data-action="undo"]').disabled = !undo.length;
    ui.querySelector('[data-action="redo"]').disabled = !redo.length;
    ui.querySelector('[data-action="save"]').disabled = saving;
    ui.querySelector('[data-action="saveas"]').disabled = saving;
    ui.querySelector('[data-action="download"]').disabled = saving;
    const movable = selected && zones.includes(selected.parentElement) && !placed(selected);
    for (const action of ["up", "down", "duplicate", "move"]) {
      ui.querySelector(`[data-action="${action}"]`).disabled = !movable;
    }
    ui.querySelector('[data-action="remove"]').disabled = !selected;
    ui.querySelector('[data-action="parent"]').disabled = !selected?.parentElement.closest(blockSelector);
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
    action();
    record(before);
  }

  function restore(state) {
    select(null);
    pages().forEach((page, index) => {
      const template = document.createElement("template");
      template.innerHTML = state[index];
      page.replaceWith(template.content.firstElementChild);
    });
    refresh();
    notify(dirty() ? "Unsaved changes" : "No unsaved changes");
  }

  function placed(element) {
    const style = getComputedStyle(element);
    return ["gridRowStart", "gridRowEnd", "gridColumnStart", "gridColumnEnd"].some(key =>
      style[key] !== "auto"
    ) || style.position === "absolute" || style.position === "fixed";
  }

  function children(zone) {
    return Array.from(zone.children).filter(child => child.matches(blockSelector));
  }

  function kind(block) {
    if (block.matches(".spell_line")) return "spell";
    if (block.matches(".weapon_line")) return "weapon";
    if (block.matches(".statbox")) return "stat";
    if (block.matches("inventory-section,inventory-line")) return "inventory";
    return "block";
  }

  function zoneKind(zone) {
    const blocks = children(zone);
    if (blocks.length && blocks.every(block => kind(block) === "spell")) return "spell";
    if (blocks.length && blocks.every(block => kind(block) === "weapon")) return "weapon";
    if (blocks.length && blocks.every(block => kind(block) === "stat")) return "stat";
    return zone.getAttribute("data-sheet-zone") || "block";
  }

  function compatible(block, zone) {
    const targetKind = zoneKind(zone);
    return targetKind === "block"
      ? !["spell", "weapon", "stat"].includes(kind(block))
      : kind(block) === targetKind;
  }

  function findZones() {
    const candidates = new Set(document.querySelectorAll(`.page ${layoutSelector.split(",").join(",.page ")}`));
    for (const row of document.querySelectorAll(".page .weapon_line,.page .spell_line")) candidates.add(row.parentElement);
    return Array.from(candidates).filter(zone => {
      if (zone.closest("inventory-section,inventory-line,.hpbox,.namebanner,.statbox")) return false;
      const blocks = children(zone);
      if (blocks.some(placed)) return false;
      const columns = getComputedStyle(zone).gridTemplateColumns.split(/\s+/).filter(Boolean);
      const rowGroup = ["spell", "weapon"].includes(zoneKind(zone));
      if (columns.length > 1 && !rowGroup) return false;
      if (!blocks.length && !zone.matches("grid-container,column-container,.column") && !zone.hasAttribute("data-sheet-zone")) return false;
      if (zone.querySelector(":scope > .namebanner")) return false;
      return true;
    });
  }

  function name(block) {
    let heading = block.querySelector(".boxLabelInside,boxlabel-inside,.banner,.header");
    if (!heading && block.matches("inventory-section,inventory-line")) {
      heading = block.parentElement?.querySelector(":scope > .boxLabelInside, :scope > boxlabel-inside");
      if (heading) return `Inventory: ${heading.textContent.trim()}`.slice(0, 65);
      return `Inventory: ${(block.getAttribute("header") || "section").replaceAll("_", " ")}`.slice(0, 65);
    }
    const classes = Array.from(block.classList).filter(cls => !cls.startsWith("se-")).join(" ");
    return (heading?.textContent.trim() || classes || block.tagName.toLowerCase()).slice(0, 65);
  }

  function zoneName(zone) {
    const pageNumber = pages().indexOf(zone.closest(".page")) + 1;
    return `Page ${pageNumber}: ${name(zone)} (${zones.indexOf(zone) + 1})`;
  }

  function refresh() {
    document.querySelectorAll(".se-empty").forEach(node => node.classList.remove("se-empty"));
    zones = findZones();
    const previous = destination.value;
    destination.replaceChildren(...zones.map((zone, index) => {
      const option = document.createElement("option");
      option.value = index;
      option.textContent = zoneName(zone);
      if (editing && !children(zone).length) zone.classList.add("se-empty");
      return option;
    }));
    if (selected && zones.includes(selected.parentElement)) destination.value = zones.indexOf(selected.parentElement);
    else if (previous !== "" && zones[Number(previous)]) destination.value = previous;
    if (selected && !selected.isConnected) select(null);
    controls();
    checkOverflow();
  }

  function positionHandle() {
    handle.hidden = !editing || !selected || !zones.includes(selected.parentElement) || placed(selected);
    if (handle.hidden) return;
    const rect = selected.getBoundingClientRect();
    handle.style.left = `${Math.max(0, rect.left)}px`;
    handle.style.top = `${Math.max(58, rect.top - 27)}px`;
  }

  function select(block) {
    selected?.classList.remove("se-selected");
    selected = block;
    if (selected && editing) selected.classList.add("se-selected");
    ui.querySelector(".se-selection").textContent = selected ? name(selected) : "Click a block to select it.";
    if (selected && zones.includes(selected.parentElement)) destination.value = zones.indexOf(selected.parentElement);
    controls();
    showInventory();
  }

  function reconcile(zone) {
    if (!zone) return;
    let run = [];
    const apply = () => {
      run.forEach((block, i) => {
        block.classList.remove(...stacked);
        block.classList.add(run.length === 1 ? stacked[3] : i === 0 ? stacked[0] : i === run.length - 1 ? stacked[2] : stacked[1]);
      });
      run = [];
    };
    for (const block of Array.from(zone.children)) {
      if (stacked.some(cls => block.classList.contains(cls))) run.push(block);
      else apply();
    }
    apply();
  }

  function move(block, zone, before = null) {
    if (!zone || !zones.includes(zone) || block.contains(zone) || !compatible(block, zone)) {
      throw new Error("Choose a compatible column or row group; this drop would break the layout.");
    }
    if (block.isConnected && (!zones.includes(block.parentElement) || placed(block))) {
      throw new Error("This block has a fixed grid position. Move its nested content instead.");
    }
    if (before === block) return;
    const oldParent = block.parentElement;
    const targetKind = zoneKind(zone);
    const oldKind = oldParent ? zoneKind(oldParent) : null;
    zone.insertBefore(block, before);
    zone.setAttribute("data-sheet-zone", targetKind);
    if (oldParent) oldParent.setAttribute("data-sheet-zone", oldKind);
    reconcile(oldParent);
    reconcile(zone);
    select(block);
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
    for (const section of block.querySelectorAll("inventory-section")) inventory.renderSection(section);
    return block;
  }

  for (const [index, template] of window.SheetEditorTemplates.entries()) {
    const button = document.createElement("button");
    button.textContent = template.name;
    button.draggable = true;
    button.addEventListener("click", () => guarded(() => change(() => move(newBlock(index), zones[Number(destination.value)]))));
    button.addEventListener("dragstart", event => {
      finishText();
      drag = { palette: index };
      event.dataTransfer.setData("text/plain", template.name);
      event.dataTransfer.effectAllowed = "copy";
    });
    ui.querySelector(".se-palette").appendChild(button);
  }

  handle.addEventListener("dragstart", event => {
    finishText();
    drag = { block: selected };
    event.dataTransfer.setData("text/plain", name(selected));
    event.dataTransfer.effectAllowed = "move";
  });
  document.addEventListener("dragover", event => {
    if (!editing || !drag) return;
    clearDrop();
    const block = drag.block || newBlock(drag.palette);
    const zone = zones.filter(zone =>
      zone.contains(event.target) && !block.contains(zone) && compatible(block, zone)
    ).sort((a, b) => a.contains(b) ? 1 : b.contains(a) ? -1 : 0)[0];
    if (!zone) return;
    const before = children(zone).find(child => {
      const rect = child.getBoundingClientRect();
      return event.clientY < rect.top + rect.height / 2;
    }) || null;
    event.preventDefault();
    drop = { zone, before };
    zone.classList.add("se-destination");
    const rect = (before || zone).getBoundingClientRect();
    marker.hidden = false;
    marker.style.left = `${rect.left}px`;
    marker.style.top = `${before ? rect.top : rect.bottom}px`;
    marker.style.width = `${rect.width}px`;
  });
  document.addEventListener("drop", event => {
    if (event.target.closest("[data-se-text]")) {
      event.preventDefault();
      notify("Paste plain text to edit this field; drop blocks into a column instead.", true);
      return;
    }
    if (!editing || !drag) return;
    event.preventDefault();
    if (drop) guarded(() => change(() => move(drag.block || newBlock(drag.palette), drop.zone, drop.before)));
    else notify("Drop on a compatible column or row group.", true);
    drag = null;
    clearDrop();
  });
  function clearDrop() {
    document.querySelectorAll(".se-destination").forEach(zone => zone.classList.remove("se-destination"));
    marker.hidden = true;
    drop = null;
  }
  document.addEventListener("dragend", () => { drag = null; clearDrop(); });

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
    select(event.target.closest(blockSelector));
  });
  document.addEventListener("dblclick", event => {
    if (!editing || event.composedPath().includes(ui)) return;
    const text = event.target.closest(textSelector);
    if (!text || !text.closest(".page")) return;
    if (text.closest("inventory-section,inventory-line")) {
      select(text.closest("inventory-section,inventory-line"));
      notify("Edit generated inventory through the inventory panel.");
      return;
    }
    if (text.querySelector(blockSelector + ",img,script")) return;
    finishText();
    textBefore = snapshot();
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
    if (!editing || event.target.closest("input,select,[contenteditable]")) return;
    if ((event.ctrlKey || event.metaKey) && ["z", "y"].includes(event.key.toLowerCase())) {
      event.preventDefault();
      ui.querySelector(`[data-action="${event.key.toLowerCase() === "y" || event.shiftKey ? "redo" : "undo"}"]`).click();
    }
    if (event.key === "Escape") { finishText(); select(null); }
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

  function checkOverflow() {
    if (!editing) return;
    const overflowing = pages().flatMap((page, index) => {
      const bounds = page.getBoundingClientRect();
      const cutout = page.querySelector(".page_cutout");
      const contentBounds = cutout?.getBoundingClientRect() || bounds;
      const right = Math.min(bounds.right, contentBounds.right);
      const bottom = Math.min(bounds.bottom, contentBounds.bottom);
      const overflow = Array.from(page.querySelectorAll("*")).some(node => {
        if (["SCRIPT", "TEMPLATE", "STYLE"].includes(node.tagName) || !node.getClientRects().length) return false;
        const rect = node.getBoundingClientRect();
        return rect.right > right + 1 || rect.bottom > bottom + 1;
      });
      return overflow ? [index + 1] : [];
    });
    ui.querySelector(".se-overflow").textContent = overflowing.length
      ? `Content exceeds the print area on page(s) ${overflowing.join(", ")}. Move or remove blocks before printing.`
      : "Content fits within the existing page boundaries.";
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
          selected?.classList.toggle("se-selected", editing);
          event.target.textContent = editing ? "Preview sheet" : "Edit sheet";
          refresh();
          showInventory();
          notify(editing ? "Editing sheet. Changes are not saved automatically." : dirty() ? "Preview: unsaved changes" : "Viewing sheet");
          break;
        case "save": void saveFile(); break;
        case "saveas": void saveFile(true); break;
        case "download": download(); break;
        case "undo": if (undo.length) { redo.push(snapshot()); restore(undo.pop()); } break;
        case "redo": if (redo.length) { undo.push(snapshot()); restore(redo.pop()); } break;
        case "parent": select(selected?.parentElement.closest(blockSelector) || null); break;
        case "remove": if (selected) change(() => {
          const parent = selected.parentElement;
          parent.setAttribute("data-sheet-zone", zoneKind(parent));
          selected.remove();
          reconcile(parent);
          select(null);
        }); break;
        case "duplicate": if (selected) change(() => move(duplicate(selected), selected.parentElement, selected.nextElementSibling)); break;
        case "move": if (selected) change(() => move(selected, zones[Number(destination.value)])); break;
        case "up": if (selected) change(() => {
          const siblings = children(selected.parentElement);
          const index = siblings.indexOf(selected);
          if (index > 0) move(selected, selected.parentElement, siblings[index - 1]);
        }); break;
        case "down": if (selected) change(() => {
          const siblings = children(selected.parentElement);
          const index = siblings.indexOf(selected);
          if (index < siblings.length - 1) move(selected, selected.parentElement, siblings[index + 1].nextElementSibling);
        }); break;
      }
    });
  });
  window.addEventListener("scroll", positionHandle, true);
  window.addEventListener("resize", () => { positionHandle(); checkOverflow(); });
  window.addEventListener("beforeunload", event => {
    finishText();
    if (dirty()) { event.preventDefault(); event.returnValue = ""; }
  });
  refresh();
})();
