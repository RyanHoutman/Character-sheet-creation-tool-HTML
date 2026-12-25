// Editor core: state, history, toolbar, selection, inline text editing and saving.
// The sheet is always re-rendered from the model; the DOM is never edited directly.
(() => {
  "use strict";
  const registry = window.SheetRegistry;
  const M = window.SheetModel;
  const P = window.SheetPlacement;

  const E = window.SheetEditor = {
    model: null, root: null, ui: null, selectedId: null, editing: false,
    history: [], future: [], saved: null, fileHandle: null, saving: false, textEdit: null
  };

  const label = node => registry.get(node.type).label;
  const state = () => JSON.stringify(E.model);
  E.dirty = () => state() !== E.saved;

  E.notify = (message, error = false) => {
    const status = E.ui.querySelector(".ui-status");
    status.textContent = message;
    status.classList.toggle("ui-error", error);
  };

  E.guarded = action => {
    try {
      const result = action();
      if (result && typeof result.catch === "function") result.catch(error => E.notify(error.message, true));
      return result;
    } catch (error) {
      E.notify(error.message, true);
      return undefined;
    }
  };

  // Runs a model change on a copy; the copy only replaces the model if nothing threw.
  E.change = (action, message) => {
    const next = M.copy(E.model);
    const result = action(next);
    E.history.push(state());
    if (E.history.length > 100) E.history.shift();
    E.future = [];
    E.model = next;
    E.refresh();
    E.notify(message || "");
    return result;
  };

  E.selected = () => E.selectedId ? M.find(E.model, E.selectedId) : null;

  E.select = nodeId => {
    E.selectedId = nodeId;
    E.refresh(false);
  };

  // Re-render the sheet (unless only the selection changed) and the sidebar.
  E.refresh = (render = true) => {
    if (render) window.SheetRender.render(E.model, E.root);
    if (E.selectedId && !M.find(E.model, E.selectedId)) E.selectedId = null;
    for (const el of E.root.querySelectorAll(".ui-selected")) el.classList.remove("ui-selected");
    if (E.editing && E.selectedId) E.root.querySelector(`[data-id="${E.selectedId}"]`)?.classList.add("ui-selected");
    document.body.classList.toggle("ui-editing", E.editing);
    E.ui.querySelector('[data-action="edit"]').textContent = E.editing ? "Preview" : "Edit sheet";
    E.ui.querySelector('[data-action="undo"]').disabled = !E.history.length;
    E.ui.querySelector('[data-action="redo"]').disabled = !E.future.length;
    for (const button of E.ui.querySelectorAll('[data-action^="save"]')) button.disabled = E.saving;
    E.ui.querySelector(".ui-sidebar").hidden = !E.editing;
    E.sidebar?.();
    E.handles?.();
  };

  function travel(from, to, word) {
    if (!from.length) return;
    to.push(state());
    E.model = JSON.parse(from.pop());
    E.refresh();
    E.notify(`${word}.`);
  }

  // Adds a new element of `type` next to the current selection.
  E.add = type => E.change(model => {
    const node = M.create(type);
    if (M.isAttached(node)) {
      const target = E.selectedId && M.find(model, E.selectedId);
      if (!target || !M.hasEdges(target.node)) throw new Error("Select an element in a grid to attach this to.");
      P.attach(model, node, target.node.id, { edgeLength: E.edgeLength });
      E.selectedId = node.id;
      return;
    }
    const host = P.addHost(model, E.selectedId);
    E.selectedId = P.place(model, node, { kind: "auto", parentId: host.id }).id;
  }, `Added ${registry.get(type).label}.`);

  // Edge length in mm of a rendered element, for the edge-fit rule.
  E.edgeLength = (hostId, side) => {
    const el = E.root.querySelector(`[data-id="${hostId}"]`);
    if (!el) return null;
    const rect = el.getBoundingClientRect();
    return (side === "n" || side === "s" ? rect.width : rect.height) * 25.4 / 96;
  };

  // ---- Inline text editing -------------------------------------------------------------------------
  function startText(target) {
    finishText();
    const el = target.closest("[data-id]");
    if (!el) return;
    E.textEdit = { target, nodeId: el.dataset.id, path: target.dataset.prop, before: target.textContent };
    target.contentEditable = "plaintext-only";
    target.dataset.editing = "";
    target.focus();
    const range = document.createRange();
    range.selectNodeContents(target);
    getSelection().removeAllRanges();
    getSelection().addRange(range);
  }

  function finishText(cancel = false) {
    const edit = E.textEdit;
    if (!edit) return;
    E.textEdit = null;
    edit.target.removeAttribute("contenteditable");
    delete edit.target.dataset.editing;
    const text = edit.target.innerText.replace(/\n$/, "");
    if (cancel || text === edit.before) {
      E.refresh();
      return;
    }
    E.guarded(() => E.change(model => {
      window.SheetContent.setPath(M.get(model, edit.nodeId).node.props, edit.path, text);
    }));
  }
  E.finishText = finishText;

  // ---- Saving -----------------------------------------------------------------------------------------
  const rootFinder = `
  <!-- Set <base> to the repository root: the nearest folder above this sheet that contains README.md -->
  <base href="about:blank">
  <script>
    window.onerror = () => true; // hide the syntax error from loading README.md as a script
    let sheetRoot = new URL("./", location.href).href;
    function tryRoot() {
      document.write(\`<script src="\${sheetRoot}README.md" onload="document.querySelector('base').href = sheetRoot; window.onerror = null" onerror="nextRoot()"><\\/script>\`);
    }
    function nextRoot() {
      const parent = new URL("../", sheetRoot).href;
      if (parent === sheetRoot) window.onerror = null; // reached the top of the drive without finding README.md
      else { sheetRoot = parent; tryRoot(); }
    }
    tryRoot();
  </script>`;

  const escapeHtml = text => text.replace(/[&<>"]/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char]);

  E.serialize = () => {
    finishText();
    const json = JSON.stringify(E.model, null, 1).replace(/</g, "\\u003c");
    return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">${rootFinder}
  <script src="scripts/styles.js"></script>
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>${escapeHtml(document.title || "Character sheet")}</title>
</head>
<body>
<script type="application/json" id="sheet-data">
${json}
</script>
</body>
</html>
`;
  };

  const sheetFileName = decodeURIComponent(location.pathname.split("/").pop()) || "character.html";

  // Remember the file chosen for this sheet so later sessions save straight back to it.
  function handleStore(mode, action) {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open("sheet-editor", 1);
      request.onupgradeneeded = () => request.result.createObjectStore("handles");
      request.onerror = () => reject(request.error);
      request.onsuccess = () => {
        try {
          const transaction = request.result.transaction("handles", mode);
          const result = action(transaction.objectStore("handles"));
          transaction.oncomplete = () => { request.result.close(); resolve(result.result); };
          transaction.onerror = () => { request.result.close(); reject(transaction.error); };
        } catch (error) {
          request.result.close();
          reject(error);
        }
      };
    });
  }
  const rememberHandle = handle => handleStore("readwrite", store => store.put(handle, location.href)).catch(() => {});
  const storedHandle = () => handleStore("readonly", store => store.get(location.href)).catch(() => null);

  async function writable(handle) {
    const options = { mode: "readwrite" };
    if (handle.queryPermission && await handle.queryPermission(options) !== "granted" &&
        await handle.requestPermission(options) !== "granted") {
      throw new DOMException(`Write permission for ${handle.name} was not granted.`, "NotAllowedError");
    }
    return handle.createWritable();
  }

  async function save(pickNew = false) {
    if (E.saving) return;
    if (!window.showSaveFilePicker) {
      E.notify("Direct file writing is unavailable here (use desktop Chrome or Edge). Use Download HTML and place it inside the repository.", true);
      return;
    }
    E.saving = true;
    E.refresh(false);
    let stream = null;
    try {
      const html = E.serialize();
      const saved = state();
      if (pickNew) E.fileHandle = null;
      if (!E.fileHandle && !pickNew) E.fileHandle = await storedHandle() || null;
      if (!E.fileHandle) {
        E.fileHandle = await window.showSaveFilePicker({
          id: "sheet-editor", suggestedName: sheetFileName,
          types: [{ description: "HTML character sheet", accept: { "text/html": [".html"] } }]
        });
        await rememberHandle(E.fileHandle);
      }
      stream = await writable(E.fileHandle);
      await stream.write(html);
      await stream.close();
      stream = null;
      E.saved = saved;
      const other = E.fileHandle.name !== sheetFileName ? ` (this page was opened from ${sheetFileName}; reopen ${E.fileHandle.name} to see the saved copy)` : "";
      E.notify(E.dirty() ? `Saved ${E.fileHandle.name}${other}; newer edits remain unsaved.` : `Saved ${E.fileHandle.name}${other}.`);
    } catch (error) {
      if (stream) await stream.abort().catch(() => {});
      if (error.name === "NotFoundError") E.fileHandle = null;
      if (error.name === "AbortError") E.notify("Save cancelled. Your edits are still here.");
      else E.notify(`Save failed: ${error.message}. Your edits are still here; use Save as… or Download HTML instead.`, true);
    } finally {
      E.saving = false;
      E.refresh(false);
    }
  }

  function download() {
    const url = URL.createObjectURL(new Blob([E.serialize()], { type: "text/html;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = sheetFileName;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    E.notify("HTML downloaded, not overwritten. Place it inside the repository; the original file is unchanged.");
  }

  // ---- Actions ----------------------------------------------------------------------------------------
  E.actions = {
    edit: () => { finishText(); E.editing = !E.editing; E.refresh(false); },
    save: () => save(false),
    "save-as": () => save(true),
    download,
    undo: () => travel(E.history, E.future, "Undone"),
    redo: () => travel(E.future, E.history, "Redone"),
    "add-page": () => E.change(model => {
      const page = M.create("page");
      model.pages.push(page);
      E.selectedId = page.id;
    }, "Added a page."),
    parent: () => {
      const found = E.selected();
      if (!found?.parent) throw new Error("This element has no parent.");
      E.select(found.parent.id);
    },
    duplicate: () => E.change(model => {
      E.selectedId = P.duplicate(model, E.selectedId, { edgeLength: E.edgeLength }).id;
    }, "Duplicated."),
    remove: () => {
      const found = E.selected();
      E.change(model => P.remove(model, E.selectedId), `Removed ${label(found.node)}.`);
    },
    left: () => E.change(model => P.move(model, E.selectedId, "left")),
    right: () => E.change(model => P.move(model, E.selectedId, "right")),
    up: () => E.change(model => P.move(model, E.selectedId, "up")),
    down: () => E.change(model => P.move(model, E.selectedId, "down"))
  };

  function buildUi() {
    const ui = document.createElement("div");
    ui.id = "sheet-ui";
    ui.innerHTML = `
      <div class="ui-toolbar" role="toolbar" aria-label="Sheet editor">
        <button type="button" data-action="edit">Edit sheet</button>
        <button type="button" data-action="save">Save HTML</button>
        <button type="button" data-action="save-as">Save as…</button>
        <button type="button" data-action="download">Download HTML</button>
        <button type="button" data-action="undo">Undo</button>
        <button type="button" data-action="redo">Redo</button>
        <button type="button" data-action="add-page" class="ui-edit-only">Add page</button>
        <span class="ui-status" role="status" aria-live="polite"></span>
      </div>
      <aside class="ui-sidebar" hidden>
        <section class="ui-panel ui-add" aria-label="Add"></section>
        <section class="ui-panel ui-selection" aria-label="Selection"></section>
        <section class="ui-panel ui-inventory" aria-label="Inventory" hidden></section>
      </aside>`;
    ui.addEventListener("click", event => {
      const action = event.target.closest("[data-action]")?.dataset.action;
      if (action && E.actions[action]) E.guarded(E.actions[action]);
    });
    document.body.appendChild(ui);
    return ui;
  }

  function bindSheet() {
    E.root.addEventListener("click", event => {
      if (!E.editing || E.textEdit?.target.contains(event.target) || E.suppressClick) return;
      const el = event.target.closest("[data-id]");
      if (el) E.select(el.dataset.id);
    });
    E.root.addEventListener("dblclick", event => {
      if (!E.editing) return;
      const target = event.target.closest("[data-prop]");
      if (target) startText(target);
    });
    E.root.addEventListener("focusout", event => {
      if (E.textEdit && event.target === E.textEdit.target) finishText();
    });
    E.root.addEventListener("keydown", event => {
      if (!E.textEdit) return;
      const multiline = E.textEdit.target.classList.contains("el-text");
      // Single-line text commits on Enter; Text elements commit on Ctrl+Enter or by clicking away.
      if (event.key === "Escape") { event.preventDefault(); finishText(true); }
      else if (event.key === "Enter" && (!multiline || event.ctrlKey)) {
        event.preventDefault();
        finishText();
      }
    });
    document.addEventListener("keydown", event => {
      if (!E.editing || E.textEdit || event.target.closest("input, select, textarea")) return;
      const key = event.key.toLowerCase();
      if ((event.ctrlKey || event.metaKey) && key === "z") { event.preventDefault(); E.guarded(event.shiftKey ? E.actions.redo : E.actions.undo); }
      else if ((event.ctrlKey || event.metaKey) && key === "y") { event.preventDefault(); E.guarded(E.actions.redo); }
      else if (event.key === "Delete" && E.selectedId) { event.preventDefault(); E.guarded(E.actions.remove); }
      else if (event.key === "Escape") E.select(null);
    });
    addEventListener("beforeunload", event => {
      if (E.dirty()) event.preventDefault();
    });
  }

  E.start = (model, root) => {
    E.model = model;
    E.root = root;
    E.saved = state();
    E.ui = buildUi();
    bindSheet();
    E.initSidebar?.();
    E.initDrag?.();
    E.refresh();
  };
})();
