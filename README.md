A4.css is used for rendering inside a browser
The rest of the stylesheets are found in the "stylesheets" folder and are loaded in using styles.js script.
This ensures that changes to the stylesheets are made to all character sheets past, present and future.

index.html is a blank sheet with a bunch of elements. Use the browser editor described below, or copy paste HTML elements to create the sheet you want.
The basic structure is the header with the name and race, with three columns below. On the left is the first column
which is filled with prof bonus banners, your skills and stats, and some racial/background stuff.
The second column contains your spellslots, hp, attacks and whatever you want below.
The third column are your class abilities. But you are allowed and capable to change the order as you wish.

Code for characters contains all the code of previous sheets (some more up to date than others)
Empty sheets contains the pdf versions of them.


Sheets can be opened from any folder inside the repository. The small script at the top of each sheet's <head>
searches upwards from the sheet's folder for README.md (so this file must stay in the root), with no limit on how deep the sheet is,
and sets the <base> tag to that folder, so scripts/, stylesheets/ and elements/ are always loaded from the repository root.
styles.js contains the shared stylesheet list (A4.css and stylesheets/) and loads the visual editor; to change which stylesheets are loaded, only edit styles.js.
When creating a new sheet, start from index.html (or any existing sheet) so the script is included, and keep it above the styles.js script.
The browser console shows a "Failed to load resource" error for every folder level the search passed; these are harmless.
For printing in edge: enable background graphics and first print to pdf and then print the pdf using your printer.

## Visual sheet editor

Open index.html or an existing complete sheet in desktop Chrome/Edge. No server or build is required.
Click **Edit sheet** in the toolbar to open the editor; **Preview sheet** hides editing controls.
The editor is loaded through the shared styles.js script, so existing complete sheets get it without individual HTML changes.
Historical HTML fragments without that loader and a `.page` wrapper are not upgraded automatically.

- Click a box to select it. **Select parent** selects the enclosing group instead of an individual nested feature.
- Drag the selected block's blue **Drag block** handle to reorder it or move it between compatible existing columns/pages.
  A blue insertion line indicates the drop location. Alternatively use **Move up**, **Move down**, or the **Destination** selector and **Move to destination**.
- Drag a starter block from **Add a block**, or choose its destination and click its palette button.
  The palette includes feature/text boxes, stats/skills, HP/AC, attacks, spell slots/rows, and inventory.
- Use **Duplicate** to reuse an existing block and **Remove** to delete the selection.
  Fixed-position grid groups cannot be moved or duplicated; select their nested content instead.
  Spell/attack rows stay in compatible row groups, and stacked feature borders adjust after reordering.
- Double-click a label, description, or text cell to edit it. Click elsewhere to finish.
  Existing emphasis and line breaks are retained; pasted content is plain text.
- **Undo** and **Redo** include block, text, and inventory changes. Ctrl+Z / Ctrl+Y work outside text inputs.
  Inside a text field, browser-native text undo applies until you finish the edit.
- The **Print area** warning reports overflowing pages. The editor does not create pages or paginate content automatically;
  move or remove content that will otherwise be clipped by printing.

### Inventory

Select an inventory section (or its enclosing box) to open its editor.
Search its items and check/uncheck which ones are visible, or use **Show all** / **Hide all**.
Hidden items remain in the HTML data. Visibility is local to that section and follows item names;
variants with the same name share visibility.

Use **Search repository catalog** and **Add catalog item** to add existing equipment records.
The catalog is extracted from the repository's current inventory lists, **not a verified complete 2014/2024 D&D catalog**.
**Add custom item** and **Edit item** support your own names, prices, weights, and other existing fields.
You can also set the number of blank rows. Existing section columns and spacing are preserved.
Inventory lines have an underscore-separated data editor matching their existing HTML format.

Inventory sections keep their `content`, `parser`, `header`, `content_exclude`, `height`, and `emptyrows` attributes.
Generated cells are recreated by the shared inventory renderer on reopening, rather than being saved twice.
Saved copies also replace legacy inline inventory generators and retired inventory_line.js references with that shared renderer.
For catalog maintenance, run `python scripts\build_inventory_catalog.py` after updating source inventory lists.
Conflicting item variants retain their own values and source provenance.

### Saving and printing

- **Save HTML** writes straight back to the sheet's HTML file. The first time you save a sheet, Chrome/Edge shows a file picker
  (pre-filled with the sheet's file name): select the HTML file you opened and confirm the overwrite.
  The browser remembers that file for this sheet, so later saves (also after reopening the sheet) write to it directly;
  the browser may ask once per session to allow editing the file. If you pick a different file, the status bar says so.
  **Save as…** picks another file. Opening a sheet does not itself grant write permission (browser security),
  and denied or cancelled writes keep your edits in the browser.
- **Download HTML** downloads an edited copy; it does **not** overwrite the original. Move/replace the file yourself.
  The unsaved-changes warning remains because the editor cannot confirm that replacement.
- Keep saved/downloaded sheets **inside this repository's folder tree** so the root bootstrap can find scripts, styles, and images.
  Exported HTML is not a standalone file with embedded assets.
- Saved HTML contains your edited layout/text and inventory data, but no editor overlays or transient editing state.
  Simple repeat-X-times scripts (such as spell rows) are materialized into ordinary HTML; inventory generation is retained.
  Source formatting is normalized. Saving stops with a visible error for unrecognized scripts instead of silently deleting them.
- Changes are not saved automatically. Save before closing the tab; undo history is kept only for the current tab.
- Print normally, even while editing: the toolbar, sidebar, handles, outlines, and drop indicators are excluded from print.
  Continue using Edge's background graphics setting and PDF-first printing workflow.

### Editor regression checks

With Python, desktop Edge, and the Python Playwright package installed:

```powershell
python -m pip install playwright
python tests\test_sheet_editor.py -v
```

The tests use installed Edge (no downloaded browser required) and cover real drag/drop, edits, inventory filtering,
HTML download/reopen cycles, print geometry, and saving through a real browser file handle (reused after reload).
The native file picker dialog itself cannot be automated and needs a manual check.
