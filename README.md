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
The right sidebar has three vertically stacked panels: **Selection controls**, **Selected**, and **Add**.
The editor is loaded through the shared styles.js script, so existing complete sheets get it without individual HTML changes.
Historical HTML fragments without that loader and a `.page` wrapper are not upgraded automatically.

- Click a box to select it. **Select parent** selects the enclosing container; the page itself is the outermost container.
  **Selected** shows the matching **Add** entry's name rather than the box's text. Types without a matching entry are marked **not in Add list**.
- Drag the selected block's blue **Drag block** handle to move it into another container or cell (also across pages).
  A preview shows the target cell, or a blue insertion line in a legacy fit-content column. Use **Up**/**Down**/**Left**/**Right**
  to move it within its current container.
- In a shadowbox or grid container (not a page), dropping on an inner division line, onto an occupied cell, or just
  outside the cells inserts new rows or columns at the nearest line (as many as the block spans) and puts the block
  there; a labelled bar previews it. Later blocks move down/right and blocks crossing the line stretch over it.
- Adding a block to a full container appends rows at its bottom. The container only takes extra rows from its
  parent grid when its content would otherwise overflow, one row at a time until it fits: downwards when the cells
  below are free, otherwise upwards. If neither is free it keeps its size.
- Drag a starter block from **Add a block**, or select a container (or a block inside it) and click a palette button.
  The palette includes an empty **Grid container** (starting with 1 column and 1 row), **Shadowbox**, feature/text boxes, stats/skills, HP/AC,
  attacks, spell slots, prepared spells, and inventory. **Layout mode** offers **Fixed grid**, **Free rows**, and **Free columns**.
- The **Containers** tab in **Add** opens a list beside the sidebar with **Grid container** and **Shadowbox**.
  Nested grid containers fill their assigned grid area, including inside shadowboxes, whether empty or containing blocks.
- Use **Duplicate** to reuse an existing block and **Remove** to delete the selection.
  Stacked feature borders adjust after reordering.
- Select a shadowbox and use **Title** in the **Selected** panel to add or edit its heading. Clear the field to remove it.
- The **Feature box** tab in **Add** opens a list with **Stacked box** (Automatic), **Standalone box**, and
  **Fancy standalone box**. All three start with empty text and an empty title above a horizontal line.
  Double-click the text or title to write; title editing preserves the line. You can also use **Title** in **Selected**.
- Feature boxes have **Type** and **Title** options. Type can be **Top**, **Middle**, **Bottom**, **Standalone**, or
  **Standalone fancy** (the former Text box); **Automatic** adjusts stacked borders. Explicit types survive moving and duplicating.
  Only adjacent Automatic, Top, Middle, and Bottom boxes form a stack; standalone and fancy standalone boxes break it.
  Explicit Top boxes start a new stack, and explicit Bottom boxes end it. Automatic boxes never connect across those closed edges.
  In grids, automatic borders follow cell row order, not the order in which boxes were added.
  Clear Title to remove it.
- **Banner** adds a plain banner. Old banners with a box drawn on the left are converted to a banner with an
  attached small box when the editor opens.
- The **Simple box** tab in **Add** opens a list beside the sidebar with **Simple box**, **Circle box**, **Square box**,
  **Ornate box**, **Level box**, and **Shield box**. Simple boxes and shields can be placed in a container;
  the circle, square, ornate, and level boxes attach to a feature box or banner. Edit **Text** in **Selected**, or double-click the text on the sheet.
  For simple boxes and shields, **Text** changes the label; new boxes start with an empty label.
  Drag a small box (from the list or with the blue handle) onto a feature box to snap it to the top left or top right
  corner, or onto a banner to attach it to its left or right side, whichever half you drop on. Each corner or side
  holds one box. **Left**/**Right** switch sides; drag a simple box or shield onto a container to detach it.
  Simple boxes and shields keep their normal size in a container, match the banner height when attached to a banner,
  and shrink to level-box size in a feature corner. Their attached labels use the ornate box's centred, bold text format;
  detaching restores their normal label formatting.
  In a grid container a simple box keeps its normal size in a single cell. Sized to more cells (**Width**/**Height**)
  it fills them: when Width equals Height (2x2, 3x3, ...) it is the largest square that fits, centred; otherwise it
  stretches to fill the whole area.
  Historical sheets keep their existing attached level tags; new feature boxes do not include one.
- The **Content** tab in **Add** opens a separate list beside the sidebar with **Max uses**, **Attacks** (weapon lines),
  **Spell slots**, and **Prepared spells**.
- The **Stats and skills** tab offers three separate content elements: **Stat block**, **Skill list**, and **Saving throws**.
  A new stat block contains only its stat heading and drawing. Add the lists separately by selecting the stat block
  and clicking their entries, or drag them onto it. All three can also go into feature boxes or containers.
  Select a stat block and choose **Stat**: Strength, Dexterity, Constitution, Wisdom, Intelligence, Charisma, or
  **Custom** with a **Custom stat name**.
  Stat drawings stay fixed at 60 × 24 mm. Grid placement reserves enough columns and rows to contain the drawing;
  initial placement defaults to **Center** and moves the reserved area inward at the edges when needed.
  Changing the parent's divisions recalculates the minimum footprint while retaining deliberately enlarged spans.
  Drag the green edges, or edit **C. Span** and **R. Span**, to resize the reserved grid area without stretching
  the drawing. Moving or resizing preserves its chosen alignment; **Alignment** also offers Top, Bottom, Left,
  Right, and the four corners. Areas too small for the drawing, or overlapping other blocks, are rejected.
  Extra custom list entries can extend beyond the fixed drawing and may overlap nearby content.
  Lists start in **Automatic** mode. Inside a stat block, a skill list shows that stat's skills and saving throws
  show its saving throw. Outside a stat, skills include all 18 standard skills alphabetically; saving throws list
  Strength, Dexterity, Constitution, Wisdom, Intelligence, and Charisma, in that order.
  Custom-named stats have no standard automatic skills, and their saving throw uses the custom name.
  Saving-throw lists always appear above skill lists inside a stat, regardless of insertion or drag order.
  Select either list and choose **Custom** in **List mode** to edit **List entries**, one per line, or double-click
  an existing row. Returning to **Automatic** regenerates the list for its current location.
  Existing stat sections are split into independently editable lists without discarding their text.
  Recognized standard lists use Automatic; historical nonstandard lists keep their entries in Custom mode.
- **Max uses** attaches a small labelled box to the bottom right of a simple box. Select a simple box and click
  **Max uses**, or drag it onto the box. Each simple box holds one; select the tracker to edit its label, remove it,
  or drag it to another simple box. Existing nested max-uses boxes can be edited in the same way.
- **Spell slots** adds only the slot bubbles, without a frame. Drag them into a feature box or another container,
  or select a feature box before clicking **Add > Content > Spell slots**. The frame and bubbles can be selected and moved separately.
  In **Selected**, choose **Caster type** (Full, Half, Third, or Warlock) and **Class level** (1-20).
  Bubbles update using the 2024 single-class progression; Artificers use the Half caster type. Each slot level has
  its own column, arranged side by side.
  Warlock shows Pact Magic in the first column, then a gap of the same width, then a "Mystic Arcanum" column whose
  rows line up with the Pact Magic bubbles:
  levels 11, 13, 15, and 17 unlock the 6th-, 7th-, 8th-, and 9th-level rows. Each row shows the level, a
  full-size double bubble and a text line;
  double-click its spell-name field to edit it. Names on retained rows survive level changes.
  Third casters have no slots before level 3.
  Existing historical slot boxes are preserved; replace their old columns with the new element to use these settings.
- **Attacks** adds the attack list (column headers plus rows) as one element, without a frame. Like spell slots, drag
  it into a feature box or another container, or select a feature box before clicking **Add > Content > Attacks**. Clicking any
  row selects the whole list; double-click a cell to type in it. Set **Rows** (1-30) in **Selected** to add or remove
  rows at the bottom; text in the remaining rows is kept. Older sheets with loose attack headers and rows are grouped
  into an attack list automatically when opened.
- **Prepared spells** works the same way for spell rows: it adds the rows as one frameless element (10 rows in 2
  columns) that can go in a feature box or any container. In **Selected**, set **Rows** (1-60) and **Columns** (1-6);
  rows fill left to right, then top to bottom. Older sheets with loose spell rows are grouped into a prepared spells
  list automatically, keeping their column count.

### Layout: containers, columns and fractions

Every page is one container (.page_cutout). Containers hold blocks and other containers, to any depth.
Choose their **Layout mode**:

- **Fixed grid** (data-layout="grid"): divided into --cols × --rows equal cells. Each child's top-left cell is column --x,
  row --y (**Column**/**Row**), and it reserves --w columns and --h rows (**C. Span**/**R. Span**), so it always
  takes an integer fraction of its parent (e.g. 1 of 3 columns, 2 of 3, all 12 rows).
  Inside that span, --width × --height (**Width**/**Height**, whole cells) is the element's visible
  size, placed by data-align (**Alignment**: Center, the four edge centres, or the four corners). Without --width the
  element fills its span, as in older sheets. Newly placed elements take 1 × 1 cell, centred. Increasing the span
  leaves the visible size unchanged; shrinking the span clamps the size if necessary. Increasing Width or Height
  beyond the span automatically enlarges it. Sidebar growth tries right/down first, then left/up if an edge or
  another block prevents it, without shifting along the other axis. Growth is rejected if no free area fits.
  Stat blocks keep their
  fixed 60 × 24 mm drawing and only get a span and alignment. Shield, level and small boxes, banners, name banners and
  images, like simple boxes, keep their normal drawing at 1 × 1 (also when unsized) and cover exactly their cells at
  larger sizes; their images stretch to that area. The parent's gaps are copied onto sized
  children (--cell-gap-x/--cell-gap-y), so a size of several cells includes the gaps between them.
- **Free rows** (data-layout="grid", data-track-sizing="rows"): each row fits its tallest child; columns stay equal.
  Child height is automatic, so **Height** and its blue resize handles are disabled. The stored manual height is
  retained for switching back to Fixed grid. Drawings retain their natural height.
- **Free columns** (data-layout="grid", data-track-sizing="columns"): each column fits its widest child; rows stay equal.
  Child width is automatic, so **Width** and its blue resize handles are disabled. The stored manual width is retained.
  Drawings retain their natural width.

Free tracks always get the space their content needs, even when that is more than the container has: the extra
tracks overflow out of the container below (free rows) or to the right (free columns). Free columns can wrap text
down to its narrowest width before overflowing, and spare width is shared among columns up to their widest content.
A shadowbox title (a direct **boxLabelInside**/**boxlabel-inside** child, also in older sheets) is not a cell: it takes
only the height its text needs, spans the full width and wraps rather than widening columns. Row 1 of the grid
starts directly below it, and **Fixed grid** rows divide only the space below the title.
Spanning children contribute their content needs across the tracks they cover. Unused space stays unused.
Overflowing content remains visible, rather than being clipped or scrolled. In the editor, affected
containers have an orange outline and the **Selected** panel shows an overflow warning.
Changing mode preserves positions, spans, alignment, and saved manual sizes; it does not reflow children.
**Rows** and **Columns** remain editable in all three modes; add divisions when more placement cells are needed.

Older **fit-content columns** (data-layout="stack") keep their existing flowing layout until you choose a mode.
Their dropdown initially has no selection and the panel explains this legacy state. Choosing a mode converts
the current reading order into explicit row/column coordinates and preserves column spans (undoable).

Select any block or container to see the **Layout** panel: its place in the parent and, in grids, its size and
alignment; for containers, the number of columns and rows and the **Layout mode** dropdown. Adding rows appends empty
rows at the bottom and leaves children unchanged; other division changes rescale the
children proportionally. Grid selection edges are split into green span handles at the top-left and bottom-right
corners, and blue size handles at the top-right and bottom-left corners. Size handles can enlarge the span as
needed; span handles preserve the size, clamping it only when the span becomes too small. Stat blocks and legacy fit-content
columns have only green span handles. On a free axis, its green span handles take the full edge. Resizing snaps to whole cells, and a red preview means the change would leave
the container or overlap another block.
All existing sheets have been converted to this model. A sheet that is still in the old layout shows a **Convert layout**
button, which measures the rendered page and rounds every box to the nearest fraction (undoable).
Converted pages normally use 12 rows. Sheets with a 23 mm header and very full columns use 25 rows instead
(header 2/25 ≈ 23 mm), so the columns keep the height they had before conversion and still fit when printed.
- Double-click a label, description, or text cell to edit it. Click elsewhere to finish.
  Existing emphasis and line breaks are retained; pasted content is plain text.
- **Undo** and **Redo** include block, text, and inventory changes. Ctrl+Z / Ctrl+Y work outside text inputs.
  Inside a text field, browser-native text undo applies until you finish the edit.
- The dashed print-area guide on screen is an outline that takes up no space, so the on-screen layout matches the printed one exactly.
  The editor does not create pages or paginate content automatically; move or remove content that will otherwise be clipped by printing.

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

The tests use installed Edge (no downloaded browser required) and cover real drag/drop, grid cells and edge resizing, layout conversion, edits, inventory filtering,
HTML download/reopen cycles, print geometry, and saving through a real browser file handle (reused after reload).
The native file picker dialog itself cannot be automated and needs a manual check.
