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
        group = self.page.evaluate(
            "name => window.SheetEditorTemplates?.find(entry => entry.name === name)?.group", name)
        if group and group != name:
            tab = self.page.locator(".se-tab").get_by_text(group, exact=True)
            if tab.get_attribute("aria-expanded") != "true":
                tab.click()
        return self.page.get_by_role("button", name=name, exact=True)

    def edit(self):
        self.button("Edit sheet").click()

    def small_box(self, name):
        if name == "Max uses":
            return self.button(name)
        tab = self.page.locator(".se-tab", has_text="Simple box")
        if tab.get_attribute("aria-expanded") != "true":
            tab.click()
        return self.page.locator('.se-flyout[aria-label="Simple box"]').get_by_role("button", name=name, exact=True)

    def add_fancy(self):
        self.button("Fancy standalone box").click()

    def write_feature_text(self, text):
        self.page.locator(".se-selected > .text").dblclick()
        self.page.locator("[data-se-text]").fill(text)
        self.page.locator(".se-selection").click()

    def free_rows(self, rows=12):
        self.page.get_by_label("Rows", exact=True).fill(str(rows))
        self.page.get_by_label("Rows", exact=True).dispatch_event("change")
        self.page.get_by_label("Layout mode", exact=True).select_option("rows")
        # Component tests need a natural-height host; sizing tests use explicitly bounded containers.
        self.page.locator(".se-selected").evaluate("""el => {
            SheetLayout.setExtent(el, null);
            el.style.height = 'max-content';
        }""")

    def stats_host(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'stats-test-host'")
        self.free_rows()
        return self.page.locator("#stats-test-host")

    def stats_grid_host(self, width=100, height=120, columns=3, rows=4):
        self.open(Path("index.html"))
        self.edit()
        root = self.page.locator(".page_cutout").first
        root.evaluate("el => { el.replaceChildren(); SheetLayout.setSize(el, 'grid', 1, 1); }")
        root.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("""(el, size) => {
            el.id = 'stat-grid-parent';
            SheetLayout.setExtent(el, null);
            el.style.width = `${size[0]}mm`;
            el.style.height = `${size[1]}mm`;
        }""", [width, height])
        for label, value in (("Columns", columns), ("Rows", rows)):
            self.page.get_by_label(label, exact=True).fill(str(value))
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        return self.page.locator("#stat-grid-parent")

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
        self.button("Stacked box").drag_to(columns.nth(1), target_position={"x": 100, "y": 100})
        self.assertEqual(self.page.locator(".se-selected .text").inner_text(), "")
        self.page.locator(".se-selected .text").dblclick()
        self.page.locator("[data-se-text]").fill("Edited feature")
        self.page.locator(".se-selection").click()
        self.assertEqual(self.page.locator(".se-selected .text").inner_text(), "Edited feature")
        self.button("Undo").click()
        self.assertEqual(self.page.locator(".se-selected > .text").text_content(), "")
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
        self.assertEqual(self.page.locator(".se-overflow").count(), 0)

    def test_file_save_success_cancellation_and_failure(self):
        self.open(Path("index.html"))
        self.edit()
        self.button("Stacked box").click()
        self.write_feature_text("Saved feature")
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
        self.assertIn("Saved feature", self.page.evaluate("window.testWritten"))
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
        self.button("Stacked box").click()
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
        self.add_fancy()
        self.write_feature_text("Saved feature")
        self.button("Save HTML").click()
        self.page.wait_for_function("document.querySelector('.se-status').textContent.startsWith('Saved index.html.')")
        written = self.page.evaluate("""async () => {
          const root = await navigator.storage.getDirectory();
          return (await (await root.getFileHandle('index.html')).getFile()).text();
        }""")
        self.assertIn('class="textbox_big"', written)
        self.assertEqual(written.count("Saved feature"), 1)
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
        self.button("Stacked box").drag_to(root, target_position=target)
        self.write_feature_text("Grid drop feature")
        added = self.page.locator(".page_cutout > *").filter(has_text="Grid drop feature")
        self.assertEqual(added.evaluate(place), [3, 8, 1, 1])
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
        self.page.get_by_label("R. Span", exact=True).fill("2")
        self.page.get_by_label("R. Span", exact=True).dispatch_event("change")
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
        self.add_fancy()
        self.assertEqual(self.page.locator(".se-selected").evaluate(place)[0], 3)
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        moved = self.page.locator(".page_cutout > .textbox_stacked_lone").filter(has_text="Grid drop feature")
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
        destination = self.page.locator(".page").nth(1).locator("grid-container").nth(1)
        self.page.locator(".se-handle").drag_to(destination, target_position={"x": 20, "y": 20})
        self.assertEqual(destination.locator("#notes").count(), 1)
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
        self.assertEqual(self.page.locator(".se-selection").inner_text(), "Simple box")

    def test_content_flyout_groups_components_and_switches_tabs(self):
        self.open(Path("index.html"))
        self.edit()
        content_tab = self.page.locator(".se-tab", has_text="Content")
        simple_tab = self.page.locator(".se-tab", has_text="Simple box")
        content = self.page.locator('.se-flyout[aria-label="Content"]')
        simple = self.page.locator('.se-flyout[aria-label="Simple box"]')
        self.assertTrue(content.is_hidden())
        self.assertEqual(content_tab.get_attribute("aria-expanded"), "false")
        for name in ("Max uses", "Attacks", "Spell slots", "Prepared spells"):
            self.assertEqual(self.page.locator(".se-add-panel").get_by_role("button", name=name, exact=True).count(), 0)
            self.assertEqual(simple.get_by_role("button", name=name, exact=True).count(), 0)
        content_tab.click()
        self.assertTrue(content.is_visible())
        self.assertEqual(content.locator("button").all_text_contents(),
                         ["Max uses", "Attacks", "Spell slots", "Prepared spells"])
        self.assertLessEqual(content.bounding_box()["x"] + content.bounding_box()["width"],
                             self.page.locator(".se-sidebar").bounding_box()["x"])
        simple_tab.click()
        self.assertTrue(content.is_hidden())
        self.assertEqual(content_tab.get_attribute("aria-expanded"), "false")
        self.assertTrue(simple.is_visible())
        content_tab.click()
        self.assertTrue(simple.is_hidden())
        self.assertEqual(simple_tab.get_attribute("aria-expanded"), "false")
        self.assertTrue(content.is_visible())
        content_tab.click()
        self.assertTrue(content.is_hidden())
        self.assertEqual(content_tab.get_attribute("aria-expanded"), "false")

    def test_containers_flyout_groups_entries_and_supports_dragging(self):
        self.open(Path("index.html"))
        self.edit()
        tab = self.page.locator(".se-tab", has_text="Containers")
        content_tab = self.page.locator(".se-tab", has_text="Content")
        flyout = self.page.locator('.se-flyout[aria-label="Containers"]')
        self.assertTrue(flyout.is_hidden())
        self.assertEqual(tab.get_attribute("aria-expanded"), "false")
        for name in ("Grid container", "Shadowbox"):
            self.assertEqual(self.page.locator(".se-add-panel").get_by_role("button", name=name, exact=True).count(), 0)
        tab.click()
        self.assertTrue(flyout.is_visible())
        self.assertEqual(flyout.locator("button").all_text_contents(), ["Grid container", "Shadowbox"])
        self.assertLessEqual(flyout.bounding_box()["x"] + flyout.bounding_box()["width"],
                             self.page.locator(".se-sidebar").bounding_box()["x"])
        content_tab.click()
        self.assertTrue(flyout.is_hidden())
        self.assertEqual(tab.get_attribute("aria-expanded"), "false")

        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Grid container").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'container-flyout-test-zone'")
        zone = self.page.locator("#container-flyout-test-zone")
        # Drop near the bottom so overflowing content from a neighbour above cannot intercept the drop.
        target = {"x": 20, "y": zone.bounding_box()["height"] - 20}
        for name in ("Shadowbox", "Grid container"):
            self.button(name).drag_to(zone, target_position=target)
            self.assertEqual(self.page.locator(".se-selection").text_content(), name)
            self.assertEqual(zone.locator(":scope > [data-layout='grid']").count(), 1)
            self.button("Undo").click()
            self.assertEqual(zone.locator(":scope > [data-layout='grid']").count(), 0)

    def test_nested_grid_fills_shadowbox_cells_before_and_after_adding_content(self):
        host = self.stats_grid_host(width=140, columns=3, rows=4)
        self.page.get_by_label("Title", exact=True).fill("Nested grid")
        self.page.get_by_label("Title", exact=True).press("Tab")
        self.button("Grid container").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'nested-grid'")
        grid = self.page.locator("#nested-grid")
        for label, value in (("Width", 2), ("Height", 3)):
            self.page.get_by_label(label, exact=True).fill(str(value))
            self.page.get_by_label(label, exact=True).dispatch_event("change")

        def verify_area():
            area = grid.evaluate("el => SheetLayout.area(el.parentElement, SheetLayout.place(el))")
            bounds = grid.bounding_box()
            self.assertAlmostEqual(bounds["x"], area["left"], delta=0.5)
            self.assertAlmostEqual(bounds["y"], area["top"], delta=0.5)
            self.assertAlmostEqual(bounds["width"], area["width"], delta=0.5)
            self.assertAlmostEqual(bounds["height"], area["height"], delta=0.5)

        verify_area()
        self.button("Stacked box").click()
        self.assertEqual(grid.locator(":scope > .textbox_stacked_lone").count(), 1)
        verify_area()
        self.button("Undo").click()
        verify_area()
        self.button("Redo").click()
        verify_area()
        self.button("Preview sheet").click()
        for medium in ("screen", "print"):
            self.page.emulate_media(media=medium)
            verify_area()
        self.page.emulate_media(media="screen")
        self.edit()
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        verify_area()

    def test_feature_flyout_variants_start_empty_and_can_be_edited(self):
        self.open(Path("index.html"))
        self.edit()
        tab = self.page.locator(".se-tab", has_text="Feature box")
        flyout = self.page.locator('.se-flyout[aria-label="Feature box"]')
        variants = [("Stacked box", ""), ("Standalone box", "textbox_stacked_lone"),
                    ("Fancy standalone box", "textbox_big")]
        self.assertTrue(flyout.is_hidden())
        tab.click()
        self.assertEqual(flyout.locator("button").all_text_contents(), [name for name, _ in variants])
        self.page.locator(".se-tab", has_text="Containers").click()
        self.assertTrue(flyout.is_hidden())
        self.assertEqual(tab.get_attribute("aria-expanded"), "false")
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'feature-variant-host'")
        host = self.page.locator("#feature-variant-host")
        self.free_rows()
        for method in ("click", "drag"):
            for name, expected_type in variants:
                with self.subTest(method=method, variant=name):
                    host.dispatch_event("click")
                    button = self.button(name)
                    if method == "click":
                        button.click()
                    else:
                        button.drag_to(host, target_position={"x": 20, "y": 20})
                    feature = host.locator(":scope > :is(.textbox_stacked_lone,.textbox_big)")
                    self.assertEqual(self.page.locator(".se-selection").text_content(), name)
                    self.assertEqual(self.page.get_by_label("Type", exact=True).input_value(), expected_type)
                    self.assertEqual(self.page.get_by_label("Title", exact=True).input_value(), "")
                    self.assertEqual(feature.locator(":scope > .boxLabelInside b").text_content(), "")
                    self.assertEqual(feature.locator(":scope > .boxLabelInside hr").count(), 1)
                    self.assertEqual(feature.locator(":scope > .text").text_content(), "")
                    self.assertGreater(feature.locator(":scope > .text").bounding_box()["height"], 0)
                    self.write_feature_text("Written feature")
                    self.page.get_by_label("Title", exact=True).fill("Written title")
                    self.page.get_by_label("Title", exact=True).press("Tab")
                    self.assertEqual(feature.locator(":scope > .boxLabelInside b").text_content(), "Written title")
                    self.assertEqual(feature.locator(":scope > .text").text_content(), "Written feature")
                    self.page.get_by_label("Title", exact=True).fill("")
                    self.page.get_by_label("Title", exact=True).press("Tab")
                    self.assertEqual(feature.locator(":scope > .boxLabelInside").count(), 0)
                    self.button("Remove").click()

    def test_feature_title_inline_editing_preserves_horizontal_rule(self):
        for name in ("Stacked box", "Standalone box", "Fancy standalone box"):
            with self.subTest(variant=name):
                self.open(Path("index.html"))
                self.edit()
                self.page.locator(".page_cutout").first.dispatch_event("click")
                self.button(name).click()
                self.page.locator(".se-selected").evaluate("el => el.id = 'inline-title-feature'")
                feature = self.page.locator("#inline-title-feature")
                title = feature.locator(":scope > .boxLabelInside")
                rule = title.locator(":scope > hr")
                self.assertEqual(title.locator(":scope > b").text_content(), "")
                self.assertGreater(rule.bounding_box()["width"], 0)
                title.locator(":scope > b").dblclick()
                self.assertEqual(self.page.locator("[data-se-text]").evaluate("el => el.tagName"), "B")
                self.page.locator("[data-se-text]").fill("First title")
                self.page.locator(".se-selection").click()
                self.assertEqual(title.locator(":scope > b").text_content(), "First title")
                self.assertEqual(rule.count(), 1)
                title.dblclick()
                self.page.locator("[data-se-text]").press("Control+A")
                self.page.keyboard.insert_text("Replacement title")
                self.page.locator(".se-selection").click()
                self.assertEqual(title.locator(":scope > b").text_content(), "Replacement title")
                self.assertEqual(rule.count(), 1)
                self.assertEqual(self.page.get_by_label("Title", exact=True).input_value(), "Replacement title")
                title.dblclick()
                self.page.locator("[data-se-text]").fill("")
                self.page.locator(".se-selection").click()
                self.assertEqual(title.locator(":scope > b").text_content(), "")
                self.assertEqual(rule.count(), 1)
                self.button("Undo").click()
                self.assertEqual(title.locator(":scope > b").text_content(), "Replacement title")
                self.assertEqual(rule.count(), 1)
                self.button("Redo").click()
                self.assertEqual(title.locator(":scope > b").text_content(), "")
                self.assertEqual(rule.count(), 1)
                self.button("Undo").click()
                path = self.download()
                self.page.goto(path.as_uri())
                self.page.wait_for_selector("#sheet-editor")
                self.assertEqual(title.locator(":scope > b").text_content(), "Replacement title")
                self.assertEqual(rule.count(), 1)
                self.assertEqual(feature.locator(":scope > .text").text_content(), "")

    def test_unwrapped_legacy_feature_title_editing_keeps_rule_and_body(self):
        self.open(Path("index.html"))
        self.edit()
        feature = self.page.locator(".textbox_stacked_top").first
        feature.evaluate("""el => {
            const title = el.querySelector('.boxLabelInside');
            const legacy = document.createElement('boxlabel-inside');
            legacy.innerHTML = title.innerHTML;
            title.replaceWith(legacy);
        }""")
        title = feature.locator(":scope > boxlabel-inside")
        self.assertEqual(title.locator(":scope > b, :scope > strong").count(), 0)
        body = feature.locator(":scope > .text").inner_html()
        title.dblclick()
        self.page.locator("[data-se-text]").fill("Edited legacy title")
        self.page.locator(".se-selection").click()
        self.assertEqual(title.locator(":scope > b").text_content(), "Edited legacy title")
        self.assertEqual(title.locator(":scope > hr").count(), 1)
        self.assertEqual(feature.locator(":scope > .text").inner_html(), body)

    def test_feature_quick_pick_types_survive_stacking_and_save(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'quick-pick-host'")
        host = self.page.locator("#quick-pick-host")
        self.free_rows()
        self.button("Stacked box").click()
        self.button("Stacked box").click()
        self.assertEqual(host.locator(":scope > div").evaluate_all("boxes => boxes.map(box => box.classList[0])"),
                         ["textbox_stacked_top", "textbox_stacked_bottom"])
        self.button("Standalone box").click()
        self.button("Duplicate").click()
        self.button("Down").click()
        self.button("Fancy standalone box").click()
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        host = self.page.locator("#quick-pick-host")
        self.assertEqual(host.locator(":scope > [data-feature-position='textbox_stacked_lone']").count(), 2)
        self.assertEqual(host.locator(":scope > .textbox_big").count(), 1)
        for feature in host.locator(":scope > div").all():
            feature.dispatch_event("click")
            expected = ("Fancy standalone box" if feature.evaluate("el => el.matches('.textbox_big')") else
                        "Standalone box" if feature.get_attribute("data-feature-position") else "Stacked box")
            self.assertEqual(self.page.locator(".se-selection").text_content(), expected)
            self.assertEqual(self.page.get_by_label("Title", exact=True).input_value(), "")
            self.assertEqual(feature.locator(":scope > .text").text_content(), "")

    def test_stacked_grid_borders_follow_position_when_added_above(self):
        for method in ("click", "drag"):
            with self.subTest(method=method):
                self.open(Path("index.html"))
                self.edit()
                self.page.locator(".page_cutout").first.dispatch_event("click")
                self.button("Shadowbox").click()
                self.page.locator(".se-selected").evaluate("el => el.id = 'grid-stack-host'")
                host = self.page.locator("#grid-stack-host")
                self.page.get_by_label("Rows", exact=True).fill("4")
                self.page.get_by_label("Rows", exact=True).dispatch_event("change")
                self.button("Stacked box").click()
                self.page.locator(".se-selected").evaluate("el => el.id = 'grid-stack-lower'")
                lower = self.page.locator("#grid-stack-lower")
                self.page.get_by_label("R. Span", exact=True).fill("1")
                self.page.get_by_label("R. Span", exact=True).dispatch_event("change")
                self.page.get_by_label("Row", exact=True).fill("3")
                self.page.get_by_label("Row", exact=True).dispatch_event("change")
                if method == "click":
                    self.button("Stacked box").click()
                else:
                    lines = host.evaluate("el => SheetLayout.lines(el, 'y')")
                    self.button("Stacked box").drag_to(host, target_position={
                        "x": host.bounding_box()["width"] / 2,
                        "y": (lines[0] + lines[1]) / 2 - host.bounding_box()["y"]
                    })
                self.page.locator(".se-selected").evaluate("el => el.id = 'grid-stack-upper'")
                upper = self.page.locator("#grid-stack-upper")
                self.assertEqual(host.locator(":scope > div").evaluate_all("boxes => boxes.map(box => box.id)"),
                                 ["grid-stack-lower", "grid-stack-upper"])
                self.assertEqual(upper.evaluate("el => SheetLayout.place(el).y"), 1)
                self.assertEqual(lower.evaluate("el => SheetLayout.place(el).y"), 3)
                for medium in ("screen", "print"):
                    self.page.emulate_media(media=medium)
                    self.assertLess(upper.bounding_box()["y"], lower.bounding_box()["y"])
                    self.assertIn("stackedbox_top.png", upper.evaluate("el => getComputedStyle(el).borderImageSource"))
                    self.assertIn("stackedbox_bottom.png", lower.evaluate("el => getComputedStyle(el).borderImageSource"))
                self.page.emulate_media(media="screen")
                path = self.download()
                self.page.goto(path.as_uri())
                self.page.wait_for_selector("#sheet-editor")
                self.assertIn("stackedbox_top.png", upper.evaluate("el => getComputedStyle(el).borderImageSource"))
                self.assertIn("stackedbox_bottom.png", lower.evaluate("el => getComputedStyle(el).borderImageSource"))

    def test_adding_rows_appends_empty_rows_at_bottom(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'append-rows-host'")
        host = self.page.locator("#append-rows-host")
        self.page.get_by_label("Rows", exact=True).fill("2")
        self.page.get_by_label("Rows", exact=True).dispatch_event("change")
        for row in (1, 2):
            self.button("Stacked box").click()
            self.page.get_by_label("R. Span", exact=True).fill("1")
            self.page.get_by_label("R. Span", exact=True).dispatch_event("change")
            self.page.get_by_label("Row", exact=True).fill(str(row))
            self.page.get_by_label("Row", exact=True).dispatch_event("change")
        snapshot = "el => SheetLayout.items(el).map(c => [SheetLayout.place(c), SheetLayout.extent(c)])"
        before = host.evaluate(snapshot)
        host.dispatch_event("click")
        self.page.get_by_label("Rows", exact=True).fill("4")
        self.page.get_by_label("Rows", exact=True).dispatch_event("change")
        self.assertEqual(host.evaluate("el => SheetLayout.size(el).rows"), 4)
        self.assertEqual(host.evaluate(snapshot), before)
        self.assertTrue(host.evaluate("""el => SheetLayout.items(el).every(c => {
            const p = SheetLayout.place(c); return p.y + p.h - 1 <= 2; })"""))

    def test_dropping_on_lines_or_occupied_cells_inserts_rows_and_columns(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'insert-host'")
        host = self.page.locator("#insert-host")
        self.page.get_by_label("Rows", exact=True).fill("2")
        self.page.get_by_label("Rows", exact=True).dispatch_event("change")
        for row, name in ((1, "insert-upper"), (2, "insert-lower")):
            self.button("Stacked box").click()
            self.page.locator(".se-selected").evaluate("(el, id) => el.id = id", name)
            self.page.get_by_label("R. Span", exact=True).fill("1")
            self.page.get_by_label("R. Span", exact=True).dispatch_event("change")
            self.page.get_by_label("Row", exact=True).fill(str(row))
            self.page.get_by_label("Row", exact=True).dispatch_event("change")
        place = "el => SheetLayout.place(el)"
        upper, lower = self.page.locator("#insert-upper"), self.page.locator("#insert-lower")

        def drop_at(x, y):
            box = host.bounding_box()
            self.button("Stacked box").drag_to(host, target_position={"x": x - box["x"], "y": y - box["y"]})
            return self.page.locator(".se-selected")

        # On the line between the two rows: a new row 2 in between.
        xs, ys = host.evaluate("el => SheetLayout.lines(el, 'x')"), host.evaluate("el => SheetLayout.lines(el, 'y')")
        added = drop_at((xs[0] + xs[1]) / 2, ys[1])
        self.assertEqual(host.evaluate("el => SheetLayout.size(el)"), {"cols": 1, "rows": 3})
        self.assertEqual(added.evaluate(place)["y"], 2)
        self.assertEqual(upper.evaluate(place)["y"], 1)
        self.assertEqual(lower.evaluate(place)["y"], 3)

        # Onto the upper part of an occupied cell: a new row above it.
        xs, ys = host.evaluate("el => SheetLayout.lines(el, 'x')"), host.evaluate("el => SheetLayout.lines(el, 'y')")
        added = drop_at((xs[0] + xs[1]) / 2, ys[0] + (ys[1] - ys[0]) * 0.3)
        self.assertEqual(host.evaluate("el => SheetLayout.size(el).rows"), 4)
        self.assertEqual(added.evaluate(place)["y"], 1)
        self.assertEqual(upper.evaluate(place)["y"], 2)

        # On the right edge: a new column to the right, the other blocks keep their cells.
        xs, ys = host.evaluate("el => SheetLayout.lines(el, 'x')"), host.evaluate("el => SheetLayout.lines(el, 'y')")
        added = drop_at(xs[-1] - 2, (ys[2] + ys[3]) / 2)
        self.assertEqual(host.evaluate("el => SheetLayout.size(el)"), {"cols": 2, "rows": 4})
        self.assertEqual(added.evaluate(place), {"x": 2, "y": 3, "w": 1, "h": 1})
        self.assertEqual(upper.evaluate(place), {"x": 1, "y": 2, "w": 1, "h": 1})

        self.button("Undo").click()
        self.assertEqual(host.evaluate("el => SheetLayout.size(el)"), {"cols": 1, "rows": 4})
        self.assertEqual(host.locator(":scope > .textbox_stacked_top, :scope > .textbox_stacked_middle, "
                                      ":scope > .textbox_stacked_bottom, :scope > .textbox_stacked_lone").count(), 4)

    def test_full_container_adds_rows_and_grows_in_its_parent_only_to_avoid_overflow(self):
        overflow = ("el => Math.max(...[...el.children].map(c => c.getBoundingClientRect().bottom))"
                    " - el.getBoundingClientRect().bottom")
        # (root rows, host row, host span, blockers): roomy cells never grow; cramped ones grow down, else up.
        for rows, start, span, blockers in ((4, 1, 1, ()), (40, 1, 1, ()), (40, 40, 1, ()), (40, 20, 1, (19, 21))):
            with self.subTest(rows=rows, start=start, blockers=blockers):
                self.open(Path("index.html"))
                self.edit()
                root = self.page.locator(".page_cutout").first
                root.evaluate(f"el => {{ el.replaceChildren(); SheetLayout.setSize(el, 'grid', 1, {rows}); }}")
                for row in blockers:
                    root.dispatch_event("click")
                    self.button("Shadowbox").click()
                    self.page.get_by_label("Row", exact=True).fill(str(row))
                    self.page.get_by_label("Row", exact=True).dispatch_event("change")
                root.dispatch_event("click")
                self.button("Shadowbox").click()
                self.page.locator(".se-selected").evaluate("el => el.id = 'growing-host'")
                host = self.page.locator("#growing-host")
                for label, value in (("Row", start), ("R. Span", span)):
                    self.page.get_by_label(label, exact=True).fill(str(value))
                    self.page.get_by_label(label, exact=True).dispatch_event("change")
                before = host.evaluate("el => SheetLayout.place(el)")
                self.button("Stacked box").click()
                middle = host.evaluate("el => SheetLayout.place(el)")
                self.button("Stacked box").click()
                self.assertEqual(host.evaluate("el => SheetLayout.size(el).rows"), 2)
                self.assertEqual(host.locator(":scope > div").evaluate_all(
                    "boxes => boxes.map(box => SheetLayout.place(box).y)"), [1, 2])
                after = host.evaluate("el => SheetLayout.place(el)")
                if rows == 4 or blockers:
                    self.assertEqual(after, before)
                else:
                    self.assertGreater(after["h"], 1)
                    self.assertLessEqual(host.evaluate(overflow), 1)
                    if start == 1:
                        self.assertEqual(after["y"], 1)
                    else:
                        self.assertEqual(after["y"] + after["h"] - 1, 40)
                self.button("Undo").click()
                self.assertEqual(host.evaluate("el => SheetLayout.size(el).rows"), 1)
                self.assertEqual(host.evaluate("el => SheetLayout.place(el)"), middle)

    def test_stacked_grid_borders_update_after_moving_above(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'moving-stack-host'")
        host = self.page.locator("#moving-stack-host")
        self.page.get_by_label("Rows", exact=True).fill("4")
        self.page.get_by_label("Rows", exact=True).dispatch_event("change")
        self.button("Stacked box").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'moving-stack-first'")
        first = self.page.locator("#moving-stack-first")
        self.page.get_by_label("R. Span", exact=True).fill("1")
        self.page.get_by_label("R. Span", exact=True).dispatch_event("change")
        self.page.get_by_label("Row", exact=True).fill("3")
        self.page.get_by_label("Row", exact=True).dispatch_event("change")
        self.button("Stacked box").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'moving-stack-second'")
        second = self.page.locator("#moving-stack-second")
        self.page.get_by_label("R. Span", exact=True).fill("1")
        self.page.get_by_label("R. Span", exact=True).dispatch_event("change")
        self.page.get_by_label("Row", exact=True).fill("2")
        self.page.get_by_label("Row", exact=True).dispatch_event("change")
        first.dispatch_event("click")
        lines = host.evaluate("el => SheetLayout.lines(el, 'y')")
        self.page.locator(".se-handle").drag_to(host, target_position={
            "x": host.bounding_box()["width"] / 2,
            "y": (lines[0] + lines[1]) / 2 - host.bounding_box()["y"]
        })
        self.assertEqual(first.evaluate("el => SheetLayout.place(el).y"), 1)
        self.assertIn("stackedbox_top.png", first.evaluate("el => getComputedStyle(el).borderImageSource"))
        self.assertIn("stackedbox_bottom.png", second.evaluate("el => getComputedStyle(el).borderImageSource"))
        self.button("Undo").click()
        self.assertIn("stackedbox_bottom.png", first.evaluate("el => getComputedStyle(el).borderImageSource"))
        self.button("Redo").click()
        self.assertIn("stackedbox_top.png", first.evaluate("el => getComputedStyle(el).borderImageSource"))
        first.dispatch_event("click")
        self.page.get_by_label("Row", exact=True).fill("3")
        self.page.get_by_label("Row", exact=True).dispatch_event("change")
        self.assertIn("stackedbox_bottom.png", first.evaluate("el => getComputedStyle(el).borderImageSource"))
        self.page.get_by_label("Row", exact=True).fill("1")
        self.page.get_by_label("Row", exact=True).dispatch_event("change")
        self.assertIn("stackedbox_top.png", first.evaluate("el => getComputedStyle(el).borderImageSource"))

    def test_automatic_boxes_respect_explicit_top_and_bottom_edges(self):
        for position in ("top", "bottom"):
            for count in (1, 2):
                with self.subTest(position=position, automatic_boxes=count):
                    self.open(Path("index.html"))
                    self.edit()
                    self.page.locator(".page_cutout").first.dispatch_event("click")
                    self.button("Shadowbox").click()
                    self.page.locator(".se-selected").evaluate("el => el.id = 'closed-edge-host'")
                    host = self.page.locator("#closed-edge-host")
                    self.free_rows()
                    self.button("Stacked box").click()
                    self.page.locator(".se-selected").evaluate("el => el.id = 'closed-edge-box'")
                    edge = self.page.locator("#closed-edge-box")
                    self.page.get_by_label("Type", exact=True).select_option(f"textbox_stacked_{position}")
                    if position == "top":
                        self.page.get_by_label("Row", exact=True).fill(str(count + 1))
                        self.page.get_by_label("Row", exact=True).dispatch_event("change")
                    for _ in range(count):
                        self.button("Stacked box").click()
                    automatic_styles = ["lone"] if count == 1 else ["top", "bottom"]
                    expected = (automatic_styles + ["top"] if position == "top" else
                                ["bottom"] + automatic_styles)
                    boxes = host.locator(":scope > div")
                    sources = "boxes => boxes.sort((a, b) => SheetLayout.place(a).y - SheetLayout.place(b).y).map(box => getComputedStyle(box).borderImageSource)"
                    for source, style in zip(boxes.evaluate_all(sources), expected):
                        self.assertIn(f"stackedbox_{style}.png", source)
                    edge.dispatch_event("click")
                    self.page.get_by_label("Type", exact=True).select_option("textbox_stacked_middle")
                    automatic_edge = host.locator(":scope > div:not(#closed-edge-box)").nth(count - 1 if position == "top" else 0)
                    joined_style = ("top" if count == 1 else "middle") if position == "top" else (
                        "bottom" if count == 1 else "middle")
                    self.assertIn(f"stackedbox_{joined_style}.png",
                                  automatic_edge.evaluate("el => getComputedStyle(el).borderImageSource"))
                    self.button("Undo").click()
                    for source, style in zip(boxes.evaluate_all(sources), expected):
                        self.assertIn(f"stackedbox_{style}.png", source)
                    path = self.download()
                    self.page.goto(path.as_uri())
                    self.page.wait_for_selector("#sheet-editor")
                    for source, style in zip(boxes.evaluate_all(sources), expected):
                        self.assertIn(f"stackedbox_{style}.png", source)

    def test_standalone_boxes_break_automatic_stacks(self):
        self.open(Path("index.html"))
        self.edit()
        classes = "boxes => boxes.map(box => [...box.classList].find(cls => cls.startsWith('textbox_stacked_')))"
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'separate-stacks-host'")
        host = self.page.locator("#separate-stacks-host")
        self.free_rows()
        self.button("Stacked box").click()
        self.button("Standalone box").click()
        self.assertEqual(host.locator(":scope > div").evaluate_all(classes),
                         ["textbox_stacked_lone", "textbox_stacked_lone"])
        self.button("Stacked box").click()
        boxes = host.locator(":scope > div")
        self.assertEqual(boxes.evaluate_all(classes),
                         ["textbox_stacked_lone"] * 3)
        boxes.nth(1).dispatch_event("click")
        for position, expected in (
                ("textbox_stacked_top", ["textbox_stacked_lone", "textbox_stacked_top", "textbox_stacked_bottom"]),
                ("textbox_stacked_middle", ["textbox_stacked_top", "textbox_stacked_middle", "textbox_stacked_bottom"]),
                ("textbox_stacked_bottom", ["textbox_stacked_top", "textbox_stacked_bottom", "textbox_stacked_lone"])):
            with self.subTest(position=position):
                self.page.get_by_label("Type", exact=True).select_option(position)
                self.assertEqual(boxes.evaluate_all(classes), expected)
        self.page.get_by_label("Type", exact=True).select_option("textbox_stacked_lone")
        self.assertEqual(boxes.evaluate_all(classes),
                         ["textbox_stacked_lone"] * 3)
        self.button("Remove").click()
        self.assertEqual(boxes.evaluate_all(classes),
                         ["textbox_stacked_top", "textbox_stacked_bottom"])
        self.button("Undo").click()
        self.assertEqual(boxes.evaluate_all(classes),
                         ["textbox_stacked_lone"] * 3)
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(boxes.evaluate_all(classes),
                         ["textbox_stacked_lone"] * 3)
        self.assertEqual(boxes.nth(1).get_attribute("data-feature-position"), "textbox_stacked_lone")
        self.assertIsNone(boxes.nth(0).get_attribute("data-feature-position"))
        self.assertIsNone(boxes.nth(2).get_attribute("data-feature-position"))

    def test_stat_block_keeps_fixed_dimensions_in_grid_and_free_rows(self):
        host = self.stats_grid_host(width=140, columns=2)
        self.button("Stat block").click()
        stat = host.locator(":scope > .statbox")
        self.page.get_by_label("Stat", exact=True).select_option("wisdom")
        self.button("Skill list").click()
        self.button("Saving throws").click()
        stat.dispatch_event("click")

        def verify_size_and_controls():
            self.assertEqual(self.page.locator(".se-edge:visible").count(), 4)
            self.assertTrue(self.page.locator(".se-handle").is_visible())
            self.assertEqual(self.page.get_by_label("Width", exact=True).count(), 0)
            self.assertEqual(self.page.get_by_label("Height", exact=True).count(), 0)
            self.assertEqual(self.page.get_by_label("Column", exact=True).count(), 1)
            self.assertEqual(self.page.get_by_label("Row", exact=True).count(), 1)
            self.assertEqual(self.page.get_by_label("C. Span", exact=True).count(), 1)
            self.assertEqual(self.page.get_by_label("R. Span", exact=True).count(), 1)
            for medium in ("screen", "print"):
                self.page.emulate_media(media=medium)
                bounds = stat.bounding_box()
                self.assertAlmostEqual(bounds["width"], 60 * 96 / 25.4, delta=0.5)
                self.assertAlmostEqual(bounds["height"], 24 * 96 / 25.4, delta=0.5)
            self.page.emulate_media(media="screen")
            bounds = stat.bounding_box()
            rows = stat.locator("dl > dt")
            self.assertEqual(rows.count(), 6)
            self.assertLessEqual(rows.last.bounding_box()["y"] + rows.last.bounding_box()["height"],
                                 bounds["y"] + bounds["height"] + 0.5)

        verify_size_and_controls()
        self.page.get_by_label("Column", exact=True).fill("2")
        self.page.get_by_label("Column", exact=True).dispatch_event("change")
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el).x"), 2)
        verify_size_and_controls()
        host.dispatch_event("click")
        self.page.get_by_label("Layout mode", exact=True).select_option("rows")
        stat.dispatch_event("click")
        verify_size_and_controls()
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        stat.dispatch_event("click")
        verify_size_and_controls()

    def test_stat_grid_divisions_recalculate_minimum_footprint(self):
        host = self.stats_grid_host(width=180, columns=1, rows=1)
        self.button("Stat block").click()
        stat = host.locator(":scope > .statbox")
        for columns, rows, w, h in ((2, 4, 1, 1), (4, 8, 2, 2), (2, 4, 1, 1)):
            with self.subTest(columns=columns, rows=rows):
                host.dispatch_event("click")
                for label, value in (("Columns", columns), ("Rows", rows)):
                    self.page.get_by_label(label, exact=True).fill(str(value))
                    self.page.get_by_label(label, exact=True).dispatch_event("change")
                self.assertEqual(stat.evaluate("el => SheetLayout.place(el)"),
                                 {"x": 1, "y": 1, "w": w, "h": h})
        stat.dispatch_event("click")
        self.page.get_by_label("Alignment", exact=True).select_option("bottom-right")
        for label, value in (("C. Span", 2), ("R. Span", 3)):
            self.page.get_by_label(label, exact=True).fill(str(value))
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        host.dispatch_event("click")
        for label, value in (("Columns", 4), ("Rows", 8)):
            self.page.get_by_label(label, exact=True).fill(str(value))
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        # Added rows are empty at the bottom; the enlarged row span is kept as-is.
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el)"), {"x": 1, "y": 1, "w": 4, "h": 3})
        self.assertEqual(stat.get_attribute("data-align"), "bottom-right")

    def test_stat_grid_drops_reserve_minimum_cells_and_default_to_center(self):
        for width, columns, span, side in ((100, 3, 2, "left"), (100, 3, 2, "right"),
                                           (140, 2, 1, "left"), (140, 2, 1, "right")):
            with self.subTest(width=width, columns=columns, side=side):
                host = self.stats_grid_host(width=width, columns=columns)
                xs = host.evaluate("el => SheetLayout.lines(el, 'x')")
                ys = host.evaluate("el => SheetLayout.lines(el, 'y')")
                bounds = host.bounding_box()
                x = xs[0] + 5 if side == "left" else xs[-1] - 5
                self.button("Stat block").drag_to(host, target_position={
                    "x": x - bounds["x"], "y": (ys[0] + ys[1]) / 2 - bounds["y"]
                })
                stat = host.locator(":scope > .statbox")
                self.assertEqual(stat.count(), 1)
                self.assertEqual(stat.evaluate("el => SheetLayout.place(el)"),
                                 {"x": 1 if side == "left" else columns - span + 1, "y": 1, "w": span, "h": 1})
                self.assertEqual(self.page.get_by_label("Alignment", exact=True).input_value(), "center")
                for medium in ("screen", "print"):
                    self.page.emulate_media(media=medium)
                    area = stat.evaluate("el => SheetLayout.area(el.parentElement, SheetLayout.place(el))")
                    drawing = stat.bounding_box()
                    self.assertGreaterEqual(drawing["x"], area["left"] - 0.5)
                    self.assertLessEqual(drawing["x"] + drawing["width"], area["right"] + 0.5)
                    self.assertAlmostEqual(drawing["x"], area["left"] + (area["width"] - drawing["width"]) / 2,
                                           delta=0.5)
                    self.assertAlmostEqual(drawing["y"], area["top"] + (area["height"] - drawing["height"]) / 2,
                                           delta=0.5)
                    self.assertAlmostEqual(drawing["width"], 60 * 96 / 25.4, delta=0.5)
                    self.assertAlmostEqual(drawing["height"], 24 * 96 / 25.4, delta=0.5)
                self.page.emulate_media(media="screen")

    def test_stat_grid_footprint_dragging_and_all_alignment_positions(self):
        host = self.stats_grid_host()
        self.button("Stat block").click()
        stat = host.locator(":scope > .statbox")
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el).w"), 2)
        self.assertEqual(stat.get_attribute("data-align"), "center")
        self.page.get_by_label("Alignment", exact=True).select_option("bottom-right")
        edge = self.page.locator(".se-edge-e").bounding_box()
        xs = host.evaluate("el => SheetLayout.lines(el, 'x')")
        self.page.mouse.move(edge["x"] + 4, edge["y"] + edge["height"] / 2)
        self.page.mouse.down()
        self.page.mouse.move(xs[3] - 2, edge["y"] + edge["height"] / 2, steps=5)
        self.page.mouse.up()
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el).w"), 3)
        self.assertEqual(stat.get_attribute("data-align"), "bottom-right")
        edge = self.page.locator(".se-edge-s").bounding_box()
        ys = host.evaluate("el => SheetLayout.lines(el, 'y')")
        self.page.mouse.move(edge["x"] + edge["width"] / 2, edge["y"] + 4)
        self.page.mouse.down()
        self.page.mouse.move(edge["x"] + edge["width"] / 2, ys[3] - 2, steps=5)
        self.page.mouse.up()
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el).h"), 3)
        self.assertEqual(stat.get_attribute("data-align"), "bottom-right")
        for alignment in ("center", "top-left", "top", "top-right", "left", "right",
                          "bottom-left", "bottom", "bottom-right"):
            with self.subTest(alignment=alignment):
                self.page.get_by_label("Alignment", exact=True).select_option(alignment)
                for medium in ("screen", "print"):
                    self.page.emulate_media(media=medium)
                    area = stat.evaluate("el => SheetLayout.area(el.parentElement, SheetLayout.place(el))")
                    drawing = stat.bounding_box()
                    x = (area["left"] if "left" in alignment else area["right"] - drawing["width"]
                         if "right" in alignment else area["left"] + (area["width"] - drawing["width"]) / 2)
                    y = (area["top"] if "top" in alignment else area["bottom"] - drawing["height"]
                         if "bottom" in alignment else area["top"] + (area["height"] - drawing["height"]) / 2)
                    self.assertAlmostEqual(drawing["x"], x, delta=0.5)
                    self.assertAlmostEqual(drawing["y"], y, delta=0.5)
                    self.assertAlmostEqual(drawing["width"], 60 * 96 / 25.4, delta=0.5)
                    self.assertAlmostEqual(drawing["height"], 24 * 96 / 25.4, delta=0.5)
                self.page.emulate_media(media="screen")
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        stat.dispatch_event("click")
        self.assertEqual(self.page.get_by_label("C. Span", exact=True).input_value(), "3")
        self.assertEqual(self.page.get_by_label("R. Span", exact=True).input_value(), "3")
        self.assertEqual(self.page.get_by_label("Alignment", exact=True).input_value(), "bottom-right")
        self.page.get_by_label("C. Span", exact=True).fill("1")
        self.page.get_by_label("C. Span", exact=True).dispatch_event("change")
        self.assertIn("60 mm wide and 24 mm high", self.page.locator(".se-status").text_content())
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el).w"), 3)
        self.page.get_by_label("C. Span", exact=True).fill("2")
        self.page.get_by_label("C. Span", exact=True).dispatch_event("change")
        self.assertEqual(stat.get_attribute("data-align"), "bottom-right")
        self.page.get_by_label("R. Span", exact=True).fill("2")
        self.page.get_by_label("R. Span", exact=True).dispatch_event("change")
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el).h"), 2)
        self.assertEqual(stat.get_attribute("data-align"), "bottom-right")
        self.button("Undo").click()
        self.button("Undo").click()
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el)"), {"x": 1, "y": 1, "w": 3, "h": 3})
        self.assertEqual(stat.get_attribute("data-align"), "bottom-right")

    def test_stat_grid_reserves_rows_when_cells_are_short(self):
        host = self.stats_grid_host(height=100, rows=8)
        xs = host.evaluate("el => SheetLayout.lines(el, 'x')")
        ys = host.evaluate("el => SheetLayout.lines(el, 'y')")
        bounds = host.bounding_box()
        self.button("Stat block").drag_to(host, target_position={
            "x": xs[0] + 5 - bounds["x"], "y": ys[-1] - 5 - bounds["y"]
        })
        stat = host.locator(":scope > .statbox")
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el)"), {"x": 1, "y": 6, "w": 2, "h": 3})
        area = stat.evaluate("el => SheetLayout.area(el.parentElement, SheetLayout.place(el))")
        drawing = stat.bounding_box()
        self.assertGreaterEqual(drawing["y"], area["top"] - 0.5)
        self.assertLessEqual(drawing["y"] + drawing["height"], area["bottom"] + 0.5)

    def test_stat_grid_rejects_small_parents_and_partial_free_areas(self):
        for width, height in ((50, 120), (100, 15)):
            with self.subTest(width=width, height=height):
                host = self.stats_grid_host(width=width, height=height)
                self.button("Stat block").click()
                self.assertEqual(host.locator(".statbox").count(), 0)
                self.assertIn("60 mm wide and 24 mm high", self.page.locator(".se-status").text_content())
                self.button("Stat block").drag_to(host, target_position={
                    "x": host.bounding_box()["width"] / 2, "y": host.bounding_box()["height"] / 2
                })
                self.assertEqual(host.locator(".statbox").count(), 0)
                self.assertIn("60 mm wide and 24 mm high", self.page.locator(".se-status").text_content())
        host = self.stats_grid_host()
        self.small_box("Simple box").click()
        self.page.get_by_label("Column", exact=True).fill("2")
        self.page.get_by_label("Column", exact=True).dispatch_event("change")
        self.page.get_by_label("R. Span", exact=True).fill("4")
        self.page.get_by_label("R. Span", exact=True).dispatch_event("change")
        self.button("Stat block").click()
        self.assertEqual(host.locator(".statbox").count(), 0)
        self.assertIn("no free cell", self.page.locator(".se-status").text_content())

    def test_existing_stat_moves_to_right_without_losing_its_footprint(self):
        host = self.stats_grid_host()
        self.button("Stat block").click()
        stat = host.locator(":scope > .statbox")
        self.page.get_by_label("Alignment", exact=True).select_option("top-left")
        xs = host.evaluate("el => SheetLayout.lines(el, 'x')")
        ys = host.evaluate("el => SheetLayout.lines(el, 'y')")
        bounds = host.bounding_box()
        self.page.locator(".se-handle").drag_to(host, target_position={
            "x": xs[-1] - 5 - bounds["x"], "y": (ys[0] + ys[1]) / 2 - bounds["y"]
        })
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el)"), {"x": 2, "y": 1, "w": 2, "h": 1})
        self.assertEqual(stat.get_attribute("data-align"), "top-left")
        self.button("Undo").click()
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el).x"), 1)
        self.assertEqual(stat.get_attribute("data-align"), "top-left")
        self.button("Redo").click()
        self.assertEqual(stat.evaluate("el => SheetLayout.place(el).x"), 2)
        self.assertEqual(stat.get_attribute("data-align"), "top-left")

    def test_stat_grid_duplicate_preserves_alignment_and_single_cell_footprint(self):
        host = self.stats_grid_host(width=140, columns=2)
        self.button("Stat block").click()
        self.page.get_by_label("Alignment", exact=True).select_option("bottom-right")
        self.button("Duplicate").click()
        stats = host.locator(":scope > .statbox")
        self.assertEqual(stats.count(), 2)
        for index in range(2):
            self.assertEqual(stats.nth(index).evaluate("el => SheetLayout.place(el)"),
                             {"x": index + 1, "y": 1, "w": 1, "h": 1})
            self.assertEqual(stats.nth(index).get_attribute("data-align"), "bottom-right")
        host.dispatch_event("click")
        self.page.get_by_label("Columns", exact=True).fill("1")
        self.page.get_by_label("Columns", exact=True).dispatch_event("change")
        self.assertIn("overlap", self.page.locator(".se-status").text_content())
        self.assertEqual(host.evaluate("el => SheetLayout.size(el).cols"), 2)
        for index in range(2):
            self.assertEqual(stats.nth(index).evaluate("el => SheetLayout.place(el)"),
                             {"x": index + 1, "y": 1, "w": 1, "h": 1})
            self.assertEqual(stats.nth(index).get_attribute("data-align"), "bottom-right")

    def test_long_custom_stat_list_does_not_stretch_or_hide_entries(self):
        host = self.stats_host()
        self.button("Stat block").click()
        stat = host.locator(":scope > .statbox")
        self.button("Skill list").click()
        self.page.get_by_label("List mode", exact=True).select_option("custom")
        entries = [f"Custom skill {index}" for index in range(1, 13)]
        self.page.get_by_label("List entries", exact=True).fill("\n".join(entries))
        self.page.get_by_label("List entries", exact=True).press("Tab")
        rows = stat.locator(":scope > .skills > dt")
        self.assertEqual(rows.all_text_contents(), entries)
        for medium in ("screen", "print"):
            self.page.emulate_media(media=medium)
            self.assertAlmostEqual(stat.bounding_box()["height"], 24 * 96 / 25.4, delta=0.5)
            self.assertGreater(rows.last.bounding_box()["y"], stat.bounding_box()["y"] + stat.bounding_box()["height"])
            self.assertTrue(rows.last.is_visible())
        self.page.emulate_media(media="screen")

    def test_stat_flyout_adds_independent_lists_and_detects_each_stat(self):
        host = self.stats_host()
        tab = self.page.locator(".se-tab", has_text="Stats and skills")
        tab.click()
        flyout = self.page.locator('.se-flyout[aria-label="Stats and skills"]')
        self.assertEqual(flyout.locator("button").all_text_contents(), ["Stat block", "Skill list", "Saving throws"])
        self.button("Stat block").click()
        stat = host.locator(":scope > .statbox")
        self.assertEqual(stat.count(), 1)
        self.assertEqual(stat.locator("dl").count(), 0)
        self.assertEqual(stat.locator(":scope > .boxLabelInside").text_content(), "Strength")
        self.button("Skill list").click()
        self.assertEqual(stat.locator(":scope > .skills > dt").all_text_contents(), ["Athletics"])
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Skill list")
        self.button("Saving throws").click()
        self.assertEqual(stat.locator(":scope > .saving_throws > dt").all_text_contents(), ["Strength Saving Throw"])
        self.assertEqual(stat.locator(":scope > dl").evaluate_all("lists => lists.map(list => list.classList[0])"),
                         ["saving_throws", "skills"])
        expected = {
            "strength": ("Strength", ["Athletics"]),
            "dexterity": ("Dexterity", ["Acrobatics", "Sleight of Hand", "Stealth"]),
            "constitution": ("Constitution", []),
            "wisdom": ("Wisdom", ["Animal Handling", "Insight", "Medicine", "Perception", "Survival"]),
            "intelligence": ("Intelligence", ["Arcana", "History", "Investigation", "Nature", "Religion"]),
            "charisma": ("Charisma", ["Deception", "Intimidation", "Performance", "Persuasion"])
        }
        for value, (name, skills) in expected.items():
            with self.subTest(stat=value):
                stat.dispatch_event("click")
                self.page.get_by_label("Stat", exact=True).select_option(value)
                self.assertEqual(stat.locator(":scope > .boxLabelInside").text_content(), name)
                self.assertEqual(stat.locator(":scope > .skills > dt").all_text_contents(), skills)
                self.assertEqual(stat.locator(":scope > .saving_throws > dt").all_text_contents(), [f"{name} Saving Throw"])
        stat.locator(":scope > .skills > dt").first.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Skill list")
        self.button("Select parent").click()
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Stat block")
        stat.dispatch_event("click")
        self.page.get_by_label("Stat", exact=True).select_option("custom")
        self.page.get_by_label("Custom stat name", exact=True).fill("Luck")
        self.page.get_by_label("Custom stat name", exact=True).press("Tab")
        self.assertEqual(stat.locator(":scope > .skills > dt").count(), 0)
        self.assertEqual(stat.locator(":scope > .saving_throws > dt").all_text_contents(), ["Luck Saving Throw"])
        self.page.get_by_label("Custom stat name", exact=True).fill("")
        self.page.get_by_label("Custom stat name", exact=True).press("Tab")
        self.assertIn("Enter a custom stat name", self.page.locator(".se-status").text_content())
        self.assertEqual(stat.get_attribute("data-stat-name"), "Luck")

    def test_automatic_stat_lists_outside_stats_have_required_order(self):
        host = self.stats_host()
        self.button("Skill list").click()
        skills = host.locator(":scope > .skills")
        expected = ["Acrobatics", "Animal Handling", "Arcana", "Athletics", "Deception", "History",
                    "Insight", "Intimidation", "Investigation", "Medicine", "Nature", "Perception",
                    "Performance", "Persuasion", "Religion", "Sleight of Hand", "Stealth", "Survival"]
        self.assertEqual(skills.locator(":scope > dt").all_text_contents(), expected)
        self.button("Saving throws").click()
        saving = host.locator(":scope > .saving_throws")
        expected_saving = [f"{name} Saving Throw" for name in
                           ("Strength", "Dexterity", "Constitution", "Wisdom", "Intelligence", "Charisma")]
        self.assertEqual(saving.locator(":scope > dt").all_text_contents(), expected_saving)
        skills.locator("dt").first.dblclick()
        self.assertEqual(self.page.locator("[data-se-text]").count(), 0)
        self.assertIn("Custom mode", self.page.locator(".se-status").text_content())
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(skills.locator(":scope > dt").all_text_contents(), expected)
        self.assertEqual(saving.locator(":scope > dt").all_text_contents(), expected_saving)

    def test_stat_lists_move_independently_and_follow_their_new_parent(self):
        host = self.stats_host()
        self.button("Stat block").click()
        first = host.locator(":scope > .statbox").first
        first.evaluate("el => el.id = 'first-stat'")
        self.button("Skill list").click()
        self.button("Saving throws").click()
        host.dispatch_event("click")
        self.button("Stat block").click()
        second = host.locator(":scope > .statbox").last
        second.evaluate("el => el.id = 'second-stat'")
        self.page.get_by_label("Stat", exact=True).select_option("dexterity")
        skills = first.locator(":scope > .skills")
        skills.dispatch_event("click")
        self.page.locator(".se-handle").drag_to(second, target_position={"x": 90, "y": 25})
        self.assertEqual(first.locator(":scope > .skills").count(), 0)
        skills = second.locator(":scope > .skills")
        self.assertEqual(skills.locator("dt").all_text_contents(), ["Acrobatics", "Sleight of Hand", "Stealth"])
        first.locator(":scope > .saving_throws").dispatch_event("click")
        self.page.locator(".se-handle").drag_to(second, target_position={"x": 90, "y": 25})
        saving = second.locator(":scope > .saving_throws")
        self.assertEqual(saving.locator("dt").all_text_contents(), ["Dexterity Saving Throw"])
        self.assertEqual(second.locator(":scope > dl").evaluate_all("lists => lists.map(list => list.className.split(' ')[0])"),
                         ["saving_throws", "skills"])
        self.assertLessEqual(saving.bounding_box()["y"] + saving.bounding_box()["height"], skills.bounding_box()["y"] + 0.5)
        saving.dispatch_event("click")
        self.button("Duplicate").click()
        self.assertEqual(second.locator(":scope > .saving_throws").count(), 2)
        self.button("Remove").click()
        self.assertEqual(second.locator(":scope > .saving_throws").count(), 1)
        host.dispatch_event("click")
        self.button("Grid container").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'outside-stat-target'")
        outside = self.page.locator("#outside-stat-target")
        skills.dispatch_event("click")
        self.page.locator(".se-handle").drag_to(outside, target_position={"x": 20, "y": 20})
        standalone = outside.locator(":scope > .skills")
        self.assertEqual(standalone.locator("dt").count(), 18)
        self.button("Undo").click()
        self.assertEqual(second.locator(":scope > .skills > dt").all_text_contents(),
                         ["Acrobatics", "Sleight of Hand", "Stealth"])
        self.button("Redo").click()
        self.assertEqual(outside.locator(":scope > .skills > dt").count(), 18)
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(second.locator(":scope > .saving_throws > dt").all_text_contents(), ["Dexterity Saving Throw"])
        self.assertEqual(outside.locator(":scope > .skills > dt").count(), 18)

    def test_custom_stat_lists_preserve_entries_across_stat_changes(self):
        host = self.stats_host()
        self.button("Stat block").click()
        stat = host.locator(":scope > .statbox")
        self.button("Skill list").click()
        skills = stat.locator(":scope > .skills")
        self.page.get_by_label("List mode", exact=True).select_option("custom")
        self.page.get_by_label("List entries", exact=True).fill("Climbing\nNavigation")
        self.page.get_by_label("List entries", exact=True).press("Tab")
        self.button("Saving throws").click()
        saving = stat.locator(":scope > .saving_throws")
        self.page.get_by_label("List mode", exact=True).select_option("custom")
        self.page.get_by_label("List entries", exact=True).fill("Resilience\nResolve")
        self.page.get_by_label("List entries", exact=True).press("Tab")
        stat.dispatch_event("click")
        self.page.get_by_label("Stat", exact=True).select_option("wisdom")
        self.assertEqual(skills.locator("dt").all_text_contents(), ["Climbing", "Navigation"])
        self.assertEqual(saving.locator("dt").all_text_contents(), ["Resilience", "Resolve"])
        skills.locator("dt").first.dblclick()
        self.page.locator("[data-se-text]").fill("Mountaineering")
        self.page.locator(".se-selection").click()
        self.assertEqual(skills.locator("dt").all_text_contents(), ["Mountaineering", "Navigation"])
        self.page.get_by_label("List mode", exact=True).select_option("automatic")
        self.assertEqual(skills.locator("dt").all_text_contents(),
                         ["Animal Handling", "Insight", "Medicine", "Perception", "Survival"])
        self.button("Undo").click()
        self.assertEqual(skills.locator("dt").all_text_contents(), ["Mountaineering", "Navigation"])
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(skills.locator("dt").all_text_contents(), ["Mountaineering", "Navigation"])
        self.assertEqual(saving.locator("dt").all_text_contents(), ["Resilience", "Resolve"])

    def test_legacy_stat_lists_split_without_losing_text_or_geometry(self):
        self.page.add_init_script("""document.addEventListener('DOMContentLoaded', () => {
            window.legacyStatRows = [...document.querySelectorAll('.statbox')].map(box =>
                [...box.querySelectorAll('dt')].map(row => row.textContent));
        });""")
        self.open(Path("index.html"))
        stats = self.page.locator(".statbox")
        self.assertEqual(stats.count(), 6)
        self.assertEqual(stats.evaluate_all("boxes => boxes.map(box => [...box.querySelectorAll('dt')].map(row => row.textContent))"),
                         self.page.evaluate("window.legacyStatRows"))
        self.assertEqual(stats.locator(":scope > .saving_throws").count(), 6)
        self.assertEqual(stats.locator(":scope > .skills").count(), 6)
        for stat in stats.all():
            self.assertAlmostEqual(stat.bounding_box()["height"], 24 * 96 / 25.4, delta=1)
        self.edit()
        stats.first.locator(":scope > .skills > dt").first.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Skill list")
        self.assertEqual(self.page.get_by_label("List mode", exact=True).input_value(), "custom")
        self.assertEqual(self.page.get_by_label("List entries", exact=True).input_value(), "Athlethics")
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(stats.locator(":scope > .saving_throws").count(), 6)
        self.assertEqual(stats.first.locator(":scope > .skills > dt").all_text_contents(), ["Athlethics"])

    def test_stat_components_embed_in_feature_boxes_without_a_shadowbox(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.add_fancy()
        self.page.locator(".se-selected").evaluate("el => el.id = 'stat-feature-host'")
        feature = self.page.locator("#stat-feature-host")
        self.button("Stat block").drag_to(feature, target_position={"x": 20, "y": 20})
        stat = feature.locator(":scope > .statbox")
        self.assertEqual(stat.count(), 1)
        self.assertEqual(stat.locator("dl").count(), 0)
        self.button("Skill list").click()
        self.button("Saving throws").click()
        self.assertEqual(stat.locator(":scope > .skills > dt").all_text_contents(), ["Athletics"])
        self.assertEqual(stat.locator(":scope > .saving_throws > dt").all_text_contents(), ["Strength Saving Throw"])
        self.button("Select parent").click()
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Stat block")
        self.button("Stat block").click()
        self.assertEqual(feature.locator(":scope > .statbox").count(), 2)
        self.assertEqual(feature.locator(".statbox .statbox").count(), 0)
        self.button("Select parent").click()
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Fancy standalone box")

    def test_selection_name_matches_palette_instead_of_content(self):
        self.open(Path("index.html"))
        self.edit()
        for entry, group in self.page.evaluate("() => SheetEditorTemplates.map(entry => [entry.name, entry.group || null])"):
            attach_only = (group == "Simple box" and entry not in ("Simple box", "Shield box")) or entry == "Max uses"
            host = (self.page.locator(".simplebox").filter(has_text="Speed").first if entry == "Max uses"
                    else self.page.locator(".textbox_stacked_top").first if attach_only
                    else self.page.locator(".page_cutout").first)
            host.dispatch_event("click")
            (self.small_box(entry) if group == "Simple box" else self.button(entry)).click()
            self.assertEqual(self.page.locator(".se-selection").inner_text(), entry)
            if attach_only:
                self.button("Remove").click()
            if entry == "Grid container":
                self.assertEqual(self.page.locator(".se-selected").evaluate("el => SheetLayout.size(el)"),
                                 {"cols": 1, "rows": 1})
                self.assertEqual(self.page.get_by_label("Title", exact=True).count(), 0)
            if entry == "Shadowbox":
                shadowbox = self.page.locator(".se-selected")
                self.assertIn("shadowbox", shadowbox.get_attribute("class").split())
                self.assertEqual(shadowbox.evaluate("el => [el.getAttribute('data-layout'), ...Object.values(SheetLayout.size(el))]"),
                                 ["grid", 1, 1])
            self.button("Remove").click()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Stacked box").click()
        feature = self.page.locator(".se-selected")
        self.page.get_by_label("Title", exact=True).fill("A different label")
        self.page.get_by_label("Title", exact=True).press("Tab")
        feature.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").inner_text(), "Stacked box")

    def test_free_tracks_follow_largest_child_and_update_with_content(self):
        for axis in ("rows", "columns"):
            with self.subTest(axis=axis):
                host = self.stats_grid_host(width=160, height=150,
                                            columns=2 if axis == "rows" else 3,
                                            rows=3 if axis == "rows" else 2)
                host.evaluate("""(el, axis) => {
                    for (const [track, sizes] of [[20, 50], [30, 70], [25, 40]].entries()) {
                        sizes.forEach((size, cross) => {
                            const child = document.createElement('div'), content = document.createElement('div');
                            content.style.width = `${axis === 'columns' ? size : 10}px`;
                            content.style.height = `${axis === 'rows' ? size : 10}px`;
                            child.appendChild(content);
                            child.setAttribute('data-align', 'bottom-right');
                            if (!track && !cross) SheetLayout.setSize(child, 'grid', 1, 1);
                            el.appendChild(child);
                            SheetLayout.setPlace(child, el, {
                                x: axis === 'rows' ? cross + 1 : track + 1,
                                y: axis === 'rows' ? track + 1 : cross + 1, w: 1, h: 1
                            });
                            SheetLayout.setExtent(child, { width: 1, height: 1 });
                        });
                    }
                }""", axis)
                before = host.evaluate("el => SheetLayout.items(el).map(SheetLayout.place)")
                self.assertEqual(self.page.get_by_label("Layout mode", exact=True).locator("option").all_text_contents(),
                                 ["Fixed grid", "Free rows", "Free columns"])
                self.page.get_by_label("Layout mode", exact=True).select_option(axis)
                self.settle()
                for medium in ("screen", "print"):
                    self.page.emulate_media(media=medium)
                    tracks = host.evaluate("(el, axis) => getComputedStyle(el)[axis === 'rows' ? 'gridTemplateRows' : 'gridTemplateColumns'].split(' ').map(parseFloat)", axis)
                    for actual, expected in zip(tracks, [50, 70, 40], strict=True):
                        self.assertAlmostEqual(actual, expected, delta=0.5)
                self.page.emulate_media(media="screen")
                self.assertEqual(host.evaluate("el => SheetLayout.items(el).map(SheetLayout.place)"), before)
                first = host.locator(":scope > div").first
                first.locator(":scope > div").evaluate("(el, axis) => el.style[axis === 'rows' ? 'height' : 'width'] = '90px'", axis)
                self.settle()
                tracks = host.evaluate("(el, axis) => getComputedStyle(el)[axis === 'rows' ? 'gridTemplateRows' : 'gridTemplateColumns'].split(' ').map(parseFloat)", axis)
                self.assertAlmostEqual(tracks[0], 90, delta=0.5)
                first.dispatch_event("click")
                automatic = "Height" if axis == "rows" else "Width"
                manual = "Width" if axis == "rows" else "Height"
                self.assertTrue(self.page.get_by_label(automatic, exact=True).is_disabled())
                self.assertEqual(self.page.get_by_label(automatic, exact=True).get_attribute("placeholder"), "Auto")
                self.assertTrue(self.page.get_by_label(manual, exact=True).is_enabled())
                for side in (("n", "s") if axis == "rows" else ("e", "w")):
                    self.assertTrue(self.page.locator(f".se-size-edge-{side}").is_hidden())
                    edge = self.page.locator(f".se-edge-{side}").bounding_box()
                    area = first.evaluate("el => SheetLayout.area(el.parentElement, SheetLayout.place(el))")
                    length = "width" if axis == "rows" else "height"
                    self.assertAlmostEqual(edge[length], area[length], delta=0.5)
                self.assertFalse(host.evaluate("el => el.hasAttribute('data-se-overflow')"))

    def test_free_tracks_keep_content_size_and_overflow_below_or_right(self):
        for axis in ("rows", "columns"):
            with self.subTest(axis=axis):
                host = self.stats_grid_host(width=120, height=120,
                                            columns=1 if axis == "rows" else 3,
                                            rows=3 if axis == "rows" else 1)
                host.evaluate("""(el, axis) => {
                    [20, 500, 500].forEach((size, index) => {
                        const child = document.createElement('div'), content = document.createElement('div');
                        content.style.width = `${axis === 'columns' ? size : 10}px`;
                        content.style.height = `${axis === 'rows' ? size : 10}px`;
                        child.appendChild(content);
                        el.appendChild(child);
                        SheetLayout.setPlace(child, el, {
                            x: axis === 'columns' ? index + 1 : 1,
                            y: axis === 'rows' ? index + 1 : 1, w: 1, h: 1
                        });
                        SheetLayout.setExtent(child, { width: 1, height: 1 });
                    });
                }""", axis)
                self.page.get_by_label("Layout mode", exact=True).select_option(axis)
                self.settle()
                tracks, available, gap = host.evaluate("""(el, axis) => {
                    const style = getComputedStyle(el), box = SheetLayout.contentBox(el);
                    return [style[axis === 'rows' ? 'gridTemplateRows' : 'gridTemplateColumns'].split(' ').map(parseFloat),
                            box[axis === 'rows' ? 'height' : 'width'],
                            parseFloat(style[axis === 'rows' ? 'rowGap' : 'columnGap'])];
                }""", axis)
                for track, size in zip(tracks, (20, 500, 500)):
                    self.assertAlmostEqual(track, size, delta=0.5)
                self.assertGreater(sum(tracks) + 2 * gap, available)
                # Every child keeps its full size; the last one ends past the container's bottom/right edge.
                self.assertTrue(host.evaluate("""(el, axis) => [...el.children].every(child => {
                    const outer = child.getBoundingClientRect(), inner = child.firstElementChild.getBoundingClientRect();
                    return axis === 'rows' ? outer.height + 0.5 >= inner.height : outer.width + 0.5 >= inner.width;
                })""", axis))
                self.assertEqual(host.evaluate("el => getComputedStyle(el).overflow"), "visible")
                self.assertTrue(host.evaluate("el => el.hasAttribute('data-se-overflow')"))
                self.assertTrue(self.page.locator(".se-overflow-warning").is_visible())
                self.assertIn("overflow remains visible", self.page.locator(".se-overflow-warning").text_content())
                self.assertNotIn("data-se-overflow", self.page.evaluate("() => SheetEditor.serialize()"))
                self.assertTrue(host.evaluate("""(el, axis) => {
                    const content = el.lastElementChild.firstElementChild.getBoundingClientRect();
                    const box = SheetLayout.contentBox(el);
                    return axis === 'rows' ? content.bottom > box.bottom : content.right > box.right;
                }""", axis))
                host.evaluate("""(el, axis) => {
                    [...el.children].forEach((child, index) => {
                        child.firstElementChild.style[axis === 'rows' ? 'height' : 'width'] = `${[20, 40, 60][index]}px`;
                    });
                }""", axis)
                self.settle()
                self.assertFalse(host.evaluate("el => el.hasAttribute('data-se-overflow')"))
                self.assertTrue(self.page.locator(".se-overflow-warning").is_hidden())

    def test_free_modes_preserve_spans_alignment_titles_and_saved_sizes(self):
        host = self.stats_grid_host(width=180, height=160, columns=3, rows=4)
        self.page.get_by_label("Title", exact=True).fill("Adaptive grid")
        self.page.get_by_label("Title", exact=True).press("Tab")
        self.add_fancy()
        self.page.locator(".se-selected").evaluate("el => el.id = 'adaptive-child'")
        child = self.page.locator("#adaptive-child")
        for label, value in (("C. Span", 3), ("R. Span", 3), ("Width", 2), ("Height", 2)):
            self.page.get_by_label(label, exact=True).fill(str(value))
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        self.page.get_by_label("Alignment", exact=True).select_option("bottom-right")
        self.write_feature_text("Content-driven rows\n" * 8)
        before = child.evaluate("el => [SheetLayout.place(el), SheetLayout.extent(el), el.getAttribute('data-align')]")
        for mode in ("rows", "columns", "fixed", "columns"):
            host.dispatch_event("click")
            self.page.get_by_label("Layout mode", exact=True).select_option(mode)
            self.assertEqual(child.evaluate("el => [SheetLayout.place(el), SheetLayout.extent(el), el.getAttribute('data-align')]"), before)
            self.assertEqual(host.evaluate("el => SheetLayout.size(el)"), {"cols": 3, "rows": 4})
            self.assertTrue(self.page.get_by_label("Rows", exact=True).is_enabled())
            area = child.evaluate("el => SheetLayout.area(el.parentElement, SheetLayout.place(el))")
            title = host.locator(":scope > [data-shadowbox-title]").bounding_box()
            self.assertLessEqual(title["y"] + title["height"], area["top"] + 0.5)
            if mode != "fixed":
                content_size = child.evaluate("(el, mode) => mode === 'rows' ? el.scrollHeight : el.scrollWidth", mode)
                self.assertLessEqual(content_size, area["height" if mode == "rows" else "width"] + 1)
        child.dispatch_event("click")
        self.assertTrue(self.page.get_by_label("Width", exact=True).is_disabled())
        self.assertEqual(self.page.get_by_label("Height", exact=True).input_value(), "2")
        self.button("Undo").click()
        self.assertEqual(host.evaluate("el => SheetLayout.sizing(el)"), "fixed")
        self.assertEqual(self.page.get_by_label("Width", exact=True).input_value(), "2")
        self.button("Redo").click()
        path = self.download()
        self.assertNotIn("data-se-overflow", path.read_text(encoding="utf-8"))
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(host.get_attribute("data-track-sizing"), "columns")
        self.assertEqual(child.evaluate("el => [SheetLayout.place(el), SheetLayout.extent(el), el.getAttribute('data-align')]"), before)
        self.assertEqual(host.locator(":scope > [data-shadowbox-title]").text_content(), "Adaptive grid")
        self.edit()
        host.dispatch_event("click")
        self.assertEqual(self.page.get_by_label("Layout mode", exact=True).input_value(), "columns")

    def test_stat_drawings_can_grow_empty_free_tracks_without_stretching(self):
        for axis in ("rows", "columns"):
            with self.subTest(axis=axis):
                host = self.stats_grid_host(width=180, height=160, columns=6, rows=6)
                self.page.get_by_label("Layout mode", exact=True).select_option(axis)
                self.button("Stat block").click()
                stat = host.locator(":scope > .statbox")
                self.assertEqual(stat.count(), 1)
                place = stat.evaluate("el => SheetLayout.place(el)")
                self.assertEqual(place["h" if axis == "rows" else "w"], 1)
                bounds = stat.bounding_box()
                self.assertAlmostEqual(bounds["width"], 60 * 96 / 25.4, delta=0.5)
                self.assertAlmostEqual(bounds["height"], 24 * 96 / 25.4, delta=0.5)
                area = stat.evaluate("el => SheetLayout.area(el.parentElement, SheetLayout.place(el))")
                self.assertGreaterEqual(area["width"] + 0.5, bounds["width"])
                self.assertGreaterEqual(area["height"] + 0.5, bounds["height"])

    def test_legacy_fit_content_converts_only_when_a_mode_is_chosen(self):
        host = self.stats_grid_host(width=140, height=140, columns=2)
        host.evaluate("""el => {
            SheetLayout.setSize(el, 'stack', 2, 1);
            for (const w of [1, 1, 2, 1]) {
                const child = document.createElement('div'), content = document.createElement('div');
                content.style.cssText = 'height:20px;width:20px';
                child.appendChild(content);
                el.appendChild(child);
                SheetLayout.setPlace(child, el, { x: 1, y: 1, w, h: 1 });
            }
        }""")
        host.dispatch_event("click")
        self.assertEqual(host.get_attribute("data-layout"), "stack")
        self.assertEqual(self.page.get_by_label("Layout mode", exact=True).input_value(), "")
        self.assertIn("Legacy fit-content", self.page.locator(".se-layout").text_content())
        self.page.get_by_label("Layout mode", exact=True).select_option("rows")
        self.assertEqual(host.evaluate("el => SheetLayout.size(el)"), {"cols": 2, "rows": 3})
        self.assertEqual(host.evaluate("el => SheetLayout.items(el).map(SheetLayout.place)"), [
            {"x": 1, "y": 1, "w": 1, "h": 1},
            {"x": 2, "y": 1, "w": 1, "h": 1},
            {"x": 1, "y": 2, "w": 2, "h": 1},
            {"x": 1, "y": 3, "w": 1, "h": 1},
        ])
        self.button("Undo").click()
        self.assertEqual(host.get_attribute("data-layout"), "stack")
        self.button("Redo").click()
        self.assertEqual(host.get_attribute("data-track-sizing"), "rows")

    def test_grid_container_can_use_free_rows_and_save(self):
        self.open(Path("index.html"))
        self.edit()
        self.assertEqual(self.button("Column (fits content)").count(), 0)
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Grid container").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'fit-content-test-grid'")
        grid = self.page.locator("#fit-content-test-grid")
        self.free_rows()
        self.assertEqual(grid.get_attribute("data-layout"), "grid")
        self.assertEqual(grid.get_attribute("data-track-sizing"), "rows")
        self.assertEqual(self.page.locator(".se-selection").inner_text(), "Grid container")
        self.button("Stacked box").click()
        self.assertEqual(self.page.get_by_role("heading", name="Width in its column", exact=True).count(), 0)
        self.assertEqual(self.page.get_by_label("C. Span", exact=True).input_value(), "1")
        self.add_fancy()
        self.assertEqual(grid.locator(":scope > *").count(), 2)
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        saved = self.page.locator('#fit-content-test-grid[data-track-sizing="rows"]')
        self.assertEqual(saved.locator(":scope > *").count(), 2)

    def test_legacy_shadowbox_title_stays_above_cells_in_every_layout_mode(self):
        self.open(Path("index.html"))
        self.edit()
        box = self.page.locator(".shadowbox:has(> .boxLabelInside:text-is('Race and Background'))")
        box.evaluate("el => el.id = 'legacy-title-box'")
        box = self.page.locator("#legacy-title-box")
        title = box.locator(":scope > .boxLabelInside")
        children = box.evaluate("el => SheetLayout.items(el).length")
        box.dispatch_event("click")
        for mode in ("rows", "fixed", "columns"):
            with self.subTest(mode=mode):
                self.page.get_by_label("Layout mode", exact=True).select_option(mode)
                self.settle()
                self.assertEqual(box.evaluate("el => SheetLayout.items(el).length"), children)
                self.assertEqual(title.get_attribute("style"), None)
                self.assertEqual(box.evaluate("el => SheetLayout.items(el).map(c => SheetLayout.place(c).y)")[0], 1)
                tight = title.evaluate("""el => {
                    const range = document.createRange();
                    range.selectNodeContents(el);
                    return [el.getBoundingClientRect().height, range.getBoundingClientRect().height];
                }""")
                self.assertAlmostEqual(tight[0], tight[1], delta=1)
                cells = box.evaluate("el => SheetLayout.lines(el, 'y')")
                bounds = title.bounding_box()
                self.assertLessEqual(bounds["y"] + bounds["height"], cells[0] + 0.5)
                first = box.evaluate("el => SheetLayout.items(el)[0].getBoundingClientRect().top")
                self.assertGreaterEqual(first, bounds["y"] + bounds["height"] - 0.5)
                rows = box.evaluate("el => getComputedStyle(el).gridTemplateRows.split(' ').length")
                self.assertEqual(rows, box.evaluate("el => SheetLayout.size(el).rows") + 1)
        # A long title wraps instead of widening free columns.
        title.evaluate("el => el.textContent = 'An extremely long shadowbox title '.repeat(8)")
        self.settle()
        self.assertLessEqual(title.bounding_box()["width"], box.evaluate("el => SheetLayout.contentBox(el).width") + 0.5)
        self.assertGreater(title.bounding_box()["height"], 30)

    def test_fixed_grid_rows_share_space_below_legacy_shadowbox_title(self):
        self.open(Path("index.html"))
        box = self.page.locator(".shadowbox:has(> .boxLabelInside:text-is('Class Features'))")
        result = box.evaluate("""el => {
            const style = getComputedStyle(el);
            const content = SheetLayout.contentBox(el);
            const title = el.querySelector(':scope > .boxLabelInside').getBoundingClientRect();
            const rows = style.gridTemplateRows.split(' ').map(parseFloat).slice(1);
            const gap = parseFloat(style.rowGap) || 0;
            return {
                available: content.bottom - title.bottom - gap * rows.length,
                rows,
                first: SheetLayout.lines(el, 'y')[0], titleBottom: title.bottom,
                last: Math.max(...SheetLayout.items(el).map(c => c.getBoundingClientRect().bottom)),
                bottom: content.bottom,
            };
        }""")
        self.assertEqual(len(result["rows"]), 4)
        for row in result["rows"]:
            self.assertAlmostEqual(row, result["available"] / 4, delta=0.5)
        self.assertGreaterEqual(result["first"], result["titleBottom"] - 0.5)
        self.assertLessEqual(result["last"], result["bottom"] + 0.5)

    def test_sidebar_panels_are_stacked_and_keep_controls_separate(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Grid container").click()
        selection = self.page.get_by_role("region", name="Selection controls", exact=True)
        options = self.page.get_by_role("region", name="Selected", exact=True)
        add = self.page.get_by_role("region", name="Add", exact=True)
        panels = [selection.bounding_box(), options.bounding_box(), add.bounding_box()]
        for first, second in zip(panels, panels[1:]):
            self.assertGreater(second["y"], first["y"] + first["height"])
            self.assertEqual(second["x"], first["x"])
        self.assertTrue(selection.get_by_role("button", name="Duplicate", exact=True).is_enabled())
        self.assertEqual(selection.locator(".se-selection").count(), 0)
        self.assertEqual(options.locator(".se-selection").inner_text(), "Grid container")
        self.assertEqual(options.get_by_text("Destination container", exact=True).count(), 0)
        self.assertEqual(options.get_by_text("Print area", exact=True).count(), 0)
        self.assertEqual(options.locator(".se-overflow").count(), 0)
        self.assertEqual(options.get_by_role("button", name="Move to destination", exact=True).count(), 0)
        self.assertEqual(options.get_by_label("Columns", exact=True).input_value(), "1")
        self.assertEqual(add.locator(".se-tab").get_by_text("Containers", exact=True).count(), 1)
        self.button("Preview sheet").click()
        self.assertFalse(selection.is_visible())
        self.assertFalse(options.is_visible())
        self.assertFalse(add.is_visible())

    def test_shadowbox_title_keeps_grid_cells_usable_and_roundtrips(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        # Span a free full-height column so the long title leaves room for the grid cells.
        self.page.locator(".se-selected").evaluate("""el => {
            const parent = el.parentElement;
            SheetLayout.setPlace(el, parent, SheetLayout.freeSpot(parent, 1, SheetLayout.size(parent).rows, [el]));
            SheetLayout.setExtent(el, { width: 1, height: SheetLayout.place(el).h });
        }""")
        title_input = self.page.get_by_label("Title", exact=True)
        self.assertEqual(title_input.input_value(), "")
        title = "A long shadowbox title that wraps across multiple lines withoutanyspacesatallinthefinalpart"
        title_input.fill(title)
        title_input.press("Tab")
        box = self.page.locator(".page .shadowbox:has(> [data-shadowbox-title])")
        self.assertEqual(box.locator(":scope > [data-shadowbox-title]").text_content(), title)
        self.assertEqual(box.evaluate("el => SheetLayout.items(el).length"), 0)
        self.button("Undo").click()
        self.assertEqual(self.page.get_by_label("Title", exact=True).input_value(), "")
        self.button("Redo").click()
        self.assertEqual(self.page.get_by_label("Title", exact=True).input_value(), title)
        self.add_fancy()
        self.assertEqual(box.evaluate("el => SheetLayout.items(el).length"), 1)
        self.assertEqual(box.evaluate("el => SheetLayout.size(el)"), {"cols": 1, "rows": 1})
        for medium in ("screen", "print"):
            self.page.emulate_media(media=medium)
            geometry = box.evaluate("""el => {
              const title = el.querySelector(':scope > [data-shadowbox-title]').getBoundingClientRect();
              const child = SheetLayout.items(el)[0].getBoundingClientRect();
              return { titleBottom: title.bottom, titleHeight: title.height,
                       childTop: child.top, lines: SheetLayout.lines(el, 'y') };
            }""")
            self.assertGreater(geometry["titleHeight"], 30)
            self.assertLessEqual(geometry["titleBottom"], geometry["childTop"] + 0.5)
            self.assertEqual(len(geometry["lines"]), 2)
            self.assertLessEqual(geometry["titleBottom"], geometry["lines"][0] + 0.5)
        self.page.emulate_media(media="screen")

        box.dispatch_event("click")
        rows = self.page.get_by_label("Rows", exact=True)
        rows.fill("2")
        rows.press("Tab")
        box.locator(":scope > .textbox_big").dispatch_event("click")
        height = self.page.get_by_label("R. Span", exact=True)
        height.fill("1")
        height.press("Tab")
        row = self.page.get_by_label("Row", exact=True)
        row.fill("2")
        row.press("Tab")
        self.assertEqual(box.locator(":scope > .textbox_big").evaluate("el => SheetLayout.place(el).y"), 2)
        lines = box.evaluate("el => SheetLayout.lines(el, 'y')")
        self.assertEqual(len(lines), 3)
        self.assertGreaterEqual(box.locator(":scope > .textbox_big").bounding_box()["y"], lines[1] - 2)

        box.evaluate("el => el.scrollIntoView({block: 'center'})")
        self.settle()
        bounds = box.bounding_box()
        xs = box.evaluate("el => SheetLayout.lines(el, 'x')")
        ys = box.evaluate("el => SheetLayout.lines(el, 'y')")
        self.page.locator(".se-handle").drag_to(box, target_position={
            "x": (xs[0] + xs[1]) / 2 - bounds["x"],
            "y": (ys[0] + ys[1]) / 2 - bounds["y"],
        })
        self.assertEqual(box.locator(":scope > .textbox_big").evaluate("el => SheetLayout.place(el).y"), 1)

        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        saved = self.page.locator(".page .shadowbox:has(> [data-shadowbox-title])")
        self.assertEqual(saved.locator(":scope > [data-shadowbox-title]").text_content(), title)
        self.assertEqual(saved.locator(":scope > .textbox_big").evaluate("el => SheetLayout.place(el).y"), 1)
        self.edit()
        saved.dispatch_event("click")
        self.assertEqual(self.page.get_by_label("Title", exact=True).input_value(), title)

    def test_shadowbox_title_updates_existing_title_without_touching_children(self):
        self.open(Path("index.html"))
        self.edit()
        box = self.page.locator(".shadowbox").filter(has=self.page.get_by_text("Languages", exact=True))
        heading = box.locator(":scope > .boxLabelInside")
        heading.evaluate("el => el.innerHTML = '<strong>Race and Background</strong><hr>'")
        box.dispatch_event("click")
        title_input = self.page.get_by_label("Title", exact=True)
        self.assertEqual(title_input.input_value(), "Race and Background")
        title_input.fill("Custom <title>")
        title_input.press("Tab")
        self.assertEqual(heading.locator("strong").text_content(), "Custom <title>")
        self.assertEqual(heading.locator("hr").count(), 1)
        self.assertEqual(box.locator(".textbox_stacked_top .boxLabelInside").text_content(), "Languages")
        self.assertEqual(box.evaluate("el => SheetLayout.items(el).length"), 5)

        heading.dispatch_event("dblclick")
        heading.fill("Direct edit")
        heading.press("Tab")
        self.assertEqual(self.page.get_by_label("Title", exact=True).input_value(), "Direct edit")
        title_input = self.page.get_by_label("Title", exact=True)
        title_input.fill("")
        title_input.press("Tab")
        self.assertEqual(box.locator(":scope > .boxLabelInside").count(), 0)
        self.assertEqual(box.locator(".textbox_stacked_top .boxLabelInside").text_content(), "Languages")
        self.button("Undo").click()
        self.assertEqual(self.page.get_by_label("Title", exact=True).input_value(), "Direct edit")
        self.button("Redo").click()
        self.assertEqual(self.page.get_by_label("Title", exact=True).input_value(), "")

    def test_shadowbox_title_works_with_legacy_and_fit_content_layouts(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("HP and AC").click()
        legacy = self.page.locator(".se-selected")
        self.assertIsNone(legacy.get_attribute("data-layout"))
        self.page.get_by_label("Title", exact=True).fill("Combat")
        self.page.get_by_label("Title", exact=True).press("Tab")
        rects = legacy.evaluate("""el => {
          const title = el.querySelector(':scope > .boxLabelInside').getBoundingClientRect();
          const hp = el.querySelector(':scope > .hpbox').getBoundingClientRect();
          return [title.bottom, hp.top];
        }""")
        self.assertLessEqual(rects[0], rects[1] + 0.5)

        self.button("Remove").click()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.get_by_label("Title", exact=True).fill("Features")
        self.page.get_by_label("Title", exact=True).press("Tab")
        self.free_rows()
        box = self.page.locator(".shadowbox:has(> [data-shadowbox-title])")
        self.button("Stacked box").click()
        self.add_fancy()
        box.dispatch_event("click")
        self.page.get_by_label("Layout mode", exact=True).select_option("fixed")
        self.assertEqual(box.get_attribute("data-layout"), "grid")
        self.assertEqual(box.evaluate("el => SheetLayout.items(el).length"), 2)
        self.assertEqual(box.evaluate("el => SheetLayout.lines(el, 'y').length"),
                         box.evaluate("el => SheetLayout.size(el).rows + 1"))

    def test_title_on_custom_shadowbox_spans_fit_content_columns(self):
        self.open(Path("Code for characters") / "Support sheets" / "Inventory A4.html")
        self.edit()
        box = self.page.locator("shadow-box[data-layout]").first
        box.dispatch_event("click")
        title_input = self.page.get_by_label("Title", exact=True)
        self.assertEqual(title_input.input_value(), "")
        self.assertGreater(box.evaluate("el => SheetLayout.size(el).cols"), 1)
        title_input.fill("Inventory")
        title_input.press("Tab")
        self.assertEqual(box.locator(":scope > boxlabel-inside[data-shadowbox-title]").text_content(), "Inventory")
        bounds = box.evaluate("""el => {
          const title = el.querySelector(':scope > [data-shadowbox-title]').getBoundingClientRect();
          const children = SheetLayout.items(el).map(child => child.getBoundingClientRect());
          return { titleBottom: title.bottom, titleWidth: title.width,
                   childTop: Math.min(...children.map(child => child.top)),
                   contentWidth: SheetLayout.contentBox(el).width };
        }""")
        self.assertLessEqual(bounds["titleBottom"], bounds["childTop"] + 0.5)
        self.assertAlmostEqual(bounds["titleWidth"], bounds["contentWidth"], delta=1)
        self.assertGreater(box.locator("inventory-section").count(), 0)

    def test_feature_options_persist_through_reconciliation_and_save(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.free_rows()
        self.button("Stacked box").click()
        feature = self.page.locator(".se-selected")
        self.page.get_by_label("Type", exact=True).select_option("textbox_stacked_top")
        self.page.get_by_label("Title", exact=True).fill("Custom feature")
        self.page.get_by_label("Title", exact=True).press("Tab")
        self.assertEqual(self.page.get_by_label("Text", exact=True).count(), 0)
        self.assertTrue(feature.evaluate("el => el.classList.contains('textbox_stacked_top')"))
        self.assertEqual(feature.locator(":scope > .boxLabelInside b").text_content(), "Custom feature")
        self.assertEqual(feature.locator(".leveltag, .leveltag_text, .levelbox").count(), 0)
        self.page.get_by_label("Row", exact=True).fill("3")
        self.page.get_by_label("Row", exact=True).dispatch_event("change")
        self.button("Duplicate").click()
        self.button("Down").click()
        self.assertEqual(self.page.locator('[data-feature-position="textbox_stacked_top"]').count(), 2)
        self.assertTrue(feature.evaluate("el => el.classList.contains('textbox_stacked_top')"))
        self.page.get_by_label("Type", exact=True).select_option("textbox_stacked_middle")
        self.assertTrue(feature.evaluate("el => el.classList.contains('textbox_stacked_middle')"))
        self.button("Undo").click()
        self.assertEqual(self.page.get_by_label("Type", exact=True).input_value(), "textbox_stacked_top")
        self.button("Redo").click()
        self.assertEqual(self.page.get_by_label("Type", exact=True).input_value(), "textbox_stacked_middle")
        self.page.get_by_label("Type", exact=True).select_option("textbox_stacked_bottom")
        self.assertTrue(feature.evaluate("el => el.classList.contains('textbox_stacked_bottom')"))
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        saved = self.page.locator('[data-feature-position="textbox_stacked_bottom"]')
        saved.dispatch_event("click")
        self.assertEqual(self.page.get_by_label("Title", exact=True).input_value(), "Custom feature")
        self.assertEqual(self.page.get_by_label("Text", exact=True).count(), 0)
        self.assertEqual(self.page.get_by_label("Type", exact=True).input_value(), "textbox_stacked_bottom")
        self.page.get_by_label("Type", exact=True).select_option("")
        self.assertTrue(self.page.locator(".se-selected").evaluate("el => el.classList.contains('textbox_stacked_lone')"))

    def test_spell_slot_caster_progressions_and_invalid_levels(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.button("Spell slots").click()
        slots = self.page.locator(".se-selected")
        cases = [
            ("full", 1, [2]), ("full", 3, [4, 2]), ("full", 5, [4, 3, 2]),
            ("full", 17, [4, 3, 3, 3, 2, 1, 1, 1, 1]),
            ("full", 18, [4, 3, 3, 3, 3, 1, 1, 1, 1]),
            ("full", 19, [4, 3, 3, 3, 3, 2, 1, 1, 1]),
            ("full", 20, [4, 3, 3, 3, 3, 2, 2, 1, 1]),
            ("half", 1, [2]), ("half", 3, [3]), ("half", 5, [4, 2]),
            ("half", 17, [4, 3, 3, 3, 1]), ("half", 20, [4, 3, 3, 3, 2]),
            ("third", 2, []), ("third", 3, [2]), ("third", 4, [3]),
            ("third", 7, [4, 2]), ("third", 13, [4, 3, 2]), ("third", 20, [4, 3, 3, 1]),
            ("warlock", 1, [1]), ("warlock", 2, [2]), ("warlock", 3, [0, 2]),
            ("warlock", 9, [0, 0, 0, 0, 2]), ("warlock", 11, [0, 0, 0, 0, 3]),
            ("warlock", 16, [0, 0, 0, 0, 3]), ("warlock", 17, [0, 0, 0, 0, 4])
        ]
        for caster, level, expected in cases:
            with self.subTest(caster=caster, level=level):
                self.page.get_by_label("Caster type", exact=True).select_option(caster)
                field = self.page.get_by_label("Class level", exact=True)
                field.fill(str(level))
                field.dispatch_event("change")
                actual = slots.evaluate("""el => {
                  const result = Array(9).fill(0);
                  for (const column of el.querySelectorAll('.spellslot_column')) {
                    result[Number(column.dataset.slotLevel) - 1] = column.querySelectorAll('img').length;
                  }
                  return result;
                }""")
                self.assertEqual(actual, expected + [0] * (9 - len(expected)))
                self.assertEqual(slots.locator(".spellslot_column").count(), sum(count > 0 for count in expected))
                self.assertEqual(slots.locator(".textbox_big,.textbox_stacked_lone").count(), 0)
        options = self.page.get_by_label("Caster type", exact=True).locator("option").all_text_contents()
        self.assertEqual(options, ["Full caster", "Half caster", "Third caster", "Warlock"])
        self.page.get_by_label("Caster type", exact=True).select_option("full")
        self.page.get_by_label("Class level", exact=True).fill("20")
        self.page.get_by_label("Class level", exact=True).dispatch_event("change")
        columns = slots.locator(".spellslot_column")
        positions = columns.evaluate_all("""items => items.map(item => {
          const rect = item.getBoundingClientRect();
          return { center: rect.left + rect.width / 2, top: rect.top };
        })""")
        self.assertEqual(len(positions), 9)
        self.assertTrue(all(abs(item["top"] - positions[0]["top"]) < 1 for item in positions))
        self.assertTrue(all(left["center"] < right["center"] for left, right in zip(positions, positions[1:])))
        self.page.get_by_label("Caster type", exact=True).select_option("warlock")
        self.page.get_by_label("Class level", exact=True).fill("17")
        self.page.get_by_label("Class level", exact=True).dispatch_event("change")
        before = slots.inner_html()
        for invalid in ("0", "21", "1.5", ""):
            field = self.page.get_by_label("Class level", exact=True)
            field.fill(invalid)
            field.dispatch_event("change")
            self.assertIn("whole number from 1 to 20", self.page.locator(".se-status").text_content())
            self.assertEqual(slots.get_attribute("data-level"), "17")
            self.assertEqual(slots.inner_html(), before)

    def test_spell_slot_bubbles_move_independently_and_save(self):
        self.open(Path("index.html"))
        self.edit()
        default = self.page.locator(".spell_slots").first
        frame = default.locator("..")
        frame.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Fancy standalone box")
        self.assertEqual(self.page.get_by_label("Type", exact=True).input_value(), "textbox_big")
        default.locator("img").first.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Spell slots")
        self.assertEqual(self.page.get_by_label("Class level", exact=True).input_value(), "20")
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        zone = self.page.locator(".se-selected")
        self.button("Spell slots").drag_to(zone, target_position={"x": 20, "y": 20})
        slots = self.page.locator(".spell_slots[data-level='1']").last
        self.assertTrue(slots.evaluate("el => el.parentElement.classList.contains('shadowbox')"))
        self.assertEqual(slots.evaluate("el => getComputedStyle(el).borderImageSource"), "none")
        self.assertEqual(slots.locator("img").count(), 2)
        self.page.get_by_label("Class level", exact=True).fill("5")
        self.page.get_by_label("Class level", exact=True).dispatch_event("change")
        slots = self.page.locator(".spell_slots[data-level='5']")
        self.assertEqual(slots.locator("img").count(), 9)
        self.page.locator(".se-handle").drag_to(frame, target_position={"x": 20, "y": 20})
        self.assertEqual(frame.locator(":scope > .spell_slots").count(), 2)
        self.assertEqual(frame.locator(":scope > .boxLabelInside").text_content(), "Spellslots")
        self.button("Duplicate").click()
        self.assertEqual(frame.locator(".spell_slots[data-level='5']").count(), 2)
        self.button("Remove").click()
        self.button("Undo").click()
        self.assertEqual(frame.locator(".spell_slots[data-level='5']").count(), 2)
        self.button("Redo").click()
        slots = frame.locator(".spell_slots[data-level='5']")
        slots.dispatch_event("click")
        self.button("Select parent").click()
        self.assertEqual(self.page.get_by_label("Type", exact=True).input_value(), "textbox_big")
        self.page.get_by_label("Type", exact=True).select_option("textbox_stacked_lone")
        self.assertEqual(frame.locator(".spell_slots[data-level='5']").count(), 1)
        self.page.get_by_label("Type", exact=True).select_option("textbox_big")
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        destination = self.page.locator(".shadowbox[data-layout='grid']").last
        slots.dispatch_event("click")
        self.page.locator(".se-handle").drag_to(destination, target_position={"x": 20, "y": 20})
        self.assertEqual(frame.locator(":scope > .spell_slots").count(), 1)
        self.assertTrue(self.page.locator(".spell_slots[data-level='5']").evaluate(
            "el => el.parentElement.classList.contains('shadowbox')"))
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        slots = self.page.locator(".spell_slots[data-level='5']")
        slots.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Spell slots")
        self.assertEqual(self.page.get_by_label("Caster type", exact=True).input_value(), "full")
        self.assertEqual(self.page.get_by_label("Class level", exact=True).input_value(), "5")
        self.assertEqual(slots.locator("img").count(), 9)
        self.assertTrue(slots.locator("img").evaluate_all("images => images.every(img => img.naturalWidth > 0)"))
        self.page.emulate_media(media="print")
        self.assertEqual(slots.evaluate("el => getComputedStyle(el).borderImageSource"), "none")
        self.assertGreater(slots.bounding_box()["height"], 0)

    def test_spell_slots_can_be_added_to_feature_without_replacing_text(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.free_rows()
        self.add_fancy()
        self.write_feature_text("Preserved feature text")
        feature = self.page.locator(".se-selected")
        self.button("Spell slots").click()
        self.assertEqual(self.page.locator(".se-selected").evaluate("el => el.parentElement.querySelector('.text').textContent"),
                         "Preserved feature text")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Spell slots")
        self.page.locator(".spell_slots[data-level='1']").last.locator(".header").dblclick()
        self.assertEqual(self.page.locator("[data-se-text]").count(), 0)
        self.button("Remove").click()
        self.assertEqual(feature.locator(".spell_slots").count(), 0)
        self.assertEqual(feature.locator(":scope > .text").text_content(), "Preserved feature text")

    def test_warlock_mystic_arcanum_rows_progress_edit_and_save(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout > grid-container").nth(2).dispatch_event("click")
        self.button("Shadowbox").click()
        self.free_rows()
        self.add_fancy()
        self.page.get_by_label("Title", exact=True).fill("Arcanum frame")
        self.page.get_by_label("Title", exact=True).press("Tab")
        self.button("Spell slots").click()
        frame = self.page.locator(".textbox_big").filter(has_text="Arcanum frame")
        slots = frame.locator(":scope > .spell_slots")
        self.page.get_by_label("Caster type", exact=True).select_option("warlock")
        for level, expected in [(10, []), (11, [6]), (12, [6]), (13, [6, 7]),
                                (15, [6, 7, 8]), (17, [6, 7, 8, 9])]:
            with self.subTest(level=level):
                field = self.page.get_by_label("Class level", exact=True)
                field.fill(str(level))
                field.dispatch_event("change")
                rows = slots.locator(".mystic_arcanum > .spell_line")
                self.assertEqual(rows.locator(":scope > .header").all_text_contents(), [f"{value}th" for value in expected])
                self.assertEqual(rows.evaluate_all("rows => rows.map(row => [...row.children].map(child => child.className || child.tagName))"),
                                 [["header", "IMG", "text_underscore"]] * len(expected))
                self.assertEqual(slots.locator(":scope > .spellslot_column").count(), 1)
                self.assertEqual(rows.locator("img").count(), len(expected))
                self.assertTrue(rows.locator("img").evaluate_all(
                    "images => images.every(img => img.getAttribute('src') === 'elements/Checkbox_dubble.png')"))
        geometry = slots.evaluate("""el => ({
          pact: el.querySelector('.spellslot_column').getBoundingClientRect().toJSON(),
          arcanum: el.querySelector('.mystic_arcanum').getBoundingClientRect().toJSON(),
          rows: [...el.querySelectorAll('.mystic_arcanum > .spell_line')].map(row => row.getBoundingClientRect().toJSON()),
          pactBubble: el.querySelector('.spellslot_column img').getBoundingClientRect().width,
          arcanumBubbles: [...el.querySelectorAll('.mystic_arcanum img')].map(img => img.getBoundingClientRect().width),
          pactFont: getComputedStyle(el.querySelector('.spellslot_column .header')).font,
          arcanumFonts: [...el.querySelectorAll('.mystic_arcanum .header')].map(header => getComputedStyle(header).font),
          arcanumTitle: el.querySelector('.mystic_arcanum > .header:first-child').textContent,
          headerTops: [...el.querySelectorAll(':scope > * > .header:first-child')].map(header => header.getBoundingClientRect().top),
          pactCenters: [...el.querySelectorAll('.spellslot_column img')].map(img => { const r = img.getBoundingClientRect(); return r.top + r.height / 2; }),
          arcanumCenters: [...el.querySelectorAll('.mystic_arcanum img')].map(img => { const r = img.getBoundingClientRect(); return r.top + r.height / 2; })
        })""")
        self.assertEqual(geometry["arcanumTitle"], "Mystic Arcanum")
        self.assertAlmostEqual(geometry["headerTops"][0], geometry["headerTops"][1], delta=0.5)
        for pact, arcanum in zip(geometry["pactCenters"], geometry["arcanumCenters"]):
            self.assertAlmostEqual(pact, arcanum, delta=0.5)
        self.assertAlmostEqual(geometry["arcanum"]["left"] - geometry["pact"]["right"], geometry["pact"]["width"], delta=0.5)
        self.assertTrue(all(abs(width - geometry["pactBubble"]) < 0.5 for width in geometry["arcanumBubbles"]))
        self.assertTrue(all(font == geometry["pactFont"] for font in geometry["arcanumFonts"]))
        self.assertAlmostEqual(geometry["pact"]["top"], geometry["arcanum"]["top"], delta=1)
        self.assertTrue(all(previous["bottom"] <= following["top"] for previous, following in
                            zip(geometry["rows"], geometry["rows"][1:])))
        name = slots.locator('[data-arcanum-level="6"] > .text_underscore')
        name.dblclick()
        self.page.locator("[data-se-text]").fill("Mass Suggestion")
        self.page.locator(".se-selection").click()
        self.page.get_by_label("Class level", exact=True).fill("20")
        self.page.get_by_label("Class level", exact=True).dispatch_event("change")
        self.assertEqual(name.text_content(), "Mass Suggestion")
        self.page.get_by_label("Caster type", exact=True).select_option("full")
        self.assertEqual(slots.locator(".mystic_arcanum").count(), 0)
        self.button("Undo").click()
        self.assertEqual(self.page.get_by_label("Caster type", exact=True).input_value(), "warlock")
        self.assertEqual(name.text_content(), "Mass Suggestion")
        self.button("Select parent").click()
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Fancy standalone box")
        self.assertEqual(self.page.get_by_label("Type", exact=True).input_value(), "textbox_big")
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        slots = self.page.locator(".spell_slots[data-caster='warlock'][data-level='20']")
        self.assertEqual(slots.locator(".mystic_arcanum > .spell_line").count(), 4)
        self.assertEqual(slots.locator('[data-arcanum-level="6"] > .text_underscore').text_content(), "Mass Suggestion")
        slots.locator('[data-arcanum-level="7"] > .text_underscore').dblclick()
        self.page.locator("[data-se-text]").fill("Plane Shift")
        self.page.locator(".se-selection").click()
        self.assertEqual(slots.locator('[data-arcanum-level="7"] > .text_underscore').text_content(), "Plane Shift")

    def test_feature_standalone_fancy_switching_and_level_box(self):
        self.open(Path("index.html"))
        self.edit()
        self.assertEqual(self.button("Text box").count(), 0)
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.free_rows()
        self.button("Stacked box").click()
        self.button("Stacked box").click()
        self.button("Stacked box").click()
        features = self.page.locator(".shadowbox[data-track-sizing='rows']").last.locator(":scope > div")
        feature = features.nth(1)
        feature.dispatch_event("click")
        self.write_feature_text("Preserved feature text")
        self.page.get_by_label("Title", exact=True).fill("Kept title")
        self.page.get_by_label("Title", exact=True).press("Tab")
        self.small_box("Level box").drag_to(feature, target_position={"x": 10, "y": 10})
        feature.dispatch_event("click")
        self.page.get_by_label("Type", exact=True).select_option(label="Standalone fancy")
        self.assertTrue(feature.evaluate("el => el.classList.contains('textbox_big')"))
        self.assertIn("textbox_big.png", feature.evaluate("el => getComputedStyle(el).borderImageSource"))
        self.assertEqual(feature.locator(":scope > .boxLabelInside b").text_content(), "Kept title")
        self.assertEqual(feature.locator(":scope > .text").text_content(), "Preserved feature text")
        self.assertEqual(feature.locator(":scope > .levelbox[data-corner='left']").count(), 1)
        self.assertEqual(features.nth(0).get_attribute("class"), "textbox_stacked_lone")
        self.assertEqual(features.nth(2).get_attribute("class"), "textbox_stacked_lone")
        self.small_box("Level box").drag_to(feature, target_position={"x": feature.bounding_box()["width"] - 10, "y": 10})
        self.assertEqual(feature.locator(":scope > .levelbox[data-corner='right']").count(), 1)
        feature.dispatch_event("click")
        self.page.get_by_label("Type", exact=True).select_option("")
        self.assertTrue(feature.evaluate("el => el.classList.contains('textbox_stacked_middle')"))
        self.button("Undo").click()
        self.assertEqual(self.page.get_by_label("Type", exact=True).input_value(), "textbox_big")
        self.button("Redo").click()
        self.assertEqual(self.page.get_by_label("Type", exact=True).input_value(), "")
        self.page.get_by_label("Type", exact=True).select_option("textbox_big")
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        feature = self.page.locator(".textbox_big").filter(has_text="Kept title")
        feature.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Fancy standalone box")
        self.assertEqual(self.page.get_by_label("Type", exact=True).input_value(), "textbox_big")
        self.assertEqual(feature.locator(":scope > .levelbox[data-corner='left']").count(), 1)
        feature.locator(".levelbox[data-corner='right']").dispatch_event("click")
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "")

    def test_existing_custom_text_box_can_change_feature_type(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.add_fancy()
        self.page.locator(".se-selected").evaluate("""el => {
          const box = document.createElement('textbox-big');
          for (const attr of Array.from(el.attributes)) box.setAttribute(attr.name, attr.value);
          box.id = 'old-notes';
          box.innerHTML = '<boxlabel-inside><b>Old title</b><hr></boxlabel-inside><div class="text">Old text</div>';
          el.replaceWith(box);
        }""")
        feature = self.page.locator("#old-notes")
        feature.dispatch_event("click")
        self.assertEqual(self.page.get_by_label("Type", exact=True).input_value(), "textbox_big")
        self.page.get_by_label("Type", exact=True).select_option("textbox_stacked_top")
        self.assertIn("stackedbox_top.png", feature.evaluate("el => getComputedStyle(el).borderImageSource"))
        self.page.get_by_label("Title", exact=True).fill("Changed")
        self.page.get_by_label("Title", exact=True).press("Tab")
        self.page.get_by_label("Type", exact=True).select_option("textbox_big")
        self.assertIn("textbox_big.png", feature.evaluate("el => getComputedStyle(el).borderImageSource"))
        self.assertEqual(feature.locator(":scope > boxlabel-inside b").text_content(), "Changed")
        self.assertEqual(feature.locator(":scope > .text").text_content(), "Old text")

    def test_feature_title_can_be_removed_without_changing_legacy_level(self):
        self.open(Path("index.html"))
        self.edit()
        feature = self.page.locator(".textbox_stacked_top").first
        feature.evaluate("""el => {
          el.insertAdjacentHTML('beforeend',
            '<img class="leveltag" src="elements/smallbox_4.png"><div class="leveltag_text">L</div>');
        }""")
        feature.dispatch_event("click")
        self.assertEqual(self.page.get_by_label("Text", exact=True).count(), 0)
        original_text = feature.locator(":scope > .text").text_content()
        self.page.get_by_label("Title", exact=True).fill("")
        self.page.get_by_label("Title", exact=True).press("Tab")
        self.assertEqual(feature.locator(":scope > .boxLabelInside").count(), 0)
        self.page.get_by_label("Title", exact=True).fill("New title")
        self.page.get_by_label("Title", exact=True).press("Tab")
        self.assertEqual(feature.locator(":scope > .boxLabelInside b").text_content(), "New title")
        self.assertEqual(feature.locator(":scope > .boxLabelInside hr").count(), 1)
        self.assertEqual(feature.locator(":scope > .leveltag_text").text_content(), "L")
        self.assertEqual(feature.locator(":scope > .leveltag").count(), 1)
        self.assertEqual(self.page.locator(".se-selected > .text").text_content(), original_text)

    def test_level_box_is_independent_editable_and_survives_save(self):
        self.open(Path("index.html"))
        self.assertEqual(self.page.locator(".leveltag, .leveltag_text").count(), 0)
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'level-test-shadow'")
        shadow = self.page.locator("#level-test-shadow")
        # Only simple boxes are laid out by containers; the other small boxes can only be attached.
        self.small_box("Level box").drag_to(shadow, target_position={"x": 20, "y": 20})
        self.assertEqual(shadow.locator(".levelbox").count(), 0)
        self.small_box("Circle box").click()
        self.assertIn("can only be attached", self.page.locator(".se-status").text_content())
        self.assertEqual(shadow.locator(".smallbox").count(), 0)
        self.button("Stacked box").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'level-test-feature'")
        feature = self.page.locator("#level-test-feature")
        self.small_box("Level box").click()
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Level box")
        self.assertEqual(feature.locator(":scope > .levelbox[data-corner='right']").count(), 1)
        self.small_box("Level box").click()
        self.assertEqual(feature.locator(":scope > .levelbox[data-corner='left']").count(), 1)
        self.button("Remove").click()
        level = feature.locator(":scope > .levelbox")
        self.assertEqual(level.count(), 1)
        level.dispatch_event("click")
        self.assertEqual(level.locator(":scope > .level").text_content(), "")
        self.page.get_by_label("Text", exact=True).fill("7")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.assertEqual(level.locator(":scope > .level").text_content(), "7")
        level.locator(".level").dblclick()
        self.page.locator("[data-se-text]").fill("8")
        self.page.locator(".se-selection").click()
        self.assertEqual(level.locator(".level").text_content(), "8")
        level.dispatch_event("click")
        self.page.get_by_label("Text", exact=True).fill("")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.assertEqual(level.locator(".level").text_content(), "")
        self.assertEqual(level.locator("img").count(), 1)
        self.button("Undo").click()
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "8")
        self.button("Redo").click()
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "")
        self.page.locator(".se-handle").drag_to(shadow, target_position={"x": 20, "y": 20})
        self.assertEqual(shadow.locator(":scope > .levelbox").count(), 0)
        self.assertEqual(feature.locator(":scope > .levelbox").count(), 1)
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        level = self.page.locator("#level-test-feature > .levelbox")
        level.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Level box")
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "")
        self.assertEqual(level.locator("img").get_attribute("src"), "elements/smallbox_4.png")
        dimensions = level.bounding_box()
        self.assertAlmostEqual(dimensions["width"], 8 * 96 / 25.4, delta=1)
        self.assertGreater(dimensions["height"], 0)
        self.page.emulate_media(media="print")
        printed = level.bounding_box()
        self.assertAlmostEqual(printed["width"], dimensions["width"], delta=1)
        self.assertAlmostEqual(printed["height"], dimensions["height"], delta=1)

    def test_level_box_snaps_to_feature_box_corners(self):
        self.open(Path("index.html"))
        self.edit()
        feature = self.page.locator(".textbox_stacked_top").first
        box = feature.bounding_box()
        self.small_box("Level box").drag_to(feature, target_position={"x": 10, "y": box["height"] / 2})
        level = feature.locator(":scope > .levelbox")
        self.assertEqual(level.get_attribute("data-corner"), "left")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Level box")
        rect = level.bounding_box()
        box = feature.bounding_box()
        self.assertAlmostEqual(rect["x"], box["x"] - 0.5 * 96 / 25.4, delta=1)
        self.assertAlmostEqual(rect["y"], box["y"] - 2 * 96 / 25.4, delta=1)
        self.button("Right").click()
        self.assertEqual(level.get_attribute("data-corner"), "right")
        self.assertAlmostEqual(level.bounding_box()["x"] + rect["width"], box["x"] + box["width"] + 0.5 * 96 / 25.4, delta=1)
        self.small_box("Level box").drag_to(feature, target_position={"x": box["width"] - 10, "y": box["height"] / 2})
        self.assertEqual(feature.locator(":scope > .levelbox").count(), 1)
        self.assertIn("corner already has a box", self.page.locator(".se-status").text_content())
        feature.locator(".levelbox .level").dispatch_event("click")
        self.page.locator(".se-handle").drag_to(feature, target_position={"x": 10, "y": box["height"] / 2})
        self.assertEqual(level.get_attribute("data-corner"), "left")
        self.page.get_by_label("Text", exact=True).fill("5")
        self.page.get_by_label("Text", exact=True).press("Tab")
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        level = self.page.locator(".textbox_stacked_top > .levelbox[data-corner='left']")
        self.assertEqual(level.locator(".level").text_content(), "5")
        level.dispatch_event("click")
        self.button("Select parent").click()
        self.assertTrue(self.page.locator(".se-selected").evaluate("el => el.classList.contains('textbox_stacked_top')"))
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        destination = self.page.locator(".shadowbox[data-layout='grid']").last
        level.dispatch_event("click")
        self.page.locator(".se-handle").drag_to(destination, target_position={"x": 20, "y": 20})
        self.assertEqual(destination.locator(".levelbox").count(), 0)
        self.assertEqual(level.count(), 1)

    def test_small_boxes_attach_to_banner_sides_and_feature_corners(self):
        self.open(Path("index.html"))
        # Default banners use attached small boxes instead of bare tag images.
        self.assertEqual(self.page.locator(".skill_banner > img").count(), 0)
        self.assertEqual(self.page.locator(".skill_banner > .smallbox[data-corner='left']").count(), 4)
        self.edit()
        tab = self.page.locator(".se-tab", has_text="Simple box")
        self.assertEqual(self.page.locator(".se-add-panel .se-palette > button", has_text="Level box").count(), 0)
        self.assertEqual(self.page.locator(".se-add-panel .se-palette > button", has_text="Bonus banner").count(), 0)
        tab.click()
        flyout = self.page.locator('.se-flyout[aria-label="Simple box"]')
        self.assertEqual(flyout.locator("button").all_text_contents(),
                         ["Simple box", "Circle box", "Square box", "Ornate box", "Level box", "Shield box"])
        self.assertLessEqual(flyout.bounding_box()["x"] + flyout.bounding_box()["width"],
                             self.page.locator(".se-sidebar").bounding_box()["x"])
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.free_rows()
        self.button("Banner").click()
        shadow = self.page.locator(".shadowbox[data-track-sizing='rows']").last
        banner = shadow.locator(":scope > .skill_banner")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Banner")
        self.assertEqual(banner.locator(":scope > *").count(), 1)
        plain = banner.locator(".banner").bounding_box()
        box = banner.bounding_box()
        self.small_box("Level box").drag_to(banner, target_position={"x": box["width"] - 5, "y": 5})
        self.small_box("Square box").drag_to(banner, target_position={"x": 5, "y": 5})
        right = banner.locator(":scope > .levelbox[data-corner='right']")
        left = banner.locator(":scope > .smallbox[data-corner='left']")
        self.assertEqual((right.count(), left.count()), (1, 1))
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Square box")

        self.assertAlmostEqual(right.bounding_box()["height"], box["height"], delta=1)
        self.assertAlmostEqual(right.bounding_box()["x"] + right.bounding_box()["width"], box["x"] + box["width"], delta=1)
        self.assertAlmostEqual(left.bounding_box()["x"], box["x"], delta=1)
        inner = banner.locator(".banner").bounding_box()
        self.assertGreater(inner["x"], plain["x"] + 5)
        self.assertLess(inner["x"] + inner["width"], plain["x"] + plain["width"] - 5)
        self.small_box("Circle box").drag_to(banner, target_position={"x": 5, "y": 5})
        self.assertIn("left side of the banner already has a box", self.page.locator(".se-status").text_content())
        self.page.get_by_label("Text", exact=True).fill("+2")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.assertEqual(left.locator(".level").text_content(), "+2")
        self.button("Right").click()
        self.assertIn("right side of the banner already has a box", self.page.locator(".se-status").text_content())
        self.button("Select parent").click()
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Banner")
        # A simple box scales to where it is placed: full size in a container, banner height, or corner size.
        self.small_box("Simple box").click()
        simple = shadow.locator(":scope > .simplebox")
        self.page.get_by_label("Text", exact=True).fill("+1")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.assertAlmostEqual(simple.evaluate("el => parseFloat(getComputedStyle(el, '::before').width)"),
                               18.5 * 96 / 25.4, delta=1)
        self.page.locator(".se-handle").drag_to(banner, target_position={"x": box["width"] - 5, "y": 5})
        self.assertIn("right side of the banner already has a box", self.page.locator(".se-status").text_content())
        right.dispatch_event("click")
        self.button("Remove").click()
        simple.dispatch_event("click")
        self.page.locator(".se-handle").drag_to(banner, target_position={"x": box["width"] - 5, "y": 5})
        simple = banner.locator(":scope > .simplebox[data-corner='right']")
        self.assertAlmostEqual(simple.bounding_box()["height"], box["height"], delta=1)
        self.assertAlmostEqual(simple.bounding_box()["width"], box["height"], delta=1)
        feature = self.page.locator(".textbox_stacked_top").first
        self.page.locator(".se-handle").drag_to(feature, target_position={"x": 5, "y": 5})
        simple = feature.locator(":scope > .simplebox[data-corner='left']")
        self.assertAlmostEqual(simple.bounding_box()["width"], 8 * 96 / 25.4, delta=1)
        self.assertEqual(simple.locator(":scope > .boxLabelInside").text_content(), "+1")
        self.small_box("Ornate box").drag_to(feature, target_position={"x": feature.bounding_box()["width"] - 5, "y": 5})
        self.assertEqual(feature.locator(":scope > .smallbox[data-corner='right']").count(), 1)
        self.page.locator(".se-handle").drag_to(shadow, target_position={"x": 20, "y": 5})
        self.assertEqual(shadow.locator(":scope > .smallbox").count(), 0)
        self.assertEqual(feature.locator(":scope > .smallbox[data-corner='right']").count(), 1)
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Ornate box")
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(self.page.locator(".skill_banner .smallbox[data-corner='left'] .level", has_text="+2").count(), 1)
        self.assertEqual(self.page.locator(".textbox_stacked_top > .simplebox[data-corner='left']").count(), 1)

    def test_simple_box_keeps_its_size_in_one_cell_and_fills_larger_spans(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.small_box("Simple box").click()
        simple = self.page.locator(".se-selected")
        simple.evaluate("el => el.id = 'span-test-simple'")
        simple = self.page.locator("#span-test-simple")
        # Without an explicit size the box fills whatever span it is given.
        simple.evaluate("el => SheetLayout.setExtent(el, null)")
        self.page.get_by_label("Text", exact=True).fill("Box")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.small_box("Max uses").click()
        tracker = simple.locator(":scope > .simplebox")
        frame = """el => { const a = el.getBoundingClientRect(), s = getComputedStyle(el, '::before');
            return [a.width, a.height, parseFloat(s.width), parseFloat(s.height),
                    parseFloat(s.left) + parseFloat(s.width) / 2 - a.width / 2, parseFloat(s.top) + parseFloat(s.height) / 2 - a.height / 2]; }"""
        for w, h in [(1, 1), (2, 2), (2, 1), (1, 2)]:
            simple.evaluate("(el, [w, h]) => { el.parentElement.style.setProperty('--cols', 2); el.parentElement.style.setProperty('--rows', 2);"
                            " el.style.setProperty('--w', w); el.style.setProperty('--h', h); }", [w, h])
            area_w, area_h, frame_w, frame_h, dx, dy = simple.evaluate(frame)
            side = min(area_w, area_h)
            inset = 2 * 1.3 * 96 / 25.4
            native = (18.5 * 96 / 25.4, 17 * 96 / 25.4)
            grown = (side - inset, side - inset) if w == h else (area_w - inset, area_h - inset)
            expected = native if w == h == 1 else (max(native[0], grown[0]), max(native[1], grown[1]))
            self.assertAlmostEqual(frame_w, expected[0], delta=1, msg=f"{w}x{h}")
            self.assertAlmostEqual(frame_h, expected[1], delta=1, msg=f"{w}x{h}")
            self.assertAlmostEqual(dx, 0, delta=1)
            self.assertAlmostEqual(dy, 0, delta=1)
            label_position = simple.locator(":scope > .boxLabelInside").evaluate("""el => {
                const text = el.getBoundingClientRect(), box = el.parentElement.getBoundingClientRect();
                return [text.x + text.width / 2 - box.x, text.y - box.y];
            }""")
            self.assertAlmostEqual(label_position[0], area_w / 2, delta=1)
            self.assertAlmostEqual(label_position[1], (area_h - frame_h) / 2 + 96 / 25.4, delta=1)
            tracker_position = tracker.evaluate("""el => {
                const box = el.parentElement.getBoundingClientRect(), child = el.getBoundingClientRect();
                const frame = getComputedStyle(el.parentElement, '::before');
                return [child.right - box.left, parseFloat(frame.left) + parseFloat(frame.width) * 0.9,
                        child.bottom - box.top, parseFloat(frame.top) + parseFloat(frame.height) * 0.9];
            }""")
            self.assertAlmostEqual(tracker_position[0], tracker_position[1], delta=1, msg=f"{w}x{h}")
            self.assertAlmostEqual(tracker_position[2], tracker_position[3], delta=1, msg=f"{w}x{h}")
            self.assertGreater(area_w, 18.5 * 96 / 25.4 if w == 2 else 0)

    def test_size_growth_expands_span_and_span_inputs_preserve_size(self):
        host = self.stats_grid_host(width=180, height=160, columns=6, rows=6)
        self.add_fancy()
        self.page.locator(".se-selected").evaluate("el => el.id = 'growth-feature'")
        feature = self.page.locator("#growth-feature")

        def fill(label, value):
            self.page.get_by_label(label, exact=True).fill(str(value))
            self.page.get_by_label(label, exact=True).dispatch_event("change")

        fill("C. Span", 3)
        boxes = {name: self.page.get_by_label(name, exact=True).bounding_box()
                 for name in ("Column", "C. Span", "Width", "Row", "R. Span", "Height")}
        for top, bottom in (("Column", "Row"), ("C. Span", "R. Span"), ("Width", "Height")):
            self.assertAlmostEqual(boxes[top]["x"], boxes[bottom]["x"], delta=0.5)
            self.assertGreater(boxes[bottom]["y"], boxes[top]["y"] + boxes[top]["height"] - 1)
        for first, second in (("Column", "C. Span"), ("C. Span", "Width"), ("Row", "R. Span"), ("R. Span", "Height")):
            self.assertAlmostEqual(boxes[first]["y"], boxes[second]["y"], delta=0.5)
            self.assertLessEqual(boxes[first]["x"] + boxes[first]["width"], boxes[second]["x"])
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 1, "height": 1})
        fill("Column", 4)
        fill("Row", 6)
        fill("C. Span", 4)
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 3, "y": 6, "w": 4, "h": 1})
        fill("R. Span", 3)
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 3, "y": 4, "w": 4, "h": 3})
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 1, "height": 1})
        self.page.get_by_label("Alignment", exact=True).select_option("bottom-right")
        fill("Width", 5)
        fill("Height", 4)
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 2, "y": 3, "w": 5, "h": 4})
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 5, "height": 4})
        self.assertEqual(feature.get_attribute("data-align"), "bottom-right")
        self.button("Undo").click()
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 2, "y": 4, "w": 5, "h": 3})
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 5, "height": 1})
        self.button("Redo").click()
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 2, "y": 3, "w": 5, "h": 4})
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 5, "height": 4})

        # Occupied cells also force left/up growth, without moving on the other axis.
        host = self.stats_grid_host(width=180, height=160, columns=6, rows=6)
        self.add_fancy()
        self.page.locator(".se-selected").evaluate("el => el.id = 'growth-feature'")
        fill("Column", 3)
        fill("Row", 3)
        host.evaluate("""el => {
            for (const [x, y] of [[4, 3], [2, 4]]) {
                const block = document.createElement('div');
                block.className = 'textbox_stacked_lone';
                el.appendChild(block);
                SheetLayout.setPlace(block, el, { x, y, w: 1, h: 1 });
            }
        }""")
        fill("C. Span", 2)
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 2, "y": 3, "w": 2, "h": 1})
        fill("R. Span", 2)
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 2, "y": 2, "w": 2, "h": 2})
        fill("Width", 3)
        fill("Height", 3)
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 1, "y": 1, "w": 3, "h": 3})
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 3, "height": 3})
        fill("Width", 6)
        self.assertIn("cover another block", self.page.locator(".se-status").inner_text())
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 3, "height": 3})
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 1, "y": 1, "w": 3, "h": 3})

    def test_split_size_and_span_handles_resize_independently(self):
        host = self.stats_grid_host(width=180, height=160, columns=6, rows=6)
        self.add_fancy()
        self.page.locator(".se-selected").evaluate("el => el.id = 'split-feature'")
        feature = self.page.locator("#split-feature")
        for label in ("C. Span", "R. Span"):
            self.page.get_by_label(label, exact=True).fill("3")
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        self.assertEqual(self.page.locator(".se-edge:visible").count(), 8)
        area = feature.evaluate("el => SheetLayout.area(el.parentElement, SheetLayout.place(el))")
        for side in ("n", "e", "s", "w"):
            blue = self.page.locator(f".se-size-edge-{side}")
            green = self.page.locator(f".se-edge-{side}")
            b, g = blue.bounding_box(), green.bounding_box()
            self.assertEqual(blue.evaluate("el => getComputedStyle(el).backgroundColor"), "rgba(18, 103, 196, 0.667)")
            self.assertEqual(green.evaluate("el => getComputedStyle(el).backgroundColor"), "rgba(33, 135, 57, 0.667)")
            vertical = side in ("e", "w")
            axis, length = ("y", "height") if vertical else ("x", "width")
            start, total = (area["top"], area["height"]) if vertical else (area["left"], area["width"])
            blue_offset = total / 2 if side in ("n", "w") else 0
            green_offset = total / 2 - blue_offset
            self.assertAlmostEqual(b[axis], start + blue_offset, delta=0.5)
            self.assertAlmostEqual(b[length], total / 2, delta=0.5)
            self.assertAlmostEqual(g[axis], start + green_offset, delta=0.5)
            self.assertAlmostEqual(g[length], total / 2, delta=0.5)
            line = {"n": area["top"], "s": area["bottom"], "w": area["left"], "e": area["right"]}[side]
            for box in (b, g):
                centre = box["x"] + box["width"] / 2 if vertical else box["y"] + box["height"] / 2
                self.assertAlmostEqual(centre, line, delta=0.5)

        def drag(selector, dx, dy):
            edge = self.page.locator(selector).bounding_box()
            x, y = edge["x"] + edge["width"] / 2, edge["y"] + edge["height"] / 2
            self.page.mouse.move(x, y)
            self.page.mouse.down()
            self.page.mouse.move(x + dx, y + dy, steps=5)
            self.page.mouse.up()

        xs = host.evaluate("el => SheetLayout.lines(el, 'x')")
        ys = host.evaluate("el => SheetLayout.lines(el, 'y')")
        step_x, step_y = (xs[-1] - xs[0]) / 6, (ys[-1] - ys[0]) / 6
        drag(".se-edge-e", step_x, 0)
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 1, "y": 1, "w": 4, "h": 3})
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 1, "height": 1})
        drag(".se-size-edge-e", step_x, 0)
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 2, "height": 1})
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el).w"), 4)
        drag(".se-size-edge-s", 0, step_y * 3)
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 2, "height": 4})
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el).h"), 4)
        drag(".se-edge-s", 0, step_y)
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 2, "height": 4})
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el).h"), 5)
        drag(".se-size-edge-e", -step_x * 3, 0)
        self.assertIn("cover another block", self.page.locator(".se-status").inner_text())
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 2, "height": 4})
        feature.dispatch_event("click")
        edge = self.page.locator(".se-size-edge-e").bounding_box()
        self.page.mouse.move(edge["x"] + 4, edge["y"] + edge["height"] / 2)
        self.page.mouse.down()
        self.page.mouse.move(edge["x"] + 4 + step_x, edge["y"] + edge["height"] / 2, steps=3)
        self.assertTrue(self.page.locator(".se-preview").is_visible())
        self.page.locator("#sheet-editor").dispatch_event("pointercancel")
        self.page.mouse.up()
        self.assertTrue(self.page.locator(".se-preview").is_hidden())
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 2, "height": 4})

        for label in ("Column", "Row"):
            self.page.get_by_label(label, exact=True).fill("2")
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        drag(".se-edge-n", 0, -step_y)
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 2, "y": 1, "w": 4, "h": 6})
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 2, "height": 4})
        drag(".se-edge-w", -step_x, 0)
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 1, "y": 1, "w": 5, "h": 6})
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 2, "height": 4})
        drag(".se-size-edge-n", 0, -step_y)
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 1, "y": 1, "w": 5, "h": 6})
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 2, "height": 5})
        drag(".se-size-edge-w", -step_x, 0)
        self.assertEqual(feature.evaluate("el => SheetLayout.place(el)"), {"x": 1, "y": 1, "w": 5, "h": 6})
        self.assertEqual(feature.evaluate("el => SheetLayout.extent(el)"), {"width": 3, "height": 5})

    def test_grid_elements_have_span_size_in_cells_and_nine_alignments(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        host = self.page.locator(".se-selected")
        host.evaluate("el => { el.id = 'extent-host'; SheetLayout.setExtent(el, null); el.style.width = '150mm'; el.style.height = '120mm'; }")
        for label in ("Columns", "Rows"):
            self.page.get_by_label(label, exact=True).fill("4")
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        self.small_box("Simple box").click()
        simple = self.page.locator("#extent-host > .simplebox")
        # New elements take one cell, centred.
        self.assertEqual(simple.evaluate("el => SheetLayout.place(el)"), {"x": 1, "y": 1, "w": 1, "h": 1})
        self.assertEqual(simple.get_attribute("data-align"), "center")
        for label, value in (("C. Span", "3"), ("R. Span", "3")):
            self.page.get_by_label(label, exact=True).fill(value)
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        # Span changes leave the visible size alone.
        self.assertEqual(self.page.get_by_label("Width", exact=True).input_value(), "1")
        for label in ("Width", "Height"):
            self.page.get_by_label(label, exact=True).fill("1")
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        native = (18.5 * 96 / 25.4, 17 * 96 / 25.4)
        geometry = """el => {
            const parent = el.parentElement, box = el.getBoundingClientRect(), frame = getComputedStyle(el, '::before');
            const p = SheetLayout.place(el), cell = (x, y, w = 1, h = 1) => SheetLayout.area(parent, { x, y, w, h });
            return { box: [box.left, box.top, box.width, box.height],
                     cells: [0, 1, 2].map(dy => [0, 1, 2].map(dx => cell(p.x + dx, p.y + dy))),
                     frame: [parseFloat(frame.width), parseFloat(frame.height)] };
        }"""
        expected_x = {"left": 0, "right": 2, "top-left": 0, "bottom-left": 0, "top-right": 2, "bottom-right": 2}
        expected_y = {"top": 0, "bottom": 2, "top-left": 0, "top-right": 0, "bottom-left": 2, "bottom-right": 2}
        alignments = ["top-left", "top", "top-right", "left", "center", "right", "bottom-left", "bottom", "bottom-right"]
        for alignment in alignments:
            self.page.emulate_media(media="screen")
            self.page.get_by_label("Alignment", exact=True).select_option(alignment)
            for medium in ("screen", "print"):
                self.page.emulate_media(media=medium)
                with self.subTest(medium=medium, alignment=alignment):
                    g = simple.evaluate(geometry)
                    cell = g["cells"][expected_y.get(alignment, 1)][expected_x.get(alignment, 1)]
                    for actual, wanted in zip(g["box"], [cell["left"], cell["top"], cell["width"], cell["height"]]):
                        self.assertAlmostEqual(actual, wanted, delta=0.5)
                    self.assertAlmostEqual(g["frame"][0], native[0], delta=1)
                    self.assertAlmostEqual(g["frame"][1], native[1], delta=1)
        self.page.emulate_media(media="screen")
        # Width = Height above one cell keeps the simple box's largest-square look.
        for label in ("Width", "Height"):
            self.page.get_by_label(label, exact=True).fill("2")
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        g = simple.evaluate(geometry)
        self.assertAlmostEqual(g["frame"][0], g["frame"][1], delta=0.5)
        self.assertGreater(g["frame"][0], native[0] + 10)
        self.assertAlmostEqual(g["box"][0], g["cells"][1][1]["left"], delta=0.5)
        # The size cannot exceed the parent, and a smaller span shrinks it.
        self.page.get_by_label("Width", exact=True).fill("5")
        self.page.get_by_label("Width", exact=True).dispatch_event("change")
        self.assertIn("within the container", self.page.locator(".se-status").inner_text())
        self.page.get_by_label("C. Span", exact=True).fill("1")
        self.page.get_by_label("C. Span", exact=True).dispatch_event("change")
        self.assertEqual(simple.evaluate("el => SheetLayout.extent(el)"), {"width": 1, "height": 2})
        self.assertEqual(simple.get_attribute("data-align"), "bottom-right")

        # Other elements are sized to exactly their cells, including gaps.
        host.dispatch_event("click")
        self.add_fancy()
        feature = self.page.locator(".se-selected")
        feature.evaluate("el => el.id = 'extent-feature'")
        feature = self.page.locator("#extent-feature")
        self.page.get_by_label("Column", exact=True).fill("2")
        self.page.get_by_label("Column", exact=True).dispatch_event("change")
        for label, value in (("C. Span", "3"), ("R. Span", "2")):
            self.page.get_by_label(label, exact=True).fill(value)
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        self.page.get_by_label("Width", exact=True).fill("2")
        self.page.get_by_label("Width", exact=True).dispatch_event("change")
        self.page.get_by_label("Height", exact=True).fill("2")
        self.page.get_by_label("Height", exact=True).dispatch_event("change")
        self.page.get_by_label("Alignment", exact=True).select_option("right")
        for medium in ("screen", "print"):
            self.page.emulate_media(media=medium)
            g = feature.evaluate(geometry)
            self.assertAlmostEqual(g["box"][0], g["cells"][0][1]["left"], delta=0.5)
            self.assertAlmostEqual(g["box"][0] + g["box"][2], g["cells"][0][2]["right"], delta=0.5)
        self.page.emulate_media(media="screen")

        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(self.page.locator("#extent-host > .simplebox").get_attribute("data-align"), "bottom-right")
        self.assertEqual(self.page.locator("#extent-feature").evaluate("el => SheetLayout.extent(el)"), {"width": 2, "height": 2})
        self.assertEqual(self.page.locator("#extent-feature").get_attribute("data-align"), "right")

    def test_drawings_keep_natural_size_at_one_cell_and_cover_larger_sizes(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate(
            "el => { el.id = 'drawing-host'; SheetLayout.setExtent(el, null); el.style.width = '200mm'; el.style.height = '160mm'; }")
        host = self.page.locator("#drawing-host")
        for label in ("Columns", "Rows"):
            self.page.get_by_label(label, exact=True).fill("4")
            self.page.get_by_label(label, exact=True).dispatch_event("change")
        mm = 96 / 25.4
        geometry = """el => {
            const box = el.getBoundingClientRect(), p = SheetLayout.place(el);
            return { box: [box.left, box.top, box.width, box.height], place: p,
                     cells: [0, 1, 2].map(dy => [0, 1, 2].map(dx =>
                         SheetLayout.area(el.parentElement, { x: p.x + dx, y: p.y + dy, w: 1, h: 1 }))) };
        }"""

        def fill(*pairs):
            for label, value in pairs:
                self.page.get_by_label(label, exact=True).fill(str(value))
                self.page.get_by_label(label, exact=True).dispatch_event("change")

        # A new shield is one cell in size, showing its normal drawing centred in the cell.
        self.small_box("Shield box").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'drawing-shield'")
        shield = self.page.locator("#drawing-shield")
        self.assertEqual(shield.evaluate("el => SheetLayout.extent(el)"), {"width": 1, "height": 1})
        g = shield.evaluate(geometry)
        cell = g["cells"][0][0]
        self.assertAlmostEqual(g["box"][2], 16.8 * mm, delta=0.5)
        self.assertAlmostEqual(g["box"][3], 16.8 * mm, delta=0.5)
        self.assertAlmostEqual(g["box"][0], cell["left"] + (cell["width"] - g["box"][2]) / 2, delta=0.5)
        # Larger sizes cover exactly those cells, in any of the nine positions inside the span.
        fill(("C. Span", 3), ("R. Span", 3), ("Width", 2), ("Height", 1))
        self.assertEqual(shield.evaluate("el => SheetLayout.extent(el)"), {"width": 2, "height": 1})
        columns = {"left": 0, "top-left": 0, "bottom-left": 0, "right": 1, "top-right": 1, "bottom-right": 1}
        rows = {"top": 0, "top-left": 0, "top-right": 0, "bottom": 2, "bottom-left": 2, "bottom-right": 2}
        for alignment in ("top-left", "top", "top-right", "left", "center", "right", "bottom-left", "bottom", "bottom-right"):
            self.page.emulate_media(media="screen")
            self.page.get_by_label("Alignment", exact=True).select_option(alignment)
            for medium in ("screen", "print"):
                self.page.emulate_media(media=medium)
                with self.subTest(alignment=alignment, medium=medium):
                    g = shield.evaluate(geometry)
                    first, last = g["cells"][0][0], g["cells"][0][2]
                    if alignment in columns:
                        left = g["cells"][0][columns[alignment]]["left"]
                    else:
                        left = (first["left"] + last["right"]) / 2 - g["box"][2] / 2
                    row = g["cells"][rows.get(alignment, 1)][0]
                    self.assertAlmostEqual(g["box"][0], left, delta=0.5)
                    self.assertAlmostEqual(g["box"][1], row["top"], delta=0.5)
                    self.assertAlmostEqual(g["box"][2], g["cells"][0][1]["right"] - first["left"], delta=0.5)
                    self.assertAlmostEqual(g["box"][3], row["height"], delta=0.5)
        self.page.emulate_media(media="screen")

        # A banner is one cell wide at its normal height, and covers its cells when larger.
        host.dispatch_event("click")
        self.button("Banner").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'drawing-banner'")
        banner = self.page.locator("#drawing-banner")
        fill(("Column", 4), ("Row", 1))
        g = banner.evaluate(geometry)
        self.assertAlmostEqual(g["box"][2], g["cells"][0][0]["width"], delta=0.5)
        self.assertAlmostEqual(g["box"][3], 9 * mm, delta=0.5)
        fill(("R. Span", 2), ("Height", 2))
        g = banner.evaluate(geometry)
        self.assertAlmostEqual(g["box"][1], g["cells"][0][0]["top"], delta=0.5)
        self.assertAlmostEqual(g["box"][1] + g["box"][3], g["cells"][1][0]["bottom"], delta=0.5)

        # Saved level boxes and name banners without a size keep their drawings and get the same controls.
        host.evaluate("""el => el.insertAdjacentHTML('beforeend',
            '<div class="levelbox" id="drawing-level" style="--x: 4; --y: 3; --w: 1; --h: 2"><img src="elements/smallbox_4.png"><div class="level"></div></div>')""")
        level = self.page.locator("#drawing-level")
        natural = level.bounding_box()
        level.dispatch_event("click")
        self.assertEqual(self.page.get_by_label("Width", exact=True).input_value(), "1")
        self.page.get_by_label("Alignment", exact=True).select_option("top-left")
        self.assertEqual(level.evaluate("el => SheetLayout.extent(el)"), {"width": 1, "height": 1})
        self.assertAlmostEqual(level.bounding_box()["width"], natural["width"], delta=0.5)
        self.assertAlmostEqual(level.bounding_box()["height"], natural["height"], delta=0.5)
        fill(("Height", 2))
        g = level.evaluate(geometry)
        self.assertAlmostEqual(g["box"][2], g["cells"][0][0]["width"], delta=0.5)
        self.assertAlmostEqual(g["box"][3], g["cells"][1][0]["bottom"] - g["cells"][0][0]["top"], delta=0.5)
        image = level.locator("img").bounding_box()
        self.assertAlmostEqual(image["height"], g["box"][3], delta=0.5)

        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(self.page.locator("#drawing-shield").evaluate("el => SheetLayout.extent(el)"), {"width": 2, "height": 1})
        self.assertEqual(self.page.locator("#drawing-shield").get_attribute("data-align"), "bottom-right")
        self.assertEqual(self.page.locator("#drawing-banner").evaluate("el => SheetLayout.extent(el)"), {"width": 1, "height": 2})
        self.assertEqual(self.page.locator("#drawing-level").evaluate("el => SheetLayout.extent(el)"), {"width": 1, "height": 2})

    def test_stat_alignment_attribute_is_migrated(self):
        source = (ROOT / "index.html").read_text(encoding="utf-8").replace(
            '<div class="statbox"', '<div class="statbox" data-stat-align="bottom-left"', 1)
        handle = tempfile.NamedTemporaryFile("w", suffix=".html", prefix="editor-test-", dir=ROOT, delete=False, encoding="utf-8")
        handle.write(source)
        handle.close()
        self.temporary.append(Path(handle.name))
        self.open(Path(handle.name))
        stat = self.page.locator(".statbox").first
        self.assertEqual(stat.get_attribute("data-align"), "bottom-left")
        self.assertIsNone(stat.get_attribute("data-stat-align"))

    def test_legacy_banner_tag_images_become_small_boxes(self):
        source = (ROOT / "index.html").read_text(encoding="utf-8").replace(
            '<div class="smallbox" data-corner="left"><img src="elements/smallbox_2.png"><div class="level"></div></div>',
            '<img class="tag2" src="elements/smallbox_2.png">')
        handle = tempfile.NamedTemporaryFile("w", suffix=".html", prefix="editor-test-", dir=ROOT, delete=False, encoding="utf-8")
        handle.write(source)
        handle.close()
        self.temporary.append(Path(handle.name))
        self.open(Path(handle.name))
        box = self.page.locator(".skill_banner", has_text="Inspiration").locator(":scope > .smallbox[data-corner='left']")
        self.assertEqual(box.locator("img").get_attribute("src"), "elements/smallbox_2.png")
        self.assertIsNone(box.locator("img").get_attribute("class"))
        self.edit()
        box.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Square box")

    def test_attacks_list_is_a_component_with_adjustable_rows(self):
        self.open(Path("index.html"))
        self.edit()
        lists = self.page.locator(".attack_list")
        self.assertEqual(lists.count(), 2)
        self.assertTrue(lists.evaluate_all("lists => lists.every(list => list.parentElement.classList.contains('textbox_big'))"))
        attacks = lists.first
        cell = attacks.locator(".weapon_line .text_notchedbox").first
        cell.dblclick()
        self.page.keyboard.type("Longsword")
        attacks.locator(".weapon_line_headers .shaded_text").first.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Attacks")
        rows = self.page.get_by_label("Rows", exact=True)
        self.assertEqual(rows.input_value(), "5")
        rows.fill("8")
        rows.dispatch_event("change")
        self.assertEqual(attacks.locator(":scope > .weapon_line").count(), 8)
        self.assertEqual(cell.text_content(), "Longsword")
        self.page.get_by_label("Rows", exact=True).fill("0")
        self.page.get_by_label("Rows", exact=True).dispatch_event("change")
        self.assertEqual(attacks.locator(":scope > .weapon_line").count(), 8)
        self.page.get_by_label("Rows", exact=True).fill("2")
        self.page.get_by_label("Rows", exact=True).dispatch_event("change")
        self.assertEqual(attacks.locator(":scope > .weapon_line").count(), 2)
        self.button("Undo").click()
        self.assertEqual(attacks.locator(":scope > .weapon_line").count(), 8)
        self.button("Redo").click()
        self.assertEqual(attacks.locator(":scope > .weapon_line").count(), 2)
        self.assertEqual(cell.text_content(), "Longsword")

        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.free_rows()
        self.add_fancy()
        self.write_feature_text("Preserved attack frame text")
        self.button("Attacks").click()
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Attacks")
        added = self.page.locator(".se-selected")
        self.assertEqual(added.locator(":scope > .weapon_line").count(), 3)
        self.assertTrue(added.evaluate("el => el.parentElement.matches('.textbox_big')"))
        self.assertEqual(added.evaluate("el => el.parentElement.querySelector(':scope > .text').textContent"), "Preserved attack frame text")
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        zone = self.page.locator(".se-selected")
        self.button("Attacks").drag_to(zone, target_position={"x": 20, "y": 20})
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Attacks")
        self.assertTrue(self.page.locator(".se-selected").evaluate("el => el.parentElement.hasAttribute('data-layout') && !el.parentElement.matches('.textbox_big')"))
        self.assertEqual(self.page.locator(".attack_list").count(), 4)

        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(self.page.locator(".attack_list").count(), 4)
        edited = self.page.locator(".attack_list").filter(has=self.page.locator(".text_notchedbox", has_text="Longsword"))
        self.assertEqual(edited.count(), 1)
        self.assertEqual(edited.locator(":scope > .weapon_line").count(), 2)

    def test_legacy_attack_rows_become_an_attacks_list(self):
        source = (ROOT / "index.html").read_text(encoding="utf-8")
        source = source.replace('<div class="attack_list">\n',
                                '<div style="display: grid; row-gap: 0.5mm; --cols: 1;" data-layout="stack">\n', 1)
        source = source.replace('<div class="attack_list"><div class="weapon_line_headers">', '<div class="weapon_line_headers">', 1)
        source = source.replace('<div class="text_notchedbox"></div></div></div></div></div>', '<div class="text_notchedbox"></div></div></div></div>', 1)
        self.assertNotIn('class="attack_list"', source)
        handle = tempfile.NamedTemporaryFile("w", suffix=".html", prefix="editor-test-", dir=ROOT, delete=False, encoding="utf-8")
        handle.write(source)
        handle.close()
        self.temporary.append(Path(handle.name))
        self.open(Path(handle.name))
        lists = self.page.locator(".attack_list")
        self.assertEqual(lists.count(), 2)
        self.assertEqual(lists.evaluate_all("lists => lists.map(list => list.querySelectorAll(':scope > .weapon_line').length)"), [5, 3])
        self.assertTrue(lists.evaluate_all("lists => lists.every(list => list.parentElement.classList.contains('textbox_big'))"))
        self.edit()
        lists.last.locator(".weapon_line .text_notchedbox").first.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Attacks")

    def test_prepared_spells_list_is_a_component_with_rows_and_columns(self):
        self.open(Path("index.html"))
        self.edit()
        spells = self.page.locator(".spell_list")
        self.assertEqual(spells.count(), 1)
        self.assertEqual(spells.evaluate("el => el.parentElement.id"), "spellbox1")
        columns = "el => getComputedStyle(el).gridTemplateColumns.split(' ').length"
        self.assertEqual(spells.evaluate(columns), 2)
        rows = spells.locator(":scope > .spell_line")
        initial = rows.count()
        cell = spells.locator(".spell_line .text_underscore").first
        cell.dblclick()
        self.page.keyboard.type("Shield")
        spells.locator(".spell_line img").nth(3).dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Prepared spells")
        self.assertEqual(self.page.get_by_label("Rows", exact=True).input_value(), str(initial))
        self.assertEqual(self.page.get_by_label("Columns", exact=True).input_value(), "2")
        self.page.get_by_label("Rows", exact=True).fill("4")
        self.page.get_by_label("Rows", exact=True).dispatch_event("change")
        self.assertEqual(rows.count(), 4)
        self.page.get_by_label("Columns", exact=True).fill("3")
        self.page.get_by_label("Columns", exact=True).dispatch_event("change")
        self.assertEqual(spells.evaluate(columns), 3)
        self.page.get_by_label("Columns", exact=True).fill("9")
        self.page.get_by_label("Columns", exact=True).dispatch_event("change")
        self.assertEqual(spells.evaluate(columns), 3)
        self.page.get_by_label("Rows", exact=True).fill("6")
        self.page.get_by_label("Rows", exact=True).dispatch_event("change")
        self.assertEqual(rows.count(), 6)
        self.assertEqual(cell.text_content(), "Shield")
        self.button("Undo").click()
        self.assertEqual(rows.count(), 4)
        self.button("Undo").click()
        self.assertEqual(spells.evaluate(columns), 2)
        self.button("Redo").click()
        self.assertEqual(spells.evaluate(columns), 3)

        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.free_rows()
        self.add_fancy()
        self.write_feature_text("Preserved spell frame text")
        self.button("Prepared spells").click()
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Prepared spells")
        added = self.page.locator(".se-selected")
        self.assertEqual(added.locator(":scope > .spell_line").count(), 10)
        self.assertEqual(added.evaluate("el => el.parentElement.querySelector(':scope > .text').textContent"), "Preserved spell frame text")

        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        spells = self.page.locator("#spellbox1 > .spell_list")
        self.assertEqual(spells.locator(":scope > .spell_line").count(), 4)
        self.assertEqual(spells.evaluate(columns), 3)
        self.assertEqual(spells.locator(".text_underscore").first.text_content(), "Shield")
        self.assertEqual(self.page.locator(".spell_list").count(), 2)

    def test_shield_and_simple_box_text_edits_labels_and_roundtrips(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'text-box-test'")
        shadow = self.page.locator("#text-box-test")
        self.page.get_by_label("Columns", exact=True).fill("2")
        self.page.get_by_label("Columns", exact=True).press("Tab")
        self.small_box("Shield box").drag_to(shadow, target_position={"x": 20, "y": 20})
        shield = shadow.locator(":scope > .shieldbox")
        self.assertEqual(shield.count(), 1)
        self.assertEqual(shield.locator(".boxLabelInside").text_content(), "")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Shield box")
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "")
        shield.dblclick(position={"x": shield.bounding_box()["width"] / 2,
                                  "y": shield.bounding_box()["height"] / 2})
        self.page.keyboard.type("Direct")
        self.page.locator(".se-selection").click()
        self.assertEqual(shield.locator(":scope > .boxLabelInside > b").text_content(), "Direct")
        self.button("Undo").click()
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "")
        self.page.get_by_label("Text", exact=True).fill("Defense")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.assertEqual(shield.locator(":scope > .boxLabelInside > b").text_content(), "Defense")
        self.assertEqual(shield.locator(":scope > .level").count(), 0)
        self.button("Undo").click()
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "")
        self.button("Redo").click()
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "Defense")
        shield.locator(":scope > .boxLabelInside").dblclick()
        self.page.locator("[data-se-text]").fill("Guard")
        self.page.locator(".se-selection").click()
        self.assertEqual(shield.locator(":scope > .boxLabelInside").text_content(), "Guard")

        shield.dispatch_event("click")
        self.button("Select parent").click()
        self.small_box("Simple box").click()
        simple = shadow.locator(":scope > .simplebox")
        self.assertEqual(simple.count(), 1)
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "")
        self.assertEqual(simple.locator(":scope > .level").count(), 0)
        simple.dblclick(position={"x": simple.bounding_box()["width"] / 2,
                                  "y": simple.bounding_box()["height"] / 2})
        self.page.keyboard.type("Direct")
        self.page.locator(".se-selection").click()
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "Direct")
        self.assertEqual(simple.locator(":scope > .boxLabelInside > b").text_content(), "Direct")
        self.button("Undo").click()
        self.assertEqual(simple.locator(":scope > .boxLabelInside").count(), 0)
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "")
        self.page.get_by_label("Text", exact=True).fill("Speed")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.assertEqual(simple.locator(":scope > .boxLabelInside > b").text_content(), "Speed")
        self.page.get_by_label("Text", exact=True).fill("")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.assertEqual(simple.locator(":scope > .boxLabelInside").text_content(), "")
        self.page.get_by_label("Text", exact=True).fill("Initiative")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.assertEqual(simple.locator(":scope > .boxLabelInside > b").text_content(), "Initiative")
        simple.locator(":scope > .boxLabelInside").dblclick()
        self.page.locator("[data-se-text]").fill("Focus")
        self.page.locator(".se-selection").click()
        self.assertEqual(simple.locator(":scope > .boxLabelInside").text_content(), "Focus")
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        shadow = self.page.locator("#text-box-test")
        self.assertEqual(shadow.locator(".shieldbox > .boxLabelInside").text_content(), "Guard")
        self.assertEqual(shadow.locator(".simplebox > .boxLabelInside").text_content(), "Focus")
        self.assertEqual(shadow.locator(".simplebox > .level, .shieldbox > .level").count(), 0)
        shadow.locator(".simplebox").dispatch_event("click")
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "Focus")

    def test_existing_box_labels_and_previously_saved_values(self):
        self.open(Path("index.html"))
        self.edit()
        shield = self.page.locator(".shieldbox").first
        simple = self.page.locator(".simplebox", has_text="Initiative").first
        simple.evaluate("el => el.id = 'existing-simple'")
        simple = self.page.locator("#existing-simple")
        for box, value, label in ((shield, "Defense", "AC"), (simple, "Reflex", "Initiative")):
            box.evaluate("""el => {
                const oldValue = document.createElement('div');
                oldValue.className = 'level';
                oldValue.textContent = '17';
                el.appendChild(oldValue);
            }""")
            box.dispatch_event("click")
            self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), label)
            self.page.get_by_label("Text", exact=True).fill(value)
            self.page.get_by_label("Text", exact=True).press("Tab")
            self.assertEqual(box.locator(":scope > .boxLabelInside > b").text_content(), value)
            self.assertEqual(box.locator(":scope > .level").text_content(), "17")
            self.assertEqual(box.locator(":scope > .level").evaluate("el => getComputedStyle(el).fontSize"), "16px")
            self.button("Undo").click()
            self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), label)
            self.assertEqual(box.locator(":scope > .level").text_content(), "17")
        outside = self.page.locator(".hpbox > .simplebox").first
        outside.evaluate("el => el.parentElement.setAttribute('data-layout', 'stack')")
        outside.dispatch_event("click")
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "Maximum hitpoints")
        self.page.get_by_label("Text", exact=True).fill("Maximum HP")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.assertEqual(outside.locator(":scope > .boxLabelOutside").text_content(), "Maximum HP")
        self.assertEqual(outside.locator(":scope > .boxLabelInside").count(), 0)
        nested = self.page.locator(".simplebox", has_text="Cool Ability").first
        nested.evaluate("el => el.id = 'nested-simple'")
        nested = self.page.locator("#nested-simple")
        nested.dispatch_event("click")
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "Cool Ability")
        self.page.get_by_label("Text", exact=True).fill("Feature")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.assertEqual(nested.locator(":scope > .boxLabelInside").text_content(), "Feature")
        label = nested.locator(":scope > .simplebox > .boxLabelOutside")
        label.dblclick()
        self.assertEqual(self.page.locator("[data-se-text]").text_content(), "Max uses")

    def test_max_uses_add_edit_undo_and_roundtrip(self):
        self.open(Path("index.html"))
        self.edit()
        legacy = self.page.locator(".simplebox").filter(has_text="Cool Ability").locator(":scope > .simplebox")
        legacy.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Max uses")
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "Max uses")
        self.button("Select parent").click()
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Simple box")

        host = self.page.locator(".simplebox").filter(has_text="Speed").first
        host.evaluate("el => el.id = 'max-uses-host'")
        host = self.page.locator("#max-uses-host")
        host.dispatch_event("click")
        self.small_box("Max uses").click()
        tracker = host.locator(":scope > .simplebox")
        self.assertEqual(tracker.count(), 1)
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Max uses")
        self.assertEqual(tracker.locator(":scope > .boxLabelOutside").text_content(), "Max uses")
        self.assertTrue(self.button("Duplicate").is_disabled())
        self.assertTrue(self.button("Remove").is_enabled())
        self.assertAlmostEqual(tracker.bounding_box()["width"], 18.5 * 0.3 * 96 / 25.4, delta=1)
        position = tracker.evaluate("""el => {
            const box = el.parentElement.getBoundingClientRect(), child = el.getBoundingClientRect();
            const frame = getComputedStyle(el.parentElement, '::before');
            return [child.right - box.left, parseFloat(frame.left) + parseFloat(frame.width) * 0.9,
                    child.bottom - box.top, parseFloat(frame.top) + parseFloat(frame.height) * 0.9];
        }""")
        self.assertAlmostEqual(position[0], position[1], delta=1)
        self.assertAlmostEqual(position[2], position[3], delta=1)

        self.page.get_by_label("Text", exact=True).fill("Charges")
        self.page.get_by_label("Text", exact=True).press("Tab")
        self.button("Undo").click()
        self.assertEqual(tracker.locator(":scope > .boxLabelOutside").text_content(), "Max uses")
        self.button("Undo").click()
        self.assertEqual(tracker.count(), 0)
        self.button("Redo").click()
        self.button("Redo").click()
        self.assertEqual(tracker.locator(":scope > .boxLabelOutside").text_content(), "Charges")

        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.edit()
        tracker.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Max uses")
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "Charges")
        self.button("Remove").click()
        self.assertEqual(tracker.count(), 0)
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Simple box")
        self.button("Undo").click()
        self.assertEqual(tracker.locator(":scope > .boxLabelOutside").text_content(), "Charges")

    def test_max_uses_drag_between_boxes_and_reject_invalid_targets(self):
        self.open(Path("index.html"))
        self.edit()
        first = self.page.locator(".simplebox").filter(has_text="Initiative").first
        second = self.page.locator(".simplebox").filter(has_text="Speed").first
        first.evaluate("el => el.id = 'max-uses-first'")
        second.evaluate("el => el.id = 'max-uses-second'")
        first, second = self.page.locator("#max-uses-first"), self.page.locator("#max-uses-second")
        self.small_box("Max uses").drag_to(first, target_position={"x": 8, "y": 12})
        self.assertEqual(first.locator(":scope > .simplebox").count(), 1)
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Max uses")
        self.small_box("Max uses").click()
        self.assertIn("already has a Max uses box", self.page.locator(".se-status").text_content())
        self.assertEqual(first.locator(":scope > .simplebox").count(), 1)

        self.page.locator(".se-handle").drag_to(second, target_position={"x": 8, "y": 12})
        self.assertEqual(first.locator(":scope > .simplebox").count(), 0)
        self.assertEqual(second.locator(":scope > .simplebox").count(), 1)
        occupied = self.page.locator(".simplebox").filter(has_text="Cool Ability").locator(":scope > .simplebox")
        self.page.locator(".se-handle").drag_to(occupied)
        self.assertIn("already has a Max uses box", self.page.locator(".se-status").text_content())
        self.assertEqual(second.locator(":scope > .simplebox").count(), 1)
        self.assertEqual(occupied.count(), 1)
        self.button("Undo").click()
        self.assertEqual(first.locator(":scope > .simplebox").count(), 1)
        self.assertEqual(second.locator(":scope > .simplebox").count(), 0)
        self.button("Redo").click()
        self.assertEqual(second.locator(":scope > .simplebox").count(), 1)

        feature = self.page.locator(".textbox_stacked_top").first
        self.small_box("Max uses").drag_to(feature, target_position={"x": 20, "y": 20})
        self.assertIn("can only be attached to a simple box", self.page.locator(".se-status").text_content())
        self.button("Preview sheet").click()
        self.button("Edit sheet").click()
        second.locator(":scope > .simplebox").dispatch_event("click")
        self.page.locator(".se-handle").drag_to(feature, target_position={"x": 20, "y": 20})
        self.assertIn("can only be attached to a simple box", self.page.locator(".se-status").text_content())
        self.assertEqual(second.locator(":scope > .simplebox").count(), 1)
        feature.dispatch_event("click")
        self.small_box("Max uses").click()
        self.assertIn("can only be attached to a simple box", self.page.locator(".se-status").text_content())
        self.assertEqual(second.locator(":scope > .simplebox").count(), 1)

    def test_max_uses_keeps_its_size_in_scaled_hp_boxes(self):
        self.open(Path("index.html"))
        self.edit()
        host = self.page.locator(".hpbox > .simplebox").first
        self.small_box("Max uses").drag_to(host, target_position={"x": 10, "y": 10})
        tracker = host.locator(":scope > .simplebox")
        self.assertEqual(tracker.count(), 1)
        self.assertAlmostEqual(tracker.bounding_box()["width"], 18.5 * 0.3 * 96 / 25.4, delta=1)
        label = tracker.locator(":scope > .boxLabelOutside")
        self.assertAlmostEqual(label.evaluate("el => parseFloat(getComputedStyle(el).top)"), 1.5 * 96 / 25.4, delta=1)
        self.assertAlmostEqual(label.bounding_box()["width"], 10 * 96 / 25.4, delta=1)
        self.assertEqual(host.evaluate("el => getComputedStyle(el).getPropertyValue('--size').trim()"), "0.6")
        self.assertAlmostEqual(host.locator(":scope > .boxLabelOutside").evaluate(
            "el => parseFloat(getComputedStyle(el).top)"), 11 * 96 / 25.4, delta=1)

    def test_max_uses_host_can_be_duplicated_and_followed_by_another_box(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'max-uses-stack'")
        shadow = self.page.locator("#max-uses-stack")
        self.free_rows()
        self.small_box("Simple box").click()
        self.small_box("Max uses").click()
        self.small_box("Simple box").click()
        boxes = shadow.locator(":scope > .simplebox")
        self.assertEqual(boxes.count(), 2)
        self.assertEqual(boxes.nth(0).locator(":scope > .simplebox").count(), 1)
        self.assertEqual(boxes.nth(1).locator(":scope > .simplebox").count(), 0)
        boxes.nth(0).dispatch_event("click")
        self.button("Duplicate").click()
        self.assertEqual(boxes.count(), 3)
        self.assertEqual(shadow.locator(":scope > .simplebox > .simplebox").count(), 2)

    def test_attached_simple_box_label_does_not_change_feature_layout(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.free_rows()
        self.button("Stacked box").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'label-host'")
        feature = self.page.locator("#label-host")
        self.page.get_by_label("Title", exact=True).fill("")
        self.page.get_by_label("Title", exact=True).press("Tab")
        own_title = feature.locator(":scope > .boxLabelInside")
        title_state = "el => [...el.querySelectorAll(':scope > .boxLabelInside')].map(t => [t.textContent.trim(), t.querySelectorAll('hr').length])"
        initial_title = feature.evaluate(title_state)
        padding = feature.evaluate("el => parseFloat(getComputedStyle(el).paddingTop)")
        self.small_box("Simple box").drag_to(feature, target_position={"x": 5, "y": 5})
        simple = feature.locator(":scope > .simplebox[data-corner='left']")
        self.assertEqual(simple.count(), 1)
        self.page.get_by_label("Text", exact=True).fill("Uses")
        self.page.get_by_label("Text", exact=True).press("Tab")
        label = simple.locator(":scope > .boxLabelInside")
        self.assertEqual(label.text_content(), "Uses")
        # The feature keeps its own (empty, lined) title; the label belongs to the simple box.
        self.assertEqual(feature.evaluate(title_state), initial_title)
        self.assertAlmostEqual(feature.evaluate("el => parseFloat(getComputedStyle(el).paddingTop)"), padding, delta=0.1)
        self.assertAlmostEqual(label.evaluate("el => parseFloat(getComputedStyle(el).top)"), 0, delta=0.1)
        self.button("Select parent").click()
        self.page.get_by_label("Type", exact=True).select_option("textbox_big")
        self.assertEqual(self.page.get_by_label("Title", exact=True).input_value(), "")
        # The empty lined title gives the big box its titled padding; the simple-box label does not affect it.
        self.assertAlmostEqual(feature.evaluate("el => parseFloat(getComputedStyle(el).paddingTop)"), 5 * 96 / 25.4, delta=0.1)
        self.page.get_by_label("Title", exact=True).fill("Feature")
        self.page.get_by_label("Title", exact=True).press("Tab")
        self.assertEqual(own_title.text_content(), "Feature")
        self.assertEqual(label.text_content(), "Uses")

    def test_shields_and_simple_boxes_attach_with_ornate_text_format(self):
        self.open(Path("index.html"))
        self.edit()
        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.free_rows()
        self.page.locator(".se-selected").evaluate("el => el.id = 'attachment-zone'")
        shadow = self.page.locator("#attachment-zone")
        self.button("Banner").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'attachment-banner'")
        banner = self.page.locator("#attachment-banner")
        self.small_box("Ornate box").drag_to(banner, target_position={"x": 5, "y": 5})
        ornate = banner.locator(":scope > .smallbox")
        style = """el => { const s = getComputedStyle(el);
            return [s.fontFamily, s.fontSize, s.fontWeight, s.textTransform, s.textAlign,
                    s.display, s.alignItems, s.justifyContent, s.color]; }"""
        reference = ornate.locator(":scope > .level").evaluate(style)
        self.small_box("Shield box").drag_to(banner, target_position={"x": banner.bounding_box()["width"] - 5, "y": 5})
        self.page.locator(".se-selected").evaluate("el => el.id = 'attached-shield'")
        shield = self.page.locator("#attached-shield")
        self.assertEqual(shield.get_attribute("data-corner"), "right")
        self.assertEqual(self.page.get_by_label("Text", exact=True).input_value(), "")
        self.page.get_by_label("Text", exact=True).fill("aC")
        self.page.get_by_label("Text", exact=True).press("Tab")

        def assert_format(box):
            label = box.locator(":scope > .boxLabelInside")
            self.assertEqual(label.evaluate(style), reference)
            for child in label.locator("b, strong").all():
                self.assertEqual(child.evaluate("el => getComputedStyle(el).fontWeight"), reference[2])
            self.assertEqual(label.text_content(), "aC")
            outer, inner = box.bounding_box(), label.bounding_box()
            self.assertAlmostEqual(inner["x"] + inner["width"] / 2, outer["x"] + outer["width"] / 2, delta=1)
            self.assertAlmostEqual(inner["y"] + inner["height"] / 2, outer["y"] + outer["height"] / 2, delta=1)

        assert_format(shield)
        self.assertAlmostEqual(shield.bounding_box()["width"], banner.bounding_box()["height"], delta=1)
        self.assertAlmostEqual(shield.bounding_box()["height"], banner.bounding_box()["height"], delta=1)
        ornate.dispatch_event("click")
        self.button("Remove").click()
        shield.dispatch_event("click")
        self.button("Left").click()
        self.assertEqual(shield.get_attribute("data-corner"), "left")
        self.button("Undo").click()
        self.assertEqual(shield.get_attribute("data-corner"), "right")
        self.button("Redo").click()
        self.assertEqual(shield.get_attribute("data-corner"), "left")
        self.small_box("Simple box").drag_to(banner, target_position={"x": banner.bounding_box()["width"] - 5, "y": 5})
        self.page.locator(".se-selected").evaluate("el => el.id = 'attached-simple'")
        simple = self.page.locator("#attached-simple")
        self.page.get_by_label("Text", exact=True).fill("aC")
        self.page.get_by_label("Text", exact=True).press("Tab")
        assert_format(simple)
        simple.locator(":scope > .boxLabelInside > b").evaluate(
            "el => { el.outerHTML = '<strong><b>aC</b></strong>'; }")
        assert_format(simple)
        shadow.dispatch_event("click")
        self.button("Stacked box").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'attachment-feature'")
        feature = self.page.locator("#attachment-feature")
        shield.dispatch_event("click")
        self.page.locator(".se-handle").drag_to(feature, target_position={"x": feature.bounding_box()["width"] - 5, "y": 5})
        self.assertEqual(feature.locator(":scope > #attached-shield[data-corner='right']").count(), 1)
        assert_format(shield)
        self.assertAlmostEqual(shield.bounding_box()["width"], 8 * 96 / 25.4, delta=1)
        self.assertAlmostEqual(shield.bounding_box()["height"], 8 * 96 / 25.4, delta=1)
        simple.dispatch_event("click")
        self.page.locator(".se-handle").drag_to(feature, target_position={"x": 5, "y": 5})
        self.assertEqual(feature.locator(":scope > #attached-simple[data-corner='left']").count(), 1)
        assert_format(simple)
        self.small_box("Max uses").click()
        self.assertEqual(simple.locator(":scope > .simplebox > .boxLabelOutside").text_content(), "Max uses")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Max uses")
        self.button("Select parent").click()
        self.button("Right").click()
        self.assertIn("already has a box", self.page.locator(".se-status").text_content())
        self.assertEqual(simple.get_attribute("data-corner"), "left")

        self.page.locator(".page_cutout").first.dispatch_event("click")
        self.button("Shadowbox").click()
        self.page.locator(".se-selected").evaluate("el => el.id = 'detach-zone'")
        destination = self.page.locator("#detach-zone")
        for box, size in ((simple, (18.5, 17)), (shield, (16.8, 16.8))):
            box.dispatch_event("click")
            self.page.locator(".se-handle").drag_to(destination, target_position={"x": 20, "y": 5})
            self.assertIsNone(box.get_attribute("data-corner"))
            self.assertEqual(box.locator(":scope > .boxLabelInside").evaluate("el => getComputedStyle(el).fontSize"), "8px")
            self.assertEqual(box.locator(":scope > .boxLabelInside").evaluate("el => getComputedStyle(el).textTransform"), "uppercase")
            self.assertEqual(box.locator(":scope > .boxLabelInside > :is(b, strong)").evaluate(
                "el => getComputedStyle(el).fontWeight"), reference[2])
            self.assertAlmostEqual(box.bounding_box()["width"], size[0] * 96 / 25.4, delta=1)
            self.assertAlmostEqual(box.bounding_box()["height"], size[1] * 96 / 25.4, delta=1)
            self.button("Undo").click()
            assert_format(box)
        path = self.download()
        self.page.goto(path.as_uri())
        self.page.wait_for_selector("#sheet-editor")
        self.assertEqual(feature.locator(":scope > #attached-shield[data-corner='right']").count(), 1)
        self.assertEqual(feature.locator(":scope > #attached-simple[data-corner='left']").count(), 1)
        assert_format(shield)
        assert_format(simple)
        self.assertEqual(simple.locator(":scope > .simplebox > .boxLabelOutside").text_content(), "Max uses")
        self.page.emulate_media(media="print")
        assert_format(shield)
        assert_format(simple)

    def test_legacy_spell_rows_become_a_prepared_spells_list(self):
        source = (ROOT / "index.html").read_text(encoding="utf-8")
        box = source.index('id="spellbox1"')
        end = source.index("</div><!---->", box)
        close = source.rindex("</div>", box, end)
        source = source[:close] + source[close + len("</div>"):]
        source = source.replace('<div class="spell_list" style="--columns: 2;">', "", 1)
        source = source.replace('id="spellbox1" style="--cols: 1;"', 'id="spellbox1" style="--cols: 2;"', 1)
        self.assertNotIn('class="spell_list"', source)
        handle = tempfile.NamedTemporaryFile("w", suffix=".html", prefix="editor-test-", dir=ROOT, delete=False, encoding="utf-8")
        handle.write(source)
        handle.close()
        self.temporary.append(Path(handle.name))
        self.open(Path(handle.name))
        spells = self.page.locator(".spell_list")
        self.assertEqual(spells.count(), 1)
        self.assertEqual(spells.evaluate("el => [el.parentElement.id, el.parentElement.style.getPropertyValue('--cols').trim()]"),
                         ["spellbox1", "1"])
        self.assertEqual(spells.evaluate("el => getComputedStyle(el).gridTemplateColumns.split(' ').length"), 2)
        self.assertEqual(self.page.locator(".page .spell_line:not(.spell_list > *, .spell_slots *)").count(), 0)
        self.edit()
        spells.locator(".spell_line img").first.dispatch_event("click")
        self.assertEqual(self.page.locator(".se-selection").text_content(), "Prepared spells")


if __name__ == "__main__":
    unittest.main()
