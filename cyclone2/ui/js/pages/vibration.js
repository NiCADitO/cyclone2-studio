// Vibration: strength of the two grip motors, with a way to feel the result.

import { button, card, h, pageHead, slider, toast, toggle } from "../dom.js";

const LEVELS = ["Off", "Light", "Medium", "Strong", "Maximum"];
const TEST_STRENGTH = 200;
const levelOf = (percent) => Math.max(0, Math.min(4, Math.floor(percent / 25)));

export function mount(root, ctx) {
  const motors = ctx.profile.general.motors;
  let follow = false;
  let pulls = [0, 0];
  let buzzing = false;
  // Live updates only arrive when something changes, so a steady pull is
  // re-sent on a timer to keep the motors going.
  const timer = setInterval(() => {
    if (!follow) return;
    const active = pulls[0] > 0 || pulls[1] > 0;
    if (!active && !buzzing) return;
    buzzing = active;
    ctx.api.vibrate(pulls[0], pulls[1], 400).catch(() => {});
  }, 90);

  const strength = (label, key) => slider({
    label, min: 0, max: 4, value: levelOf(motors[key]), format: (value) => LEVELS[value],
    onInput: (value) => { motors[key] = value * 25; ctx.saveProfile(); },
  });
  const pulse = (left, right) => async () => {
    try { await ctx.api.vibrate(left, right, 700); } catch (error) { toast(error.message, true); }
  };
  const stop = () => ctx.api.vibrate(0, 0, 0).catch(() => {});

  root.append(
    pageHead("Vibration", `How strongly games can shake each grip in profile ${ctx.slot}. Changes are saved to the controller as you make them.`),
    h("div", { class: "grid cols-2", style: "align-items:start" },
      card("Strength", "Games still decide when to vibrate. This sets how strong it feels.",
        strength("Left grip", "left"), strength("Right grip", "right")),
      card("Try it", "Sends a short test buzz from this app.",
        h("div", { class: "row wrap" }, button("Left grip", pulse(TEST_STRENGTH, 0)), button("Right grip", pulse(0, TEST_STRENGTH)), button("Both", pulse(TEST_STRENGTH, TEST_STRENGTH), "primary")),
        h("hr", { class: "divider" }),
        toggle({
          label: "Follow the triggers", hint: "While on, squeeze LT for the left grip and RT for the right grip. The harder you pull, the stronger it shakes.",
          checked: false, onChange: (on) => { follow = on; if (!on) stop(); },
        }))));

  // No live updates arrive while the window is hidden, so a pull seen last would shake on for ever.
  const rest = () => { if (document.hidden) { pulls = [0, 0]; if (follow) stop(); } };
  document.addEventListener("visibilitychange", rest);

  return {
    live(state) { pulls = [state.phy.lt, state.phy.rt]; },
    destroy() { document.removeEventListener("visibilitychange", rest); clearInterval(timer); if (follow) stop(); },
  };
}
