// Starts the editor on a JSON sheet: reads #sheet-data, renders it into <main id="sheet"> and starts editing.
(() => {
  const data = document.getElementById("sheet-data");
  let model;
  try {
    model = window.SheetModel.normalize(JSON.parse(data.textContent));
  } catch (error) {
    throw new Error(`The sheet data is not valid: ${error.message}`);
  }
  const root = document.createElement("main");
  root.id = "sheet";
  data.before(root);
  window.SheetRender.render(model, root);
  window.SheetEditor.start(model, root);
})();
