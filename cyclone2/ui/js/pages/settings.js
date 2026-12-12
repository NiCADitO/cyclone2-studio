// Backups & settings: restore points, the app's theme, per-profile options, and about.

import { button, card, clear, confirmDialog, field, h, pageHead, promptDialog, segmented, toast, toggle } from "../dom.js";

const RATES = [{ value: 0, label: "250 Hz" }, { value: 1, label: "500 Hz" }, { value: 2, label: "1000 Hz" }];

// The looks the app can take. Their colours are in style.css, one block per id, and the ids the
// app will store are in cyclone2/prefs.py; tests/test_themes.py keeps the three in step.
const THEMES = [
  { id: "emerald", name: "Emerald" },
  { id: "ocean", name: "Ocean" },
  { id: "ember", name: "Ember" },
  { id: "amethyst", name: "Amethyst" },
  { id: "daylight", name: "Daylight" },
  { id: "contrast", name: "High contrast" },
];

/** One tile per theme. Picking one changes the whole app at once and keeps the choice for next time. */
function themePicker(ctx) {
  const page = document.documentElement;
  const current = () => (THEMES.some((theme) => theme.id === page.dataset.theme) ? page.dataset.theme : THEMES[0].id);
  const tiles = THEMES.map((theme) => h("button", { type: "button", class: "theme-tile", onclick: () => pick(theme.id) },
    // the sample takes its three colours from the theme's own block in the stylesheet
    h("span", { class: "theme-chips", "data-theme": theme.id, "aria-hidden": "true" }, h("i"), h("i"), h("i")),
    h("span", null, theme.name)));
  const paint = () => tiles.forEach((tile, index) => tile.setAttribute("aria-pressed", String(THEMES[index].id === current())));

  function pick(id) {
    page.dataset.theme = id;
    paint();
    ctx.remember({ theme: id });
  }

  paint();
  return field("Theme", h("div", { class: "theme-tiles", role: "group", "aria-label": "Theme" }, tiles));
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
