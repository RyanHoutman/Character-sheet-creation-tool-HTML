// Model -> DOM. Used by the editor and by saved sheets, so both always look the same.
(() => {
  "use strict";
  const registry = window.SheetRegistry;
  const M = window.SheetModel;
  const alignItems = {
    center: ["center", "center"], "top-left": ["start", "start"], top: ["start", "center"], "top-right": ["start", "end"],
    left: ["center", "start"], right: ["center", "end"], "bottom-left": ["end", "start"], bottom: ["end", "center"],
    "bottom-right": ["end", "end"]
  };
  const edgeJustify = { start: "flex-start", center: "center", end: "flex-end", spread: "space-evenly" };
  const div = (className, attributes = {}) => {
    const element = document.createElement("div");
    element.className = className;
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    return element;
  };

  // Size of `cells` out of a span of `span` cells, including the 1 mm gaps between them.
  const visible = (cells, span, unit) => cells == null || cells >= span ? `100${unit}` :
    `calc((100${unit} - ${span - 1}mm) / ${span} * ${cells} + ${cells - 1}mm)`;

  // Stacked boxes join with the stacked box directly above/below them in the same columns.
  const isStacked = node => node.type === "box" && node.props.border === "stacked";
  function stackPosition(node, siblings, free) {
    if (!isStacked(node)) return null;
    const stacked = siblings.filter(other => other !== node && isStacked(other) &&
      other.place.x === node.place.x && other.place.w === node.place.w);
    const height = item => free ? 1 : item.place.h;
    const above = stacked.some(other => other.place.y + height(other) === node.place.y);
    const below = stacked.some(other => node.place.y + height(node) === other.place.y);
    return above && below ? "middle" : above ? "bottom" : below ? "top" : "lone";
  }

  function aspectOf(node, place, free) {
    const aspect = registry.get(node.type).aspect;
    if (!aspect) return null;
    if (!aspect.steps) return { w: aspect.w, h: aspect.h };
    const a = place.width ?? place.w, b = free ? 1 : place.height ?? place.h;
    return { w: aspect.w * a, h: aspect.h * b };
  }

  function element(node, context) {
    const entry = registry.get(node.type);
    const el = div(`el el-${node.type}`, { "data-id": node.id, "data-type": node.type, "data-category": entry.category });
    if (entry.category === "attached") {
      el.appendChild(window.SheetContent.render(node, context));
      return el;
    }
    const inner = div("el-inner");
    if (entry.category === "container") el.appendChild(div("el-frame"));
    el.appendChild(inner);
    if (entry.category === "container") {
      if (node.type === "box") el.dataset.border = node.props.border;
      const pad = typeof entry.padding === "function" ? entry.padding(node.props) : entry.padding || [0, 0, 0, 0];
      const childContext = { ...context };
      if (node.type === "statblock") {
        const key = node.props.stat;
        const name = key === "custom" ? node.props.statName || "Custom" : registry.stats.find(([value]) => value === key)?.[1] || key;
        childContext.stat = { key, name };
        const title = div("el-title el-stat-name");
        title.textContent = name;
        inner.appendChild(title);
      } else if (entry.title && node.props.title) {
        const title = div("el-title");
        const text = document.createElement("span");
        text.setAttribute("data-prop", "title");
        text.textContent = node.props.title;
        title.appendChild(text);
        inner.appendChild(title);
        if (node.type === "box" && ["stacked", "standalone", "fancy"].includes(node.props.border)) {
          title.appendChild(document.createElement("hr"));
        }
        // Top-edge attachments reach (size - 2) mm into the element; push the title below them.
        const topItems = node.edges?.n.items || [];
        if (topItems.length) {
          const reach = Math.max(...topItems.map(item => registry.get(item.type).size)) - 2;
          title.style.marginTop = `max(0mm, calc(${reach}mm - ${pad[0]} * var(--mm)))`;
        }
      }
      inner.style.setProperty("--pad", pad.map(value => `calc(${value} * var(--mm))`).join(" "));
      inner.appendChild(grid(node, childContext));
    } else {
      inner.appendChild(window.SheetContent.render(node, context));
    }
    return el;
  }

  function attachments(node, el, context) {
    for (const side of M.sides) {
      const edge = node.edges[side];
      if (!edge.items.length) continue;
      const strip = div("el-edge", { "data-side": side, "data-align": edge.align });
      strip.style.justifyContent = edgeJustify[edge.align] || "center";
      // Each end of the strip only makes room for its corner when that corner is occupied.
      const [startCorner, endCorner] = M.sideCorners[side];
      const [start, end] = side === "n" || side === "s" ? ["left", "right"] : ["top", "bottom"];
      strip.style[start] = node.corners[startCorner] ? `${registry.edge.cornerReserve}mm` : "0";
      strip.style[end] = node.corners[endCorner] ? `${registry.edge.cornerReserve}mm` : "0";
      for (const item of edge.items) strip.appendChild(element(item, context));
      el.appendChild(strip);
    }
    for (const corner of M.corners) {
      const item = node.corners[corner];
      if (!item) continue;
      const slot = div("el-corner", { "data-corner": corner });
      slot.appendChild(element(item, context));
      el.appendChild(slot);
    }
  }

  // A container's inner grid. Each child sits in an area wrapper that owns its grid position.
  function grid(container, context) {
    const { mode, cols, rows } = container.layout;
    const free = mode === "free";
    const body = div(`el-body el-${mode}`, { "data-mode": mode });
    body.style.setProperty("--cols", cols);
    body.style.setProperty("--rows", rows);
    const ordered = [...container.children].sort((a, b) => a.place.y - b.place.y || a.place.x - b.place.x);
    for (const child of ordered) {
      const p = child.place;
      const area = div("el-area", { "data-align": p.align });
      area.style.gridColumn = `${p.x} / span ${p.w}`;
      area.style.gridRow = free ? `${p.y}` : `${p.y} / span ${p.h}`;
      const [alignY, alignX] = alignItems[p.align] || alignItems.center;
      area.style.alignItems = alignY;
      area.style.justifyItems = alignX;
      const el = element(child, context);
      el.style.setProperty("--vw", visible(p.width, p.w, "cqw"));
      if (!free) el.style.setProperty("--vh", visible(p.height, p.h, "cqh"));
      const aspect = aspectOf(child, p, free);
      if (aspect) {
        el.classList.add("el-aspect");
        el.style.setProperty("--ratio", `${aspect.w} / ${aspect.h}`);
        el.style.setProperty("--unit", aspect.w);
      }
      const stack = stackPosition(child, container.children, free);
      if (stack) el.dataset.stack = stack;
      attachments(child, el, context);
      area.appendChild(el);
      body.appendChild(area);
    }
    return body;
  }

  function page(node) {
    const sheet = div("page");
    const el = div("el el-page page_cutout", { "data-id": node.id, "data-type": "page", "data-category": "container" });
    el.appendChild(grid(node, {}));
    sheet.appendChild(el);
    return sheet;
  }

  function render(model, host) {
    host.classList.add("el-sheet");
    host.replaceChildren(...model.pages.map(page));
  }

  window.SheetRender = { render, element, visible, stackPosition };
})();
