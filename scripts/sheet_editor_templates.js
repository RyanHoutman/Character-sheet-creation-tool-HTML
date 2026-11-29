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
  window.SheetEditorWeaponRow = weaponRow;
  window.SheetEditorSpellRow = spellRow;
  window.SheetEditorTemplates = [
    { name: "Grid container", group: "Containers", layout: "grid", html: '<div data-layout="grid" style="--cols: 1; --rows: 1"></div>' },
    { name: "Stacked box", group: "Feature box", selector: ":is(.textbox_stacked_top,.textbox_stacked_middle,.textbox_stacked_bottom,.textbox_stacked_lone):not([data-feature-position='textbox_stacked_lone'])", html: `<div class="textbox_stacked_lone">${label("")}<div class="text"></div></div>` },
    { name: "Standalone box", group: "Feature box", selector: ".textbox_stacked_lone[data-feature-position='textbox_stacked_lone']", html: `<div class="textbox_stacked_lone" data-feature-position="textbox_stacked_lone">${label("")}<div class="text"></div></div>` },
    { name: "Fancy standalone box", group: "Feature box", selector: ":is(.textbox_big,textbox-big):not(:is(.textbox_stacked_top,.textbox_stacked_middle,.textbox_stacked_bottom,.textbox_stacked_lone)):not(:has(.weapon_line:not(.attack_list .weapon_line),.spell_line:not(.spell_slots .spell_line,.spell_list .spell_line),inventory-section,inventory-line))", html: `<div class="textbox_big">${label("")}<div class="text"></div></div>` },
    { name: "Simple box", group: "Simple box", badge: true, selector: ".simplebox:not(.simplebox > .simplebox)", html: '<div class="simplebox"></div>' },
    ...[["Circle box", 1], ["Square box", 2], ["Ornate box", 3]].map(([name, image]) => ({
      name, group: "Simple box", badge: true, attachOnly: true, selector: `.smallbox:has(> img[src$="smallbox_${image}.png"])`,
      html: `<div class="smallbox"><img src="elements/smallbox_${image}.png"><div class="level"></div></div>`
    })),
    { name: "Level box", group: "Simple box", badge: true, attachOnly: true, selector: ".levelbox", html: '<div class="levelbox"><img src="elements/smallbox_4.png"><div class="level"></div></div>' },
    { name: "Shield box", group: "Simple box", badge: true, selector: ".shieldbox", html: '<div class="shieldbox"><div class="boxLabelInside"><b></b></div></div>' },
    { name: "Max uses", group: "Content", maxUses: true, selector: ".simplebox > .simplebox", html: '<div class="simplebox"><div class="boxLabelOutside">Max uses</div></div>' },
    { name: "Stats and skills", selector: ":is(.shadowbox,shadow-box):has(> .statbox)", html: `<div class="shadowbox" data-layout="stack" style="--cols: 1">${stats.map(([stat, ...skills]) =>
      `<div class="statbox"><div class="boxLabelInside"><b>${stat}</b></div><dl class="skills"><dt class="savingThrowProf">${stat} Saving Throw</dt>${skills.map(skill => `<dt class="skillProf">${skill}</dt>`).join("")}</dl></div>`).join("")}</div>` },
    { name: "Banner", selector: ".skill_banner", html: '<div class="skill_banner"><div class="banner"><p>Banner</p></div></div>' },
    { name: "HP and AC", selector: ":is(.shadowbox,shadow-box):has(> .hpbox)", html: `<div class="shadowbox" style="grid-template-columns: 1fr max-content"><div class="textbox_paper hpbox">${["Maximum hitpoints", "Current hitpoints", "Temporary hitpoints"].map(text => `<div class="simplebox"><div class="boxLabelOutside">${text}</div></div>`).join("")}</div><div class="shieldbox"><div class="boxLabelInside"><b>AC</b></div></div></div>` },
    { name: "Shadowbox", group: "Containers", selector: ".shadowbox,shadow-box", html: '<div class="shadowbox" data-layout="grid" style="--cols: 1; --rows: 1"></div>' },
    { name: "Attacks", group: "Content", selector: ".attack_list", html: `<div class="attack_list"><div class="weapon_line_headers"><div class="shaded_text">Weapon name</div><div class="shaded_text">Atk bonus</div><div class="shaded_text">Damage/type</div></div>${weaponRow.repeat(3)}</div>` },
    { name: "Spell slots", group: "Content", selector: ".spell_slots", html: '<div class="spell_slots" data-caster="full" data-level="1"></div>' },
    { name: "Prepared spells", group: "Content", selector: ".spell_list", html: `<div class="spell_list" style="--columns: 2">${spellRow.repeat(10)}</div>` },
    { name: "Inventory", selector: "inventory-section,inventory-line,:is(.textbox_big,textbox-big):has(> inventory-section,> inventory-line)", html: `<textbox-big><boxlabel-inside><b>Inventory</b><hr></boxlabel-inside><inventory-section header="BODY_BAG_ITEM_COST_WEIGHT" parser="ITEM_COST_WEIGHT" emptyrows="3" height="low" content=""></inventory-section></textbox-big>` }
  ];
})();
