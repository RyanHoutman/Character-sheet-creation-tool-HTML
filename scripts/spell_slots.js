(() => {
  "use strict";
  const casters = [
    ["full", "Full caster"],
    ["half", "Half caster"],
    ["third", "Third caster"],
    ["warlock", "Warlock"]
  ];
  const fullSlots = [
    [],
    [2], [3], [4, 2], [4, 3], [4, 3, 2], [4, 3, 3],
    [4, 3, 3, 1], [4, 3, 3, 2], [4, 3, 3, 3, 1], [4, 3, 3, 3, 2],
    [4, 3, 3, 3, 2, 1], [4, 3, 3, 3, 2, 1],
    [4, 3, 3, 3, 2, 1, 1], [4, 3, 3, 3, 2, 1, 1],
    [4, 3, 3, 3, 2, 1, 1, 1], [4, 3, 3, 3, 2, 1, 1, 1],
    [4, 3, 3, 3, 2, 1, 1, 1, 1], [4, 3, 3, 3, 3, 1, 1, 1, 1],
    [4, 3, 3, 3, 3, 2, 1, 1, 1], [4, 3, 3, 3, 3, 2, 2, 1, 1]
  ];

  function counts(caster, level) {
    if (caster === "artificer") caster = "half";
    if (!casters.some(([value]) => value === caster)) throw new Error("Choose a valid caster type.");
    if (!Number.isInteger(level) || level < 1 || level > 20) throw new Error("Class level must be a whole number from 1 to 20.");
    if (caster === "warlock") {
      const slots = Array(9).fill(0);
      const slotLevel = Math.min(5, Math.ceil(level / 2));
      slots[slotLevel - 1] = level === 1 ? 1 : level < 11 ? 2 : level < 17 ? 3 : 4;
      return slots;
    }
    // Single-class progression, not the effective level used for multiclassing.
    const effective = caster === "full" ? level :
      caster === "third" ? (level < 3 ? 0 : Math.ceil(level / 3)) : Math.ceil(level / 2);
    return Array.from({ length: 9 }, (_, index) => fullSlots[effective][index] || 0);
  }

  function render(element) {
    const caster = element.getAttribute("data-caster");
    const level = Number(element.getAttribute("data-level"));
    const slots = counts(caster, level);
    const columns = [];
    slots.forEach((count, index) => {
      if (!count) return;
      const column = document.createElement("div");
      column.className = "spellslot_column";
      column.setAttribute("data-slot-level", String(index + 1));
      const header = document.createElement("div");
      header.className = "header";
      header.textContent = `${index + 1}${["st", "nd", "rd"][index] || "th"}`;
      column.appendChild(header);
      for (let i = 0; i < count; i++) {
        const bubble = document.createElement("img");
        bubble.setAttribute("src", "elements/Checkbox_dubble.png");
        bubble.setAttribute("alt", `Level ${index + 1} spell slot`);
        bubble.draggable = false;
        column.appendChild(bubble);
      }
      columns.push(column);
    });
    if (caster === "warlock" && level >= 11) {
      const arcanum = document.createElement("div");
      arcanum.className = "mystic_arcanum";
      const arcanumHeader = document.createElement("div");
      arcanumHeader.className = "header";
      arcanumHeader.textContent = "Mystic Arcanum";
      arcanum.appendChild(arcanumHeader);
      for (const [requiredLevel, spellLevel] of [[11, 6], [13, 7], [15, 8], [17, 9]]) {
        if (level < requiredLevel) break;
        const previous = element.querySelector(`.mystic_arcanum > .spell_line[data-arcanum-level="${spellLevel}"] > .text_underscore`);
        const row = document.createElement("div");
        row.className = "spell_line";
        row.setAttribute("data-arcanum-level", String(spellLevel));
        const header = document.createElement("div");
        header.className = "header";
        header.textContent = `${spellLevel}th`;
        const bubble = document.createElement("img");
        bubble.setAttribute("src", "elements/Checkbox_dubble.png");
        bubble.setAttribute("alt", `Level ${spellLevel} Mystic Arcanum`);
        bubble.draggable = false;
        const name = document.createElement("div");
        name.className = "text_underscore";
        name.innerHTML = previous ? previous.innerHTML : "";
        row.append(header, bubble, name);
        arcanum.appendChild(row);
      }
      columns.push(arcanum);
    }
    if (!columns.length) {
      const empty = document.createElement("span");
      empty.textContent = "No spell slots at this level";
      columns.push(empty);
    }
    element.replaceChildren(...columns);
  }

  window.SheetSpellSlots = { casters, counts, render };
})();
