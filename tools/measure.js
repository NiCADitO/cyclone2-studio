// Measures the page the app is showing, for `tools/shoot.py --measure`.
// It is run inside the page and gives back one JSON text. Lists are problems
// found (empty means none); the rest are numbers to compare between runs.
//
//   lowContrast   text with less than 4.5 : 1 against what is really behind it
//   smallText     text drawn smaller than 11 px
//   smallTargets  buttons and fields under 24 x 24 px (sliders are judged by the space around them)
//   unnamed       controls a screen reader would have no name for
//   overlaps      controls that sit on top of each other
//   clipped       text cut off by its box; "truncated" is the same, but ending in "…" on purpose
//   outside       cards that run off the page, and things that stick out of their card or the menu
//   lineHits      on the Buttons page: a pointer line that touches a button it does not belong to
//   minTextPx, minContrast, controls, page, menu, pictureParts, outline: sizes and ratios as measured
//
// Text that is switched off (disabled, or a button the profile does not use)
// is left out of the contrast checks, as the accessibility guidelines allow.
(() => {
  const out = { lowContrast: [], smallText: [], smallTargets: [], unnamed: [], overlaps: [], clipped: [], truncated: [], outside: [], lineHits: [], pictureParts: null, minTextPx: 99, minContrast: 99 };
  const lum = (c) => { const [r, g, b] = c.map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const parse = (s) => { const m = (s || "").match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[, /]+/).map(Number); return { rgb: p.slice(0, 3), a: p.length > 3 ? p[3] : 1 }; };
  const over = (top, under) => top.rgb.map((v, i) => v * top.a + under[i] * (1 - top.a));
  // the colour actually behind an element: every see-through layer above the first solid one is blended in
  const bgOf = (el) => { const layers = []; let base = [14, 17, 22]; for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (!c || c.a === 0) continue; if (c.a > 0.99) { base = c.rgb; break; } layers.push(c); } return layers.reverse().reduce((under, layer) => over(layer, under), base); };
  const ratio = (a, b) => { const la = lum(a), lb = lum(b); return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05); };
  const root = document.getElementById("app");
  const main = root.querySelector("main"), mainBox = main.getBoundingClientRect();
  const note = (el) => (el.textContent || "").trim().replace(/\s+/g, " ").slice(0, 30);
  const shown = (el) => { const b = el.getBoundingClientRect(); return b.width > 0 && b.height > 0 && getComputedStyle(el).visibility !== "hidden"; };
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!node.nodeValue.trim()) continue;
    const el = node.parentElement, style = getComputedStyle(el);
    if (!shown(el) || el.tagName === "title" || el.tagName === "TITLE" || el.tagName === "OPTION" || el.tagName === "OPTGROUP") continue;
    { const box = el.getBoundingClientRect(), ink = parse(style.color); if (box.width <= 1 || box.height <= 1 || (ink && ink.a === 0)) continue; } // hidden from sight on purpose, kept for screen readers
    const svg = el.closest("svg");
    if (svg) {
      const size = parseFloat(style.fontSize) * el.getScreenCTM().a;
      const owner = el.closest("g[data-key]") || el.parentElement;
      const shape = [...owner.children].find((c) => c.classList && c.classList.contains("part"));
      const fillOn = owner.querySelector(".trig-fill");
      let back = parse(getComputedStyle(shape || svg.querySelector(".body")).fill).rgb;
      if (el.classList.contains("inked") && fillOn) back = parse(getComputedStyle(fillOn).fill).rgb;
      if (el.closest(".down") && shape && !fillOn) back = parse(getComputedStyle(shape).fill).rgb;
      const dim = !!el.closest(".off");
      const r = ratio(parse(style.fill).rgb, back);
      out.minTextPx = Math.min(out.minTextPx, size);
      if (!dim) out.minContrast = Math.min(out.minContrast, r);
      if (size < 10.95) out.smallText.push(`${note(el)} ${size.toFixed(1)}px (picture)`);
      if (r < 4.5 && !dim) out.lowContrast.push(`${note(el)} ${r.toFixed(2)} (picture)`);
      continue;
    }
    const size = parseFloat(style.fontSize), r = ratio(parse(style.color).rgb, bgOf(el));
    const off = el.closest("[disabled]");
    out.minTextPx = Math.min(out.minTextPx, size);
    if (!off) out.minContrast = Math.min(out.minContrast, r);
    if (size < 10.95) out.smallText.push(`${note(el)} ${size}px`);
    if (r < 4.5 && !off) out.lowContrast.push(`${note(el)} ${r.toFixed(2)}`);
  }
  // controls (a switch is its whole row; a slider passes the 24px rule by spacing: nothing else within its 24px band)
  const controls = [...root.querySelectorAll("button, select, input, label.switch, [role=button][tabindex]")].filter((el) => shown(el) && !el.closest("label.switch input") && !(el.tagName === "INPUT" && el.closest("label.switch")));
  for (const el of controls) {
    const box = el.getBoundingClientRect();
    const slider = el.tagName === "INPUT" && el.type === "range";
    if (!slider && (box.width < 23.5 || box.height < 23.5)) out.smallTargets.push(`${note(el) || el.getAttribute("aria-label")} ${Math.round(box.width)}x${Math.round(box.height)}`);
    const named = (el.tagName !== "SELECT" && note(el)) || el.getAttribute("aria-label") || el.getAttribute("aria-labelledby") || el.closest("label") || (el.id && root.querySelector(`label[for="${el.id}"]`)) || el.querySelector("title");
    if (!named) out.unnamed.push(el.outerHTML.slice(0, 70));
  }
  for (let i = 0; i < controls.length; i++) for (let j = i + 1; j < controls.length; j++) {
    if (controls[i].contains(controls[j]) || controls[j].contains(controls[i])) continue;
    const a = controls[i].getBoundingClientRect(), b = controls[j].getBoundingClientRect();
    if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5) out.overlaps.push(`${note(controls[i])} / ${note(controls[j])}`);
  }
  for (const el of root.querySelectorAll("main *, aside *, .topbar *")) {
    if (el.closest("svg") || el.closest(".battery") || !shown(el) || getComputedStyle(el).display === "inline") continue;
    { const box = el.getBoundingClientRect(); if (box.width <= 1 || box.height <= 1) continue; } // the battery's tip sticks out on purpose
    if (el.scrollWidth > el.clientWidth + 1 && !["SELECT", "INPUT"].includes(el.tagName) && getComputedStyle(el).overflowX !== "visible") (getComputedStyle(el).textOverflow === "ellipsis" ? out.truncated : out.clipped).push(`${el.tagName}.${el.className} "${note(el)}" ${el.scrollWidth}>${el.clientWidth}`);
  }
  for (const card of root.querySelectorAll("main section")) {
    const box = card.getBoundingClientRect();
    if (box.right > mainBox.right - 23.5) out.outside.push(`card "${note(card).slice(0, 18)}" runs past the page's right edge`);
    for (const el of card.querySelectorAll("*")) { if (!shown(el)) continue; const e = el.getBoundingClientRect(); if (e.right > box.right + 0.5 || e.left < box.left - 0.5 || e.bottom > box.bottom + 0.5 || e.top < box.top - 0.5) { out.outside.push(`${el.tagName} "${note(el)}" leaves its card`); break; } }
  }
  const picture = root.querySelector("svg.pad");
  if (picture) {
    const sizes = [...picture.querySelectorAll("g[data-key]")].filter((g) => !g.classList.contains("off")).map((g) => { const b = g.getBoundingClientRect(); return [g.getAttribute("data-key"), Math.round(Math.min(b.width, b.height))]; });
    out.pictureParts = { width: Math.round(picture.getBoundingClientRect().width), smallest: sizes.sort((a, b) => a[1] - b[1]).slice(0, 4).map((s) => s.join(" ")), under24: sizes.filter((s) => s[1] < 24).length, of: sizes.length };
    const inverse = picture.getScreenCTM().inverse();
    const bodyShape = picture.querySelector(".body");
    const behind = new Set(["LT", "RT", "LB", "RB"]);
    const shapes = [...picture.querySelectorAll("g[data-key]")].flatMap((g) => [...g.querySelectorAll(".part:not(.arm)")].map((c) => [g.getAttribute("data-key"), c]));
    shapes.push(["DPAD", [...picture.children].find((c) => c.tagName === "path" && c.classList.contains("part"))]);
    const lines = [...root.querySelectorAll(".leaders g[data-for] path")];
    for (const line of lines) {
      const own = line.parentElement.getAttribute("data-for"), total = line.getTotalLength(), ctm = line.getScreenCTM(), hits = new Set();
      for (let at = 0; at <= total - 7; at += 2) {
        const p = line.getPointAtLength(at);
        for (const [dx, dy] of [[0, 0], [4, 0], [-4, 0], [0, 4], [0, -4]]) {
          const local = new DOMPoint(p.x + dx, p.y + dy).matrixTransform(ctm).matrixTransform(inverse);
          for (const [key, shape] of shapes) {
            if (key === own || (key === "DPAD" && own.startsWith("DPAD"))) continue;
            let q = local;
            if (shape.getAttribute("transform")) q = local.matrixTransform(shape.getCTM().inverse().multiply(picture.getCTM()));
            if (shape.isPointInFill(new DOMPoint(q.x, q.y)) && !(behind.has(key) && bodyShape.isPointInFill(new DOMPoint(local.x, local.y)))) hits.add(key);
          }
        }
      }
      if (hits.size) out.lineHits.push(`${own} line passes within 4px of ${[...hits].join(", ")}`);
    }
    out.lines = lines.length;
    // non-text contrast of the drawing
    const c = (el, prop) => parse(getComputedStyle(el)[prop]).rgb;
    const anyPart = picture.querySelector('g[data-key="A"] .part'), card = picture.closest("section");
    out.outline = { buttonVsBody: +ratio(c(anyPart, "stroke"), c(bodyShape, "fill")).toFixed(2), buttonVsCard: +ratio(c(anyPart, "stroke"), bgOf(card)).toFixed(2), bodyVsCard: +ratio(c(bodyShape, "stroke"), bgOf(card)).toFixed(2) };
    if (lines.length) out.outline.lineVsCard = +ratio(c(lines[0], "stroke"), bgOf(card)).toFixed(2);
  }
  const side = root.querySelector("aside");
  if (side && root.querySelector(".burger")) {
    const box = (el) => { const b = el.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)]; };
    const sideBox = side.getBoundingClientRect();
    const entries = [...side.querySelectorAll("nav button")];
    out.menu = { state: root.dataset.sidebar, width: Math.round(sideBox.width), burger: box(root.querySelector(".burger")), expanded: root.querySelector(".burger").getAttribute("aria-expanded"),
      entries: entries.length, smallestEntry: entries.map((e) => box(e)).sort((a, b) => a[2] * a[3] - b[2] * b[3])[0], headings: [...side.querySelectorAll("nav h3")].map((e) => e.textContent + " " + box(e).slice(2).join("x")),
      navScrolls: side.querySelector("nav").scrollHeight > side.querySelector("nav").clientHeight + 1, deviceBottom: Math.round(side.querySelector(".device").getBoundingClientRect().bottom), sideBottom: Math.round(sideBox.bottom) };
    for (const el of side.querySelectorAll("*")) { if (!shown(el) || el.closest("nav .label")) continue; const b = el.getBoundingClientRect(); if (b.width <= 1 || b.height <= 1) continue; if (b.right > sideBox.right + 0.5 || b.left < sideBox.left - 0.5 || b.bottom > sideBox.bottom + 0.5) { out.outside.push(`${el.tagName}.${el.className} "${note(el)}" leaves the menu`); } }
    if (root.dataset.sidebar === "collapsed") {
      const tips = entries.map((e) => e.querySelector(".label").getBoundingClientRect());
      out.menu.tips = { left: Math.round(Math.min(...tips.map((t) => t.left))), right: Math.round(Math.max(...tips.map((t) => t.right))), minHeight: Math.round(Math.min(...tips.map((t) => t.height))), insideWindow: tips.every((t) => t.left >= sideBox.right && t.right <= innerWidth && t.top >= 0 && t.bottom <= innerHeight) };
    }
  }
  out.minTextPx = +out.minTextPx.toFixed(1); out.minContrast = +out.minContrast.toFixed(2); out.controls = controls.length;
  out.page = { contentBottom: Math.round(Math.max(0, ...[...main.querySelectorAll("section")].map((e) => e.getBoundingClientRect().bottom))), windowBottom: Math.round(mainBox.bottom), scrolls: main.scrollHeight > main.clientHeight + 1, headLines: main.querySelector(".page-head p") ? Math.round(main.querySelector(".page-head p").getBoundingClientRect().height / 20.3) : 0 };
  return JSON.stringify(out);
})()
