var sheetAuthoredStyles = new Set(document.head.querySelectorAll('link[rel="stylesheet"]'));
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

<!-- Fraction based page layout (data-layout containers) -->
<link rel="stylesheet" href="stylesheets/layout.css"/>
<link rel="stylesheet" href="stylesheets/sheet_editor.css"/>
`);

// Remember injected links so saving does not turn them into duplicate authored styles.
Array.from(document.head.querySelectorAll('link[rel="stylesheet"]')).filter(link =>
  !sheetAuthoredStyles.has(link)
).forEach(link => link.setAttribute("data-sheet-runtime", ""));

document.addEventListener("DOMContentLoaded", async () => {
  try {
    for (const file of ["inventory_sections.js", "inventory_catalog.js", "spell_slots.js", "stat_blocks.js", "sheet_layout.js", "sheet_editor_templates.js", "sheet_editor.js"]) {
      if (file === "inventory_sections.js" && window.SheetInventory) continue;
      await new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = `scripts/${file}`;
        script.dataset.sheetRuntime = "";
        script.onload = resolve;
        script.onerror = () => reject(new Error(`Could not load scripts/${file}`));
        document.head.appendChild(script);
      });
    }
  } catch (error) {
    console.error("Sheet editor failed to load:", error);
    const notice = document.createElement("aside");
    notice.textContent = `Sheet editor failed to load: ${error.message}. Check the repository assets and reload.`;
    notice.dataset.sheetRuntime = "";
    notice.style.cssText = "position:fixed;top:0;left:0;background:white;color:#a00;z-index:10000";
    document.body.appendChild(notice);
  }
});
