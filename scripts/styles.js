document.head.insertAdjacentHTML("beforeend", `
<!-- Page size and print layout -->
<link rel="stylesheet" href="A4.css"/>

<!-- General styles -->
<link rel="stylesheet" href="stylesheets/colors.css"/>
<link rel="stylesheet" href="stylesheets/fonts.css"/>

<!-- Player fillable boxes -->
<link rel="stylesheet" href="stylesheets/simplebox.css"/>
<link rel="stylesheet" href="stylesheets/shieldbox.css"/>
<link rel="stylesheet" href="stylesheets/text_notchedbox.css"/>
<link rel="stylesheet" href="stylesheets/checkboxes.css"/>
<link rel="stylesheet" href="stylesheets/moneyboxes.css"/>

<!-- Large containers capable of being player fillable or filled with smaller items -->
<link rel="stylesheet" href="stylesheets/namebanners.css"/>
<link rel="stylesheet" href="stylesheets/textbox_big.css"/>
<link rel="stylesheet" href="stylesheets/textbox_paper.css"/>
<link rel="stylesheet" href="stylesheets/textbox_stacked.css"/>
<link rel="stylesheet" href="stylesheets/shadowbox.css"/>

<!-- Layout rules for certain specific goal groupings -->
<link rel="stylesheet" href="stylesheets/containers.css"/>
<link rel="stylesheet" href="stylesheets/columns.css"/>
<link rel="stylesheet" href="stylesheets/spellslot_column.css"/>
<link rel="stylesheet" href="stylesheets/statbox.css"/>
<link rel="stylesheet" href="stylesheets/skill_banner.css"/>
<link rel="stylesheet" href="stylesheets/hpbox.css"/>
<link rel="stylesheet" href="stylesheets/weapon_line.css"/>
<link rel="stylesheet" href="stylesheets/spell_line.css"/>
<link rel="stylesheet" href="stylesheets/inventory_line.css"/>
<link rel="stylesheet" href="stylesheets/ability_trackers.css"/>
<link rel="stylesheet" href="stylesheets/profiency_checkbox.css"/>
<link rel="stylesheet" href="stylesheets/companion.css"/>

<!-- Sheet elements and editor chrome -->
<link rel="stylesheet" href="stylesheets/elements.css"/>
<link rel="stylesheet" href="stylesheets/editor.css"/>
`);

document.addEventListener("DOMContentLoaded", async () => {
  try {
    if (!document.getElementById("sheet-data")) throw new Error("This page has no #sheet-data block");
    const editorFiles = ["editor/registry.js", "editor/model.js", "editor/placement.js", "editor/content.js", "editor/render.js",
      "editor/editor.js", "editor/editor_sidebar.js", "editor/editor_drag.js", "editor/boot.js"];
    for (const file of ["inventory_sections.js", "inventory_catalog.js", "spell_slots.js", "stat_blocks.js", ...editorFiles]) {
      if (file === "inventory_sections.js" && window.SheetInventory) continue;
      await new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = `scripts/${file}`;
        script.onload = resolve;
        script.onerror = () => reject(new Error(`Could not load scripts/${file}`));
        document.head.appendChild(script);
      });
    }
  } catch (error) {
    console.error("Sheet editor failed to load:", error);
    const notice = document.createElement("aside");
    notice.textContent = `Sheet editor failed to load: ${error.message}. Check the repository assets and reload.`;
    notice.style.cssText = "position:fixed;top:0;left:0;background:white;color:#a00;z-index:10000";
    document.body.appendChild(notice);
  }
});
