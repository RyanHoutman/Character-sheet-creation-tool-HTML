// Ability scores with their skills, used by the stat block, skills and saving throw elements.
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
  window.SheetStatBlocks = { stats };
})();