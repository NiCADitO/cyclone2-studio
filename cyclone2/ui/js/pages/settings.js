// Backups & settings: restore points, the app's theme, per-profile options, and about.

import { button, card, clear, confirmDialog, field, h, pageHead, promptDialog, segmented, toast, toggle } from "../dom.js";

const RATES = [{ value: 0, label: "250 Hz" }, { value: 1, label: "500 Hz" }, { value: 2, label: "1000 Hz" }];

// The looks the app can take. Their colours are in style.css, one block per id, and the ids the
// app will store are in cyclone2/prefs.py; tests/test_themes.py keeps the three in step.
// "custom" has no block there: cyclone2/themes.py works its colours out from three picks, and
// the page keeps them in the style element named below.
const THEMES = [
  { id: "emerald", name: "Emerald" },
  { id: "ocean", name: "Ocean" },
  { id: "ember", name: "Ember" },
  { id: "amethyst", name: "Amethyst" },
  { id: "daylight", name: "Daylight" },
  { id: "contrast", name: "High contrast" },
  { id: "custom", name: "Custom" },
];
const STORE_AFTER_MS = 400; // a colour is stored once it has stopped changing for this long
// The three picks of the Custom theme: read once from what is stored, then kept here while the app is open.
const picks = { scheme: "dark", tint: "", highlight: "" }; // "" until a colour has been picked
let picksRead = null;

/** A colour swatch that opens the system's colour picker. `changed(colour, done)`: done is true once the picker has settled. */
function colourPick(label, changed) {
  const input = h("input", { type: "color", "aria-label": label });
  const swatch = h("span", { class: "swatch", title: label }, input);
  input.addEventListener("input", () => { swatch.style.background = input.value; changed(input.value, false); });
  input.addEventListener("change", () => changed(input.value, true));
  return { node: field(label, swatch), set(colour) { input.value = colour; swatch.style.background = colour; } };
}

/**
 * One tile per theme. Picking one changes the whole app at once and keeps the choice for next time.
 * Under the tiles, while Custom is the one in use: its three picks.
 */
function themePicker(ctx) {
  const page = document.documentElement;
  const sheet = document.getElementById("custom-theme");
  const current = () => (THEMES.some((theme) => theme.id === page.dataset.theme) ? page.dataset.theme : THEMES[0].id);
  let asked = 0;
  let storing = null;

  const scheme = segmented({ value: picks.scheme, options: [{ value: "dark", label: "Dark" }, { value: "light", label: "Light" }], onChange: (value) => change({ scheme: value }, true) });
  scheme.setAttribute("aria-label", "Background");
  const tint = colourPick("Background tint", (colour, done) => change({ tint: colour }, done));
  const highlight = colourPick("Highlight", (colour, done) => change({ highlight: colour }, done));
  const note = h("p", { class: "muted small" });
  const editor = h("div", { class: "theme-custom", hidden: true },
    h("hr", { class: "divider" }),
    h("h3", null, "Custom theme"),
    h("div", { class: "picks" }, field("Background", scheme), tint.node, highlight.node),
    note);

  function show() {
    scheme.set(picks.scheme);
    if (picks.tint) tint.set(picks.tint);
    if (picks.highlight) highlight.set(picks.highlight);
    note.textContent = `The app keeps the background very ${picks.scheme} and adjusts the highlight when it has to, so text stays readable.`;
    editor.hidden = current() !== "custom";
  }

  /** Put the colours for the picks in use. The newest picks win, whichever answer comes back first. */
  async function draw() {
    const mine = ++asked;
    const made = await ctx.api.customTheme(picks);
    if (mine === asked) sheet.textContent = made.css;
  }

  function store() {
    clearTimeout(storing);
    storing = null;
    ctx.remember({ custom_scheme: picks.scheme, custom_tint: picks.tint, custom_highlight: picks.highlight });
  }

  /** One of the picks was changed. While a colour is still being dragged about, it is drawn at once and stored when it settles. */
  function change(part, done) {
    Object.assign(picks, part);
    show();
    draw().catch((error) => toast(error.message, true));
    clearTimeout(storing);
    if (done) store();
    else storing = setTimeout(store, STORE_AFTER_MS);
  }

  /** A pick that is still missing is taken from the look in use. True if there was one. */
  function fillIn() {
    if (picks.tint && picks.highlight) return false;
    const now = getComputedStyle(page);
    if (!picks.tint) picks.tint = now.getPropertyValue("--bg").trim();
    if (!picks.highlight) picks.highlight = now.getPropertyValue("--accent").trim();
    return true;
  }

  // What was picked before. Until it has arrived, the Custom tile waits, so it cannot start over from nothing.
  picksRead = picksRead || ctx.api.prefs().then((stored) => {
    Object.assign(picks, { scheme: stored.custom_scheme, tint: stored.custom_tint, highlight: stored.custom_highlight });
  }).catch(() => { picksRead = null; });
  const ready = picksRead.then(() => {
    if (current() === "custom") fillIn();
    show();
  });
  const tiles = THEMES.map((theme) => h("button", { type: "button", class: "theme-tile", onclick: () => pick(theme.id) },
    // the sample takes its three colours from the theme's own block in the stylesheet
    h("span", { class: "theme-chips", "data-theme": theme.id, "aria-hidden": "true" }, h("i"), h("i"), h("i")),
    h("span", null, theme.name)));
  const paint = () => tiles.forEach((tile, index) => tile.setAttribute("aria-pressed", String(THEMES[index].id === current())));

  async function pick(id) {
    if (id === "custom" && current() !== "custom") {
      await ready;
      const first = !picks.tint && !picks.highlight;
      if (fillIn()) {
        // The first time, the custom theme starts from the look in use, ready to be changed.
        if (first) picks.scheme = getComputedStyle(page).colorScheme === "light" ? "light" : "dark";
        try {
          await draw();
        } catch (error) {
          toast(error.message, true);
          return;
        }
        store();
      }
    }
    page.dataset.theme = id;
    paint();
    show();
    ctx.remember({ theme: id });
  }

  paint();
  show();
  return h("div", { class: "stack" }, field("Theme", h("div", { class: "theme-tiles", role: "group", "aria-label": "Theme" }, tiles)), editor);
}

function when(stamp) {
  const match = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})/.exec(stamp || "");
  if (!match) return stamp || "Unknown time";
  const [, year, month, day, hour, minute] = match;
  return new Date(Number(year), Number(month) - 1, Number(day), Number(hour), Number(minute))
    .toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function mount(root, ctx) {
  const general = ctx.profile.general;
  const save = () => ctx.saveProfile();
  const list = h("div", { class: "stack" });
  const where = h("div", { class: "code" });

  async function loadBackups() {
    let data;
    try {
      data = await ctx.api.backups();
    } catch (error) {
      clear(list).append(h("p", { class: "muted" }, error.message));
      return;
    }
    where.textContent = data.root;
    const mine = data.backups.filter((entry) => entry.this_controller);
    if (!mine.length) {
      clear(list).append(h("p", { class: "muted" }, "No backups yet for this controller."));
      return;
    }
    clear(list).append(h("table", { class: "plain" },
      h("thead", null, h("tr", null, h("th", null, "Taken"), h("th", null, "Note"), h("th", null, "Firmware"), h("th", null, ""))),
      h("tbody", null, mine.map((entry) => h("tr", null,
        h("td", null, when(entry.taken)),
        h("td", { class: "muted" }, entry.note || "—"),
        h("td", { class: "mono muted" }, (entry.firmware && entry.firmware.controller) || "?"),
        h("td", { style: "text-align:right" }, button("Restore", () => restore(entry), "sm")))))));
  }

  async function restore(entry) {
    const then = (entry.firmware && entry.firmware.controller) || "";
    const now = ctx.status.firmware.controller || "";
    const moved = then && now && then !== now;
    const ok = await confirmDialog({
      title: "Restore this backup?",
      text: `All four profiles, the Shift layer and the lighting will be set back to how they were on ${when(entry.taken)}. What is on the controller now is backed up first.`
        + (moved ? ` This backup was taken on firmware ${then} and the controller now runs ${now}. If the update changed how settings are stored, the restore may not come out right.` : ""),
      ok: "Restore", danger: Boolean(moved),
    });
    if (!ok) return;
    try {
      const result = await ctx.api.restore(entry.id);
      toast(result.restored.length ? `Restored: ${result.restored.join(", ")}.` : "The controller already matches that backup.");
      loadBackups();
    } catch (error) {
      toast(error.message, true);
    }
  }

  async function backupNow() {
    const note = await promptDialog({ title: "Back up now", text: "Add a note so you can recognise this backup later (optional).", value: "", ok: "Back up" });
    if (note === null) return;
    try {
      await ctx.api.makeBackup(note || "Manual backup");
      toast("Backup saved.");
      loadBackups();
    } catch (error) {
      toast(error.message, true);
    }
  }

  async function reload() {
    try {
      await ctx.api.reload();
      toast("Settings read from the controller again.");
    } catch (error) {
      toast(error.message, true);
    }
  }

  root.append(
    pageHead("Backups & settings", "Restore points for the whole controller, and a few extra options."),
    h("div", { class: "grid", style: "grid-template-columns:minmax(0,1.4fr) minmax(280px,1fr);align-items:start" },
      h("div", { class: "grid" },
        h("section", { class: "card" },
          h("header", null, h("div", null, h("h2", null, "Backups"), h("p", null, "A backup holds everything stored on the controller. One is taken automatically the first time a controller is seen, and before the first change of each session. The newest 20 automatic backups are kept, plus the very first one; backups you make yourself are never removed.")),
            button("Back up now", backupNow, "primary")),
          list,
          h("div", { class: "field" }, h("div", { class: "label" }, h("span", null, "Backups are kept in")), where)),
        card("Controller", null,
          h("div", { class: "row between" }, h("div", null, h("b", null, "Read settings again"), h("div", { class: "muted small" }, "Use this if you changed something with button shortcuts on the controller and the app looks out of date.")), button("Reload", reload)))),
      h("div", { class: "grid" },
        card("Appearance", "How the app looks on this computer. Nothing here is stored on the controller.", themePicker(ctx)),
        card(`Profile ${ctx.slot} options`, null,
          h("div", { class: "field" }, h("div", { class: "label" }, h("span", null, "Report rate")),
            segmented({ value: general.polling_rate_step, options: RATES, onChange: (value) => { general.polling_rate_step = value; save(); } }),
            h("div", { class: "hint" }, "How often the controller sends its state to the computer. 1000 Hz is the most responsive; lower it if a game stutters.")),
          h("hr", { class: "divider" }),
          h("h3", null, "Experimental"),
          h("p", { class: "muted small" }, "The controller stores these, but the official app does not offer them for the Cyclone 2. They may do nothing."),
          toggle({ label: "Swap A/B and X/Y in Xbox mode", checked: general.swap_abxy_xinput, onChange: (on) => { general.swap_abxy_xinput = on ? 1 : 0; save(); } }),
          toggle({ label: "Swap A/B and X/Y in Switch mode", checked: general.swap_abxy_switch, onChange: (on) => { general.swap_abxy_switch = on ? 1 : 0; save(); } }),
          toggle({ label: "D-pad diagonal lock", checked: general.dpad_diagonal_lock, onChange: (on) => { general.dpad_diagonal_lock = on ? 1 : 0; save(); } })),
        card("About", null,
          h("dl", { class: "kv" },
            h("dt", null, "App version"), h("dd", { class: "mono" }, ctx.meta.version),
            h("dt", null, "Controller"), h("dd", null, ctx.status.device.model),
            h("dt", null, "Firmware"), h("dd", null, h("span", { class: "mono" }, ctx.status.firmware.controller || "unknown"),
              ctx.status.compat && !ctx.status.compat.firmware_tested ? h("span", { class: "pill warn", style: "margin-left:8px" }, "not tried with this app") : null),
            h("dt", null, "Tried with"), h("dd", { class: "mono" }, ((ctx.status.compat && ctx.status.compat.tested_firmware) || []).join(", ") || "unknown")),
          h("p", { class: "muted small" }, "An unofficial tool, not made or endorsed by GameSir. It cannot update the controller's firmware; use the official Windows app for that. Bluetooth is not supported: connect by USB cable or the dongle, in Xbox mode.")))));

  loadBackups();
  return {};
}
