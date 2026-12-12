// Lighting: four animation slots, each a short list of colour frames.

import { button, card, confirmDialog, h, keepFocus, pageHead, segmented, select, slider, toast, toggle } from "../dom.js";

// Order the colours are stored in, with the names the official app's layout
// suggests. Positions have not been confirmed by eye on a real controller.
const ZONES = [
  ["lower_left", "Left light"],
  ["lower_right", "Right light"],
  ["home", "Home button"],
  ["upper_right", "Profile lights"],
  ["upper_left", "Extra"],
];
const USABLE_SLOTS = 4; // the controller stores a fifth that it never selects
const STANDBY = [0, 1, 5, 10, 20];
const BLACK = "#000000";

let rememberedColour = "#3ddc97";

const allZones = (colour) => Object.fromEntries(ZONES.map(([zone]) => [zone, colour]));

function presets(colour) {
  const hues = ["#ff0000", "#ff8800", "#ffee00", "#00d000", "#00c8ff", "#0040ff", "#c000ff"];
  return {
    solid: { label: "One colour", speed: 10, frames: [allZones(colour)] },
    breathe: { label: "Breathe", speed: 6, frames: [allZones(colour), allZones(BLACK)] },
    rainbow: { label: "Rainbow", speed: 10, frames: hues.map(allZones) },
    chase: {
      label: "Chase", speed: 14,
      frames: [0, 1, 2, 3, 4].map((shift) => Object.fromEntries(ZONES.map(([zone], index) => [zone, hues[(index + shift) % 5]]))),
    },
    flash: { label: "Flash", speed: 17, frames: [allZones(colour), allZones(BLACK), allZones(colour), allZones(BLACK), allZones(BLACK), allZones(BLACK)] },
    off: { label: "Lights off", speed: 10, frames: [allZones(BLACK)] },
  };
}

export function mount(root, ctx) {
  const light = ctx.light;
  const save = () => ctx.save("light");
  let held = 0; // keyframe (1-based) the controller is paused on, 0 = playing
  const slotBox = h("div", { class: "stack" });
  const paintSlot = () => keepFocus(slotBox, drawSlot);

  if (light.active_slot >= USABLE_SLOTS) light.active_slot = 0;
  const slot = () => light.slots[light.active_slot];

  const preview = (frame) => {
    if (frame === held) return;
    held = frame;
    ctx.api.lightPreview(frame === 0, frame).catch(() => {});
    paintPreviewState();
  };
  const previewState = h("div", { class: "row" });
  function paintPreviewState() {
    previewState.replaceChildren(h("span", { class: `pill${held ? " warn" : " on"}` }, held ? `Paused on frame ${held}` : "Playing"));
    if (held) previewState.append(button("Play animation", () => preview(0), "sm"));
  }

  function drawSlot() {
    const current = slot();
    const count = Math.max(1, Math.min(ctx.meta.light.frames, current.keyframes));
    const rows = [h("div", { class: "fr" }, h("span"), ZONES.map(([, label]) => h("span", { class: "hd" }, label.split(" ")[0])), h("span"))];
    for (let index = 0; index < count; index += 1) {
      const frame = current.frames[index];
      rows.push(h("div", { class: "fr" },
        h("button", { type: "button", class: "btn ghost sm", title: "Show this frame on the controller", onclick: () => preview(index + 1) }, `Frame ${index + 1}`),
        ZONES.map(([zone, label]) => {
          const input = h("input", { type: "color", value: frame[zone], "aria-label": `${label}, frame ${index + 1}` });
          const swatch = h("span", { class: "swatch", style: `background:${frame[zone]}`, title: label }, input);
          input.addEventListener("input", () => { frame[zone] = input.value; swatch.style.background = input.value; preview(index + 1); save(); });
          return swatch;
        }),
        count > 1 ? button("Remove", () => {
          current.frames.splice(index, 1);
          current.frames.push(allZones(BLACK));
          current.keyframes = count - 1;
          preview(0);
          save();
          paintSlot();
        }, "ghost sm") : h("span")));
    }

    const colour = h("input", { type: "color", value: rememberedColour, "aria-label": "Colour for presets" });
    const colourSwatch = h("span", { class: "swatch", style: `background:${rememberedColour}`, title: "Colour used by One colour, Breathe and Flash" }, colour);
    colour.addEventListener("input", () => { rememberedColour = colour.value; colourSwatch.style.background = colour.value; });
    const applyPreset = (name) => {
      const preset = presets(rememberedColour)[name];
      current.keyframes = preset.frames.length;
      current.speed_raw = ctx.meta.light.speed_max - preset.speed;
      current.frames = [...preset.frames, ...Array(ctx.meta.light.frames).fill(0).map(() => allZones(BLACK))].slice(0, ctx.meta.light.frames);
      preview(0);
      save();
      paintSlot();
    };

    slotBox.replaceChildren(
      h("div", { class: "grid cols-2" },
        slider({ label: "Brightness", min: 0, max: 100, unit: "%", value: current.brightness, onInput: (value) => { current.brightness = value; save(); } }),
        slider({
          label: "Speed", min: 0, max: ctx.meta.light.speed_max, value: ctx.meta.light.speed_max - current.speed_raw,
          onInput: (value) => { current.speed_raw = ctx.meta.light.speed_max - value; save(); },
        })),
      h("div", { class: "field" }, h("div", { class: "label" }, h("span", null, "Start from a preset")),
        h("div", { class: "row wrap" }, colourSwatch, Object.entries(presets(rememberedColour)).map(([name, preset]) => button(preset.label, () => applyPreset(name), "sm"))),
        h("div", { class: "hint" }, "A preset replaces this slot's frames and speed. The swatch sets the colour for One colour, Breathe and Flash.")),
      h("hr", { class: "divider" }),
      h("div", { class: "row between" }, h("b", null, `Frames (${count} of ${ctx.meta.light.frames})`), previewState),
      h("div", { class: "frames" }, rows),
      h("div", { class: "row between" },
        h("span", { class: "hint muted small" }, "The lights fade from each frame to the next and loop. Click a frame's name to hold it on the controller while you pick colours."),
        (() => {
          const add = button("Add frame", () => {
            current.frames[count] = { ...current.frames[count - 1] };
            current.keyframes = count + 1;
            save();
            paintSlot();
          }, "sm");
          if (count >= ctx.meta.light.frames) add.setAttribute("disabled", "");
          return add;
        })()));
    paintPreviewState();
  }

  const slots = segmented({
    value: light.active_slot,
    options: Array.from({ length: USABLE_SLOTS }, (_unused, index) => ({ value: index, label: `Slot ${index + 1}` })),
    onChange: (value) => { light.active_slot = value; held = 0; ctx.api.lightPreview(true, 0).catch(() => {}); save(); paintSlot(); },
  });

  const reset = button("Reset lighting", async () => {
    const ok = await confirmDialog({ title: "Reset lighting?", text: "All four animation slots and the sleep settings go back to how the controller came. A restore point is kept under Backups & settings.", ok: "Reset lighting", danger: true });
    if (!ok) return;
    try { await ctx.api.resetBlock("light"); toast("Lighting reset."); } catch (error) { toast(error.message, true); }
  }, "ghost sm");

  root.append(
    pageHead("Lighting", "The lights are shared by all four profiles. Changes are saved to the controller as you make them.", reset),
    h("div", { class: "grid", style: "grid-template-columns:minmax(0,1.6fr) minmax(260px,1fr);align-items:start" },
      h("section", { class: "card" },
        h("header", null, h("div", null, h("h2", null, "Animation"), h("p", null, "The controller keeps four. On the controller: hold M and push the left stick left or right to switch.")), slots),
        slotBox),
      h("div", { class: "grid" },
        card("Sleep", null,
          select({
            label: "Sleep when left alone for", value: STANDBY.includes(light.standby_minutes) ? light.standby_minutes : "",
            options: [...(STANDBY.includes(light.standby_minutes) ? [] : [{ value: "", label: `${light.standby_minutes} minutes` }]),
              ...STANDBY.map((minutes) => ({ value: minutes, label: minutes ? `${minutes} minute${minutes === 1 ? "" : "s"}` : "Never" }))],
            onChange: (value) => { if (value !== "") { light.standby_minutes = Number(value); save(); } },
          }),
          toggle({ label: "Wake when picked up", checked: light.raise_to_wake, onChange: (on) => { light.raise_to_wake = on ? 1 : 0; save(); } })),
        card("Sound", null,
          toggle({ label: "React to sound", hint: "The official app calls this Audio Reactive Mode. What it does on this controller has not been checked yet.", checked: light.audio_reactive, onChange: (on) => { light.audio_reactive = on ? 1 : 0; save(); } })),
        h("p", { class: "muted small" }, "Light names follow the official app's layout and have not been checked by eye. If a colour shows up on a different light, the label here is what is wrong."))));

  paintSlot();
  return { destroy() { if (held) ctx.api.lightPreview(true, 0).catch(() => {}); } };
}
