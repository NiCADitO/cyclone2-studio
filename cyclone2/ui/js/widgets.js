// Live visual pieces: the controller diagram, stick scope and trigger meter.

import { h } from "./dom.js";

export const LABELS = {
  A: "A", B: "B", X: "X", Y: "Y",
  LB: "LB", RB: "RB", LT: "LT", RT: "RT",
  LS: "Left stick click", RS: "Right stick click",
  VIEW: "View", MENU: "Menu", HOME: "Home", CAPTURE: "Capture", M: "M",
  L4: "L4 (back left)", R4: "R4 (back right)",
  DPAD_UP: "D-pad up", DPAD_DOWN: "D-pad down", DPAD_LEFT: "D-pad left", DPAD_RIGHT: "D-pad right",
};

const BODY =
  "M150,84 C200,70 260,68 320,68 C380,68 440,70 490,84 C548,100 588,220 606,310 C616,362 584,392 550,380 " +
  "C512,366 478,306 438,290 L202,290 C162,306 128,366 90,380 C56,392 24,362 34,310 C52,220 92,100 150,84 Z";

const STICKS = { LS: [190, 158], RS: [388, 236] };
const NUB_TRAVEL = 14;

function part(key, shape, label, labelAt, extraClass = "") {
  return h("g", { "data-key": key }, h(shape.tag, { class: `part ${extraClass}`.trim(), ...shape.attrs }),
    label ? h("text", { x: labelAt[0], y: labelAt[1] }, label) : null, h("title", null, LABELS[key] || key));
}
const circle = (cx, cy, r) => ({ tag: "circle", attrs: { cx, cy, r } });
const rect = (x, y, width, height, rx = 6) => ({ tag: "rect", attrs: { x, y, width, height, rx } });

/**
 * The controller drawing. `update(inputs)` lights what is pressed and moves
 * the sticks; with `onPick`, parts can be clicked (used to choose a button).
 */
export function createPad({ onPick, hide = [] } = {}) {
  const fills = {
    LT: h("rect", { class: "trig-fill", x: 118, y: 18, width: 0, height: 26, rx: 8 }),
    RT: h("rect", { class: "trig-fill", x: 426, y: 18, width: 0, height: 26, rx: 8 }),
  };
  const nubs = {
    LS: h("circle", { class: "nub", cx: STICKS.LS[0], cy: STICKS.LS[1], r: 20 }),
    RS: h("circle", { class: "nub", cx: STICKS.RS[0], cy: STICKS.RS[1], r: 20 }),
  };
  const parts = [
    part("LT", rect(118, 18, 96, 26, 8), "LT", [166, 31]),
    part("RT", rect(426, 18, 96, 26, 8), "RT", [474, 31]),
    part("LB", rect(110, 50, 112, 24, 10), "LB", [166, 62]),
    part("RB", rect(418, 50, 112, 24, 10), "RB", [474, 62]),
    h("path", { class: "body", d: BODY }),
    part("LS", circle(...STICKS.LS, 36), "", [0, 0]),
    part("RS", circle(...STICKS.RS, 36), "", [0, 0]),
    part("DPAD_UP", rect(241, 197, 22, 30, 5), "", [0, 0]),
    part("DPAD_DOWN", rect(241, 245, 22, 30, 5), "", [0, 0]),
    part("DPAD_LEFT", rect(213, 225, 30, 22, 5), "", [0, 0]),
    part("DPAD_RIGHT", rect(261, 225, 30, 22, 5), "", [0, 0]),
    part("A", circle(452, 190, 15), "A", [452, 190]),
    part("B", circle(484, 158, 15), "B", [484, 158]),
    part("X", circle(420, 158, 15), "X", [420, 158]),
    part("Y", circle(452, 126, 15), "Y", [452, 126]),
    part("VIEW", rect(268, 150, 28, 16, 8), "", [0, 0]),
    part("MENU", rect(344, 150, 28, 16, 8), "", [0, 0]),
    part("HOME", circle(320, 116, 15), "", [0, 0]),
    part("CAPTURE", circle(320, 160, 8), "", [0, 0]),
    part("M", rect(304, 252, 32, 18, 9), "M", [320, 261]),
    part("L4", rect(88, 300, 46, 28, 12), "L4", [111, 314], "back"),
    part("R4", rect(506, 300, 46, 28, 12), "R4", [529, 314], "back"),
  ].filter((node) => !hide.includes(node.getAttribute("data-key")));

  const node = h("svg", { class: "pad", viewBox: "0 0 640 400", role: "img", "aria-label": "Controller" }, parts);
  const byKey = {};
  for (const group of node.querySelectorAll("[data-key]")) byKey[group.getAttribute("data-key")] = group;
  for (const key of ["LT", "RT"]) if (byKey[key]) byKey[key].insertBefore(fills[key], byKey[key].querySelector("text"));
  for (const key of ["LS", "RS"]) if (byKey[key]) byKey[key].append(nubs[key]);

  if (onPick) {
    for (const [key, group] of Object.entries(byKey)) {
      group.classList.add("pick");
      group.setAttribute("tabindex", "0");
      group.setAttribute("role", "button");
      group.addEventListener("click", () => onPick(key));
      group.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onPick(key); } });
    }
  }

  let lit = new Set();
  return {
    node,
    update(inputs) {
      const now = new Set(inputs.pressed);
      for (const key of lit) if (!now.has(key) && byKey[key]) byKey[key].classList.remove("down");
      for (const key of now) if (!lit.has(key) && byKey[key]) byKey[key].classList.add("down");
      lit = now;
      fills.LT.setAttribute("width", (96 * inputs.lt) / 255);
      fills.RT.setAttribute("width", (96 * inputs.rt) / 255);
      for (const [key, value] of [["LS", inputs.ls], ["RS", inputs.rs]]) {
        nubs[key].setAttribute("cx", STICKS[key][0] + ((value[0] - 128) / 128) * NUB_TRAVEL);
        nubs[key].setAttribute("cy", STICKS[key][1] + ((value[1] - 128) / 128) * NUB_TRAVEL);
      }
    },
    select(key) {
      for (const [name, group] of Object.entries(byKey)) group.classList.toggle("sel", name === key);
    },
    mark(keys) {
      for (const [name, group] of Object.entries(byKey)) group.classList.toggle("changed", keys.has(name));
    },
    /** Grey out parts that cannot show anything in the current view. */
    dim(keys) {
      const off = new Set(keys);
      for (const [name, group] of Object.entries(byKey)) group.classList.toggle("off", off.has(name));
    },
  };
}

/**
 * A round plot of one stick: where it physically is (ring) and what the
 * game receives (dot), with the dead zone and outer limit drawn in.
 */
export function createScope() {
  const R = 90;
  const inner = h("circle", { class: "dz", cx: 100, cy: 100, r: 0 });
  const outer = h("circle", { class: "outer", cx: 100, cy: 100, r: R });
  const physical = h("circle", { class: "phy", cx: 100, cy: 100, r: 7 });
  const output = h("circle", { class: "out", cx: 100, cy: 100, r: 4.5 });
  const node = h("svg", { class: "scope", viewBox: "0 0 200 200", role: "img", "aria-label": "Stick position" },
    h("circle", { class: "ring", cx: 100, cy: 100, r: R + 4 }),
    h("line", { class: "axis", x1: 6, y1: 100, x2: 194, y2: 100 }), h("line", { class: "axis", x1: 100, y1: 6, x2: 100, y2: 194 }),
    inner, outer, physical, output);
  const place = (dot, value) => {
    dot.setAttribute("cx", 100 + ((value[0] - 128) / 127) * R);
    dot.setAttribute("cy", 100 + ((value[1] - 128) / 127) * R);
  };
  return {
    node,
    update(phy, out) { place(physical, phy); place(output, out); },
    zones(startPercent, endPercent) {
      inner.setAttribute("r", (R * startPercent) / 100);
      outer.setAttribute("r", (R * endPercent) / 100);
    },
  };
}

/** A bar for one trigger: output as the fill, physical travel as a marker. */
export function createMeter() {
  const zoneStart = h("div", { class: "zone", style: "left:0;width:0" });
  const zoneEnd = h("div", { class: "zone", style: "right:0;width:0" });
  const output = h("div", { class: "out" });
  const physical = h("div", { class: "phy" });
  const node = h("div", { class: "meter" }, zoneStart, zoneEnd, output, physical);
  return {
    node,
    update(phy, out) {
      output.style.width = `${(out / 255) * 100}%`;
      physical.style.left = `calc(${(phy / 255) * 100}% - 1.5px)`;
    },
    zones(startPercent, endPercent) {
      zoneStart.style.width = `${startPercent}%`;
      zoneEnd.style.width = `${100 - endPercent}%`;
    },
  };
}

export function percent(value) {
  return `${Math.round((value / 255) * 100)}%`;
}

/** Stick axis as -100..100. */
export function axis(value) {
  return Math.round(((value - 128) / 127) * 100);
}
