(() => {
  "use strict";
  const label = text => `<div class="boxLabelInside"><b>${text}</b><hr></div>`;
  const spellRow = '<div class="spell_line"><div class="text_notchedbox"></div><img src="elements/Checkbox.png"><div class="text_underscore"></div></div>';
  const weaponRow = '<div class="weapon_line"><div class="text_notchedbox"></div><div class="text_notchedbox"></div><div class="text_notchedbox"></div></div>';
  const stats = [
    ["Strength", "Athletics"], ["Dexterity", "Acrobatics", "Sleight of Hand", "Stealth"],
    ["Constitution"], ["Intelligence", "Arcana", "History", "Investigation", "Nature", "Religion"],
    ["Wisdom", "Animal Handling", "Insight", "Medicine", "Perception", "Survival"],
    ["Charisma", "Deception", "Intimidation", "Performance", "Persuasion"]
  ];
  window.SheetEditorTemplates = [
    { name: "Column (fits content)", html: '<div data-layout="stack" style="--cols: 1"></div>' },
    { name: "Grid (2 ? 4 cells)", html: '<div data-layout="grid" style="--cols: 2; --rows: 4"></div>' },
    { name: "Feature box", html: `<div class="textbox_stacked_lone">${label("Feature")}<div class="text">Feature description</div></div>` },
    { name: "Text box", html: `<div class="textbox_big">${label("Notes")}<div class="text">Notes</div></div>` },
    { name: "Stats and skills", html: `<div class="shadowbox" data-layout="stack" style="--cols: 1">${stats.map(([stat, ...skills]) =>
      `<div class="statbox"><div class="boxLabelInside"><b>${stat}</b></div><dl class="skills"><dt class="savingThrowProf">${stat} Saving Throw</dt>${skills.map(skill => `<dt class="skillProf">${skill}</dt>`).join("")}</dl></div>`).join("")}</div>` },
    { name: "Bonus banner", html: '<div class="skill_banner"><div class="banner"><p>Proficiency bonus</p></div><img class="tag1" src="elements/smallbox_1.png"></div>' },
    { name: "HP and AC", html: `<div class="shadowbox" style="grid-template-columns: 1fr max-content"><div class="textbox_paper hpbox">${["Maximum hitpoints", "Current hitpoints", "Temporary hitpoints"].map(text => `<div class="simplebox"><div class="boxLabelOutside">${text}</div></div>`).join("")}</div><div class="shieldbox"><div class="boxLabelInside"><b>AC</b></div></div></div>` },
    { name: "Attacks", html: `<div class="textbox_big" data-layout="stack" style="--cols: 1">${label("Attacks")}<div class="weapon_line_headers"><div class="shaded_text">Weapon name</div><div class="shaded_text">Atk bonus</div><div class="shaded_text">Damage/type</div></div>${weaponRow.repeat(3)}</div>` },
    { name: "Spell slots", html: `<div class="textbox_big" style="grid-template-columns:repeat(9,max-content);justify-content:space-evenly">${label("Spell slots")}${Array.from({ length: 9 }, (_, i) => `<div class="spellslot_column"><div class="header">${i + 1}</div>${'<img src="elements/Checkbox_dubble.png">'.repeat(i < 2 ? 3 : 1)}</div>`).join("")}</div>` },
    { name: "Prepared spells", html: `<div class="textbox_big" data-layout="stack" style="--cols: 2">${label("Prepared spells")}${spellRow.repeat(10)}</div>` },
    { name: "Spell row", html: spellRow },
    { name: "Attack row", html: weaponRow },
    { name: "Inventory", html: `<textbox-big><boxlabel-inside><b>Inventory</b><hr></boxlabel-inside><inventory-section header="BODY_BAG_ITEM_COST_WEIGHT" parser="ITEM_COST_WEIGHT" emptyrows="3" height="low" content=""></inventory-section></textbox-big>` }
  ];
})();
