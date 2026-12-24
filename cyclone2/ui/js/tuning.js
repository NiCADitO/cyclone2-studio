// Shared editors for analogue inputs: dead zones, response curves, and
// "what this axis controls" (used by sticks, triggers and motion).

import { button, clear, field, h, keepFocus, segmented, select, slider, toggle } from "./dom.js";
import { forget, keep, takeBack } from "./kept.js";
import { keyOptions } from "./keys.js";

// ---- response curves ---------------------------------------------------------
//
// The controller stores a curve as five points. The first and last are the
// corners of the active range; the middle three are positions inside that
// range on a 0-255 scale, so they stay valid when the dead zones move.

const CURVE_TYPES = [
  { value: 0, label: "Linear" },
  { value: 1, label: "Curved" },
  { value: 2, label: "S-curve" },
  { value: 3, label: "Custom" },
];

function bezier(t, p0, p1, p2, p3) {
  const u = 1 - t;
  return [0, 1].map((k) => u * u * u * p0[k] + 3 * u * u * t * p1[k] + 3 * u * t * t * p2[k] + t * t * t * p3[k]);
}

/** The three middle points (0-255) for a built-in curve shape. */
export function presetPoints(type, curvature) {
  const c = Math.max(0, Math.min(100, curvature)) / 100;
  let first = [0, 0];
  let second = [1, 1];
  if (type === 1) { first = [0.5 * c, 0.5 * (1 - c)]; second = [1 - 0.5 * (1 - c), 1 - 0.5 * c]; }
  if (type === 2) { first = [0.5 * (1 - c), 0.5 * c]; second = [1 - 0.5 * (1 - c), 1 - 0.5 * c]; }
  return [0.25, 0.5, 0.75].map((t) => bezier(t, [0, 0], first, second, [1, 1]).map((value) => Math.round(value * 255)));
}

/** A curve as the editor sees it, whether or not one is stored yet. */
export function curveView(curve) {
  if (!curve.on) return { type: 0, curvature: 100, middle: presetPoints(0, 100) };
  const type = curve.type >= 0 && curve.type <= 3 ? curve.type : 3;
  return { type, curvature: Math.min(100, curve.curvature), middle: curve.points.slice(1, 4).map((point) => [point[0], point[1]]) };
}

function storeCurve(curve, view) {
  curve.on = 1;
  curve.type = view.type;
  curve.curvature = view.curvature;
  curve.points = [[0, 0], ...view.middle.map((point) => [point[0], point[1]]), [255, 255]];
}

const PLOT = 220;
const PAD = 12;
const SPAN = PLOT - 2 * PAD;
const px = (percentX) => PAD + (percentX / 100) * SPAN;
const py = (percentY) => PLOT - PAD - (percentY / 100) * SPAN;

/**
 * Curve picker with a plot. `curve` and `zone` are edited in place;
 * onChange() is called after every edit. Returns {node, redraw(), live(%)}.
 */
export function curveEditor({ curve, zone, onChange }) {
  let view = curveView(curve);
  const windowOf = () => (zone.on ? zone : { start: 0, end: 100, anti_start: 0, anti_end: 100 });
  const absolute = (point) => {
    const w = windowOf();
    return [w.start + (point[0] / 255) * (w.end - w.start), w.anti_start + (point[1] / 255) * (w.anti_end - w.anti_start)];
  };

  const dead = h("rect", { class: "dead", x: PAD, y: PAD, width: 0, height: SPAN });
  const line = h("polyline", { class: "line" });
  const nowLine = h("line", { class: "nowline", x1: 0, x2: 0, y1: PAD, y2: PLOT - PAD, visibility: "hidden" });
  const nowDot = h("circle", { class: "now", r: 4, visibility: "hidden" });
  const handles = [0, 1, 2].map((index) => h("circle", { class: "handle", r: 7, tabindex: "0", role: "slider", "aria-label": `Curve point ${index + 1}` }));
  const grid = [25, 50, 75].flatMap((mark) => [
    h("line", { class: "gridline", x1: px(mark), x2: px(mark), y1: PAD, y2: PLOT - PAD }),
    h("line", { class: "gridline", y1: py(mark), y2: py(mark), x1: PAD, x2: PLOT - PAD }),
  ]);
  const plot = h("svg", { class: "curve", viewBox: `0 0 ${PLOT} ${PLOT}`, role: "img", "aria-label": "Response curve: movement left to right, output bottom to top" },
    h("rect", { class: "frame", x: PAD, y: PAD, width: SPAN, height: SPAN, rx: 4 }), grid,
    h("line", { class: "diag", x1: px(0), y1: py(0), x2: px(100), y2: py(100) }), dead, line, nowLine, nowDot, handles);

  const corners = () => {
    const w = windowOf();
    return [[0, 0], [w.start, 0], [w.start, w.anti_start], ...view.middle.map(absolute), [w.end, w.anti_end], [100, w.anti_end]];
  };

  function redraw() {
    const w = windowOf();
    dead.setAttribute("width", px(w.start) - PAD);
    const path = corners();
    line.setAttribute("points", path.map(([x, y]) => `${px(x).toFixed(1)},${py(y).toFixed(1)}`).join(" "));
    handles.forEach((handle, index) => {
      const [x, y] = absolute(view.middle[index]);
      handle.setAttribute("cx", px(x));
      handle.setAttribute("cy", py(y));
      handle.classList.toggle("fixed", view.type !== 3);
      handle.setAttribute("visibility", view.type === 3 ? "visible" : "hidden");
    });
  }

  /** Output (%) the stored curve gives for a physical position (%). */
  function outputAt(percentX) {
    const path = corners();
    for (let index = 1; index < path.length; index += 1) {
      const [x0, y0] = path[index - 1];
      const [x1, y1] = path[index];
      if (percentX <= x1) return x1 === x0 ? y1 : y0 + ((percentX - x0) / (x1 - x0)) * (y1 - y0);
    }
    return path[path.length - 1][1];
  }

  function movePoint(index, x, y) {
    const before = index === 0 ? [0, 0] : view.middle[index - 1];
    const after = index === 2 ? [255, 255] : view.middle[index + 1];
    view.middle[index] = [
      Math.round(Math.max(before[0] + 3, Math.min(after[0] - 3, x))),
      Math.round(Math.max(before[1] + 3, Math.min(after[1] - 3, y))),
    ];
    storeCurve(curve, view);
    redraw();
    onChange();
  }

  handles.forEach((handle, index) => {
    let dragging = false;
    handle.addEventListener("pointerdown", (event) => { if (view.type !== 3) return; dragging = true; handle.setPointerCapture(event.pointerId); event.preventDefault(); });
    handle.addEventListener("pointerup", () => { dragging = false; });
    handle.addEventListener("pointercancel", () => { dragging = false; });
    handle.addEventListener("pointermove", (event) => {
      if (!dragging) return;
      const box = plot.getBoundingClientRect();
      const w = windowOf();
      const percentX = (((event.clientX - box.left) / box.width) * PLOT - PAD) / SPAN * 100;
      const percentY = ((PLOT - PAD) - ((event.clientY - box.top) / box.height) * PLOT) / SPAN * 100;
      movePoint(index, ((percentX - w.start) / (w.end - w.start)) * 255, ((percentY - w.anti_start) / (w.anti_end - w.anti_start)) * 255);
    });
    handle.addEventListener("keydown", (event) => {
      const steps = { ArrowLeft: [-4, 0], ArrowRight: [4, 0], ArrowUp: [0, 4], ArrowDown: [0, -4] }[event.key];
      if (!steps || view.type !== 3) return;
      event.preventDefault();
      movePoint(index, view.middle[index][0] + steps[0], view.middle[index][1] + steps[1]);
    });
  });

  const shape = slider({
    label: "Shape", min: 0, max: 100, value: view.curvature,
    onInput: (value) => { view.curvature = value; view.middle = presetPoints(view.type, value); storeCurve(curve, view); redraw(); onChange(); },
  });
  const shapeHint = h("div", { class: "hint" });
  const customHint = h("div", { class: "hint" }, "Drag the three points. Left to right is how far you move; bottom to top is how much the game receives.");
  const extras = h("div", { class: "stack" });

  function showExtras() {
    clear(extras);
    if (view.type === 1 || view.type === 2) {
      shapeHint.textContent = view.type === 1
        ? "50 is a straight line. Higher is gentler near the start (finer aim), lower reacts faster."
        : "50 is a straight line. Lower is gentle at both ends and fast in the middle; higher is the reverse.";
      shape.set(view.curvature);
      extras.append(shape, shapeHint);
    } else if (view.type === 3) {
      extras.append(customHint);
    } else {
      extras.append(h("div", { class: "hint" }, "Output follows your movement evenly. Right for most games."));
    }
  }

  const types = segmented({
    options: CURVE_TYPES, value: view.type,
    onChange: (type) => {
      if (type === view.type) return;
      if (view.type === 3) keep(curve, "points", view.middle);
      view.type = type;
      // A curve drawn by hand comes back; the first time, it starts from the shape that was showing.
      if (type === 3) view.middle = takeBack(curve, "points") || view.middle;
      else view.middle = presetPoints(type, view.curvature);
      storeCurve(curve, view);
      showExtras();
      redraw();
      onChange();
    },
  });

  showExtras();
  redraw();
  return {
    node: h("div", { class: "stack" }, types, h("div", { class: "grid", style: "grid-template-columns:minmax(0,260px) minmax(0,1fr);align-items:start" }, plot, extras)),
    redraw,
    live(percentX) {
      const x = Math.max(0, Math.min(100, percentX));
      nowLine.setAttribute("visibility", "visible");
      nowDot.setAttribute("visibility", "visible");
      nowLine.setAttribute("x1", px(x));
      nowLine.setAttribute("x2", px(x));
      nowDot.setAttribute("cx", px(x));
      nowDot.setAttribute("cy", py(outputAt(x)));
    },
  };
}

// ---- dead zones ----------------------------------------------------------------

/**
 * Four sliders for a dead zone. `zone` is edited in place. `text` supplies
 * the wording for this kind of input: {start, end, min, max} hints.
 */
export function zoneControls({ zone, text, onChange, warnBelow = 0, warning = "" }) {
  const warn = h("div", { class: "pill warn", style: "white-space:normal" }, warning);
  const update = () => { zone.on = 1; warn.classList.toggle("hidden", !(warnBelow && zone.start < warnBelow)); onChange(); };
  const pair = (lowKey, highKey, lowLabel, highLabel, lowHint, highHint) => {
    const low = slider({
      label: lowLabel, hint: lowHint, min: 0, max: 99, unit: "%", value: zone[lowKey],
      onInput: (value) => { zone[lowKey] = value; if (zone[highKey] <= value) { zone[highKey] = value + 1; high.set(zone[highKey]); } update(); },
    });
    const high = slider({
      label: highLabel, hint: highHint, min: 1, max: 100, unit: "%", value: zone[highKey],
      onInput: (value) => { zone[highKey] = value; if (zone[lowKey] >= value) { zone[lowKey] = value - 1; low.set(zone[lowKey]); } update(); },
    });
    return [low, high];
  };
  warn.classList.toggle("hidden", !(warnBelow && zone.start < warnBelow));
  return h("div", { class: "stack" },
    pair("start", "end", "Inner dead zone", "Outer dead zone", text.start, text.end),
    warnBelow ? warn : null,
    h("hr", { class: "divider" }),
    pair("anti_start", "anti_end", "Minimum output", "Maximum output", text.min, text.max));
}

// ---- what an axis controls -------------------------------------------------------

const OUTPUTS = [
  { value: 1, label: "Left stick" },
  { value: 2, label: "Right stick" },
  { value: 3, label: "Buttons or keys" },
  { value: 4, label: "Mouse pointer" },
];

/** An output block as the editor sees it, whether or not one is stored yet. */
export function outputView(output, defaultTarget) {
  if (output.on) return output;
  return { ...output, target: defaultTarget, flip_x: 0, flip_y: 0, axis_ratio: 50, mouse_dpi: 50, cross: 0 };
}

/**
 * Editor for where a stick's (or motion's) movement goes. `output` is edited
 * in place. `outerKey` adds the extra "pushed to the edge" key sticks have.
 */
export function outputControls({ output, defaultTarget, meta, outerKey = false, onChange }) {
  const node = h("div", { class: "stack" });
  const keys = keyOptions(meta, { exclude: ["HOME", "L4", "R4", "LS_UP", "LS_DOWN", "LS_LEFT", "LS_RIGHT", "RS_UP", "RS_DOWN", "RS_LEFT", "RS_RIGHT"], includeEmpty: "Nothing" });
  const touch = (changes) => {
    Object.assign(output, outputView(output, defaultTarget), changes, { on: 1 });
    onChange();
  };

  const build = () => keepFocus(node, draw);

  function draw() {
    const view = outputView(output, defaultTarget);
    clear(node);
    node.append(
      select({ label: "Controls", options: OUTPUTS, value: view.target, onChange: (value) => { touch({ target: Number(value) }); build(); } }),
      slider({
        label: "Left-right / up-down balance", min: 0, max: 100, value: view.axis_ratio,
        format: (value) => (value === 50 ? "even" : value < 50 ? `left-right +${50 - value}` : `up-down +${value - 50}`),
        hint: "At even, both directions are equally sensitive. All the way to one side leaves only that direction.",
        onInput: (value) => touch({ axis_ratio: value }),
      }),
      h("div", { class: "grid cols-2" },
        toggle({ label: "Invert left-right", checked: view.flip_x, onChange: (on) => touch({ flip_x: on ? 1 : 0 }) }),
        toggle({ label: "Invert up-down", checked: view.flip_y, onChange: (on) => touch({ flip_y: on ? 1 : 0 }) })));

    if (view.target === 4) {
      node.append(slider({ label: "Pointer speed", min: 0, max: 100, value: view.mouse_dpi, onInput: (value) => touch({ mouse_dpi: value }) }));
    }
    if (view.target === 3) {
      const picker = (label, key) => select({ label, options: keys, value: view[key] || "", onChange: (value) => touch({ [key]: value }) });
      const preset = (label, values) => button(label, () => { touch(values); build(); }, "sm");
      node.append(...[
        h("hr", { class: "divider" }),
        h("div", { class: "row between" }, h("b", null, "Direction keys"),
          h("div", { class: "row" },
            preset("D-pad", { up: "DPAD_UP", down: "DPAD_DOWN", left: "DPAD_LEFT", right: "DPAD_RIGHT", ...(outerKey ? { outer: "NO_FUNCTION" } : {}) }),
            preset("WASD", { up: "KEY_W", down: "KEY_S", left: "KEY_A", right: "KEY_D", ...(outerKey ? { outer: "KEY_LSHIFT" } : {}) }))),
        h("div", { class: "grid cols-2" }, picker("Up", "up"), picker("Down", "down"), picker("Left", "left"), picker("Right", "right")),
        outerKey ? field("Pushed all the way to the edge", picker("", "outer"), "An extra key that is held while the stick is at its outer edge, for example Shift to sprint.") : null,
        slider({
          label: "Diagonals", min: 0, max: 100, value: view.cross,
          format: (value) => (value === 0 ? "4 directions only" : value === 50 ? "8 even directions" : value === 100 ? "diagonals only" : String(value)),
          hint: "How wide the areas are where two neighbouring directions are pressed together.",
          onInput: (value) => touch({ cross: value }),
        }),
      ].filter(Boolean));
    }
  }

  build();
  return node;
}

/** Replace `target`'s contents with a deep copy of `source` (keeps the object identity). */
export function copyInto(target, source) {
  forget(target); // a reset is a fresh start
  for (const key of Object.keys(target)) delete target[key];
  Object.assign(target, JSON.parse(JSON.stringify(source)));
}
