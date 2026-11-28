(() => {
  "use strict";
  if (window.SheetInventory) return;

  function lines(value) {
    const result = (value || "").split(/\r?\n/).map(line => line.trim());
    while (result.length && !result[0]) result.shift();
    while (result.length && !result[result.length - 1]) result.pop();
    return result;
  }

  function read(section) {
    const headers = (section.getAttribute("header") || "").split("_").filter(Boolean);
    let skip = 0;
    const fields = (section.getAttribute("parser") || "").split("_").filter(Boolean).map(field => {
      if (field !== "SKIP") return field;
      return ++skip === 1 ? "CATEGORY" : `SOURCE${skip === 2 ? "" : skip}`;
    });
    const tokens = (section.getAttribute("content") || "").split(/\r?\n/).map(line => line.trim());
    if (!tokens[0]) tokens.shift();
    // Empty field values are real tokens; discard only the outer formatting newline.
    while (tokens.length && !tokens[tokens.length - 1] && (!fields.length || tokens.length % fields.length)) tokens.pop();
    if (tokens.length && (!fields.length || tokens.length % fields.length)) {
      throw new Error("Inventory content does not match its parser columns.");
    }
    const rows = [];
    for (let i = 0; i < tokens.length; i += fields.length) {
      rows.push(Object.fromEntries(fields.map((field, offset) => [field, tokens[i + offset]])));
    }
    const blank = section.getAttribute("emptyrows") || "0";
    if (!/^\d+$/.test(blank) || Number(blank) > 1000) {
      throw new Error("Inventory blank rows must be a whole number between 0 and 1000.");
    }
    return {
      headers, fields, rows, excluded: lines(section.getAttribute("content_exclude")),
      emptyrows: Number(blank), height: section.getAttribute("height") || "low"
    };
  }

  function write(section, model) {
    section.setAttribute("header", model.headers.join("_"));
    section.setAttribute("parser", model.fields.join("_"));
    section.setAttribute("content", model.rows.length
      ? "\n" + model.rows.flatMap(row => model.fields.map(field => row[field] || "")).join("\n") + "\n" : "");
    section.setAttribute("content_exclude", model.excluded.length ? "\n" + model.excluded.join("\n") + "\n" : "");
    section.setAttribute("emptyrows", String(model.emptyrows));
    section.setAttribute("height", model.height);
  }

  function cell(tag, value) {
    const element = document.createElement(tag);
    // Existing inventory data can contain simple emphasis and line breaks.
    const template = document.createElement("template");
    template.innerHTML = value || "";
    const allowed = new Set(["B", "I", "EM", "STRONG", "BR", "SUB", "SUP"]);
    for (const child of Array.from(template.content.querySelectorAll("*"))) {
      if (!allowed.has(child.tagName)) child.replaceWith(document.createTextNode(child.textContent));
      else for (const attribute of Array.from(child.attributes)) child.removeAttribute(attribute.name);
    }
    element.appendChild(template.content);
    return element;
  }

  function renderSection(section) {
    const model = read(section);
    const fragment = document.createDocumentFragment();
    for (const header of model.headers) fragment.appendChild(cell("shaded-text", header));
    const visible = model.rows.filter(row => !model.excluded.includes(row.ITEM));
    for (const row of [...visible, ...Array.from({ length: model.emptyrows }, () => ({}))]) {
      for (const header of model.headers) {
        fragment.appendChild(cell(header === "ATTUNED" ? "checkbox-circle" : "text-underscore", row[header]));
      }
    }
    section.style.gridTemplateColumns = model.headers.map(header =>
      header === "ITEM" ? "1fr" : header === "PLACE" ? "minmax(15mm, max-content)" : "minmax(7mm, max-content)"
    ).join(" ");
    section.style.gridRowGap = section.style.gridRowGap || (model.height === "high" ? "1.6mm" : "0.5mm");
    section.replaceChildren(fragment);
  }

  function renderLine(line) {
    if (!line.hasAttribute("content")) return;
    const tokens = line.getAttribute("content").split("_");
    const widths = {
      3: "10mm 1fr max-content", 4: "10mm 1fr 11mm 8mm",
      5: "10mm 10mm 1fr 11mm 8mm", 6: "10mm 10mm 11mm 1fr 11mm 8mm"
    };
    if (!widths[tokens.length]) throw new Error("Inventory line must have 3, 4, 5, or 6 columns.");
    line.style.gridTemplateColumns = widths[tokens.length];
    line.replaceChildren(...tokens.map(token => token === "<checkbox-circle>"
      ? document.createElement("checkbox-circle")
      : cell(line.getAttribute("header") ? "shaded-text" : "text-underscore", token)));
  }

  function report(element, error) {
    console.error("Inventory rendering failed:", error, element);
    const notice = document.createElement("div");
    notice.dataset.sheetRuntime = "";
    notice.setAttribute("role", "alert");
    notice.textContent = `Inventory error: ${error.message}`;
    element.insertAdjacentElement("afterend", notice);
  }

  window.SheetInventory = { read, write, renderSection, renderLine };
  for (const section of document.querySelectorAll("inventory-section")) {
    // Older inline generators have already populated their sections. Adopt their rendering unchanged.
    if (section.children.length) continue;
    try { renderSection(section); } catch (error) { report(section, error); }
  }
  for (const line of document.querySelectorAll("inventory-line")) {
    if (line.children.length) continue;
    try { renderLine(line); } catch (error) { report(line, error); }
  }
})();
