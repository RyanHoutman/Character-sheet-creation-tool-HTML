// Content and attached-content markup. Text the player or editor can type into carries data-prop="path.in.props".
(() => {
  "use strict";
  const make = (tag, className, attributes = {}) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    return element;
  };
  const editable = (tag, className, node, path, value) => {
    const element = make(tag, className, { "data-prop": path });
    element.textContent = value ?? "";
    return element;
  };
  const image = (src, alt = "") => {
    const element = make("img", "", { src, alt });
    element.draggable = false;
    return element;
  };
  const cell = (props, row, column) => props.cells?.[row]?.[column] || "";

  function attacks(node) {
    const list = make("div", "attack_list");
    const headers = make("div", "weapon_line_headers");
    for (const text of ["Weapon name", "Atk bonus", "Damage/type"]) {
      const header = make("div", "shaded_text");
      header.textContent = text;
      headers.appendChild(header);
    }
    list.appendChild(headers);
    for (let row = 0; row < node.props.rows; row++) {
      const line = make("div", "weapon_line");
      for (let column = 0; column < 3; column++) {
        line.appendChild(editable("div", "text_notchedbox el-cell", node, `cells.${row}.${column}`, cell(node.props, row, column)));
      }
      list.appendChild(line);
    }
    return list;
  }

  function spells(node) {
    const list = make("div", "spell_list", { style: `--columns: ${node.props.columns}` });
    for (let row = 0; row < node.props.rows; row++) {
      const line = make("div", "spell_line");
      line.append(
        editable("div", "text_notchedbox el-cell", node, `cells.${row}.0`, cell(node.props, row, 0)),
        image("elements/Checkbox.png"),
        editable("div", "text_underscore", node, `cells.${row}.1`, cell(node.props, row, 1))
      );
      list.appendChild(line);
    }
    return list;
  }

  function spellSlots(node) {
    const element = make("div", "spell_slots", { "data-caster": node.props.caster, "data-level": String(node.props.level) });
    window.SheetSpellSlots.render(element);
    for (const name of element.querySelectorAll(".mystic_arcanum > .spell_line[data-arcanum-level] > .text_underscore")) {
      const level = name.parentElement.getAttribute("data-arcanum-level");
      name.setAttribute("data-prop", `arcanum.${level}`);
      name.textContent = node.props.arcanum?.[level] || "";
    }
    return element;
  }

  function inventory(node) {
    const p = node.props;
    const section = make("inventory-section", "", {
      header: p.header, parser: p.parser, content: p.content, content_exclude: p.exclude,
      emptyrows: String(p.emptyrows), height: p.height
    });
    window.SheetInventory.renderSection(section);
    return section;
  }

  // Inside a Stat block the lists show that stat; elsewhere they show every stat.
  function statNames(type, stat) {
    const all = window.SheetStatBlocks.stats;
    if (!stat) {
      return type === "saves" ? all.map(([, name]) => `${name} Saving Throw`) :
        all.flatMap(([, , skills]) => skills).sort((a, b) => a.localeCompare(b, "en"));
    }
    if (type === "saves") return [`${stat.name} Saving Throw`];
    return all.find(([key]) => key === stat.key)?.[2] || [];
  }

  function statList(node, context) {
    const saves = node.type === "saves";
    const list = make("dl", saves ? "saving_throws" : "skills");
    const names = node.props.mode === "custom" ? node.props.entries : statNames(node.type, context.stat);
    for (const name of names) {
      const row = make("dt", saves ? "savingThrowProf" : "skillProf");
      row.textContent = name;
      list.appendChild(row);
    }
    return list;
  }

  function maxUses(node) {
    const element = make("div", "el-maxuses");
    element.append(
      editable("span", "el-maxuses-label", node, "label", node.props.label),
      editable("div", "el-mini-box", node, "value", node.props.value)
    );
    return element;
  }

  function banner(node) {
    const element = make("div", "el-banner banner");
    element.appendChild(editable("p", "", node, "text", node.props.text));
    return element;
  }

  const badgeImages = { circle: 1, square: 2, ornate: 3, level: 4 };

  function attached(node) {
    const element = make("div", `el-attached el-${node.type}`);
    if (node.type === "badge") {
      element.dataset.shape = node.props.shape;
      element.appendChild(image(`elements/smallbox_${badgeImages[node.props.shape] || 1}.png`));
    } else {
      element.appendChild(make("div", "el-frame"));
      if (node.props.label) element.appendChild(editable("div", "el-attached-label", node, "label", node.props.label));
    }
    element.appendChild(editable("div", "el-attached-value", node, "value", node.props.value));
    return element;
  }

  const renderers = {
    attacks, spells, spellslots: spellSlots, inventory, skills: statList, saves: statList,
    maxuses: maxUses, banner, text: node => editable("div", "text el-text", node, "text", node.props.text)
  };

  // Returns the inner markup for a content node, or the whole element for attached content.
  function render(node, context = {}) {
    if (window.SheetRegistry.get(node.type).category === "attached") return attached(node);
    try {
      return renderers[node.type](node, context);
    } catch (error) {
      const notice = make("div", "el-error", { role: "alert" });
      notice.textContent = error.message;
      return notice;
    }
  }

  // Writes a data-prop path such as "cells.2.1" into props, creating arrays/objects on the way.
  function setPath(props, path, value) {
    const keys = path.split(".");
    let target = props;
    keys.slice(0, -1).forEach((key, index) => {
      if (target[key] == null || typeof target[key] !== "object") target[key] = /^\d+$/.test(keys[index + 1]) ? [] : {};
      target = target[key];
    });
    target[keys[keys.length - 1]] = value;
  }

  window.SheetContent = { render, setPath, statNames };
})();
