// One table describing every element type. Everything else (rules, rendering, sidebar, Add menu) reads from it.
(root => {
  "use strict";
  const stats = [
    ["strength", "Strength"], ["dexterity", "Dexterity"], ["constitution", "Constitution"],
    ["wisdom", "Wisdom"], ["intelligence", "Intelligence"], ["charisma", "Charisma"], ["custom", "Custom"]
  ];
  const listFields = [
    { prop: "mode", label: "List mode", type: "select", options: [["automatic", "Automatic"], ["custom", "Custom"]] },
    { prop: "entries", label: "Entries (one per line)", type: "lines", when: props => props.mode === "custom" }
  ];
  const attachedFields = [
    { prop: "label", label: "Label", type: "text" },
    { prop: "value", label: "Value", type: "text" }
  ];

  const types = {
    // Layout containers
    page: {
      label: "Page", category: "container", group: "Layout containers", addable: false,
      mode: "fixed", cols: 3, rows: 12, edges: false, props: {}
    },
    grid: {
      label: "Grid container", category: "container", group: "Layout containers",
      mode: "free", cols: 1, rows: 1, title: true, props: { title: "" }
    },
    shadowbox: {
      label: "Shadowbox", category: "container", group: "Layout containers",
      mode: "free", cols: 1, rows: 1, title: true, padding: [2, 2, 2, 2], props: { title: "" }
    },
    // Box containers
    feature: {
      label: "Feature box", category: "container", group: "Box containers",
      mode: "free", cols: 1, rows: 1, title: true, padding: [2, 2, 2, 2],
      props: { title: "", style: "stacked" },
      fields: [{ prop: "style", label: "Style", type: "select", options: [["stacked", "Stacked"], ["standalone", "Standalone"], ["fancy", "Fancy"]] }]
    },
    simple: {
      label: "Simple box", category: "container", group: "Box containers",
      mode: "fixed", cols: 1, rows: 1, title: true, padding: [5, 2, 2, 2], converts: "attachedSimple",
      aspect: { w: 18.5, h: 17, steps: true }, props: { title: "" }
    },
    shield: {
      label: "Shield box", category: "container", group: "Box containers",
      mode: "fixed", cols: 1, rows: 1, title: true, padding: [5, 2, 3, 2], converts: "attachedShield",
      aspect: { w: 16.8, h: 16.8 }, props: { title: "" }
    },
    statblock: {
      label: "Stat block", category: "container", group: "Box containers",
      mode: "free", cols: 1, rows: 1, padding: [2, 0, 0, 21],
      aspect: { w: 60, h: 24 }, props: { stat: "strength", statName: "" },
      fields: [
        { prop: "stat", label: "Stat", type: "select", options: stats },
        { prop: "statName", label: "Custom stat name", type: "text", when: props => props.stat === "custom" }
      ],
      children: () => [{ type: "saves" }, { type: "skills" }]
    },
    // Content
    attacks: {
      label: "Attacks", category: "content", group: "Content", props: { rows: 3, cells: [] },
      fields: [{ prop: "rows", label: "Rows", type: "number", min: 1, max: 30 }]
    },
    spellslots: {
      label: "Spell slots", category: "content", group: "Content", props: { caster: "full", level: 1, arcanum: {} },
      fields: [
        { prop: "caster", label: "Caster", type: "select", options: [["full", "Full caster"], ["half", "Half caster"], ["third", "Third caster"], ["warlock", "Warlock"]] },
        { prop: "level", label: "Class level", type: "number", min: 1, max: 20 }
      ]
    },
    spells: {
      label: "Prepared spells", category: "content", group: "Content", props: { rows: 10, columns: 2, cells: [] },
      fields: [
        { prop: "rows", label: "Rows", type: "number", min: 1, max: 60 },
        { prop: "columns", label: "Columns", type: "number", min: 1, max: 6 }
      ]
    },
    inventory: {
      label: "Inventory", category: "content", group: "Content",
      props: { header: "BODY_BAG_ITEM_COST_WEIGHT", parser: "ITEM_COST_WEIGHT", content: "", exclude: "", emptyrows: 3, height: "low" }
    },
    skills: { label: "Skill list", category: "content", group: "Content", props: { mode: "automatic", entries: [] }, fields: listFields },
    saves: { label: "Saving throws", category: "content", group: "Content", props: { mode: "automatic", entries: [] }, fields: listFields },
    maxuses: {
      label: "Max uses", category: "content", group: "Content", props: { label: "Max uses", value: "" },
      fields: [{ prop: "label", label: "Label", type: "text" }]
    },
    text: {
      label: "Text", category: "content", group: "Content", props: { text: "" },
      fields: [{ prop: "text", label: "Text", type: "textarea" }]
    },
    banner: {
      label: "Banner", category: "content", group: "Content", props: { text: "Banner" },
      fields: [{ prop: "text", label: "Text", type: "text" }]
    },
    // Attached content
    badge: {
      label: "Attached badge", category: "attached", group: "Attached content", size: 8, props: { shape: "circle", value: "" },
      fields: [
        { prop: "shape", label: "Shape", type: "select", options: [["circle", "Circle"], ["square", "Square"], ["ornate", "Ornate"], ["level", "Level"]] },
        { prop: "value", label: "Value", type: "text" }
      ]
    },
    attachedSimple: {
      label: "Attached simple box", category: "attached", group: "Attached content", size: 8, converts: "simple",
      props: { label: "", value: "" }, fields: attachedFields
    },
    attachedShield: {
      label: "Attached shield box", category: "attached", group: "Attached content", size: 8, converts: "shield",
      props: { label: "", value: "" }, fields: attachedFields
    }
  };

  const groups = ["Layout containers", "Box containers", "Content", "Attached content"];
  const alignments = [
    ["center", "Center"], ["top-left", "Top left"], ["top", "Top"], ["top-right", "Top right"],
    ["left", "Left"], ["right", "Right"], ["bottom-left", "Bottom left"], ["bottom", "Bottom"], ["bottom-right", "Bottom right"]
  ];
  const limits = { cols: 24, rows: 48 };
  // Edge lists keep their ends free for the corner slots.
  const edge = { gap: 1, cornerReserve: 8 };

  function get(type) {
    const entry = types[type];
    if (!entry) throw new Error(`Unknown element type "${type}".`);
    return entry;
  }

  root.SheetRegistry = { types, groups, alignments, limits, edge, stats, get };
})(typeof window !== "undefined" ? window : globalThis);
