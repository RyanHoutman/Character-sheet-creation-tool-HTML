A4.css is used for rendering inside a browser
The rest of the stylesheets are found in the "stylesheets" folder and are loaded in using styles.js script.
This ensures that changes to the stylesheets are made to all character sheets past, present and future.

index.html is a blank sheet. Open it in the browser and build your sheet with the editor described below.
The basic structure is the header with the name and race, with three columns below. On the left is the first column
which is filled with prof bonus banners, your skills and stats, and some racial/background stuff.
The second column contains your spellslots, hp, attacks and whatever you want below.
The third column are your class abilities. But you are allowed and capable to change the order as you wish.

Code for characters contains the HTML of previous sheets (some more up to date than others). These older sheets are not supported by the new editor.
Empty sheets contains the pdf versions of them.


Sheets can be opened from any folder inside the repository. The small script at the top of each sheet's <head>
searches upwards from the sheet's folder for README.md (so this file must stay in the root), with no limit on how deep the sheet is,
and sets the <base> tag to that folder, so scripts/, stylesheets/ and elements/ are always loaded from the repository root.
styles.js contains the shared stylesheet list (A4.css and stylesheets/) and loads the visual editor; to change which stylesheets are loaded, only edit styles.js.
When creating a new sheet, start from index.html (or any existing sheet) so the script is included, and keep it above the styles.js script.
The browser console shows a "Failed to load resource" error for every folder level the search passed; these are harmless.
For printing in edge: enable background graphics and first print to pdf and then print the pdf using your printer.

## Visual sheet editor

The editor's elements, rules and actions are specified in [SHEET_EDITOR_REFERENCE.md](SHEET_EDITOR_REFERENCE.md).

A sheet is an HTML file containing a JSON block (`<script type="application/json" id="sheet-data">`); styles.js loads the editor,
which renders the sheet from that JSON. Open index.html (or a sheet saved from it) in desktop Chrome or Edge; no server or build is needed.

- **Edit sheet** shows the sidebar: **Add** (elements grouped as layout containers, box containers, content and attached content),
  **Selection** (actions and the selected element's options, Place, Layout and Edges), and the **Inventory** panel when an inventory is selected.
- Click an Add entry to add it to the selected container, or drag it to a cell, row or edge. Drag elements to move them; double-click text to edit it.
- Invalid actions are refused with a message in the status bar and change nothing. Undo/Redo: Ctrl+Z / Ctrl+Y.

### Saving and printing

- **Save HTML** writes the sheet file through the browser's file picker; the file is remembered for later saves. **Save as?** picks another file.
- **Download HTML** downloads a copy without overwriting the original.
- Keep sheets inside this repository's folder tree so scripts, styles and images are found. Changes are not saved automatically.
- Print normally, even while editing: the editor chrome is never printed. In Edge, enable background graphics and print to PDF first.

### Inventory catalog

The catalog used by the inventory panel is extracted from the repository's inventory lists (not a verified complete D&D catalog).
Run `python scripts\build_inventory_catalog.py` after updating source inventory lists.

### Editor tests

With Python, desktop Edge and the Python Playwright package installed:

```powershell
python -m pip install playwright
python tests\test_editor.py -v
```
