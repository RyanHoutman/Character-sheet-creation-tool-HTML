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
        self.page.locator(".se-handle").drag_to(columns.nth(2), target_position={"x": 100, "y": 200})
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
        self.assertEqual(self.page.locator(".se-selection").inner_text(), "Inventory: Gear")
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

    def test_print_matches_baseline_and_nested_legacy_sheet_roundtrip(self):
        original_styles = subprocess.check_output(
            ["git", "show", "HEAD:scripts/styles.js"], cwd=ROOT, text=True
        )
        baseline = self.context.new_page()
        baseline.route("**/scripts/styles.js", lambda route: route.fulfill(body=original_styles, content_type="text/javascript"))
        relative = Path("Code for characters") / "Characters Ryan" / "Tufty.html"
        baseline.goto((ROOT / relative).as_uri())
        baseline.emulate_media(media="print")
        metrics = "() => [...document.querySelectorAll('.page,.spell_line,.statbox')].map(el => { const r=el.getBoundingClientRect(); return [r.x,r.y,r.width,r.height]; })"
        expected = baseline.evaluate(metrics)
        self.open(relative)
        self.edit()
        self.page.emulate_media(media="print")
        self.assertEqual(self.page.evaluate(metrics), expected)
        self.assertFalse(self.page.locator("#sheet-editor").is_visible())
        self.page.emulate_media(media="screen")
        self.assertEqual(self.page.locator(".page").count(), 2)
        self.page.locator(".column .textbox_stacked_lone").first.click()
        if not self.button("Duplicate").is_disabled():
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

    def test_empty_targets_cross_page_moves_ids_and_unsupported_scripts(self):
        source = (ROOT / "index.html").read_text(encoding="utf-8").split("<body", 1)[0]
        first = '<grid-container><div class="textbox_big" id="notes"><div class="boxLabelInside" id="heading"><b>Notes</b><hr></div><div class="text"><b>Bold</b><br>Line</div><a href="#heading">Heading link</a></div><div class="textbox_big" id="test-spells" style="grid-template-columns:repeat(2,1fr)"><div class="boxLabelInside">Test spells</div><div class="spell_line"><div class="text_notchedbox"></div><img src="elements/Checkbox.png"><div class="text_underscore"></div></div></div></grid-container><grid-container></grid-container>'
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
        self.assertNotEqual(self.page.locator(".se-target").input_value(), "")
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
        self.button("Feature box").drag_to(target, target_position={"x": 20, "y": 20})
        self.assertEqual(target.get_by_text("Feature description", exact=True).count(), 1)
        self.page.locator("#test-spells .spell_line").click()
        self.button("Remove").click()
        option = self.page.locator(".se-target option").filter(has_text="Test spells")
        self.assertEqual(option.count(), 1)
        self.page.locator(".se-target").select_option(option.get_attribute("value"))
        self.button("Spell row").click()
        self.assertEqual(self.page.locator("#test-spells .spell_line").count(), 1)
        # Selecting a flow group permits edits; explicit-grid compound content does not.
        self.page.evaluate("document.querySelector('#notes').style.gridRow = '1'")
        self.page.locator("#notes .text").click()
        self.assertTrue(self.button("Move to destination").is_disabled())
        self.page.evaluate("""() => {
          const script = document.createElement('script');
          script.textContent = 'window.customSheetBehavior = true;';
          document.body.appendChild(script);
        }""")
        self.button("Download HTML").click()
        self.assertIn("unrecognized script", self.page.locator(".se-status").inner_text())
        self.assertTrue(self.page.evaluate("window.customSheetBehavior"))


if __name__ == "__main__":
    unittest.main()
