// Motion: use the controller's tilt and turn sensors as a stick, keys or mouse.

import { button, card, h, keepFocus, pageHead, segmented, select } from "../dom.js";
import { keyLabel } from "../keys.js";
import { copyInto, curveEditor, curveView, outputControls, outputView, zoneControls } from "../tuning.js";

let remembered = "aim";

const MODES = [
  { value: 0, label: "Off" },
  { value: 1, label: "While a button is held" },
  { value: 2, label: "Button switches it on and off" },
  { value: 3, label: "Always on" },
];
const ACTIVATORS = ["DPAD_UP", "DPAD_LEFT", "DPAD_DOWN", "DPAD_RIGHT", "LB", "LT", "LS", "L4", "RB", "RT", "RS", "R4", "A", "B", "X", "Y", "VIEW", "MENU"];
const DEFAULT_TARGET = { aim: 1, tilt: 2 };
const ZONE_TEXT = {
  start: "Movement smaller than this is ignored, so shaky hands do not register.",
  end: "Full output is reached at this much movement.",
  min: "The smallest output sent once you pass the dead zone.",
  max: "The largest output motion can send.",
};

// The controller stores which sensor axes are used as two bits.
const sourceOf = (axes) => (axes === 3 ? "both" : axes === 1 ? "roll" : "yaw");
const AXES = { yaw: 2, roll: 1, both: 3 };

export function mount(root, ctx) {
  let which = remembered;
  const body = h("div");
  const build = () => keepFocus(body, draw);

  function draw() {
    const motion = ctx.profile.motion[which];
    const other = ctx.profile.motion[which === "aim" ? "tilt" : "aim"];
    const save = () => ctx.saveProfile();

    /** Fill in every field the first time motion is switched on, as the controller expects. */
    const complete = () => {
      if (!motion.axes) motion.axes = AXES.yaw;
      if (!motion.trigger_key) motion.trigger_key = "NO_FUNCTION";
      Object.assign(motion.output, outputView(motion.output, DEFAULT_TARGET[which]), { on: 1 });
      if (!motion.curve.on) {
        const view = curveView(motion.curve);
        Object.assign(motion.curve, { on: 1, type: view.type, curvature: view.curvature, points: [[0, 0], ...view.middle, [255, 255]] });
      }
      motion.deadzone.on = 1;
    };

    const curve = curveEditor({ curve: motion.curve, zone: motion.deadzone, onChange: save });
    const sources = [
      { value: "yaw", label: "Turning (like a steering wheel lying flat)" },
      { value: "roll", label: "Tilting side to side" },
      ...(which === "aim" ? [{ value: "both", label: "Both together" }] : []),
    ];
    const needsButton = motion.behaviour === 1 || motion.behaviour === 2;

    body.replaceChildren(h("div", { class: "grid cols-2", style: "align-items:start" },
      h("div", { class: "grid" },
        card("When it is active", which === "aim" ? "Aim re-centres by itself, which suits shooters." : "Tilt holds its position, which suits racing games.",
          select({
            label: "Motion control", options: MODES, value: motion.behaviour,
            onChange: (value) => {
              motion.behaviour = Number(value);
              if (motion.behaviour) { complete(); other.behaviour = 0; } // only one of Aim and Tilt can be on
              save();
              build();
            },
          }),
          needsButton ? select({
            label: "Button", value: motion.trigger_key === "NO_FUNCTION" ? "" : motion.trigger_key,
            options: [{ value: "", label: "Choose…" }, ...ACTIVATORS.map((name) => ({ value: name, label: keyLabel(name) }))],
            onChange: (value) => { motion.trigger_key = value || "NO_FUNCTION"; save(); },
          }) : null,
          other.behaviour ? h("div", { class: "hint muted small" }, `Turning this on switches ${which === "aim" ? "Tilt" : "Aim"} off. Only one can be active.`) : null,
          select({
            label: "Left-right comes from", options: sources, value: sourceOf(motion.axes),
            onChange: (value) => { motion.axes = AXES[value]; save(); },
          })),
        card("What it controls", null,
          outputControls({ output: motion.output, defaultTarget: DEFAULT_TARGET[which], meta: ctx.meta, onChange: save }))),
      h("div", { class: "grid" },
        card("Dead zones", null, zoneControls({ zone: motion.deadzone, text: ZONE_TEXT, onChange: () => { curve.redraw(); save(); } })),
        card("Response curve", "How output grows as you move the controller.", curve.node))));
  }

  const tabs = segmented({
    value: which,
    options: [{ value: "aim", label: "Aim" }, { value: "tilt", label: "Tilt" }],
    onChange: (value) => { which = value; remembered = value; build(); },
  });
  const reset = button("Reset motion", () => {
    for (const name of ["aim", "tilt"]) copyInto(ctx.profile.motion[name], ctx.meta.defaults.profile.motion[name]);
    ctx.saveProfile();
    build();
  }, "ghost sm");

  root.append(
    pageHead("Motion", `Motion control for profile ${ctx.slot}. Changes are saved to the controller as you make them.`, tabs, reset),
    h("div", { class: "pill warn", style: "white-space:normal;margin-bottom:12px" }, "Motion settings are written the way the official app writes them, but have not been tried on a real controller with this app yet."),
    body);
  build();
  return {};
}
