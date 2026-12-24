// Buttons: remap any button, turbo, toggle, the Shift layer, and paddle macros.

import { button, clear, confirmDialog, h, keepFocus, pageHead, segmented, select, slider, toast, toggle } from "../dom.js";
import { keep, takeBack } from "../kept.js";
import { keyLabel, keyOptions } from "../keys.js";
import { LABELS, PAD_VIEW, createPad } from "../widgets.js";

// A tile for every button, down each side of the picture from top to bottom: the button, the
// name on its tile, then the point on the picture its line ends at (in the drawing's own units),
// with any corners the line turns on the way so that it never crosses another button.
const LEFT = [
  ["LT", "LT", [[198, 34]]], ["LB", "LB", [[180, 72]]], ["VIEW", "View", [[288, 116]]],
  ["LS", "Left stick click", [[196, 170]]], ["DPAD_UP", "D-pad up", [[280, 227]]],
  ["DPAD_LEFT", "D-pad left", [[262, 249]]], ["DPAD_DOWN", "D-pad down", [[280, 270]]],
  ["DPAD_RIGHT", "D-pad right", [[290, 292], [314, 268], [314, 256]]], ["L4", "L4", [[188, 338]]],
];
const RIGHT = [
  ["RT", "RT", [[522, 34]]], ["RB", "RB", [[540, 72]]], ["MENU", "Menu", [[456, 108], [443, 121]]],
  ["Y", "Y", [[509, 134]]], ["B", "B", [[544, 168]]], ["A", "A", [[509, 202]]],
  ["X", "X", [[486, 232], [464, 210], [464, 184]]], ["RS", "Right stick click", [[468, 247]]],
  ["R4", "R4", [[532, 338]]],
];
const TOP = ["CAPTURE", "Share", [[332, 142], [347, 157]]]; // one tile above the picture, its line coming straight down
const TILES = [TOP, ...LEFT, ...RIGHT];
const SHORT = Object.fromEntries(TILES.map(([name, label]) => [name, label]));
// Where to find each one on the controller, shown under its name in the editor.
const WHERE = {
  A: "Face button", B: "Face button", X: "Face button", Y: "Face button",
  LB: "Left bumper", RB: "Right bumper", LT: "Left trigger", RT: "Right trigger",
  LS: "Press the left stick in", RS: "Press the right stick in",
  DPAD_UP: "Direction pad", DPAD_DOWN: "Direction pad", DPAD_LEFT: "Direction pad", DPAD_RIGHT: "Direction pad",
  VIEW: "Left of Home", MENU: "Right of Home", CAPTURE: "Below Home",
  L4: "On the back, left grip", R4: "On the back, right grip",
};
const WIDEST = 930; // the diagram stops growing here: wider only moves the tiles away from the picture
const NARROWEST = 740; // below this the tiles no longer fit beside a readable picture
const ROW = 36; // from one tile to the next
const TILE_HEIGHT = 30;
const HEADROOM = 34; // above the picture, for the Share tile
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

/** Give a control with no visible label of its own a name for screen readers. */
function named(label, control) {
  control.setAttribute("aria-label", label);
  return control;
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

  const pad = createPad({ onPick: pick, fixed: ["HOME", "M"], tabStops: false });
  pad.node.setAttribute("aria-hidden", "true"); // every button it shows has a named tile
  pad.dim(["HOME", "M"]);
  const leaders = h("svg", { class: "leaders", "aria-hidden": "true" });
  const diagram = h("div", { class: "diagram" }, pad.node, leaders);
  const box = h("div", null, diagram); // as wide as the card; the diagram inside it is sized to fit
  const editor = h("section", { class: "card editor-row" });
  let tiles = {};
  // Both panels are re-drawn after every choice; keyboard focus is put back where it was.
  const paintLists = () => keepFocus(diagram, drawDiagram);
  const paintEditor = () => keepFocus(editor, drawEditor);

  function pick(name) {
    if (!itemOf(block(), name)) return;
    selected = name;
    remembered.key = name;
    wantsMap = false;
    paintLists();
    paintEditor();
  }

  function tile(name, label, place) {
    const what = describe(itemOf(block(), name), name);
    // Live frames only arrive when something changes, so a tile drawn while its button is held has to start out lit.
    const held = !!liveState && liveState.phy.pressed.includes(name);
    const node = h("button", {
      type: "button", class: `tile${name === selected ? " on" : ""}${held ? " down" : ""}`, "aria-pressed": String(name === selected),
      title: what ? `${LABELS[name] || name}: ${what}` : null, onclick: () => pick(name),
    }, h("b", null, label), what ? h("span", { class: "what" }, what) : null);
    if (place) node.style.cssText = `left:${place.x}px;top:${place.y}px;width:${place.width}px`;
    tiles[name] = node;
    return node;
  }

  function drawDiagram() {
    for (const old of diagram.querySelectorAll(".tile")) old.remove();
    clear(leaders);
    tiles = {};
    const full = Math.min(WIDEST, Math.floor(box.clientWidth));
    const stacked = full < NARROWEST;
    diagram.classList.toggle("stacked", stacked);
    pad.select(selected);
    if (stacked) {
      diagram.style.cssText = "";
      Object.assign(pad.node.style, { left: "", top: "", width: "", height: "" });
      diagram.append(...TILES.map(([name, label]) => tile(name, label)));
      return;
    }
    const roomy = full >= 900;
    const tileWidth = roomy ? 176 : 146;
    const pictureWidth = Math.min(480, full - 2 * tileWidth - 2 * (roomy ? 40 : 24));
    const pictureHeight = Math.round((PAD_VIEW.height * pictureWidth) / PAD_VIEW.width);
    const pictureLeft = (full - pictureWidth) / 2;
    const height = Math.max(HEADROOM + pictureHeight, HEADROOM + ROW * LEFT.length - (ROW - TILE_HEIGHT));
    const at = ([x, y]) => { const [px, py] = pad.place(x, y, pictureWidth); return [pictureLeft + px, HEADROOM + py]; };
    diagram.style.cssText = `width:${full}px;height:${height}px`;
    Object.assign(pad.node.style, { left: `${pictureLeft}px`, top: `${HEADROOM}px`, width: `${pictureWidth}px`, height: `${pictureHeight}px` });
    leaders.setAttribute("viewBox", `0 0 ${full} ${height}`);
    leaders.style.cssText = `width:${full}px;height:${height}px`;

    const lines = [];
    const line = (name, points) => {
      const [endX, endY] = points[points.length - 1];
      const on = name === selected;
      lines.push(h("g", { class: on ? "on" : "", "data-for": name },
        h("path", { d: `M${points.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join(" L")}` }),
        h("circle", { cx: endX.toFixed(1), cy: endY.toFixed(1), r: on ? 3.4 : 2.6 })));
    };
    const column = (rows, left) => rows.map(([name, label, route], index) => {
      const middle = HEADROOM + 16 + ROW * index;
      const edge = left ? tileWidth : full - tileWidth;
      const out = edge + (left ? 8 : -8);
      const [first, ...rest] = route.map(at);
      const slope = Math.abs(first[1] - middle); // the line leaves level, then runs at 45 degrees to the height of its button
      line(name, [[edge, middle], [out, middle], [out + (left ? slope : -slope), first[1]], first, ...rest]);
      return tile(name, label, { x: left ? 0 : full - tileWidth, y: middle - TILE_HEIGHT / 2, width: tileWidth });
    });
    const [topName, topLabel, topRoute] = TOP;
    const topWidth = 124;
    const down = topRoute.map(at);
    line(topName, [[down[0][0], TILE_HEIGHT], ...down]);
    const nodes = [tile(topName, topLabel, { x: (full - topWidth) / 2, y: 0, width: topWidth }), ...column(LEFT, true), ...column(RIGHT, false)];
    leaders.append(...lines.filter((node) => node.getAttribute("class") !== "on"), ...lines.filter((node) => node.getAttribute("class") === "on"));
    diagram.append(...nodes);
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
        h("div", { style: "flex:1;display:grid" }, named(`Button or key ${index + 1}`, select({ options, value: target, onChange: (value) => { const next = [...rows]; next[index] = value; apply(next); } }))),
        rows.length > 1 ? button("Remove", () => apply(rows.filter((_row, at) => at !== index)), "ghost sm") : null));
    });
    if (chosen.length && chosen.length < 3) {
      const options = keyOptions(ctx.meta, { exclude, includeEmpty: "Add another to press together…" });
      box.append(h("div", { class: "row" }, h("span", { class: "muted", style: "width:1.2em" }, "+"),
        h("div", { style: "flex:1;display:grid" }, named("Add another button or key", select({ options, value: "", onChange: (value) => apply([...chosen, value]) })))));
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
    const time = (label, value, min, onSet) => {
      const input = h("input", { type: "number", min, max: TIME_MAX, step: 10, value, "aria-label": label });
      input.addEventListener("change", () => {
        const clean = Math.max(min, Math.min(TIME_MAX, Math.round(Number(input.value) || 0)));
        input.value = clean;
        onSet(clean);
      });
      return input;
    };

    const rows = macro.steps.slice(0, count).map((step, index) => h("tr", null,
      h("td", { class: "muted mono" }, index + 1),
      h("td", null, named(`Step ${index + 1}: press`, select({ options: stepKeys, value: step.key || "A", onChange: (value) => { step.key = value; change(); } }))),
      h("td", null, time(`Step ${index + 1}: hold for, in milliseconds`, step.hold_ms, HOLD_MIN, (value) => { step.hold_ms = value; change(); })),
      h("td", null, index < count - 1 ? time(`Step ${index + 1}: then wait, in milliseconds`, step.delay_ms, 0, (value) => { step.delay_ms = value; change(); }) : h("span", { class: "muted" }, "end")),
      h("td", null, button("Remove", () => {
        macro.steps.splice(index, 1);
        macro.steps.push({ key: "", hold_ms: 0, delay_ms: 0 });
        for (const each of macro.steps) each.delay_ms = each.delay_ms || 0; // the last place has no wait stored, and what was in it has just moved up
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
      macro.flags & 4 ? h("div", { class: "field" }, h("div", { class: "label" }, h("span", null, "Pause before each repeat (ms)")), time("Pause before each repeat, in milliseconds", macro.loop_ms, 0, (value) => { macro.loop_ms = value; change(); })) : null);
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
      if (value === kind) return;
      // Looking at another option must not cost what was made here: coming back brings it back.
      if (kind === "macro") keep(item, "macro", item.macro);
      if (kind === "map" && item.map_on) keep(item, "targets", item.targets);
      wantsMap = false;
      if (value === "self") { item.map_on = 0; item.targets = ["", "", ""]; clearMacro(item); }
      if (value === "none") { item.map_on = 1; item.targets = ["NO_FUNCTION", "", ""]; clearMacro(item); }
      if (value === "map") {
        clearMacro(item);
        const before = takeBack(item, "targets");
        item.map_on = before ? 1 : 0;
        item.targets = before || ["", "", ""];
        wantsMap = !before;
      }
      if (value === "macro") {
        item.map_on = 0;
        item.targets = ["", "", ""];
        const before = takeBack(item, "macro");
        if (before) Object.assign(item.macro, before);
        if (!item.macro.step_count) { item.macro.steps[0] = { key: "A", hold_ms: 100, delay_ms: 0 }; item.macro.step_count = 1; }
        item.macro.flags |= 1;
      }
      commit();
      paintEditor();
    };

    const question = layer === "shift" ? "What it does while your Shift button is held" : "What it sends to the game";
    const choice = segmented({ value: kind, options: kinds, onChange: setKind });
    choice.setAttribute("aria-label", question);
    const job = h("div", { class: "job" }, h("div", { class: "label" }, question), choice);
    if (kind === "self" && isPaddle) job.append(h("div", { class: "hint muted small" }, "Back paddles do nothing until you give them a job."));
    if (kind === "map") job.append(targetPickers(item), h("div", { class: "hint muted small" }, "Up to three. They are pressed together, and can mix controller buttons, keyboard keys and mouse buttons."));
    if (kind === "none") job.append(h("p", { class: "muted" }, "Pressing it does nothing."));
    editor.append(h("div", { class: "who" }, h("h2", null, SHORT[name] || LABELS[name] || name), h("span", null, WHERE[name] || "")), job);

    if (kind === "macro") editor.append(h("div", { class: "wide" }, macroEditor(name, item)));
    if (kind !== "macro" && kind !== "none") {
      editor.append(h("div", { class: "extras" },
        slider({
          label: "Turbo", min: 0, max: 30, value: item.turbo_on ? item.turbo_speed : 0,
          format: (value) => (value ? `${value} presses a second` : "Off"),
          hint: "Hold the button and it presses itself repeatedly.",
          onInput: (value) => { item.turbo_on = value ? 1 : 0; if (value) item.turbo_speed = value; commit(); },
        }),
        toggle({
          label: "Toggle", hint: "Press once to hold it down, press again to let go.",
          checked: item.toggle, onChange: (on) => { item.toggle = on ? 1 : 0; commit(); },
        })));
    }
  }

  // ---- page ------------------------------------------------------------------

  const hasShiftKey = () => [...Object.values(ctx.profile.buttons), ...Object.values(ctx.profile.paddles), ...Object.values(ctx.profile.triggers)]
    .some((item) => item.map_on && item.targets.includes("SHIFT_LAYER"));
  const shiftNote = h("div", { class: "pill warn", style: "white-space:normal;margin-bottom:12px" });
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
  layers.setAttribute("aria-label", "Layer");

  async function resetButtons() {
    const shift = layer === "shift";
    const ok = await confirmDialog({
      title: shift ? "Reset the Shift layer?" : `Reset the buttons of profile ${ctx.slot}?`,
      text: `${shift
        ? "Every button on the Shift layer goes back to factory settings: remaps, turbo, toggle and the back paddles' macros. The Shift layer is shared by all four profiles."
        : "Every button on this profile's Normal layer goes back to factory settings: remaps, turbo, toggle and the back paddles' macros. Its sticks, triggers, vibration and name are not changed, and neither is the Shift layer."
      } A restore point is kept under Backups & settings.`,
      ok: "Reset buttons", danger: true,
    });
    if (!ok) return;
    try {
      await ctx.api.resetButtons(shift ? "shift" : ctx.blockId); // the page re-draws when the service reports the change
      toast(shift ? "Shift layer reset." : "Buttons reset.");
    } catch (error) {
      toast(error.message, true);
    }
  }

  const legend = h("div", { class: "diagram-legend" },
    h("span", null, h("span", { class: "set" }, "Highlighted text"), "changed from factory settings"),
    h("span", null, h("svg", { viewBox: "0 0 22 10", "aria-hidden": "true" }, h("path", { d: "M1 5H21" })), "on the back of the controller"),
    h("span", null, "Home and M cannot be changed"));

  root.append(
    pageHead("Buttons", "Pick a button to change it. Changes are saved to the controller as you make them.", layers, button("Reset buttons", resetButtons)),
    shiftNote,
    h("div", { class: "grid" }, h("section", { class: "card diagram-card" }, box, legend), editor));

  if (!itemOf(block(), selected)) selected = "A";
  paintShiftNote();
  drawDiagram();
  paintEditor();
  // The diagram is laid out in pixels, so it is laid out again whenever the room for it changes.
  let width = box.clientWidth;
  const watcher = new ResizeObserver(() => { if (box.clientWidth !== width) { width = box.clientWidth; paintLists(); } });
  watcher.observe(box);

  let wasRecording = !!(liveState && liveState.recording);
  return {
    live(state) {
      liveState = state;
      pad.update(state.phy);
      for (const [name, node] of Object.entries(tiles)) node.classList.toggle("down", state.phy.pressed.includes(name));
      if (state.recording !== wasRecording) {
        wasRecording = state.recording;
        if (itemOf(block(), selected).macro) paintEditor();
      }
    },
    destroy() { watcher.disconnect(); },
  };
}
