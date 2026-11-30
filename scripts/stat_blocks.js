(() => {
  "use strict";
  const stats = [
    ["strength", "Strength", ["Athletics"]],
    ["dexterity", "Dexterity", ["Acrobatics", "Sleight of Hand", "Stealth"]],
    ["constitution", "Constitution", []],
    ["wisdom", "Wisdom", ["Animal Handling", "Insight", "Medicine", "Perception", "Survival"]],
    ["intelligence", "Intelligence", ["Arcana", "History", "Investigation", "Nature", "Religion"]],
    ["charisma", "Charisma", ["Deception", "Intimidation", "Performance", "Persuasion"]]
  ];
  const listSelector = ".skills[data-list-mode],.saving_throws[data-list-mode]";
  const rows = list => Array.from(list.children).filter(row => row.matches("dt"));
  const width = 60 * 96 / 25.4, height = 24 * 96 / 25.4;
  const fitError = "A stat block needs a grid area at least 60 mm wide and 24 mm high.";

  function fits(zone, value) {
    const layout = window.SheetLayout;
    const area = layout.area(zone, value);
    const sizing = layout.sizing(zone);
    return !!area && (sizing === "columns" || area.width + 0.5 >= width) &&
      (sizing === "rows" || area.height + 0.5 >= height);
  }

  function requiredCells(zone) {
    const layout = window.SheetLayout;
    const { cols, rows } = layout.size(zone);
    if (!fits(zone, { x: 1, y: 1, w: cols, h: rows })) return null;
    let w = 1, h = 1;
    while (layout.sizing(zone) !== "columns" && layout.area(zone, { x: 1, y: 1, w, h: rows }).width + 0.5 < width) w++;
    while (layout.sizing(zone) !== "rows" && layout.area(zone, { x: 1, y: 1, w: cols, h }).height + 0.5 < height) h++;
    return { w, h };
  }

  function name(box) {
    const stat = box.getAttribute("data-stat");
    if (stat === "custom") {
      const custom = box.getAttribute("data-stat-name")?.trim();
      if (!custom) throw new Error("Enter a custom stat name.");
      return custom;
    }
    const entry = stats.find(([value]) => value === stat);
    if (!entry) throw new Error("Choose a valid stat.");
    return entry[1];
  }

  function automaticNames(list) {
    const box = list.closest(".statbox");
    const saving = list.matches(".saving_throws");
    if (!box) {
      return saving ? stats.map(([, stat]) => `${stat} Saving Throw`) :
        stats.flatMap(([, , skills]) => skills).sort((a, b) => a.localeCompare(b, "en"));
    }
    if (saving) return [`${name(box)} Saving Throw`];
    name(box);
    return stats.find(([value]) => value === box.getAttribute("data-stat"))?.[2] || [];
  }

  function render(list) {
    const mode = list.getAttribute("data-list-mode");
    if (!["automatic", "custom"].includes(mode)) throw new Error("Choose Automatic or Custom list mode.");
    if (mode === "custom") return;
    const names = automaticNames(list);
    const current = rows(list);
    if (current.length === names.length && current.every((row, index) => row.textContent === names[index])) return;
    const rowClass = list.matches(".saving_throws") ? "savingThrowProf" : "skillProf";
    const kept = new Map(current.map(row => [row.textContent, row]));
    list.replaceChildren(...names.map(text => {
      const row = kept.get(text) || document.createElement("dt");
      row.classList.add(rowClass);
      if (!kept.has(text)) row.textContent = text;
      return row;
    }));
  }

  function setCustom(list, text) {
    const rowClass = list.matches(".saving_throws") ? "savingThrowProf" : "skillProf";
    list.replaceChildren(...text.split(/\r?\n/).map(line => line.trim()).filter(Boolean).map(line => {
      const row = document.createElement("dt");
      row.className = rowClass;
      row.textContent = line;
      return row;
    }));
  }

  function upgrade(root) {
    // Stat alignment became the general grid alignment.
    for (const box of root.querySelectorAll("[data-stat-align]")) {
      if (!box.hasAttribute("data-align")) box.setAttribute("data-align", box.getAttribute("data-stat-align"));
      box.removeAttribute("data-stat-align");
    }
    for (const box of root.querySelectorAll(".statbox:not([data-stat])")) {
      const label = box.querySelector(":scope > .boxLabelInside, :scope > boxlabel-inside")?.textContent.trim() || "Custom stat";
      const entry = stats.find(([, stat]) => stat.toLowerCase() === label.toLowerCase());
      box.setAttribute("data-stat", entry ? entry[0] : "custom");
      if (!entry) box.setAttribute("data-stat-name", label);
    }
    for (const list of root.querySelectorAll(".statbox > .skills:not([data-list-mode])")) {
      const savingRows = rows(list).filter(row => row.matches(".savingThrowProf"));
      if (savingRows.length) {
        const saving = document.createElement("dl");
        saving.className = "saving_throws";
        list.before(saving);
        saving.append(...savingRows);
      }
    }
    for (const list of root.querySelectorAll(".skills:not([data-list-mode]),.saving_throws:not([data-list-mode])")) {
      const expected = automaticNames(list);
      const current = rows(list);
      list.setAttribute("data-list-mode", current.length === expected.length &&
        current.every((row, index) => row.textContent === expected[index]) ? "automatic" : "custom");
    }
    refresh(root);
  }

  function refresh(root) {
    for (const list of root.querySelectorAll(listSelector)) render(list);
    for (const box of root.querySelectorAll(".statbox[data-stat]")) {
      const firstSkills = Array.from(box.children).find(child => child.matches(".skills[data-list-mode]"));
      if (!firstSkills) continue;
      for (const saving of Array.from(box.children).filter(child => child.matches(".saving_throws[data-list-mode]"))) {
        box.insertBefore(saving, firstSkills);
      }
    }
  }

  window.SheetStatBlocks = {
    stats, listSelector, name, rows, render, setCustom, upgrade, refresh,
    fits, requiredCells, fitError
  };
})();
