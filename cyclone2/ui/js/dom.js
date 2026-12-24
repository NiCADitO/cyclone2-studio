// Small DOM helpers and the form controls every page uses.

const SVG_NS = "http://www.w3.org/2000/svg";
const SVG_TAGS = new Set(["svg", "g", "path", "circle", "rect", "line", "text", "polyline", "polygon", "ellipse", "defs", "clipPath"]);

/** Create an element: h("div", {class: "x", onclick: fn}, child, "text", ...). */
export function h(tag, attrs, ...children) {
  const node = SVG_TAGS.has(tag) ? document.createElementNS(SVG_NS, tag) : document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on") && typeof value === "function") node.addEventListener(key.slice(2), value);
    else if (key === "class") node.setAttribute("class", value);
    else if (key === "html") node.innerHTML = value;
    else if (key in node && !SVG_TAGS.has(tag) && key !== "list") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return node;
}

export function clear(node) {
  while (node.firstChild) node.firstChild.remove();
  return node;
}

const FOCUSABLE = "button, select, input, summary, [tabindex]";

/**
 * Run `rebuild`, which replaces what is inside `container`, then put keyboard
 * focus back on the control in the same position. Without this, re-drawing a
 * panel drops focus to the top of the page after every choice.
 */
export function keepFocus(container, rebuild) {
  const stops = () => [...container.querySelectorAll(FOCUSABLE)];
  const index = stops().indexOf(document.activeElement);
  rebuild();
  if (index < 0) return;
  const again = stops();
  const target = again[Math.min(index, again.length - 1)];
  if (target) target.focus({ preventScroll: true }); // the page stays where the user scrolled it
}

export function svgIcon(path) {
  return h("svg", { viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": "1.8", "stroke-linecap": "round", "stroke-linejoin": "round", html: path });
}

export function card(title, hint, ...children) {
  return h("section", { class: "card" }, title ? h("header", null, h("div", null, h("h2", null, title), hint ? h("p", null, hint) : null)) : null, children);
}

export function pageHead(title, text, ...actions) {
  return h("div", { class: "page-head" }, h("div", null, h("h1", null, title), text ? h("p", null, text) : null), actions.length ? h("div", { class: "row" }, actions) : null);
}

function paintRange(input) {
  const min = Number(input.min), max = Number(input.max);
  input.style.setProperty("--fill", `${((Number(input.value) - min) / (max - min || 1)) * 100}%`);
}

/** A labelled slider. onInput fires while dragging with the numeric value. */
export function slider({ label, hint, min = 0, max = 100, step = 1, value, unit = "", format, onInput }) {
  const show = (v) => (format ? format(v) : `${v}${unit}`);
  const val = h("span", { class: "val" }, show(value));
  const input = h("input", {
    type: "range", min, max, step, value, "aria-label": label,
    oninput: () => { paintRange(input); val.textContent = show(Number(input.value)); onInput(Number(input.value)); },
  });
  paintRange(input);
  const node = h("div", { class: "field" }, h("label", null, h("span", null, label), val), input, hint ? h("div", { class: "hint" }, hint) : null);
  node.set = (v) => { input.value = v; paintRange(input); val.textContent = show(Number(input.value)); };
  node.input = input;
  return node;
}

export function toggle({ label, hint, checked, onChange }) {
  const input = h("input", { type: "checkbox", checked: !!checked, onchange: () => onChange(input.checked) });
  const node = h("label", { class: "switch" }, h("span", { class: "txt" }, h("b", null, label), hint ? h("span", null, hint) : null), input, h("span", { class: "knob" }));
  node.set = (v) => { input.checked = !!v; };
  return node;
}

/** options: [{value, label}] or [{group, options: [...]}]. */
export function select({ label, hint, options, value, onChange }) {
  const build = (opt) => h("option", { value: String(opt.value), selected: String(opt.value) === String(value) }, opt.label);
  const input = h("select", { onchange: () => onChange(input.value) },
    options.map((opt) => (opt.group ? h("optgroup", { label: opt.group }, opt.options.map(build)) : build(opt))));
  input.value = String(value);
  if (!label) return input;
  const node = h("div", { class: "field" }, h("label", null, h("span", null, label)), input, hint ? h("div", { class: "hint" }, hint) : null);
  node.input = input;
  return node;
}

export function segmented({ options, value, onChange }) {
  const node = h("div", { class: "seg", role: "radiogroup" });
  // The buttons are made once and only re-marked, so focus stays on the one just used.
  const buttons = options.map((opt) => h("button", { type: "button", role: "radio", onclick: () => { paint(opt.value); onChange(opt.value); } }, opt.label));
  const paint = (current) => options.forEach((opt, index) => {
    buttons[index].setAttribute("aria-checked", String(opt.value === current));
    buttons[index].classList.toggle("on", opt.value === current);
  });
  node.append(...buttons);
  paint(value);
  node.set = paint;
  return node;
}

export function field(label, control, hint) {
  return h("div", { class: "field" }, h("div", { class: "label" }, h("span", null, label)), control, hint ? h("div", { class: "hint" }, hint) : null);
}

export function button(label, onClick, kind = "") {
  return h("button", { type: "button", class: `btn ${kind}`.trim(), onclick: onClick }, label);
}

export function toast(message, isError = false) {
  const node = h("div", { class: `toast${isError ? " error" : ""}`, role: isError ? "alert" : "status" }, message);
  document.getElementById("toasts").append(node);
  setTimeout(() => node.remove(), isError ? 7000 : 3200);
}

let dialogs = 0;

/**
 * Show a modal dialog and return the function that closes it. While it is open
 * Tab stays inside it and Escape cancels; closing returns focus to where it was.
 */
function showDialog({ title, content, actions, focus, onCancel }) {
  const opener = document.activeElement;
  const titleId = `dialog-title-${++dialogs}`;
  const box = h("div", { class: "dialog", role: "dialog", "aria-modal": "true", "aria-labelledby": titleId },
    h("h2", { id: titleId }, title), content, h("div", { class: "row" }, actions));
  const veil = h("div", { class: "veil", onclick: (event) => { if (event.target === veil && event.detail < 2 && box.isConnected) onCancel(); } }, box);
  const onKey = (event) => {
    if (event.key === "Escape") { event.preventDefault(); onCancel(); return; }
    if (event.key !== "Tab") return;
    const stops = [...box.querySelectorAll("button, input, select")].filter((node) => !node.disabled);
    const first = stops[0];
    const last = stops[stops.length - 1];
    const leaving = event.shiftKey ? document.activeElement === first : document.activeElement === last;
    if (leaving || !box.contains(document.activeElement)) { event.preventDefault(); (event.shiftKey ? last : first).focus(); }
  };
  document.addEventListener("keydown", onKey, true);
  document.body.append(veil);
  focus.focus();
  return () => {
    document.removeEventListener("keydown", onKey, true);
    box.remove();
    veil.style.background = "none"; // it stays a moment longer, unseen, to catch the second half of a double click
    setTimeout(() => veil.remove(), 400);
    if (opener && opener.isConnected && typeof opener.focus === "function") opener.focus();
  };
}

/** Ask before something that cannot be undone from the page. Resolves true/false. */
export function confirmDialog({ title, text, ok = "Continue", danger = false }) {
  return new Promise((resolve) => {
    const finish = (answer) => { close(); resolve(answer); };
    const cancel = button("Cancel", () => finish(false), "ghost");
    const okButton = button(ok, () => finish(true), danger ? "danger" : "primary");
    // A destructive question opens on Cancel, so pressing Enter out of habit cannot confirm it.
    const close = showDialog({ title, content: h("p", null, text), actions: [cancel, okButton], focus: danger ? cancel : okButton, onCancel: () => finish(false) });
  });
}

/** Ask for a line of text. Resolves the string, or null if cancelled. */
export function promptDialog({ title, text, value = "", ok = "Save", maxBytes = 0 }) {
  return new Promise((resolve) => {
    const input = h("input", { type: "text", value, "aria-label": title });
    const fits = () => !maxBytes || new TextEncoder().encode(input.value).length <= maxBytes;
    const finish = (answer) => { close(); resolve(answer); };
    const submit = () => { if (fits()) finish(input.value.trim()); };
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); submit(); } }); // or the same key press would go on to click the button that gets focus back
    input.addEventListener("input", () => { okButton.toggleAttribute("disabled", !fits()); });
    const okButton = button(ok, submit, "primary");
    const close = showDialog({ title, content: [text ? h("p", null, text) : null, input], actions: [button("Cancel", () => finish(null), "ghost"), okButton], focus: input, onCancel: () => finish(null) });
    input.select();
  });
}
