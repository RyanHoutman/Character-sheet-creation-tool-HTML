// Sidebar: Add menu, the selected element's options (from the registry) and the inventory panel.
(() => {
  "use strict";
  const E = window.SheetEditor;
  const registry = window.SheetRegistry;
  const M = window.SheetModel;
  const P = window.SheetPlacement;

  const make = (tag, text, attributes = {}) => {
    const element = document.createElement(tag);
    if (text != null) element.textContent = text;
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    return element;
  };

  function button(text, action, parent, attributes = {}) {
    const element = make("button", text, { type: "button", ...attributes });
    element.addEventListener("click", () => E.guarded(action));
    parent.appendChild(element);
    return element;
  }

  // A labelled input. `commit(value)` runs on change.
  function field(parent, text, kind, value, commit, extra = {}) {
    const wrapper = make("label", text);
    let input;
    if (kind === "select") {
      input = make("select");
      for (const [optionValue, optionText] of extra.options) input.appendChild(make("option", optionText, { value: optionValue }));
    } else if (kind === "textarea" || kind === "lines") {
      input = make("textarea", null, { rows: kind === "lines" ? 6 : 3 });
    } else {
      input = make("input", null, { type: kind === "number" ? "number" : "text" });
      if (extra.min != null) input.min = extra.min;
      if (extra.max != null) input.max = extra.max;
      if (extra.placeholder) input.placeholder = extra.placeholder;
    }
    input.value = value ?? "";
    input.addEventListener("change", () => E.guarded(() => commit(input.value)));
    wrapper.appendChild(input);
    parent.appendChild(wrapper);
    return input;
  }

  const whole = (text, name, min, max) => {
    const value = Number(text);
    if (text === "" || !Number.isInteger(value) || value < min || value > max) throw new Error(`${name} must be a whole number from ${min} to ${max}.`);
    return value;
  };

  function setProp(nodeId, prop, value) {
    E.change(model => { M.get(model, nodeId).node.props[prop] = value; });
  }

  // ---- Add menu --------------------------------------------------------------------------------------
  function buildAdd(panel) {
    panel.appendChild(make("h2", "Add"));
    for (const group of registry.groups) {
      panel.appendChild(make("h3", group));
      const list = make("div", null, { class: "ui-palette" });
      for (const [type, entry] of Object.entries(registry.types)) {
        if (entry.group !== group || entry.addable === false) continue;
        const add = button(entry.label, () => {
          if (E.suppressClick) return;
          E.add(type);
        }, list, { "data-add": type });
        add.addEventListener("pointerdown", event => E.startDrag?.(event, { type }));
      }
      panel.appendChild(list);
    }
  }

  // ---- Selection panel ----------------------------------------------------------------------------------
  function showSelection(panel) {
    panel.replaceChildren();
    const found = E.selected();
    if (!found) {
      panel.appendChild(make("h2", "Selection"));
      panel.appendChild(make("p", "Click an element to select it. Drag elements to move them; double-click text to edit it."));
      return;
    }
    const { node, parent, slot } = found;
    const entry = registry.get(node.type);
    const pageNumber = slot.kind === "page" ? ` ${slot.index + 1}` : "";
    panel.appendChild(make("h2", entry.label + pageNumber));
    const where = slot.kind === "edge" ? `${{ n: "top", e: "right", s: "bottom", w: "left" }[slot.side]} edge` :
      slot.kind === "corner" ? `${{ nw: "top left", ne: "top right", se: "bottom right", sw: "bottom left" }[slot.corner]} corner` : null;
    if (where) panel.appendChild(make("p", `On the ${where} of the ${registry.get(parent.type).label}.`, { class: "ui-note" }));

    const actions = make("div", null, { class: "ui-actions" });
    if (parent) button("Select parent", E.actions.parent, actions);
    button("Duplicate", E.actions.duplicate, actions);
    button("Remove", E.actions.remove, actions);
    if (slot.kind === "child") {
      for (const [direction, arrow] of [["left", "←"], ["up", "↑"], ["down", "↓"], ["right", "→"]]) {
        button(arrow, E.actions[direction], actions, { "aria-label": `Move ${direction}`, title: `Move ${direction}` });
      }
    }
    panel.appendChild(actions);

    if (entry.title) field(panel, "Title", "text", node.props.title, value => setProp(node.id, "title", value.trim()));
    for (const spec of entry.fields || []) {
      if (spec.when && !spec.when(node.props)) continue;
      const value = spec.type === "lines" ? node.props[spec.prop].join("\n") : node.props[spec.prop];
      field(panel, spec.label, spec.type, value, text => {
        let next = text;
        if (spec.type === "number") next = whole(text, spec.label, spec.min, spec.max);
        if (spec.type === "lines") next = text.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
        if (node.type === "statblock" && spec.prop === "statName" && !next.trim()) throw new Error("Enter a custom stat name.");
        setProp(node.id, spec.prop, next);
      }, spec);
    }

    if (slot.kind === "child") showPlace(panel, node, parent);
    if (M.isContainer(node)) showLayout(panel, node);
    if (M.hasEdges(node)) showEdges(panel, node);
  }

  function showPlace(panel, node, parent) {
    const free = parent.layout.mode === "free";
    panel.appendChild(make("h3", "Place"));
    const grid = make("div", null, { class: "ui-fields" });
    const p = node.place;
    const set = changes => E.change(model => P.setPlace(model, node.id, changes));
    const number = (text, key, max) => field(grid, text, "number", p[key], value => set({ [key]: whole(value, text, 1, max) }), { min: 1, max });
    number("Column", "x", parent.layout.cols);
    number("C. Span", "w", parent.layout.cols);
    if (!free) {
      number("Row", "y", parent.layout.rows);
      number("R. Span", "h", parent.layout.rows);
    }
    field(grid, "Width", "number", p.width, value => set({ width: value === "" ? null : whole(value, "Width", 1, p.w) }), { min: 1, max: p.w, placeholder: "full" });
    if (!free) field(grid, "Height", "number", p.height, value => set({ height: value === "" ? null : whole(value, "Height", 1, p.h) }), { min: 1, max: p.h, placeholder: "full" });
    panel.appendChild(grid);
    field(panel, "Alignment", "select", p.align, value => set({ align: value }), { options: registry.alignments });
  }

  function showLayout(panel, node) {
    panel.appendChild(make("h3", "Layout"));
    const set = changes => E.change(model => P.setLayout(model, node.id, changes));
    field(panel, "Layout mode", "select", node.layout.mode, value => set({ mode: value }), { options: [["fixed", "Fixed grid"], ["free", "Free rows"]] });
    const grid = make("div", null, { class: "ui-fields" });
    field(grid, "Columns", "number", node.layout.cols, value => set({ cols: whole(value, "Columns", 1, registry.limits.cols) }), { min: 1, max: registry.limits.cols });
    if (node.layout.mode === "fixed") {
      field(grid, "Rows", "number", node.layout.rows, value => set({ rows: whole(value, "Rows", 1, registry.limits.rows) }), { min: 1, max: registry.limits.rows });
    }
    panel.appendChild(grid);
  }

  function showEdges(panel, node) {
    const used = M.sides.filter(side => node.edges[side].items.length);
    if (!used.length) return;
    panel.appendChild(make("h3", "Edges"));
    const names = { n: "Top edge", e: "Right edge", s: "Bottom edge", w: "Left edge" };
    for (const side of used) {
      field(panel, names[side], "select", node.edges[side].align, value => E.change(model => {
        M.get(model, node.id).node.edges[side].align = value;
      }), { options: [["start", "Start"], ["center", "Centre"], ["end", "End"], ["spread", "Spread"]] });
    }
  }

  // ---- Inventory panel ------------------------------------------------------------------------------
  // Inventory data is kept in props using the same attribute format the inventory script already reads.
  function inventoryData(props) {
    const section = document.createElement("inventory-section");
    section.setAttribute("header", props.header);
    section.setAttribute("parser", props.parser);
    section.setAttribute("content", props.content);
    section.setAttribute("content_exclude", props.exclude);
    section.setAttribute("emptyrows", String(props.emptyrows));
    section.setAttribute("height", props.height);
    return window.SheetInventory.read(section);
  }

  function inventoryProps(data) {
    const section = document.createElement("inventory-section");
    window.SheetInventory.write(section, data);
    return {
      header: section.getAttribute("header"), parser: section.getAttribute("parser"),
      content: section.getAttribute("content"), exclude: section.getAttribute("content_exclude"),
      emptyrows: Number(section.getAttribute("emptyrows")), height: section.getAttribute("height")
    };
  }

  function showInventory(panel) {
    const found = E.selected();
    panel.hidden = !found || found.node.type !== "inventory";
    panel.replaceChildren();
    if (panel.hidden) return;
    const nodeId = found.node.id;
    const data = inventoryData(found.node.props);
    const update = action => E.change(model => {
      const node = M.get(model, nodeId).node;
      const next = inventoryData(node.props);
      action(next);
      Object.assign(node.props, inventoryProps(next));
    });
    panel.appendChild(make("h2", "Inventory"));
    const search = field(panel, "Search section items", "text", "", () => {});
    const list = make("div");
    const draw = () => {
      list.replaceChildren();
      data.rows.forEach((row, index) => {
        if (!Object.values(row).join(" ").toLowerCase().includes(search.value.toLowerCase())) return;
        const item = make("label", null, { class: "ui-item" });
        const checkbox = make("input", null, { type: "checkbox" });
        checkbox.checked = !data.excluded.includes(row.ITEM);
        checkbox.disabled = !row.ITEM;
        checkbox.addEventListener("change", () => E.guarded(() => update(next => {
          next.excluded = next.excluded.filter(name => name !== row.ITEM);
          if (!checkbox.checked) next.excluded.push(row.ITEM);
        })));
        const text = make("span", row.ITEM || row.PLACE || `Row ${index + 1}`);
        text.appendChild(make("small", [row.COST, row.WEIGHT, row.SOURCE].filter(Boolean).join(" / "), { class: "ui-details" }));
        item.append(checkbox, text);
        list.appendChild(item);
        button("Edit item", () => editRow(panel, nodeId, data, index, update), list);
      });
    };
    search.addEventListener("input", draw);
    const actions = make("div", null, { class: "ui-actions" });
    button("Show all", () => update(next => { next.excluded = []; }), actions);
    button("Hide all", () => update(next => { next.excluded = next.rows.map(row => row.ITEM).filter(Boolean); }), actions);
    panel.append(actions, list);
    draw();
    field(panel, "Blank rows (0-1000)", "number", data.emptyrows, value => {
      const rows = whole(value, "Blank rows", 0, 1000);
      update(next => { next.emptyrows = rows; });
    }, { min: 0, max: 1000 });
    const catalogSearch = field(panel, "Search repository catalog", "text", "", () => {});
    const catalogList = make("select", null, { "aria-label": "Catalog item" });
    const catalog = window.SheetInventoryCatalog || [];
    const drawCatalog = () => {
      catalogList.replaceChildren(...catalog.flatMap((row, index) => {
        if (!Object.values(row).join(" ").toLowerCase().includes(catalogSearch.value.toLowerCase())) return [];
        return [make("option", [row.ITEM, row.COST, row.WEIGHT, row.SOURCE].filter(Boolean).join(" / "), { value: index })];
      }));
    };
    catalogSearch.addEventListener("input", drawCatalog);
    drawCatalog();
    panel.appendChild(catalogList);
    button("Add catalog item", () => {
      if (!catalogList.value) throw new Error("Choose an item from the repository catalog.");
      const { origin, ...row } = catalog[Number(catalogList.value)];
      update(next => {
        if (next.rows.some(existing => Object.keys({ ...existing, ...row }).every(key => (existing[key] || "") === (row[key] || "")))) {
          throw new Error("This exact item is already in the section.");
        }
        next.fields = [...new Set([...next.fields, ...Object.keys(row)])];
        next.rows.push(row);
        next.excluded = next.excluded.filter(name => name !== row.ITEM);
      });
    }, panel);
    button("Add custom item", () => editRow(panel, nodeId, data, -1, update), panel);
    panel.appendChild(make("p", "Catalog comes from existing repository sheets, not a verified complete 5e/2024 list. Visibility follows item names, including variants with the same name.", { class: "ui-note" }));
  }

  function editRow(panel, nodeId, data, index, update) {
    panel.replaceChildren(make("h2", index < 0 ? "Add item" : "Edit item"));
    const row = index < 0 ? {} : data.rows[index];
    const fields = [...new Set([...data.fields, "ITEM", "COST", "WEIGHT"])];
    const inputs = Object.fromEntries(fields.map(name => [name, field(panel, name, "text", row[name] || "", () => {})]));
    button("Apply item", () => {
      const values = Object.fromEntries(fields.map(name => [name, inputs[name].value.trim()]));
      if (!values.ITEM) throw new Error("An item name is required.");
      update(next => {
        const hidden = next.excluded.includes(row.ITEM);
        next.fields = fields;
        if (index < 0) next.rows.push(values);
        else next.rows[index] = values;
        if (hidden && row.ITEM !== values.ITEM) {
          if (!next.rows.some(other => other.ITEM === row.ITEM)) next.excluded = next.excluded.filter(name => name !== row.ITEM);
          next.excluded.push(values.ITEM);
        }
      });
    }, panel);
    button("Cancel item edit", () => showInventory(panel), panel);
  }

  E.initSidebar = () => buildAdd(E.ui.querySelector(".ui-add"));
  E.sidebar = () => {
    if (!E.editing) return;
    showSelection(E.ui.querySelector(".ui-selection"));
    showInventory(E.ui.querySelector(".ui-inventory"));
  };
})();
