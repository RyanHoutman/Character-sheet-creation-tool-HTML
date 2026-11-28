"""Focused Edge browser regressions. Requires: python -m pip install playwright."""

import subprocess
import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parent.parent


class SheetEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel="msedge", headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 1600, "height": 1100}, accept_downloads=True)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("dialog", lambda dialog: dialog.accept())
        self.temporary = []

    def tearDown(self):
        self.context.close()
        for path in self.temporary:
            path.unlink(missing_ok=True)
        self.assertEqual(self.errors, [])

    def open(self, relative):
        self.page.goto((ROOT / relative).as_uri())
        self.page.wait_for_selector("#sheet-editor")

    def button(self, name):
        return self.page.get_by_role("button", name=name, exact=True)

    def edit(self):
        self.button("Edit sheet").click()

    def settle(self):
        # Overlay positions follow scroll events, which fire on the next frame.
        self.page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

    def download(self):
        with self.page.expect_download() as result:
            self.button("Download HTML").click()
        handle = tempfile.NamedTemporaryFile(suffix=".html", prefix="editor-test-", dir=ROOT, delete=False)
        path = Path(handle.name)
        handle.close()
        self.temporary.append(path)
        result.value.save_as(path)
        return path

    def test_blocks_text_drag_undo_and_roundtrip(self):
        self.open(Path("index.html"))
        initial_rows = self.page.locator(".spell_line").count()
        self.edit()
        columns = self.page.locator(".page_cutout > grid-container")
        self.button("Feature box").drag_to(columns.nth(1), target_position={"x": 100, "y": 100})
        self.assertEqual(self.page.locator(".se-selected .text").inner_text(), "Feature description")
        self.page.locator(".se-selected .text").dblclick()
        self.page.locator("[data-se-text]").fill("Edited feature")
        self.page.locator(".se-selection").click()
        self.assertEqual(self.page.locator(".se-selected .text").inner_text(), "Edited feature")
        self.button("Undo").click()
        self.assertEqual(self.page.get_by_text("Feature description", exact=True).count(), 1)
        self.button("Redo").click()
        feature = self.page.locator(".textbox_stacked_lone").filter(has_text="Edited feature")
        feature.click()
        self.page.locator(".se-handle").drag_to(columns.nth(2), target_position={"x": 100, "y": 800})
        self.assertEqual(columns.nth(2).get_by_text("Edited feature", exact=True).count(), 1)
        self.button("Duplicate").click()
        self.assertEqual(self.page.get_by_text("Edited feature", exact=True).count(), 2)
        self.button("Remove").click()
        self.assertEqual(self.page.get_by_text("Edited feature", exact=True).count(), 1)
        self.button("Undo").click()
        self.assertEqual(self.page.get_by_text("Edited feature", exact=True).count(), 2)
        path = self.download()
        html = path.read_text(encoding="utf-8")
        self.assertNotIn('id="sheet-editor"', html)
        self.assertNotIn("data-se-text", html)
        self.assertNotIn("se-selected", html)
        self.assertNotIn('src="scripts/sheet_editor.js"', html)
        self.assertNotIn("cloneNode(true)", html)
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(self.page.locator(".spell_line").count(), initial_rows)
        self.assertEqual(self.page.get_by_text("Edited feature", exact=True).count(), 2)
        second = self.download()
        self.page.goto(second.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(self.page.locator(".spell_line").count(), initial_rows)
        self.assertEqual(self.page.locator("#sheet-editor").count(), 1)
        self.assertEqual(self.page.locator('link[href="A4.css"]').count(), 1)

    def test_inventory_visibility_custom_data_and_reopening(self):
        self.open(Path("Code for characters") / "Support sheets" / "Inventory A4.html")
        self.edit()
        gear = self.page.locator("inventory-section").nth(8)
        self.assertEqual(gear.count(), 1)
        gear.click()
        self.page.get_by_label("Search section items", exact=True).fill("Backpack")
        self.page.locator(".se-item").filter(has_text="Backpack").locator("input").uncheck()
        self.assertEqual(gear.locator("text-underscore", has_text="Backpack").count(), 0)
        self.assertEqual(self.page.get_by_label("Search section items", exact=True).input_value(), "Backpack")
        self.assertEqual(self.page.locator(".se-selection").inner_text(), "Inventory")
        self.button("Add custom item").click()
        self.page.get_by_label("ITEM", exact=True).fill("Test crystal")
        self.page.get_by_label("COST", exact=True).fill("3 gp")
        self.button("Apply item").click()
        self.assertEqual(gear.locator("text-underscore", has_text="Test crystal").count(), 1)
        self.button("Undo").click()
        self.assertEqual(self.page.locator("text-underscore", has_text="Test crystal").count(), 0)
        self.button("Redo").click()
        self.assertEqual(self.page.locator("text-underscore", has_text="Test crystal").count(), 1)
        path = self.download()
        self.assertEqual(path.read_text(encoding="utf-8").count('src="scripts/inventory_sections.js"'), 1)
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(self.page.locator("text-underscore", has_text="Test crystal").count(), 1)
        self.assertEqual(self.page.locator("text-underscore", has_text="Backpack").count(), 0)
        counts = self.page.locator("inventory-section").evaluate_all("(sections) => sections.map(section => section.children.length)")
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(self.page.locator("inventory-section").evaluate_all("(sections) => sections.map(section => section.children.length)"), counts)

    def test_inventory_renderer_empty_fields_and_invalid_data(self):
        self.open(Path("index.html"))
        result = self.page.evaluate("""() => {
          const section = document.createElement('inventory-section');
          section.setAttribute('header', 'ITEM_COST_WEIGHT');
          const model = { headers: ['ITEM','COST','WEIGHT'], fields: ['ITEM','COST','WEIGHT','SOURCE'],
            rows: [{ITEM:'Crystal', COST:'', WEIGHT:'', SOURCE:''}], excluded: [], emptyrows: 2, height:'low' };
          SheetInventory.write(section, model);
          SheetInventory.renderSection(section);
          const count = section.children.length;
          SheetInventory.renderSection(section);
          const parsed = SheetInventory.read(section);
          section.setAttribute('content_exclude','\\n  Crystal  \\n');
          SheetInventory.renderSection(section);
          const hiddenCount = section.children.length;
          section.style.gridRowGap = '2mm';
          SheetInventory.renderSection(section);
          const legacyGap = section.style.gridRowGap;
          section.setAttribute('emptyrows','-1');
          let rejected = false;
          try { SheetInventory.renderSection(section); } catch (error) { rejected = true; }
          return {count, parsed, hiddenCount, legacyGap, rejected};
        }""")
        self.assertEqual(result["count"], 12)
        self.assertEqual(result["hiddenCount"], 9)
        self.assertEqual(result["legacyGap"], "2mm")
        self.assertEqual(result["parsed"]["rows"][0], {"ITEM": "Crystal", "COST": "", "WEIGHT": "", "SOURCE": ""})
        self.assertTrue(result["rejected"])

    def test_print_hides_editor_and_converted_sheet_roundtrip(self):
        relative = Path("Code for characters") / "Characters Ryan" / "Tufty.html"
        self.open(relative)
        self.assertEqual(self.page.locator(".page_cutout:not([data-layout])").count(), 0)
        self.page.emulate_media(media="print")
        metrics = "() => [...document.querySelectorAll('.page,.spell_line,.statbox')].map(el => { const r=el.getBoundingClientRect(); return [r.x+scrollX,r.y+scrollY,r.width,r.height]; })"
        expected = self.page.evaluate(metrics)
        self.page.emulate_media(media="screen")
        self.edit()
        self.page.locator(".textbox_stacked_lone").first.click()
        self.page.emulate_media(media="print")
        self.assertEqual(self.page.evaluate(metrics), expected)
        self.assertFalse(self.page.locator("#sheet-editor").is_visible())
        self.page.emulate_media(media="screen")
        self.assertEqual(self.page.locator(".page").count(), 2)
        self.button("Duplicate").click()
        ids = self.page.locator("[id]").evaluate_all("(nodes) => nodes.map(node => node.id)")
        self.assertEqual(len(ids), len(set(ids)))
        counts = self.page.locator("inventory-section").evaluate_all("(sections) => sections.map(section => section.children.length)")
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(self.page.locator(".page").count(), 2)
        self.assertEqual(self.page.locator("inventory-section").evaluate_all("(sections) => sections.map(section => section.children.length)"), counts)
        self.open(Path("Code for characters") / "Characters DiA" / "Firnit Mudaxe Wild Heart Barbarian.html")
        spell_rows = self.page.locator(".spell_line").count()
        path = self.download()
        html = path.read_text(encoding="utf-8")
        self.assertNotIn('src="scripts/inventory_line.js"', html)
        self.assertEqual(html.count('src="scripts/inventory_sections.js"'), 1)
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(self.page.locator(".spell_line").count(), spell_rows)

    def test_tight_sheet_fits_print_area_with_same_screen_geometry(self):
        self.open(Path("Code for characters") / "Characters DiA" / "Morgran Flameforge Oath of Glory Paladin.html")
        # Lowest content edge inside the page-grid cells relative to the cutout's bottom, in mm
        # (cells themselves stretch to the bottom; positive = content past the print area).
        overflow = """() => { const c = document.querySelector('.page_cutout').getBoundingClientRect();
          return Math.max(...[...document.querySelectorAll('.page_cutout > * > *')]
            .filter(n => n.getClientRects().length && getComputedStyle(n).position !== 'absolute')
            .map(n => n.getBoundingClientRect().bottom - c.bottom)) * 25.4 / 96; }"""
        screen = self.page.evaluate(overflow)
        self.page.emulate_media(media="print")
        printed = self.page.evaluate(overflow)
        self.page.emulate_media(media="screen")
        self.assertLess(printed, -0.5)
        self.assertAlmostEqual(screen, printed, places=2)
        self.edit()
        self.assertEqual(self.page.locator(".se-overflow").inner_text(), "Content fits within the existing page boundaries.")

    def test_file_save_success_cancellation_and_failure(self):
        self.open(Path("index.html"))
        self.edit()
        self.button("Feature box").click()
        # Native picker cannot be automated in headless Edge; exercise the write contract.
        self.page.evaluate("""() => {
          window.testWritten = '';
          window.showSaveFilePicker = async () => ({
            name: 'test.html', createWritable: async () => ({
              write: async html => { window.testWritten = html; }, close: async () => {}
            })
          });
        }""")
        self.button("Save HTML").click()
        self.page.wait_for_function("document.querySelector('.se-status').textContent.startsWith('Saved test.html')")
        self.assertIn("Feature description", self.page.evaluate("window.testWritten"))
        # Reload resets the selected handle, as it should.
        self.open(Path("index.html"))
        self.page.evaluate("() => { window.showSaveFilePicker = async () => { throw new DOMException('Cancelled', 'AbortError'); }; }")
        self.button("Save HTML").click()
        self.page.wait_for_function("document.querySelector('.se-status').textContent.includes('cancelled')")
        self.page.evaluate("() => { window.showSaveFilePicker = async () => { throw new DOMException('Denied', 'NotAllowedError'); }; }")
        self.button("Save HTML").click()
        self.page.wait_for_function("document.querySelector('.se-status').textContent.includes('Save failed')")
        self.assertFalse(self.button("Save HTML").is_disabled())
        self.page.evaluate("""() => {
          window.testAborted = false;
          window.showSaveFilePicker = async () => ({
            name: 'failed.html', createWritable: async () => ({
              write: async () => { throw new Error('Disk full'); },
              abort: async () => { window.testAborted = true; }
            })
          });
        }""")
        self.button("Save HTML").click()
        self.page.wait_for_function("document.querySelector('.se-status').textContent.includes('Disk full')")
        self.assertTrue(self.page.evaluate("window.testAborted"))

    def test_real_file_handle_is_written_and_reused_after_reload(self):
        # Origin-private file handles are unavailable on file:// URLs, so serve the repository locally.
        handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/index.html"
        self.page.goto(url)
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        self.button("Feature box").click()
        # A real origin-private file handle exercises the browser's actual write/persistence path.
        self.page.evaluate("""async () => {
          const root = await navigator.storage.getDirectory();
          const handle = await root.getFileHandle('index.html', { create: true });
          window.showSaveFilePicker = async () => handle;
        }""")
        self.button("Save HTML").click()
        self.page.wait_for_function("document.querySelector('.se-status').textContent.startsWith('Saved index.html.')")
        self.button("Remove").click()
        self.page.goto(url)
        self.page.wait_for_selector("#sheet-editor")
        self.page.evaluate("() => { window.showSaveFilePicker = async () => { throw new Error('picker should not reopen'); }; }")
        self.edit()
        self.button("Text box").click()
        self.button("Save HTML").click()
        self.page.wait_for_function("document.querySelector('.se-status').textContent.startsWith('Saved index.html.')")
        written = self.page.evaluate("""async () => {
          const root = await navigator.storage.getDirectory();
          return (await (await root.getFileHandle('index.html')).getFile()).text();
        }""")
        self.assertIn(">Notes<", written)
        self.assertNotIn("Feature description", written)
        self.assertNotIn('id="sheet-editor"', written)
        self.page.evaluate("() => { window.showSaveFilePicker = async () => { throw new DOMException('Cancelled', 'AbortError'); }; }")
        self.button("Save as…").click()
        self.page.wait_for_function("document.querySelector('.se-status').textContent.includes('cancelled')")

    def test_grid_cell_drop_edge_resize_and_divisions(self):
        self.open(Path("index.html"))
        self.edit()
        root = self.page.locator(".page_cutout").first
        place = "(el) => ['--x','--y','--w','--h'].map(k => Number(getComputedStyle(el).getPropertyValue(k)))"
        lines = "(axis) => SheetLayout.lines(document.querySelector('.page_cutout'), axis)"
        xs = self.page.evaluate(lines, "x")
        ys = self.page.evaluate(lines, "y")
        target = {"x": (xs[2] + xs[3]) / 2 - root.bounding_box()["x"], "y": (ys[7] + ys[8]) / 2 - root.bounding_box()["y"]}
        self.button("Feature box").drag_to(root, target_position=target)
        added = self.page.locator(".page_cutout > *").filter(has_text="Feature description")
        self.assertEqual(self.page.locator(".se-selected").inner_text().count("Feature description"), 1)
        self.assertEqual(added.evaluate(place), [3, 8, 1, 5])
        # Dragging the bottom edge snaps to the parent's row lines.
        added.evaluate("el => el.scrollIntoView({block: 'center'})")
        self.settle()
        edge = self.page.locator(".se-edge-s").bounding_box()
        ys = self.page.evaluate(lines, "y")
        self.page.mouse.move(edge["x"] + edge["width"] / 2, edge["y"] + 4)
        self.page.mouse.down()
        self.page.mouse.move(edge["x"] + edge["width"] / 2, ys[11] - 3, steps=5)
        self.assertIn("1 × ", self.page.locator(".se-preview").inner_text())
        self.page.mouse.up()
        self.assertEqual(added.evaluate(place), [3, 8, 1, 4])
        # Growing into the occupied column to the left is rejected.
        edge = self.page.locator(".se-edge-w").bounding_box()
        xs = self.page.evaluate(lines, "x")
        self.page.mouse.move(edge["x"] + 4, edge["y"] + edge["height"] / 2)
        self.page.mouse.down()
        self.page.mouse.move(xs[1] + 3, edge["y"] + edge["height"] / 2, steps=5)
        self.assertEqual(self.page.locator(".se-preview.se-invalid").count(), 1)
        self.page.mouse.up()
        self.assertEqual(added.evaluate(place), [3, 8, 1, 4])
        self.assertIn("cover another block", self.page.locator(".se-status").inner_text())
        # Typed places are validated the same way.
        column = self.page.get_by_label("Column", exact=True)
        column.fill("1")
        column.dispatch_event("change")
        self.assertEqual(added.evaluate(place), [3, 8, 1, 4])
        self.assertIn("overlaps", self.page.locator(".se-status").inner_text())
        self.page.get_by_label("Height", exact=True).fill("2")
        self.page.get_by_label("Height", exact=True).dispatch_event("change")
        self.assertEqual(added.evaluate(place), [3, 8, 1, 2])
        # The page itself is a selectable container whose divisions can change.
        self.button("Select parent").click()
        self.assertEqual(self.page.locator(".se-selection").inner_text(), "Grid container")
        columns = self.page.get_by_label("Columns", exact=True)
        columns.fill("6")
        columns.dispatch_event("change")
        self.assertEqual(root.evaluate("el => getComputedStyle(el).getPropertyValue('--cols').trim()"), "6")
        self.assertEqual(added.evaluate(place), [5, 8, 2, 2])
        self.button("Undo").click()
        self.assertEqual(added.evaluate(place), [3, 8, 1, 2])
        # Palette clicks with the page selected fill a free cell.
        self.button("Text box").click()
        self.assertEqual(self.page.locator(".se-selected").evaluate(place)[0], 3)
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        moved = self.page.locator(".page_cutout > .textbox_stacked_lone").filter(has_text="Feature description")
        self.assertEqual(moved.evaluate(place), [3, 8, 1, 2])

    def test_convert_legacy_layout_ids_and_unsupported_scripts(self):
        source = (ROOT / "index.html").read_text(encoding="utf-8").split("<body", 1)[0]
        first = '<grid-container><div class="textbox_big" id="notes"><div class="boxLabelInside" id="heading"><b>Notes</b><hr></div><div class="text"><b>Bold</b><br>Line</div><a href="#heading">Heading link</a></div></grid-container><grid-container data-sheet-zone="column"></grid-container>'
        second = "<grid-container></grid-container><grid-container></grid-container>"
        body = "".join(
            '<div class="page"><div class="page_cutout" style="width:20.2cm;height:28.9cm;display:grid;grid-template-columns:1fr 1fr">' + content + "</div></div>"
            for content in (first, second)
        )
        handle = tempfile.NamedTemporaryFile(suffix=".html", prefix="editor-fixture-", dir=ROOT, delete=False)
        path = Path(handle.name)
        handle.close()
        path.write_text(source + '<body style="--bleeding:0cm;--margin:0cm">' + body + "</body></html>", encoding="utf-8")
        self.temporary.append(path)
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        self.assertTrue(self.page.locator(".se-convert").is_visible())
        self.button("Convert layout").click()
        self.assertFalse(self.page.locator(".se-convert").is_visible())
        self.assertEqual(self.page.locator(".page_cutout:not([data-layout])").count(), 0)
        self.assertEqual(self.page.locator("[data-sheet-zone]").count(), 0)
        self.assertEqual(self.page.locator(".page_cutout").first.evaluate("el => SheetLayout.size(el).cols"), 2)
        self.page.locator("#notes .text").click()
        self.button("Duplicate").click()
        self.assertEqual(self.page.locator('[id="notes"]').count(), 1)
        copied_id = self.page.locator(".se-selected").get_attribute("id")
        self.assertTrue(copied_id.startswith("notes-"))
        copied_heading = self.page.locator(".se-selected .boxLabelInside").get_attribute("id")
        self.assertEqual(self.page.locator(".se-selected a").get_attribute("href"), "#" + copied_heading)
        target = self.page.locator(".page").nth(1).locator("grid-container").first
        self.page.locator(".se-handle").drag_to(target, target_position={"x": 20, "y": 20})
        self.assertEqual(target.locator(".textbox_big").count(), 1)
        self.button("Remove").click()
        self.assertEqual(target.locator(".textbox_big").count(), 0)
        self.page.locator("#notes .text").click()
        option = self.page.locator(".se-target option").filter(has_text="Page 2:").last
        self.page.locator(".se-target").select_option(option.get_attribute("value"))
        self.button("Move to destination").click()
        self.assertEqual(self.page.locator(".page").nth(1).locator("grid-container").nth(1).locator("#notes").count(), 1)
        for _ in range(5):
            self.button("Undo").click()
        self.assertEqual(self.page.locator(".page_cutout:not([data-layout])").count(), 2)
        self.page.evaluate("""() => {
          const script = document.createElement('script');
          script.textContent = 'window.customSheetBehavior = true;';
          document.body.appendChild(script);
        }""")
        self.button("Download HTML").click()
        self.assertIn("unrecognized script", self.page.locator(".se-status").inner_text())
        self.assertTrue(self.page.evaluate("window.customSheetBehavior"))

    def test_hp_grid_converts_to_container_with_selectable_boxes(self):
        source = (ROOT / "index.html").read_text(encoding="utf-8").split("<body", 1)[0]
        boxes = "".join(f'<div class="simplebox"><div class="boxLabelInside"><b>{label}</b></div></div>'
                        for label in ("Initiative", "Ability", "Other", "Speed"))
        grid = ('<div class="shadowbox" style="grid-template-columns: repeat(3, max-content); grid-template-rows: repeat(3, 1fr)">'
                '<div class="textbox_paper hpbox" style="grid-column: 1/3; grid-row: 1/3;"><div class="simplebox">'
                '<div class="boxLabelOutside">Maximum hitpoints</div></div></div>'
                '<div class="shieldbox"><div class="boxLabelInside"><b>AC</b></div></div>' + boxes + "</div>")
        handle = tempfile.NamedTemporaryFile(suffix=".html", prefix="editor-fixture-", dir=ROOT, delete=False)
        path = Path(handle.name)
        handle.close()
        path.write_text(source + '<body style="--bleeding:0cm;--margin:0cm"><div class="page"><div class="page_cutout" '
                        'style="width:20.2cm;height:28.9cm;display:grid;grid-template-columns:1fr 1fr"><grid-container>'
                        + grid + "</grid-container></div></div></body></html>", encoding="utf-8")
        self.temporary.append(path)
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        self.button("Convert layout").click()
        place = "(el) => ['--x','--y','--w','--h'].map(k => Number(getComputedStyle(el).getPropertyValue(k)))"
        shadowbox = self.page.locator(".shadowbox")
        self.assertEqual(shadowbox.get_attribute("data-layout"), "grid")
        self.assertEqual(shadowbox.evaluate("el => [SheetLayout.size(el).cols, SheetLayout.size(el).rows]"), [3, 3])
        self.assertEqual(self.page.locator(".hpbox").evaluate(place), [1, 1, 2, 2])
        self.assertEqual(self.page.locator(".hpbox [data-layout]").count(), 0)
        self.page.locator(".shieldbox").click()
        self.assertEqual(self.page.locator(".se-selected").get_attribute("class").split()[0], "shieldbox")
        self.assertEqual(self.page.locator(".shieldbox").evaluate(place), [3, 1, 1, 1])
        self.page.locator(".simplebox").filter(has_text="Speed").click()
        self.assertEqual(self.page.locator(".se-selected").inner_text().lower(), "speed")
        self.assertEqual(self.page.locator(".se-selection").inner_text(), "simplebox (not in Add list)")

    def test_selection_name_matches_palette_instead_of_content(self):
        self.open(Path("index.html"))
        self.edit()
        for entry in self.page.evaluate("() => SheetEditorTemplates.map(entry => entry.name)"):
            self.page.locator(".page_cutout").first.dispatch_event("click")
            self.button(entry).click()
            self.assertEqual(self.page.locator(".se-selection").inner_text(), entry)
            if entry == "Grid container":
                self.assertEqual(self.page.locator(".se-selected").evaluate("el => SheetLayout.size(el)"),
                                 {"cols": 1, "rows": 1})
            self.button("Remove").click()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Feature box").click()
        feature = self.page.locator(".se-selected")
        feature.evaluate("el => el.querySelector('.boxLabelInside').textContent = 'A different label'")
        feature.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").inner_text(), "Feature box")

    def test_grid_container_can_become_a_fit_content_column(self):
        self.open(Path("index.html"))
        self.edit()
        self.assertEqual(self.button("Column (fits content)").count(), 0)
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Grid container").click()
        grid = self.page.locator(".se-selected")
        self.page.get_by_label("Fit content height (no fixed rows)").check()
        self.assertEqual(grid.get_attribute("data-layout"), "stack")
        self.assertEqual(self.page.locator(".se-selection").inner_text(), "Grid container")
        self.button("Feature box").click()
        self.button("Text box").click()
        self.assertEqual(grid.locator(":scope > *").count(), 2)
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        saved = self.page.locator('[data-layout="stack"]').filter(has_text="Feature description")
        self.assertEqual(saved.locator(":scope > *").count(), 2)


if __name__ == "__main__":
    unittest.main()
