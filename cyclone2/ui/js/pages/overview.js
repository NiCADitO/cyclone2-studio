// Overview: what is connected, and a live tester for every input.

import { card, clear, h, pageHead, segmented } from "../dom.js";
import { keyLabel } from "../keys.js";
import { LABELS, axis, createMeter, createPad, createScope, percent } from "../widgets.js";

const ORDER = ["A", "B", "X", "Y", "LB", "RB", "LT", "RT", "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "LS", "RS", "VIEW", "MENU", "HOME", "CAPTURE", "M", "L4", "R4"];

function summary(profile) {
  const remapped = [];
  const turbo = [];
  const note = (name, item) => {
    if (item.map_on && item.targets.some((target) => target && target !== name)) remapped.push(name);
    if (item.turbo_on) turbo.push(name);
  };
  for (const [name, item] of Object.entries(profile.buttons)) note(name, item);
  for (const [name, item] of Object.entries(profile.paddles)) note(name, item);
  for (const [name, item] of Object.entries(profile.triggers)) note(name, item);
  const zone = (stick) => (stick.deadzone.on ? `${stick.deadzone.start}–${stick.deadzone.end}%` : "off");
  const short = (name) => keyLabel(name).replace(/ \(.*\)$/, ""); // "L4 (back left)" → "L4"
  // Up to two are named; more than that are counted, with the names in the tooltip.
  const list = (names) => (names.length > 2 ? { text: `${names.length} buttons`, title: names.map(short).join(", ") } : names.length ? names.map(short).join(", ") : "none");
  return [
    ["Remapped", list(remapped)],
    ["Turbo", list(turbo)],
    ["Stick dead zones", `L ${zone(profile.sticks.left)} · R ${zone(profile.sticks.right)}`],
    ["Vibration", `grips ${profile.general.motors.left}% / ${profile.general.motors.right}%`],
  ];
}

export function mount(root, ctx) {
  const { status, profile } = ctx;
  let view = "phy";

  const pad = createPad();
  Object.assign(pad.node.style, { maxWidth: "500px", margin: "0 auto" });
  const pressed = h("div", { class: "pressed-now" }, h("span", { class: "muted small" }, "Pressed now"), h("span", { class: "muted" }, "nothing"));
  let pressedShown = "";
  const viewHint = h("p");
  // Games have no L4, R4 or M button to receive: they only ever see what those are mapped to.
  const paintView = () => {
    pad.dim(view === "out" ? ["L4", "R4", "M"] : []);
    viewHint.textContent = view === "out"
      ? "What a game receives after your remaps. L4, R4 and M are greyed out: games cannot see them, only the buttons or keys you map them to."
      : "Lights up every button you physically press, including the back paddles and M.";
  };
  const scopes = { ls: createScope(), rs: createScope() };
  const meters = { lt: createMeter(), rt: createMeter() };
  const readouts = { ls: h("span", { class: "mono muted small" }), rs: h("span", { class: "mono muted small" }), lt: h("span", { class: "val mono" }), rt: h("span", { class: "val mono" }) };

  for (const [key, name] of [["ls", "left"], ["rs", "right"]]) {
    const zone = profile.sticks[name].deadzone;
    scopes[key].zones(zone.on ? zone.start : 0, zone.on ? zone.end : 100);
  }
  for (const [key, name] of [["lt", "LT"], ["rt", "RT"]]) {
    const zone = profile.triggers[name].deadzone;
    meters[key].zones(zone.on ? zone.start : 0, zone.on ? zone.end : 100);
  }

  const legend = h("div", { class: "legend" },
    h("span", { class: "phy" }, h("i"), "what you do"), h("span", { class: "out" }, h("i"), "what the game receives"));

  const stickBox = (title, key) => h("div", { class: "stack", style: "justify-items:center" },
    h("div", { class: "row between", style: "width:100%" }, h("b", null, title), readouts[key]), scopes[key].node);
  const triggerRow = (title, key) => h("div", { class: "field" }, h("div", { class: "label" }, h("span", null, title), readouts[key]), meters[key].node);

  const connection = status.device.model.includes("dongle") ? "Wireless dongle" : "USB cable";
  const batteryText = (now) => (now.battery === null || now.battery === undefined ? "—" : `${now.battery}%${now.charging ? " (charging)" : ""}`);
  const battery = h("dd", null, batteryText(status));

  const head = pageHead("Overview", "Press buttons and move the sticks to check everything responds. Nothing on this page changes any setting.");
  head.classList.add("overview");
  root.append(
    head,
    h("div", { class: "grid overview-cols" },
      h("div", { class: "grid" },
        h("section", { class: "card" },
          h("header", null, h("div", { style: "flex:1;min-width:220px" }, h("h2", null, "Input tester"), viewHint),
            segmented({ value: view, options: [{ value: "phy", label: "What I press" }, { value: "out", label: "What the game gets" }], onChange: (value) => { view = value; paintView(); if (ctx.app.live) live(ctx.app.live); } })),
          pad.node, pressed),
        card(`Profile ${ctx.slot} at a glance`, null,
          h("dl", { class: "glance" }, summary(profile).map(([name, value]) => h("div", null, h("dt", null, name),
            h("dd", { title: value.title || null }, value.text || value)))))),
      h("div", { class: "grid" },
        h("section", { class: "card" }, h("header", null, h("h2", null, "Sticks"), legend),
          h("div", { class: "grid cols-2" }, stickBox("Left", "ls"), stickBox("Right", "rs"))),
        card("Triggers", null, triggerRow("LT", "lt"), triggerRow("RT", "rt")),
        card("Controller", null, h("dl", { class: "kv" },
          h("dt", null, "Model"), h("dd", null, status.device.model),
          h("dt", null, "Connection"), h("dd", null, connection),
          h("dt", null, "Firmware"), h("dd", null, h("span", { class: "mono" }, status.firmware.controller || "unknown"),
            status.compat && !status.compat.firmware_tested ? h("span", { class: "pill warn", style: "margin-left:8px" }, "not tried with this app") : null),
          status.firmware.dongle ? [h("dt", null, "Dongle firmware"), h("dd", { class: "mono" }, status.firmware.dongle)] : null,
          h("dt", null, "Battery"), battery,
          h("dt", null, "Serial"), h("dd", { class: "mono small" }, status.device.serial || "—"))))));

  paintView();

  function live(state) {
    const shown = state[view];
    pad.update(shown);
    // A trigger is listed from the first bit of travel, with how far it is pulled.
    const pull = { LT: shown.lt, RT: shown.rt };
    const names = ORDER.filter((key) => shown.pressed.includes(key) || pull[key] > 0)
      .map((key) => (key in pull ? `${key} ${percent(pull[key])}` : (LABELS[key] || key).replace(/ \(.*\)$/, "")));
    const text = names.join("|");
    if (text !== pressedShown) { // re-drawn only when it changes: state arrives many times a second
      pressedShown = text;
      clear(pressed).append(h("span", { class: "muted small" }, "Pressed now"),
        ...(names.length ? names.map((name) => h("span", { class: "keycap" }, name)) : [h("span", { class: "muted" }, "nothing")]));
    }
    for (const key of ["ls", "rs"]) {
      scopes[key].update(state.phy[key], state.out[key]);
      readouts[key].textContent = `x ${String(axis(state.out[key][0])).padStart(4)}  y ${String(-axis(state.out[key][1])).padStart(4)}`;
    }
    for (const key of ["lt", "rt"]) {
      meters[key].update(state.phy[key], state.out[key]);
      readouts[key].textContent = percent(state.out[key]);
    }
  }

  return { live, status(now) { battery.textContent = batteryText(now); } };
}
