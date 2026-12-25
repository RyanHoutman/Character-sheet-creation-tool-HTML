# Editor simplification plan (handoff)

Status of the sheet editor rewrite and the agreed next simplifications. Written so another developer/AI can continue.
Read [SHEET_EDITOR_REFERENCE.md](SHEET_EDITOR_REFERENCE.md) first: it is the spec of the current editor. Update it with every change below.

## Current state (done)
- New JSON-model editor in `scripts/editor/` (registry → model → placement → render/content → editor UI). Old editor deleted.
- `index.html` is a blank JSON sheet. Old HTML sheets in `Code for characters/` are **not supported** and need not render.
- Tests: `python tests\test_editor.py -v` (Python + Playwright using installed Edge, `channel="msedge"`). 22 tests, all pass.
- Working conventions:
  - Several files use CRLF line endings; edit with a proper editor, not naive LF string replacement.
  - The user wants candid pushback and decisions asked explicitly.
  - Windows PowerShell 5.1 (no `&&`).

## Agreed changes (user decisions; implement in this order)

### 1. Merge Grid container, Shadowbox and Feature box into one "Box"
- `registry.js`: replace `grid`, `shadowbox`, `feature` with a single type `box`:
  - category `container`, group "Containers", mode `free`, 1 column, `title: true`.
  - Padding `[2,2,2,2]`, except border `none`, which uses no padding (match the old grid).
  - Props `{ title: "", border: "none" }`.
  - Field Border, a select with: none, shadow, stacked, standalone, fancy.
- `render.js` / `content.js` / `elements.css`: choose the drawing by `props.border`. Use the existing CSS of each old type:
  - none → the old grid
  - shadow → the old shadowbox
  - stacked / standalone / fancy → the old feature styles
- `model.js normalize`: map the old types:
  - `grid` → border none
  - `shadowbox` → shadow
  - `feature` → the feature's `style` prop
  - (Only `index.html` / new sheets exist, so this is optional but cheap.)
- Groups become: "Page" (not addable), "Containers" (box, simple, shield, statblock), "Content", "Attached content".
- Update the tests that use `grid` / `shadowbox` / `feature` (e.g. the `SETUP` helper creates grid "g"; the Add-menu labels "Grid container" and "Shadowbox").

### 2. Stat block stays a container (no change)

### 3. Drop corner slots; edges cover corners
- Remove `node.corners`, `M.corners`, `M.sideCorners`, `registry.edge.cornerReserve`, and the `corner` target kind.
- Edge fit becomes: the sum of item sizes + gaps must be at most the edge length. Remove the corner re-check in `place()`.
- Edge alignment stays start / centre / end / spread. Start/end items sit at the corner end of the edge (render the strip with no insets).
- `attach()` (click-add) puts the item at the end of the top edge.
- `editor_drag.js`:
  - Remove `cornerRect` and the 8 mm corner zones.
  - `sideRect` no longer insets for corners.
  - Dropping near a corner picks the nearer side.
- `render.js`: remove the corner rendering and the corner-based strip insets. Keep the title push below top-edge items.
- `normalize`: move any existing corner item to the end (or start) of the adjacent edge. nw/ne go to edge n; sw/se go to edge s.
- Tests: replace the corner tests (`attach` to "ne", the occupied-corner edge fit, `click_add_attaches`) with edge-only equivalents.
- Spec: rewrite rule R6 and the A3 text.

### 4. Keep Width/Height + Alignment (no change)

### 5. Prune legacy CSS; archive old sheets
- Move the `Code for characters/` folder to `archive/Code for characters/` with `git mv`.
  - The root finder searches upward for README.md, so archived sheets still find the repository root; they will just look broken.
  - Update the README paragraph about that folder.
- For each stylesheet loaded in `scripts/styles.js`, keep only the rules whose selectors match classes, tags or attributes produced by:
  - `scripts/editor/*.js`
  - `scripts/spell_slots.js`
  - `scripts/inventory_sections.js`
- Delete stylesheets that end up empty and remove them from `styles.js`. Candidates with no class used by the new renderer (check tag selectors too):
  - `ability_trackers.css`, `checkboxes.css`, `containers.css`, `hpbox.css`, `moneyboxes.css`, `profiency_checkbox.css`
- Verify visually: before pruning, open `index.html`, click every Add entry (see `test_every_type_renders`), save the HTML to the repo root, and screenshot it in screen and print media. After pruning, take the same screenshots; they must be pixel-identical (compare with PIL `ImageChops.difference(...).getbbox() is None`). Delete the temporary sheet afterwards.
- Do not remove `A4.css`, `colors.css` or `fonts.css`, or the fonts/images they use, without checking.

## After each step
1. Run `python tests\test_editor.py -v`. All tests must pass. Add or adjust tests only for changed behaviour.
2. Update `SHEET_EDITOR_REFERENCE.md` (element table, rules, actions, implementation map).
3. Commit (include the trailer `Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>`).
4. Mark the step done below.

## Progress
| Step | Status |
|---|---|
| 1. Merge containers into Box | done (old type names are mapped by `normalize`) |
| 3. Drop corner slots | done (old corner items migrate to edge start/end in `normalize`) |
| 5. Prune CSS, archive old sheets | not started |
