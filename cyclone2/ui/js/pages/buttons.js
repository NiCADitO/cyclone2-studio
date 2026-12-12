// Buttons: remap any button, turbo, toggle, the Shift layer, and paddle macros.

import { button, card, clear, h, keepFocus, pageHead, segmented, select, slider, toast, toggle } from "../dom.js";
import { keyLabel, keyOptions } from "../keys.js";
import { LABELS, createPad } from "../widgets.js";

const GROUPS = [
  ["Face buttons", ["A", "B", "X", "Y"]],
  ["Shoulders and triggers", ["LB", "RB", "LT", "RT"]],
  ["D-pad", ["DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT"]],
  ["Sticks and menu", ["LS", "RS", "VIEW", "MENU", "CAPTURE"]],
  ["Back paddles", ["L4", "R4"]],
];
const STICK_DIRECTIONS = ["LS_UP", "LS_DOWN", "LS_LEFT", "LS_RIGHT", "RS_UP", "RS_DOWN", "RS_LEFT", "RS_RIGHT"];
const NOT_TARGETS = ["HOME", "L4", "R4", ...STICK_DIRECTIONS];
const HOLD_MIN = 10;
const TIME_MAX = 10000;

let remembered = { layer: "main", key: "A" }; // survives page re-draws

function itemOf(block, name) {
  return block.buttons[name] || block.paddles[name] || block.triggers[name];
}

function macroOn(item) {
  return !!item.macro && (item.macro.flags & 1) === 1 && item.macro.step_count > 0;
}

function kindOf(item, name) {
  if (macroOn(item)) return "macro";
  const targets = item.map_on ? item.targets.filter(Boolean) : [];
  if (!targets.length || (targets.length === 1 && targets[0] === name)) return "self";
  if (targets[0] === "NO_FUNCTION") return "none";
  return "map";
}

function describe(item, name) {
  const kind = kindOf(item, name);
  const parts = [];
  if (kind === "map") parts.push(`→ ${item.targets.filter(Boolean).map(keyLabel).join(" + ")}`);
  if (kind === "none") parts.push("Disabled");
  if (kind === "macro") parts.push(`Macro, ${item.macro.step_count} step${item.macro.step_count === 1 ? "" : "s"}`);
  if (item.turbo_on) parts.push(`Turbo ${item.turbo_speed}/s`);
  if (item.toggle) parts.push("Toggle");
  return parts.join(" · ");
}

function clearMacro(item) {
  if (!item.macro) return;
  item.macro.flags &= ~1;
  item.macro.step_count = 0;
}

export function mount(root, ctx) {
  let layer = remembered.layer;
  let selected = remembered.key;
  let wantsMap = false; // "Another button" chosen but no target picked yet
  let liveState = ctx.app.live;

  const block = () => (layer === "shift" ? ctx.shift : ctx.profile);
  const commit = () => { ctx.save(layer === "shift" ? "shift" : ctx.blockId); paintLists(); };

  const pad = createPad({ onPick: pick, hide: ["HOME", "M"] });
  const listBox = h("div", { class: "list" });
  const editor = h("div", { class: "stack" });
  // Both panels are re-drawn after every choice; keyboard focus is put back where it was.
  const paintLists = () => keepFocus(listBox, drawLists);
  const paintEditor = () => keepFocus(editor, drawEditor);

  function pick(name) {
    if (!itemOf(block(), name)) return;
    selected = name;
    remembered.key = name;
    wantsMap = false;
    paintLists();
    paintEditor();
  }

  function drawLists() {
    const changed = new Set();
    clear(listBox);
    for (const [title, names] of GROUPS) {
      listBox.append(h("h3", null, title));
      for (const name of names) {
        const item = itemOf(block(), name);
        const what = describe(item, name);
        if (what) changed.add(name);
        listBox.append(h("button", { type: "button", class: name === selected ? "on" : "", onclick: () => pick(name) },
          h("span", null, LABELS[name] || name), h("span", { class: `what${what ? " set" : ""}` }, what || "Normal")));
      }
    }
    pad.mark(changed);
    pad.select(selected);
  }

  // ---- the editor for one button --------------------------------------------

  function targetPickers(item) {
    const exclude = [...NOT_TARGETS, ...(layer === "shift" ? ["SHIFT_LAYER"] : [])];
    const chosen = item.map_on ? item.targets.filter(Boolean).filter((target) => target !== "NO_FUNCTION") : [];
    const box = h("div", { class: "stack" });
    const apply = (list) => {
      const targets = list.filter(Boolean).slice(0, 3);
      if (targets.length) {
        item.map_on = 1;
        item.targets = [...targets, "", "", ""].slice(0, 3);
        clearMacro(item);
        wantsMap = false;
      } else {
        item.map_on = 0;
        item.targets = ["", "", ""];
        wantsMap = true;
      }
      commit();
      paintEditor();
    };
    const rows = chosen.length ? chosen : [""];
    rows.forEach((target, index) => {
      const options = keyOptions(ctx.meta, { exclude: exclude.filter((name) => name !== target), includeEmpty: index === 0 && !target ? "Choose…" : "" });
      box.append(h("div", { class: "row" },
        h("span", { class: "muted", style: "width:1.2em" }, index === 0 ? "" : "+"),
        h("div", { style: "flex:1;display:grid" }, select({ options, value: target, onChange: (value) => { const next = [...rows]; next[index] = value; apply(next); } })),
        rows.length > 1 ? button("Remove", () => apply(rows.filter((_row, at) => at !== index)), "ghost sm") : null));
    });
    if (chosen.length && chosen.length < 3) {
      const options = keyOptions(ctx.meta, { exclude, includeEmpty: "Add another to press together…" });
      box.append(h("div", { class: "row" }, h("span", { class: "muted", style: "width:1.2em" }, "+"),
        h("div", { style: "flex:1;display:grid" }, select({ options, value: "", onChange: (value) => apply([...chosen, value]) }))));
    }
    return box;
  }

  function macroEditor(name, item) {
    const macro = item.macro;
    const count = macro.step_count;
    const stepKeys = keyOptions(ctx.meta, { exclude: ["HOME", "L4", "R4", "MIC_MUTE", "SHIFT_LAYER", "NO_FUNCTION"] })
      .filter((group) => group.group === "Controller buttons" || group.group === "Stick directions");
    const setFlags = () => { macro.flags = (macro.flags & ~1) | (macro.step_count > 0 ? 1 : 0); };
    const change = (redraw = false) => { setFlags(); item.map_on = 0; item.targets = ["", "", ""]; commit(); if (redraw) paintEditor(); };
    const time = (value, min, onSet) => {
      const input = h("input", { type: "number", min, max: TIME_MAX, step: 10, value });
      input.addEventListener("change", () => {
        const clean = Math.max(min, Math.min(TIME_MAX, Math.round(Number(input.value) || 0)));
        input.value = clean;
        onSet(clean);
      });
      return input;
    };

    const rows = macro.steps.slice(0, count).map((step, index) => h("tr", null,
      h("td", { class: "muted mono" }, index + 1),
      h("td", null, select({ options: stepKeys, value: step.key || "A", onChange: (value) => { step.key = value; change(); } })),
      h("td", null, time(step.hold_ms, HOLD_MIN, (value) => { step.hold_ms = value; change(); })),
      h("td", null, index < count - 1 ? time(step.delay_ms, 0, (value) => { step.delay_ms = value; change(); }) : h("span", { class: "muted" }, "end")),
      h("td", null, button("Remove", () => {
        macro.steps.splice(index, 1);
        macro.steps.push({ key: "", hold_ms: 0, delay_ms: 0 });
        macro.step_count -= 1;
        if (macro.step_count > 0) macro.steps[macro.step_count - 1].delay_ms = 0;
        change(true);
      }, "ghost sm"))));

    const addStep = button("Add step", () => {
      if (macro.step_count >= ctx.meta.macro_steps) return;
      if (macro.step_count > 0 && !macro.steps[macro.step_count - 1].delay_ms) macro.steps[macro.step_count - 1].delay_ms = 100;
      macro.steps[macro.step_count] = { key: "A", hold_ms: 100, delay_ms: 0 };
      macro.step_count += 1;
      change(true);
    }, "sm");
    if (count >= ctx.meta.macro_steps) addStep.setAttribute("disabled", "");

    const recording = !!(liveState && liveState.recording);
    const record = recording
      ? button("Stop recording", async () => { try { await ctx.api.macroRecord(name, "finish"); } catch (error) { toast(error.message, true); } }, "danger sm")
      : button("Record on controller", async () => {
        try {
          await ctx.api.macroRecord(name, "start");
          toast(`Recording: press the buttons on the controller, then press ${name} or Stop recording.`);
        } catch (error) { toast(error.message, true); }
      }, "sm");

    return h("div", { class: "stack" },
      h("div", { class: "row between" }, h("b", null, `Steps (${count} of ${ctx.meta.macro_steps})`), h("div", { class: "row" }, record, addStep)),
      recording ? h("div", { class: "pill warn" }, "Recording on the controller…") : null,
      count
        ? h("table", { class: "plain" }, h("thead", null, h("tr", null, h("th", null, "#"), h("th", null, "Press"), h("th", null, "Hold for (ms)"), h("th", null, "Then wait (ms)"), h("th", null, ""))), h("tbody", null, rows))
        : h("p", { class: "muted" }, "No steps yet. Add them one at a time, or record them by pressing buttons on the controller. Recording has not been verified on this app yet."),
      h("hr", { class: "divider" }),
      h("div", { class: "field" }, h("div", { class: "label" }, h("span", null, "Starts when the paddle is")),
        segmented({ value: macro.flags & 2 ? 1 : 0, options: [{ value: 0, label: "Pressed" }, { value: 1, label: "Held down" }], onChange: (value) => { macro.flags = (macro.flags & ~2) | (value ? 2 : 0); change(); } })),
      toggle({ label: "Repeat", hint: "Run the steps again and again.", checked: macro.flags & 4, onChange: (on) => { macro.flags = (macro.flags & ~4) | (on ? 4 : 0); change(true); } }),
      macro.flags & 4 ? h("div", { class: "field" }, h("div", { class: "label" }, h("span", null, "Pause before each repeat (ms)")), time(macro.loop_ms, 0, (value) => { macro.loop_ms = value; change(); })) : null);
  }

  function drawEditor() {
    const name = selected;
    const item = itemOf(block(), name);
    const isPaddle = !!item.macro;
    const kind = wantsMap && kindOf(item, name) === "self" ? "map" : kindOf(item, name);
    clear(editor);

    const kinds = [
      { value: "self", label: isPaddle ? "Nothing extra" : "Itself" },
      { value: "map", label: "Other buttons or keys" },
      { value: "none", label: "Disabled" },
      ...(isPaddle ? [{ value: "macro", label: "Macro" }] : []),
    ];
    const setKind = (value) => {
      wantsMap = false;
      if (value === "self") { item.map_on = 0; item.targets = ["", "", ""]; clearMacro(item); }
      if (value === "none") { item.map_on = 1; item.targets = ["NO_FUNCTION", "", ""]; clearMacro(item); }
      if (value === "map") {
        clearMacro(item);
        if (kindOf(item, name) !== "map") { item.map_on = 0; item.targets = ["", "", ""]; wantsMap = true; }
      }
      if (value === "macro") {
        item.map_on = 0;
        item.targets = ["", "", ""];
        if (!item.macro.step_count) { item.macro.steps[0] = { key: "A", hold_ms: 100, delay_ms: 0 }; item.macro.step_count = 1; }
        item.macro.flags |= 1;
      }
      commit();
      paintEditor();
    };

    editor.append(
      h("header", null, h("div", null, h("h2", null, LABELS[name] || name),
        h("p", null, layer === "shift" ? "What it does while your Shift button is held." : isPaddle ? "Back paddles do nothing until you give them a job." : "What this button sends to the game."))),
      segmented({ value: kind, options: kinds, onChange: setKind }));

    if (kind === "map") {
      editor.append(targetPickers(item), h("div", { class: "hint muted small" }, "Up to three. They are pressed together, and can mix controller buttons, keyboard keys and mouse buttons."));
    }
    if (kind === "macro") editor.append(macroEditor(name, item));
    if (kind === "none") editor.append(h("p", { class: "muted" }, "Pressing it does nothing."));

    if (kind !== "macro" && kind !== "none") {
      editor.append(
        h("hr", { class: "divider" }),
        slider({
          label: "Turbo", min: 0, max: 30, value: item.turbo_on ? item.turbo_speed : 0,
          format: (value) => (value ? `${value} presses a second` : "Off"),
          hint: "Hold the button and it presses itself repeatedly.",
          onInput: (value) => { item.turbo_on = value ? 1 : 0; if (value) item.turbo_speed = value; commit(); },
        }),
        toggle({
          label: "Toggle", hint: "Press once to hold it down, press again to let go.",
          checked: item.toggle, onChange: (on) => { item.toggle = on ? 1 : 0; commit(); },
        }));
    }
  }

  // ---- page ------------------------------------------------------------------

  const hasShiftKey = () => [...Object.values(ctx.profile.buttons), ...Object.values(ctx.profile.paddles), ...Object.values(ctx.profile.triggers)]
    .some((item) => item.map_on && item.targets.includes("SHIFT_LAYER"));
  const shiftNote = h("div", { class: "pill warn", style: "white-space:normal" });
  const paintShiftNote = () => {
    shiftNote.classList.toggle("hidden", layer !== "shift");
    shiftNote.textContent = hasShiftKey()
      ? "These mappings apply only while your Shift button is held. The Shift layer is shared by all four profiles."
      : "No button is set to Shift yet. On the Normal layer, map a button to \"Shift (second layer)\" to use these.";
  };

  const layers = segmented({
    value: layer,
    options: [{ value: "main", label: "Normal layer" }, { value: "shift", label: "Shift layer" }],
    onChange: (value) => { layer = value; remembered.layer = value; wantsMap = false; paintShiftNote(); paintLists(); paintEditor(); },
  });

  root.append(
    pageHead("Buttons", "Click a button on the picture or in the list, then choose what it does. Changes are saved to the controller as you make them.", layers),
    shiftNote,
    h("div", { class: "grid split", style: "margin-top:12px" },
      h("div", { class: "grid" }, h("section", { class: "card" }, pad.node), h("section", { class: "card", style: "padding:8px" }, listBox)),
      h("section", { class: "card" }, editor)));

  if (!itemOf(block(), selected)) selected = "A";
  paintShiftNote();
  paintLists();
  paintEditor();

  let wasRecording = !!(liveState && liveState.recording);
  return {
    live(state) {
      liveState = state;
      pad.update(state.phy);
      if (state.recording !== wasRecording) {
        wasRecording = state.recording;
        if (itemOf(block(), selected).macro) paintEditor();
      }
    },
  };
}
