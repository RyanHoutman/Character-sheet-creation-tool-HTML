"""Browser tests for the JSON sheet editor (scripts/editor/).

Run with:  python tests\\test_editor.py -v
Needs Python Playwright and Microsoft Edge (channel "msedge").
"""
import pathlib
import unittest

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = (ROOT / "index.html").as_uri()

# Shortcuts used by the model tests: a page with one fixed 2x2 grid ("g") in cell 1,1.
SETUP = """
window.T = (() => {
  const M = SheetModel, P = SheetPlacement;
  const model = M.blank();
  const page = model.pages[0];
  const grid = M.create("box", { border: "none" });
  grid.layout = { mode: "fixed", cols: 2, rows: 2 };
  grid.place.w = 2; grid.place.h = 4;
  page.children.push(grid);
  const add = (type, hostId, target = { kind: "auto" }) => P.place(model, M.create(type), { parentId: hostId, hostId, ...target });
  const error = action => { try { action(); return null; } catch (e) { return e.message; } };
  const edgeLength = () => 40;
  return { M, P, model, page, grid, add, error, edgeLength };
})();
"""


class EditorTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel="msedge")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 1600, "height": 1100})
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(INDEX)
        self.page.wait_for_selector("#sheet-ui", state="attached")

    def tearDown(self):
        self.page.close()
        self.assertEqual(self.errors, [])

    # ---- helpers ----
    def js(self, expression):
        return self.page.evaluate(expression)

    def status(self):
        return self.page.inner_text(".ui-status")

    def edit(self):
        self.page.click("[data-action=edit]")

    def add(self, label):
        self.page.click(f".ui-add button:text-is('{label}')")

    def drag(self, source, x, y):
        if isinstance(source, str):
            box = self.page.locator(source).first.bounding_box()
            source = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        mouse = self.page.mouse
        mouse.move(*source)
        mouse.down()
        mouse.move(source[0] + 10, source[1] + 10, steps=3)
        mouse.move(x, y, steps=8)
        mouse.up()

    def box(self, selector):
        return self.page.locator(selector).first.bounding_box()


class ModelRuleTests(EditorTestCase):
    """The placement rules, run directly against SheetPlacement."""

    def setUp(self):
        super().setUp()
        self.js(SETUP)

    def test_content_and_attached_content_host_nothing(self):
        self.assertIn("cannot hold", self.js(
            "T.error(() => { const a = T.add('attacks', T.grid.id); T.add('text', a.id); })"))
        self.assertIn("cannot hold", self.js("""T.error(() => {
            const s = T.add('simple', T.grid.id);
            const badge = T.P.place(T.model, T.M.create('badge'), { kind: 'edge', hostId: s.id, side: 'n' });
            T.P.place(T.model, T.M.create('badge'), { kind: 'edge', hostId: badge.id, side: 'n' });
        })"""))

    def test_nothing_goes_into_itself(self):
        self.assertIn("inside itself", self.js("""T.error(() => {
            const inner = T.add('box', T.grid.id);
            T.P.place(T.model, T.grid.id, { kind: 'auto', parentId: inner.id });
        })"""))

    def test_attached_without_container_form_only_on_edges(self):
        self.assertIn("only go on an edge", self.js("T.error(() => T.add('badge', T.grid.id))"))
        self.assertIn("no edges", self.js(
            "T.error(() => T.P.place(T.model, T.M.create('badge'), { kind: 'edge', hostId: T.page.id, side: 'n' }))"))

    def test_page_cannot_be_placed(self):
        self.assertIn("page cannot", self.js("T.error(() => T.P.place(T.model, T.M.create('page'), { kind: 'auto', parentId: T.grid.id }))"))

    def test_conversion_both_ways(self):
        result = self.js("""(() => {
            const host = T.add('box', T.grid.id);
            const att = T.M.create('attachedSimple'); att.props.label = 'AC'; att.props.value = '15';
            T.P.place(T.model, att, { kind: 'edge', hostId: host.id, side: 'n' }, { edgeLength: T.edgeLength });
            const box = T.P.place(T.model, att.id, { kind: 'auto', parentId: T.grid.id });
            const forward = [box.type, box.props.title, box.children.map(c => c.type + ':' + c.props.text).join()];
            const blocked = T.error(() => T.P.place(T.model, box.id, { kind: 'edge', hostId: host.id, side: 'n' }, { edgeLength: T.edgeLength }));
            box.children = [];
            const back = T.P.place(T.model, box.id, { kind: 'edge', hostId: host.id, side: 'n' }, { edgeLength: T.edgeLength });
            return { forward, blocked, back: back.type };
        })()""")
        self.assertEqual(result["forward"], ["simple", "AC", "text:15"])
        self.assertIn("Empty the", result["blocked"])
        self.assertEqual(result["back"], "attachedSimple")

    def test_edge_fit_uses_full_edge_length(self):
        # A 26 mm edge fits three 8 mm items with 1 mm gaps (26 mm), not a fourth.
        result = self.js("""(() => {
            const host = T.add('box', T.grid.id);
            const options = { edgeLength: () => 26 };
            const put = () => T.error(() => T.P.place(T.model, T.M.create('badge'), { kind: 'edge', hostId: host.id, side: 'n' }, options));
            return [put(), put(), put(), put()];
        })()""")
        self.assertEqual(result[:3], [None, None, None])
        self.assertEqual(result[3], "That edge is full.")

    def test_old_corner_items_move_to_edges(self):
        result = self.js("""(() => {
            const badge = id => ({ id, type: 'badge' });
            const model = T.M.normalize({ pages: [{ type: 'page', children: [{ type: 'box', place: { x: 1, y: 1 },
                edges: { n: { items: [badge('mid')] } }, corners: { nw: badge('nw'), ne: badge('ne'), se: badge('se') } }] }] });
            const box = model.pages[0].children[0];
            return [box.edges.n.items.map(i => i.id), box.edges.s.items.map(i => i.id), 'corners' in box];
        })()""")
        self.assertEqual(result, [["nw", "mid", "ne"], ["se"], False])

    def test_insert_tracks_on_occupied_cell(self):
        result = self.js("""(() => {
            const first = T.add('simple', T.grid.id);
            const text = T.P.place(T.model, T.M.create('text'), { kind: 'insert', parentId: T.grid.id, axis: 'x', at: 1, x: 1, y: 1 });
            return [T.grid.layout.cols, text.place.x, first.place.x];
        })()""")
        self.assertEqual(result, [3, 1, 2])

    def test_old_container_types_become_box(self):
        result = self.js("""(() => {
            const model = T.M.normalize({ pages: [{ type: 'page', children: [
                { type: 'shadowbox', props: { title: 'A' }, place: { x: 1, y: 1 } },
                { type: 'feature', props: { style: 'fancy' }, place: { x: 2, y: 1 } }] }] });
            return model.pages[0].children.map(c => [c.type, c.props.border, c.props.title]);
        })()""")
        self.assertEqual(result, [["box", "shadow", "A"], ["box", "fancy", ""]])

    def test_page_does_not_insert_tracks(self):
        self.assertIn("taken", self.js(
            "T.error(() => T.P.place(T.model, T.M.create('text'), { kind: 'insert', parentId: T.page.id, axis: 'x', at: 1, x: 1, y: 1 }))"))

    def test_fixed_to_free_compacts_rows(self):
        result = self.js("""(() => {
            const a = T.P.place(T.model, T.M.create('text'), { kind: 'cell', parentId: T.grid.id, x: 1, y: 2 });
            T.P.setLayout(T.model, T.grid.id, { mode: 'free' });
            return [a.place.y, a.place.h, T.grid.layout.mode];
        })()""")
        self.assertEqual(result, [1, 1, "free"])

    def test_free_rows_beside_and_below(self):
        result = self.js("""(() => {
            const box = T.add('box', T.grid.id);
            T.P.setLayout(T.model, box.id, { mode: 'free', cols: 2 });
            const a = T.add('text', box.id);
            const b = T.P.place(T.model, T.M.create('text'), { kind: 'row', parentId: box.id, refId: a.id, where: 'right' });
            const c = T.P.place(T.model, T.M.create('text'), { kind: 'row', parentId: box.id, refId: a.id, where: 'above' });
            const full = T.error(() => T.P.place(T.model, T.M.create('text'), { kind: 'row', parentId: box.id, refId: a.id, where: 'right' }));
            return [[a.place.x, a.place.y], [b.place.x, b.place.y], [c.place.x, c.place.y], full];
        })()""")
        self.assertEqual(result[:3], [[1, 2], [2, 2], [1, 1]])
        self.assertIn("No free column", result[3])

    def test_shrinking_span_clamps_visible_size(self):
        result = self.js("""(() => {
            const s = T.add('text', T.grid.id);
            T.P.setPlace(T.model, s.id, { w: 2 });
            T.P.setPlace(T.model, s.id, { width: 2 });
            T.P.setPlace(T.model, s.id, { w: 1 });
            return [s.place.w, s.place.width, T.error(() => T.P.setPlace(T.model, s.id, { width: 2 }))];
        })()""")
        self.assertEqual(result[:2], [1, 1])
        self.assertIn("larger than the column span", result[2])

    def test_increasing_tracks_appends_and_decreasing_rescales(self):
        result = self.js("""(() => {
            const s = T.P.place(T.model, T.M.create('text'), { kind: 'cell', parentId: T.grid.id, x: 2, y: 2 });
            T.P.setLayout(T.model, T.grid.id, { cols: 4 });
            const grown = [s.place.x, s.place.w];
            T.P.setLayout(T.model, T.grid.id, { cols: 2 });
            return [grown, [s.place.x, s.place.w]];
        })()""")
        self.assertEqual(result, [[2, 1], [1, 1]])


class EditorUiTests(EditorTestCase):
    """End-to-end flows through the toolbar, sidebar and pointer."""

    def test_every_type_renders(self):
        self.edit()
        labels = self.page.eval_on_selector_all(".ui-add button", "buttons => buttons.map(b => b.textContent)")
        for label in labels:
            self.page.keyboard.press("Escape")
            self.add(label)
        types = set(self.js("[...document.querySelectorAll('#sheet .el[data-type]')].map(e => e.dataset.type)"))
        self.assertTrue({"box", "simple", "shield", "statblock", "attacks", "spellslots",
                         "spells", "inventory", "skills", "saves", "maxuses", "text", "banner"} <= types)
        self.assertIn("Select an element in a grid", self.status())

    def test_click_add_attaches_to_selected_element(self):
        self.edit()
        self.add("Simple box")
        self.add("Attached badge")
        self.assertEqual(self.js("SheetEditor.selected().slot"), {"kind": "edge", "side": "n"})

    def test_drag_converts_attached_box_into_cell_and_back(self):
        self.edit()
        self.add("Box")
        span = self.page.locator(".ui-selection label").filter(has=self.page.locator("xpath=self::*[normalize-space(text())='R. Span']")).locator("input")
        span.fill("3")
        span.press("Tab")
        shadow = self.box("#sheet [data-type=box]")
        self.drag(".ui-add button:text-is('Attached simple box')", shadow["x"] + shadow["width"] - 1, shadow["y"] + shadow["height"] / 2)
        self.assertEqual(self.js("SheetEditor.selected().slot.side"), "e")
        body = self.box(".el-page > .el-body")
        self.drag("#sheet [data-type=attachedSimple]", body["x"] + body["width"] * 0.85, body["y"] + body["height"] * 0.6)
        self.assertEqual(self.js("SheetEditor.selected().node.type"), "simple")
        self.assertEqual(self.status(), "Placed the Simple box.")
        simple = self.box("#sheet .el-page > .el-body > .el-area > [data-type=simple]")
        shadow = self.box("#sheet [data-type=box]")
        self.drag((simple["x"] + simple["width"] / 2, simple["y"] + simple["height"] / 2), shadow["x"] + 1, shadow["y"] + shadow["height"] / 2)
        self.assertEqual(self.js("[SheetEditor.selected().node.type, SheetEditor.selected().slot.side]"), ["attachedSimple", "w"])

    def test_invalid_drop_shows_error_and_changes_nothing(self):
        self.edit()
        self.add("Simple box")
        before = self.js("JSON.stringify(SheetEditor.model)")
        body = self.box(".el-page > .el-body")
        self.drag(".ui-add button:text-is('Attached badge')", body["x"] + body["width"] / 2, body["y"] + body["height"] / 2)
        self.assertIn("no edges", self.status())
        self.assertEqual(self.js("JSON.stringify(SheetEditor.model)"), before)

    def test_resize_handle_changes_span_with_one_undo_step(self):
        self.edit()
        self.add("Box")
        handle = self.box(".ui-handle[data-side=s]")
        self.drag((handle["x"] + 4, handle["y"] + 4), handle["x"] + 4, handle["y"] + 200)
        self.assertEqual(self.js("SheetEditor.selected().node.place.h"), 3)
        self.page.click("[data-action=undo]")
        self.assertEqual(self.js("SheetEditor.selected().node.place.h"), 1)

    def test_title_moves_below_top_edge_items(self):
        self.edit()
        self.add("Box")
        title = self.page.locator(".ui-selection label").filter(has=self.page.locator("xpath=self::*[normalize-space(text())='Title']")).locator("input")
        title.fill("Notes")
        title.press("Tab")
        self.add("Attached badge")
        item = self.box("#sheet [data-type=box] > .el-edge[data-side=n] > .el")
        text = self.box("#sheet [data-type=box] [data-prop=title]")
        self.assertGreaterEqual(text["y"], item["y"] + item["height"] - 0.5)

    def test_text_editing_and_undo(self):
        self.edit()
        self.add("Box")
        title = self.page.locator(".ui-selection label").filter(has=self.page.locator("xpath=self::*[normalize-space(text())='Title']")).locator("input")
        title.fill("Notes")
        title.press("Tab")
        self.page.locator("#sheet [data-type=box] [data-prop=title]").dblclick()
        self.page.keyboard.press("End")
        self.page.keyboard.type("!")
        self.page.keyboard.press("Enter")
        self.assertEqual(self.js("SheetEditor.model.pages[0].children[0].props.title"), "Notes!")
        self.page.click("[data-action=undo]")
        self.assertEqual(self.js("SheetEditor.model.pages[0].children[0].props.title"), "Notes")

    def test_saved_file_round_trips(self):
        self.edit()
        self.add("Stat block")
        self.add("Text")
        html = self.js("SheetEditor.serialize()")
        before = self.js("JSON.stringify(SheetEditor.model)")
        saved = ROOT / "tests" / "_roundtrip.html"
        saved.write_text(html, encoding="utf-8")
        try:
            self.page.goto(saved.as_uri())
            self.page.wait_for_selector("#sheet-ui", state="attached")
            self.assertEqual(self.js("JSON.stringify(SheetEditor.model)"), before)
            self.assertFalse(self.js("SheetEditor.dirty()"))
        finally:
            saved.unlink()

    def test_inventory_catalog_and_visibility(self):
        self.edit()
        self.add("Inventory")
        self.page.locator(".ui-inventory label", has_text="Search repository catalog").locator("input").fill("Antitoxin")
        self.page.click(".ui-inventory button:text-is('Add catalog item')")
        self.assertIn("Antitoxin", self.page.inner_text("#sheet [data-type=inventory]"))
        self.page.locator(".ui-inventory input[type=checkbox]").first.uncheck()
        self.assertNotIn("Antitoxin", self.page.inner_text("#sheet [data-type=inventory]"))

    def test_preview_and_print_hide_editor(self):
        self.edit()
        self.add("Simple box")
        self.edit()
        self.assertTrue(self.js("document.querySelector('.ui-sidebar').hidden"))
        self.assertEqual(self.page.locator(".ui-selected").count(), 0)
        self.page.emulate_media(media="print")
        self.assertEqual(self.js("getComputedStyle(document.getElementById('sheet-ui')).display"), "none")


if __name__ == "__main__":
    unittest.main()
