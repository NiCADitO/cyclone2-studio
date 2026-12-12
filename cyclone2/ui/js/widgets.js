// Live visual pieces: the controller diagram, stick scope and trigger meter.

import { h } from "./dom.js";

export const LABELS = {
  A: "A", B: "B", X: "X", Y: "Y",
  LB: "LB", RB: "RB", LT: "LT", RT: "RT",
  LS: "Left stick click", RS: "Right stick click",
  VIEW: "View", MENU: "Menu", HOME: "Home", CAPTURE: "Share", M: "M",
  L4: "L4 (back left)", R4: "R4 (back right)",
  DPAD_UP: "D-pad up", DPAD_DOWN: "D-pad down", DPAD_LEFT: "D-pad left", DPAD_RIGHT: "D-pad right",
};

// The picture is an original schematic. Where each button sits follows the
// "Device Layout" figure in GameSir's Cyclone 2 manual: front view, with the
// bumpers and triggers showing above the top edge and the two back buttons
// drawn dashed where they sit behind the grips.
export const PAD_VIEW = { x: 64, y: 2, width: 592, height: 468 };
const AT = {
  HOME: [360, 120], VIEW: [296, 122], MENU: [424, 122], CAPTURE: [360, 158], M: [360, 281],
  LS: [234, 170], RS: [430, 247],
  Y: [492, 134], X: [457, 168], B: [527, 168], A: [492, 202],
  LB: [242, 67], RB: [478, 67], LT: [244, 31], RT: [476, 31],
  L4: [206, 338], R4: [514, 338],
};
const BODY =
  "M360 82 C300 80 244 82 200 88 C174 92 158 106 148 126 C122 178 98 252 88 328 " +
  "C82 378 90 422 114 442 C138 460 172 454 192 428 C218 390 246 342 286 322 C302 316 322 316 360 316 " +
  "C398 316 418 316 434 322 C474 342 502 390 528 428 C548 454 582 460 606 442 C630 422 638 378 632 328 " +
  "C622 252 598 178 572 126 C562 106 546 92 520 88 C476 82 420 80 360 82 Z";
// Drawn before the body, which hides their lower edge: the bumper shows over the body, the trigger over the bumper.
const SHOULDERS = {
  LT: "M198 72 L198 32 C198 20 208 12 220 12 L268 12 C280 12 290 20 290 32 L290 72 Z",
  RT: "M522 72 L522 32 C522 20 512 12 500 12 L452 12 C440 12 430 20 430 32 L430 72 Z",
  LB: "M172 100 C166 80 186 58 212 52 L292 50 C300 50 304 55 304 63 L304 110 Z",
  RB: "M548 100 C554 80 534 58 508 52 L428 50 C420 50 416 55 416 63 L416 110 Z",
};
const BACK = { L4: "M189 314 L221 314 L225 342 L208 364 L187 348 Z", R4: "M531 314 L499 314 L495 342 L512 364 L533 348 Z" };
const DPAD =
  "M280 224 Q280 219 285 219 L299 219 Q304 219 304 224 L304 237 L317 237 Q322 237 322 242 L322 256 Q322 261 317 261 " +
  "L304 261 L304 274 Q304 279 299 279 L285 279 Q280 279 280 274 L280 261 L267 261 Q262 261 262 256 L262 242 Q262 237 267 237 L280 237 Z";
// Each arm of the D-pad: the part that lights up, then the larger area that takes the click (it reaches outwards, away from the other arms).
const DPAD_ARMS = {
  DPAD_UP: [[280, 219, 24, 20], [277, 207, 30, 30]], DPAD_DOWN: [[280, 259, 24, 20], [277, 261, 30, 30]],
  DPAD_LEFT: [[262, 237, 20, 24], [250, 234, 30, 30]], DPAD_RIGHT: [[302, 237, 20, 24], [304, 234, 30, 30]],
};
const TRIGGER_TOP = 12; // y of a trigger's top edge
const TRIGGER_SHOWN = 38; // how much of its height shows above the bumper
const NUB_TRAVEL = 12;
const TEXT_PX = 11.5; // lettering never shows smaller than this on screen
let pads = 0;

/**
 * The controller drawing. `update(inputs)` lights what is pressed and moves the
 * sticks. With `onPick`, a part can be clicked to choose that button, except
 * those in `fixed`. `tabStops: false` keeps the parts out of the Tab order, for a
 * page that has its own control for every button. The names written beside the
 * buttons have the class "name", so such a page can hide them.
 */
export function createPad({ onPick, fixed = [], tabStops = true } = {}) {
  const id = ++pads;
  const name = (key) => { // an SVG <title>: the tooltip, and the name a screen reader gives the part
    const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
    title.textContent = LABELS[key] || key;
    return title;
  };
  const group = (key, ...children) => h("g", { "data-key": key }, children, name(key));
  const text = (x, y, value) => h("text", { x, y }, value);
  const nameAt = (x, y, value) => h("text", { class: "name", x, y }, value);
  const hit = (key) => h("rect", { class: "hit", x: AT[key][0] - 15, y: AT[key][1] - 15, width: 30, height: 30 }); // small buttons get a 30-unit click area
  const icon = (d) => h("path", { class: "ic", d });

  const fills = {};
  const shoulder = (key) => {
    const [x, y] = AT[key];
    const parts = [h("path", { class: "part", d: SHOULDERS[key] })];
    if (!(key in { LT: 1, RT: 1 })) {
      parts.push(nameAt(key === "LB" ? x + 10 : x - 10, y + 1, key));
      return group(key, parts);
    }
    // A trigger shows how far it is pulled as a bar rising inside it. Its name is written twice,
    // light above the bar and dark on it, each clipped to its side, so it reads at any pull.
    const clip = (part, shape) => h("clipPath", { id: `pad${id}-${key}-${part}` }, shape);
    const use = (part) => `url(#pad${id}-${key}-${part})`;
    const band = () => h("rect", { x: x - 50, y: 0, width: 100, height: 0 });
    const bar = h("rect", { class: "trig-fill", "clip-path": use("shape"), x: x - 50, y: 0, width: 100, height: 0 });
    fills[key] = { bar, above: band(), on: band() };
    const dark = nameAt(x, y + 1, key);
    dark.classList.add("inked");
    parts.push(clip("shape", h("path", { d: SHOULDERS[key] })), clip("above", fills[key].above), clip("on", fills[key].on), bar,
      h("g", { "clip-path": use("above") }, nameAt(x, y + 1, key)), h("g", { "clip-path": use("on") }, dark));
    return group(key, parts);
  };
  const nubs = {};
  const stick = (key) => {
    nubs[key] = h("circle", { class: "nub", cx: AT[key][0], cy: AT[key][1], r: 24 });
    return group(key, h("circle", { class: "part", cx: AT[key][0], cy: AT[key][1], r: 38 }), nubs[key]);
  };
  const face = (key) => group(key, h("circle", { class: "part", cx: AT[key][0], cy: AT[key][1], r: 17 }), text(AT[key][0], AT[key][1] + 1, key));
  const [hx, hy] = AT.HOME, [vx, vy] = AT.VIEW, [mx, my] = AT.MENU, [sx, sy] = AT.CAPTURE, [bx, by] = AT.M;

  const node = h("svg", { class: "pad", viewBox: `${PAD_VIEW.x} ${PAD_VIEW.y} ${PAD_VIEW.width} ${PAD_VIEW.height}`, role: "img", "aria-label": "Controller" },
    shoulder("LT"), shoulder("RT"), shoulder("LB"), shoulder("RB"),
    h("path", { class: "body", d: BODY }),
    stick("LS"), stick("RS"),
    h("path", { class: "part", d: DPAD }),
    Object.entries(DPAD_ARMS).map(([key, [[x, y, width, height], [ax, ay, aw, ah]]]) => group(key,
      h("rect", { class: "hit", x: ax, y: ay, width: aw, height: ah }), h("rect", { class: "part arm", x, y, width, height, rx: 5 }))),
    face("Y"), face("X"), face("B"), face("A"),
    group("HOME", h("circle", { class: "part", cx: hx, cy: hy, r: 17 }), icon(`M${hx - 7} ${hy} L${hx} ${hy - 7} L${hx + 7} ${hy} M${hx - 5} ${hy - 1} V${hy + 6} H${hx + 5} V${hy - 1}`)),
    group("VIEW", hit("VIEW"), h("ellipse", { class: "part", cx: vx, cy: vy, rx: 14, ry: 9.5, transform: `rotate(-24 ${vx} ${vy})` }),
      icon(`M${vx - 5} ${vy - 4} h6 v5 h-6 z M${vx - 2} ${vy - 1} h6 v5 h-6 z`)),
    group("MENU", hit("MENU"), h("ellipse", { class: "part", cx: mx, cy: my, rx: 14, ry: 9.5, transform: `rotate(24 ${mx} ${my})` }),
      icon(`M${mx - 5} ${my - 4} h10 M${mx - 5} ${my} h10 M${mx - 5} ${my + 4} h10`)),
    group("CAPTURE", hit("CAPTURE"), h("rect", { class: "part", x: sx - 13, y: sy - 8.5, width: 26, height: 17, rx: 6 }), h("circle", { class: "ic", cx: sx, cy: sy, r: 3 })),
    group("M", h("rect", { class: "part", x: bx - 20, y: by - 12, width: 40, height: 24, rx: 12 }), text(bx, by + 1, "M")),
    ["L4", "R4"].map((key) => group(key, h("path", { class: "part back", d: BACK[key] }), nameAt(AT[key][0], AT[key][1], key))),
    nameAt(vx - 4, vy + 24, "View"), nameAt(mx + 4, my + 24, "Menu"), nameAt(sx, sy + 21, "Share"));

  const byKey = {};
  for (const part of node.querySelectorAll("[data-key]")) byKey[part.getAttribute("data-key")] = part;

  if (onPick) {
    for (const [key, part] of Object.entries(byKey)) {
      if (fixed.includes(key)) continue;
      part.classList.add("pick");
      part.addEventListener("click", () => onPick(key));
      if (!tabStops) continue;
      part.setAttribute("tabindex", "0");
      part.setAttribute("role", "button");
      part.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onPick(key); } });
    }
  }

  // Lettering is sized in drawing units, so it shrinks with the picture: make it larger in a small picture.
  const fitText = (width) => {
    if (width > 0) node.style.setProperty("--pad-text", `${Math.min(19, Math.max(14, (TEXT_PX * PAD_VIEW.width) / width)).toFixed(1)}px`);
  };
  if (typeof ResizeObserver === "function") new ResizeObserver((entries) => fitText(entries[0].contentRect.width)).observe(node);

  const BELOW = TRIGGER_TOP + TRIGGER_SHOWN + 10; // past the part of a trigger that shows
  const pull = (key, value) => {
    const top = value ? TRIGGER_TOP + TRIGGER_SHOWN * (1 - value / 255) : BELOW;
    const { bar, above, on } = fills[key];
    for (const rect of [bar, on]) { rect.setAttribute("y", top); rect.setAttribute("height", BELOW - top); }
    above.setAttribute("height", top);
  };
  pull("LT", 0);
  pull("RT", 0);

  let lit = new Set();
  return {
    node,
    update(inputs) {
      const now = new Set(inputs.pressed);
      for (const key of lit) if (!now.has(key) && byKey[key]) byKey[key].classList.remove("down");
      for (const key of now) if (!lit.has(key) && byKey[key]) byKey[key].classList.add("down");
      lit = now;
      for (const [key, value] of [["LT", inputs.lt], ["RT", inputs.rt]]) pull(key, value);
      for (const [key, value] of [["LS", inputs.ls], ["RS", inputs.rs]]) {
        nubs[key].setAttribute("cx", AT[key][0] + ((value[0] - 128) / 128) * NUB_TRAVEL);
        nubs[key].setAttribute("cy", AT[key][1] + ((value[1] - 128) / 128) * NUB_TRAVEL);
      }
    },
    select(key) {
      for (const [name, part] of Object.entries(byKey)) part.classList.toggle("sel", name === key);
    },
    /** Grey out parts that cannot show or do anything in the current view. */
    dim(keys) {
      const off = new Set(keys);
      for (const [name, part] of Object.entries(byKey)) part.classList.toggle("off", off.has(name));
    },
    /** Where a point of the drawing lands in a picture shown `width` pixels wide. */
    place(x, y, width) {
      const scale = width / PAD_VIEW.width;
      return [(x - PAD_VIEW.x) * scale, (y - PAD_VIEW.y) * scale];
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
