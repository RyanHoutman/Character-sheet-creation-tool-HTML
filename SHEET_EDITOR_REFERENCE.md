# Sheet editor: elements, rules, and actions

This is the specification of the sheet editor in [scripts/editor/](scripts/editor/). If code and this file disagree, one of them is a bug.

A sheet is an HTML file holding one JSON block (`<script type="application/json" id="sheet-data">`). The editor renders the
sheet from that JSON and saves it back as JSON. Older hand-written HTML sheets are not supported by the editor.

## 1. Elements

Every element type is one entry in [registry.js](scripts/editor/registry.js). Rules, rendering, the Add menu and the sidebar all read from that table.

### 1.1 Categories

| Category | What it is | Hosts |
|---|---|---|
| **Container** | Border/drawing, optional title, padding, and an inner grid | Containers and content in its grid; attached content on its edges/corners |
| **Content** | Purely visual element | No children; attached content on its edges/corners |
| **Attached content** | Small item that sits on an edge or corner of another element | Nothing |

No element changes category depending on where it is placed. An element that exists in two roles (Simple box, Shield box)
is two separate types that share a drawing; dragging converts between them (rule R5).

### 1.2 Element list

Shared options for everything in a grid cell (sidebar **Place**): Column, C. Span, Row, R. Span (fixed grids only),
Width, Height (fixed grids only), Alignment. Shared options for every container (sidebar **Layout**): Layout mode, Columns, Rows (fixed only).

| Group | Element | Category | Default layout | Own options |
|---|---|---|---|---|
| Layout containers | Page | container | Fixed 3 × 12 | None. Not in the Add menu; use **Add page** |
| Layout containers | Grid container | container | Free, 1 column | Title |
| Layout containers | Shadowbox | container | Free, 1 column | Title |
| Box containers | Feature box | container | Free, 1 column | Title, Style (stacked / standalone / fancy) |
| Box containers | Simple box | container | Fixed 1 × 1 | Title |
| Box containers | Shield box | container | Fixed 1 × 1 | Title |
| Box containers | Stat block | container | Free, 1 column; starts with Saving throws above Skill list | Stat (six abilities or Custom), Custom stat name |
| Content | Attacks | content | — | Rows (1–30) |
| Content | Spell slots | content | — | Caster (full / half / third / warlock), Class level (1–20) |
| Content | Prepared spells | content | — | Rows (1–60), Columns (1–6) |
| Content | Inventory | content | — | Inventory panel (see A6) |
| Content | Skill list | content | — | List mode (automatic / custom), Entries |
| Content | Saving throws | content | — | List mode (automatic / custom), Entries |
| Content | Max uses | content | — | Label |
| Content | Text | content | — | Text |
| Content | Banner | content | — | Text |
| Attached content | Attached badge | attached | — | Shape (circle / square / ornate / level), Value |
| Attached content | Attached simple box | attached | — | Label, Value |
| Attached content | Attached shield box | attached | — | Label, Value |

Element-specific behaviour:
- **Stat block**: its grid only covers the list area beside the stat drawing (left padding 21 mm). In automatic mode the
  lists inside it show that stat's skills / saving throw; outside a stat block they show all skills / all saving throws.
- **Simple box, Shield box, Stat block** keep the proportions of their drawing.
- **Page**: no padding, no edges or corners, flush to the cut line.

## 2. Rules

### R1. Hosting (the four rejections)
These are the only reasons a placement is refused (besides the grid and edge geometry in R2–R4):
1. Content and attached content host no children (and attached content has no edges either).
2. Nothing can be placed inside itself or its own descendants.
3. Attached content goes only on edges/corners; grid cells take containers and content. Convertible types convert instead (R5).
4. The page cannot be placed; the page has no edges or corners.

There are no overflow checks: content may visually overflow its cell.

### R2. Fixed grids
- A container has `cols × rows` equal cells (max 24 × 48). Each child covers a rectangle (`x, y, w, h`); children never overlap.
- Dropping on a cell uses the element's span, shrinking it only if the full span does not fit; otherwise "That cell is taken."
- Dropping on a grid line inserts new columns/rows there (as many as the element's span); elements crossing the line grow.
  Pages never insert tracks.
- Click-add uses the first free cell (full span, then 1 × 1); otherwise "No free cell".
- Increasing Columns/Rows appends empty tracks. Decreasing rescales every child proportionally; if that causes an overlap the change is refused.

### R3. Free rows
- Columns are equal; rows exist only because elements are in them and are as tall as their content. Each element occupies one row (column spans allowed). Rows/Height are not used.
- Drop zones: empty container → new last row; top/bottom half of an element → new row above/below; outer 20% left/right of an element → beside it in the same row, if a column is free ("No free column" otherwise).
- Empty rows are removed automatically.
- Switching fixed → free turns every distinct start row into one row; free → fixed sets Rows to the number of rows. Row spans reset to 1 either way.

### R4. Size and alignment in a cell
- Width/Height are the visible size in columns/rows; empty = full span. A Width/Height larger than the span is refused; shrinking the span clamps them.
- Alignment positions the visible box inside its cell area (9 positions).

### R5. Conversion between container and attached forms
- Simple box ↔ Attached simple box, Shield box ↔ Attached shield box. The badge does not convert.
- Attached → container: Label becomes the Title; a non-empty Value becomes a Text child.
- Container → attached: Title becomes the Label. Refused unless the container is empty ("Empty the … before attaching it").
- Drag targeting: an attached convertible box within 8 mm of a host side targets that edge, otherwise the grid (and converts). A container that converts only targets an edge within 3 mm of the host's border. A badge always targets edges.

### R6. Edges and corners
- Every element in a grid cell (container or content) has 4 corner slots (one item each) and 4 edge lists. The page has none.
- Each edge has one alignment: start / centre / end / spread; items are 8 mm with a 1 mm gap.
- Edge fit: sum of item sizes + gaps ≤ edge length − 8 mm for each **occupied** corner at that edge's ends. Otherwise "That edge is full."
- Filling a corner re-checks both adjacent edges and is refused if their items would no longer fit.
- Click-add of attached content uses the first free corner (ne, nw, se, sw), then the end of the top edge.

### R7. Titles
- A title renders only when non-empty. If the top edge has items, the title is pushed below them.

### R8. Text
- Text-bearing parts are edited as plain text (titles via the sidebar; cells, labels, values and text inline).

## 3. User actions and consequences

Every action that changes the sheet goes through one model change: it either fully succeeds (one undo step, status message cleared or set to a confirmation) or is refused with the rule's message and leaves the sheet unchanged.

### A1. Toolbar
| Action | Consequence |
|---|---|
| Edit sheet / Preview | Toggles editing chrome (sidebar, outlines, handles). Preview shows the print look. |
| Save HTML | Writes the sheet file via the browser file picker (remembered per sheet). Chrome/Edge desktop only. |
| Save as… | Same, but always asks for a file. |
| Download HTML | Downloads a copy; does not overwrite the original. |
| Undo / Redo (Ctrl+Z, Ctrl+Y / Ctrl+Shift+Z) | Steps through model history (current tab only). |
| Add page | Appends a blank page (edit mode only). |

### A2. Selection
| Action | Consequence |
|---|---|
| Click element | Selects it; sidebar shows Selection (+ Place / Layout / Edges as applicable) and resize handles. |
| Escape | Deselects (or cancels inline text editing). |
| Select parent | Selects the host element. |

### A3. Adding
| Action | Consequence |
|---|---|
| Click Add-menu entry | Adds into the container that holds the selection (or the selection itself if it is a container; first page if nothing). Attached content attaches to the selected element (R6). Rules R1–R6 apply. |
| Drag Add-menu entry | Places at the drop target shown by the preview (R2, R3, R5, R6). Invalid targets show the reason and change nothing. |

### A4. Moving, duplicating, removing
| Action | Consequence |
|---|---|
| Drag element | Same targeting as adding; may convert (R5). |
| Arrow buttons | Fixed grid: move one cell. Free rows: left/right moves one column; up/down splits off into a new row or swaps with the neighbouring row. Grid children only. |
| Duplicate | Copy placed after the original: next free cell (fixed), new row below (free), next free corner/edge (attached), next page (page). |
| Remove / Delete key | Removes the element and everything in/on it. The last page cannot be removed. |

### A5. Geometry and properties
| Action | Consequence |
|---|---|
| Edit Place fields | R2–R4. |
| Drag resize handle | Changes column span (right handle) or row span (bottom handle, fixed only); one undo step per drag. |
| Edit Layout fields | R2, R3 (mode switch, append/rescale). |
| Edge alignment | Shown for each edge that has items. |
| Element options (Title, Style, Stat, Rows, …) | Updates the element; Custom stat name may not be empty. |

### A6. Text and inventory
| Action | Consequence |
|---|---|
| Double-click text | Inline plain-text editing. Enter commits (Ctrl+Enter in multi-line text), Escape cancels; one undo step. |
| Inventory panel | Search and show/hide items, Show all / Hide all, add catalog item, add custom item, edit item. Hidden items stay in the data. |

### A7. Printing
Printing (also while editing) excludes all editor chrome. In Edge, enable background graphics and print to PDF first.

## 4. Implementation map

| File | Responsibility |
|---|---|
| [registry.js](scripts/editor/registry.js) | Element types, groups, options, limits, edge sizes |
| [model.js](scripts/editor/model.js) | JSON model: create, find, walk, copy, normalize, row compaction |
| [placement.js](scripts/editor/placement.js) | All rules R1–R6 as pure functions (`place`, `attach`, `setPlace`, `setLayout`, `move`, `duplicate`, `remove`) |
| [render.js](scripts/editor/render.js), [content.js](scripts/editor/content.js) | Model → DOM, content drawings |
| [editor.js](scripts/editor/editor.js) | Toolbar, history, selection, text editing, saving |
| [editor_sidebar.js](scripts/editor/editor_sidebar.js) | Add menu, Selection/Place/Layout/Edges panels, inventory panel |
| [editor_drag.js](scripts/editor/editor_drag.js) | Drop targeting, preview, resize handles |
| [boot.js](scripts/editor/boot.js) | Reads `#sheet-data` and starts the editor |
| [elements.css](stylesheets/elements.css), [editor.css](stylesheets/editor.css) | Element layout, editor chrome |
| [test_editor.py](tests/test_editor.py) | Rule tests and browser flows |
