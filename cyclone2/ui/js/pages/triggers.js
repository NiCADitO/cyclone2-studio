// Triggers: dead zones, hair trigger and response curve for LT and RT.

import { button, card, h, keepFocus, pageHead, segmented, slider } from "../dom.js";
import { copyInto, curveEditor, zoneControls } from "../tuning.js";
import { createMeter, percent } from "../widgets.js";

let remembered = "LT";

const ZONE_TEXT = {
  start: "Travel below this is ignored, so a resting finger does not register.",
  end: "Full output is reached at this much travel. Lower it for a shorter pull.",
  min: "The smallest output sent once you pass the dead zone.",
  max: "The largest output the trigger can send.",
};

const HAIR_MODES = [
  { value: 0, label: "Off" },
  { value: 1, label: "Adaptive" },
  { value: 2, label: "Fixed" },
];
const HAIR_HINTS = {
  0: "The trigger behaves normally over its whole travel.",
  1: "Rapid trigger: it fires as soon as you start pressing and lets go as soon as you start releasing, anywhere in the range below.",
  2: "It fires and releases at set positions inside the range below.",
};

function hairView(hair) {
  const on = (hair.status & 0x80) !== 0;
  const usable = hair.start >= 1 && hair.start < hair.end && hair.end <= 100; // the range stays stored while it is off
  return { mode: on ? ((hair.status & 2) ? 2 : 1) : 0, start: on || usable ? hair.start : 10, end: on || usable ? hair.end : 90 };
}

export function mount(root, ctx) {
  let which = remembered;
  const body = h("div");
  let parts = null;

  function build() {
    const trigger = ctx.profile.triggers[which];
    const save = () => ctx.saveProfile();
    const meter = createMeter();
    const readout = h("span", { class: "val mono" });
    const paintZones = () => meter.zones(trigger.deadzone.on ? trigger.deadzone.start : 0, trigger.deadzone.on ? trigger.deadzone.end : 100);
    const curve = curveEditor({ curve: trigger.curve, zone: trigger.deadzone, onChange: save });
    paintZones();

    const hairBox = h("div", { class: "stack" });
    const paintHair = () => keepFocus(hairBox, drawHair);
    const drawHair = () => {
      const view = hairView(trigger.hair_trigger);
      const store = (changes) => {
        const next = { ...hairView(trigger.hair_trigger), ...changes };
        if (next.mode === 0) {
          trigger.hair_trigger.status = 0;
        } else {
          trigger.hair_trigger.status = 0x80 | (next.mode === 2 ? 2 : 1);
          trigger.hair_trigger.start = next.start;
          trigger.hair_trigger.end = next.end;
        }
        save();
      };
      const start = slider({
        label: "Range starts at", min: 1, max: 99, unit: "%", value: view.start,
        onInput: (value) => { const end = Math.max(hairView(trigger.hair_trigger).end, value + 1); store({ start: value, end }); finish.set(end); },
      });
      const finish = slider({
        label: "Range ends at", min: 2, max: 100, unit: "%", value: view.end,
        onInput: (value) => { const begin = Math.min(hairView(trigger.hair_trigger).start, value - 1); store({ end: value, start: begin }); start.set(begin); },
      });
      hairBox.replaceChildren(
        segmented({ value: view.mode, options: HAIR_MODES, onChange: (mode) => { store({ mode }); paintHair(); } }),
        h("div", { class: "hint muted small" }, HAIR_HINTS[view.mode]),
        ...(view.mode ? [start, finish] : []));
    };
    paintHair();

    body.replaceChildren(h("div", { class: "grid cols-2", style: "align-items:start" },
      h("div", { class: "grid" },
        h("section", { class: "card" },
          h("header", null, h("div", null, h("h2", null, "Live"), h("p", null, "Marker: how far it is pulled. Bar: what the game receives.")), readout),
          meter.node),
        card("Dead zones", null, zoneControls({ zone: trigger.deadzone, text: ZONE_TEXT, onChange: () => { paintZones(); curve.redraw(); save(); } })),
        card("Hair trigger", "Makes the trigger act like a quick button instead of a long analogue pull.", hairBox)),
      h("div", { class: "grid" },
        card("Response curve", "How output grows as you pull the trigger. The line marks where it is now.", curve.node),
        h("p", { class: "muted small" }, "Remapping and turbo for LT and RT are on the Buttons page."))));

    parts = { meter, readout, curve };
  }

  const tabs = segmented({
    value: which,
    options: [{ value: "LT", label: "Left trigger" }, { value: "RT", label: "Right trigger" }],
    onChange: (value) => { which = value; remembered = value; build(); if (ctx.app.live) live(ctx.app.live); },
  });
  const reset = button("Reset this trigger", () => {
    const fresh = ctx.meta.defaults.profile.triggers[which];
    const trigger = ctx.profile.triggers[which];
    copyInto(trigger.deadzone, fresh.deadzone);
    copyInto(trigger.hair_trigger, fresh.hair_trigger);
    copyInto(trigger.curve, fresh.curve);
    ctx.saveProfile();
    build();
  }, "ghost sm");

  root.append(pageHead("Triggers", `Tuning for profile ${ctx.slot}. Changes are saved to the controller as you make them.`, tabs, reset), body);
  build();

  function live(state) {
    const key = which === "LT" ? "lt" : "rt";
    parts.meter.update(state.phy[key], state.out[key]);
    parts.readout.textContent = percent(state.out[key]);
    parts.curve.live((state.phy[key] / 255) * 100);
  }

  return { live };
}
