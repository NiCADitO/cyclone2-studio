// Sticks: dead zones, response curve, range shape and what each stick controls.

import { button, card, h, pageHead, segmented } from "../dom.js";
import { copyInto, curveEditor, outputControls, zoneControls } from "../tuning.js";
import { axis, createScope } from "../widgets.js";

let remembered = "left";

const ZONE_TEXT = {
  start: "Movement smaller than this is ignored. Raise it if the stick drifts when you let go.",
  end: "Full output is reached at this much travel. Lower it if you cannot reach 100%.",
  min: "The smallest output sent once you leave the dead zone. Raise it for games that have their own built-in dead zone.",
  max: "The largest output the stick can send.",
};

export function mount(root, ctx) {
  let which = remembered;
  const body = h("div");
  let parts = null;

  function build() {
    const stick = ctx.profile.sticks[which];
    const save = () => ctx.saveProfile();
    const scope = createScope();
    const readout = h("span", { class: "mono muted small" });
    const paintZones = () => scope.zones(stick.deadzone.on ? stick.deadzone.start : 0, stick.deadzone.on ? stick.deadzone.end : 100);
    const curve = curveEditor({ curve: stick.curve, zone: stick.deadzone, onChange: save });
    paintZones();

    body.replaceChildren(h("div", { class: "grid cols-2", style: "align-items:start" },
      h("div", { class: "grid" },
        h("section", { class: "card" },
          h("header", null, h("div", null, h("h2", null, "Live"), h("p", null, "Ring: where the stick is. Dot: what the game receives.")), readout),
          scope.node,
          h("div", { class: "field" }, h("div", { class: "label" }, h("span", null, "Range shape")),
            segmented({
              value: stick.raw ? 1 : 0,
              options: [{ value: 0, label: "Circle" }, { value: 1, label: "Square corners" }],
              onChange: (value) => { stick.on = 1; stick.raw = value; save(); },
            }),
            h("div", { class: "hint" }, "Circle suits aiming. Square corners passes the raw sensor range, which makes full diagonals easier to reach."))),
        card("What this stick controls", "Normally itself. It can also act as the other stick, as direction keys, or move the mouse.",
          outputControls({ output: stick.output, defaultTarget: which === "left" ? 1 : 2, meta: ctx.meta, outerKey: true, onChange: () => { stick.on = 1; save(); } }))),
      h("div", { class: "grid" },
        card("Dead zones", null, zoneControls({
          zone: stick.deadzone, text: ZONE_TEXT, warnBelow: 5,
          warning: "Below 5% the stick may not settle at the centre and can drift.",
          onChange: () => { paintZones(); curve.redraw(); save(); },
        })),
        card("Response curve", "How output grows as you push the stick. The line marks where the stick is now.", curve.node))));

    parts = { scope, readout, curve };
  }

  const tabs = segmented({
    value: which,
    options: [{ value: "left", label: "Left stick" }, { value: "right", label: "Right stick" }],
    onChange: (value) => { which = value; remembered = value; build(); if (ctx.app.live) live(ctx.app.live); },
  });
  const reset = button("Reset this stick", () => {
    copyInto(ctx.profile.sticks[which], ctx.meta.defaults.profile.sticks[which]);
    ctx.saveProfile();
    build();
  }, "ghost sm");

  root.append(pageHead("Sticks", `Tuning for profile ${ctx.slot}. Changes are saved to the controller as you make them.`, tabs, reset), body);
  build();

  function live(state) {
    const key = which === "left" ? "ls" : "rs";
    const phy = state.phy[key];
    const out = state.out[key];
    parts.scope.update(phy, out);
    parts.readout.textContent = `x ${String(axis(out[0])).padStart(4)}  y ${String(-axis(out[1])).padStart(4)}`;
    parts.curve.live(Math.min(100, Math.hypot(axis(phy[0]), axis(phy[1]))));
  }

  return { live };
}
