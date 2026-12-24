// The app shell: sidebar, profile tabs, page switching, saving, live events.

import { api, openEvents } from "./api.js";
import { button, clear, confirmDialog, h, keepFocus, promptDialog, svgIcon, toast } from "./dom.js";
import * as buttons from "./pages/buttons.js";
import * as lighting from "./pages/lighting.js";
import * as motion from "./pages/motion.js";
import * as overview from "./pages/overview.js";
import * as settings from "./pages/settings.js";
import * as sticks from "./pages/sticks.js";
import * as triggers from "./pages/triggers.js";
import * as vibration from "./pages/vibration.js";

// The menu, in order. A heading starts a group: first the pages that change the profile picked at the top,
// then the pages that change the controller whichever profile is picked.
const PAGES = [
  { id: "overview", label: "Overview", page: overview, icon: '<rect x="2.5" y="7" width="19" height="10" rx="5"/><path d="M8 10v4M6 12h4"/><path d="M15.500 11h.01M18 13h.01"/>' },
  { heading: "Profile settings" },
  { id: "buttons", label: "Buttons", page: buttons, icon: '<circle cx="12" cy="6" r="2.500"/><circle cx="6" cy="12" r="2.500"/><circle cx="18" cy="12" r="2.500"/><circle cx="12" cy="18" r="2.500"/>' },
  { id: "sticks", label: "Sticks", page: sticks, icon: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3.500"/>' },
  { id: "triggers", label: "Triggers", page: triggers, icon: '<path d="M5 20V10a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v10"/><path d="M9 20v-6h6v6"/>' },
  { id: "vibration", label: "Vibration", page: vibration, icon: '<rect x="8" y="4" width="8" height="16" rx="2"/><path d="M4.500 9v6M19.500 9v6"/>' },
  { id: "motion", label: "Motion", page: motion, icon: '<path d="M12 3v18M3 12h18"/><path d="M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>' },
  { heading: "Controller settings" },
  { id: "lighting", label: "Lighting", page: lighting, icon: '<circle cx="12" cy="12" r="4"/><path d="M12 2.500v2.500M12 19v2.500M2.500 12H5M19 12h2.500M5.300 5.300l1.800 1.800M16.900 16.900l1.800 1.800M18.700 5.300l-1.800 1.800M7.100 16.900l-1.800 1.800"/>' },
  { id: "settings", label: "Backups & settings", page: settings, icon: '<path d="M4 6h8M16 6h4M4 12h2M10 12h10M4 18h10M18 18h2"/><circle cx="14" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="16" cy="18" r="2"/>' },
];
const BLOCK_IDS = ["1", "2", "3", "4", "shift", "light"];

const app = {
  status: { connected: false, problem: "searching", detail: "Looking for the controller…" },
  meta: null,
  slot: 1,
  blocks: {},
  loaded: false,
  loading: false,
  live: null,
  revision: undefined,
  checkRevision: false,
  pageId: (location.hash || "#overview").slice(1),
  mounted: null,
  noticeHidden: "", // headline of the untested-setup notice the user closed
};

const el = {};

// ---- saving ----------------------------------------------------------------

// busy: the save that is running, so that others can wait for it. base: each block as the service last
// gave it, so that the service can tell what was edited here from what has changed elsewhere since.
const saver = { timers: {}, busy: {}, dirty: {}, failed: {}, base: {} };

function setSaveState(kind) {
  if (!el.save) return;
  const messages = { idle: "", saving: "Saving…", saved: "Saved to controller", error: "Not saved" };
  el.save.className = `save-state ${kind}`;
  el.save.textContent = messages[kind];
}

/** One message for all blocks: "Saved" only when nothing is waiting, being sent, or refused. */
function showSaveState() {
  const any = (marks) => Object.values(marks).some(Boolean);
  setSaveState(any(saver.busy) || any(saver.dirty) ? "saving" : any(saver.failed) ? "error" : "saved");
}

/** Send a block's settings to the controller shortly after the last edit. */
function save(blockId) {
  saver.dirty[blockId] = true;
  showSaveState();
  clearTimeout(saver.timers[blockId]);
  saver.timers[blockId] = setTimeout(() => flush(blockId), 300);
}

/** Send a block's waiting edit now. The answer is a promise that ends when everything is stored, or refused. */
function flush(blockId) {
  clearTimeout(saver.timers[blockId]);
  if (saver.busy[blockId]) return saver.busy[blockId]; // the running one picks up the newer edit
  if (!saver.dirty[blockId]) return Promise.resolve();
  saver.busy[blockId] = send(blockId).finally(() => { saver.busy[blockId] = null; showSaveState(); });
  return saver.busy[blockId];
}

async function send(blockId) {
  try {
    let elsewhere = false;
    while (saver.dirty[blockId] && app.blocks[blockId]) {
      saver.dirty[blockId] = false;
      const sent = JSON.stringify(app.blocks[blockId]);
      const stored = await api.putBlock(blockId, app.blocks[blockId], JSON.parse(saver.base[blockId]));
      if (!app.blocks[blockId]) return; // the connection went away meanwhile
      elsewhere = !holds(JSON.parse(sent), stored);
      // Edited again while this was on its way? Then the next one starts from what was sent, or it would undo changes made elsewhere.
      saver.base[blockId] = saver.dirty[blockId] ? sent : JSON.stringify(stored);
      if (elsewhere && !saver.dirty[blockId]) app.blocks[blockId] = stored;
    }
    saver.failed[blockId] = false;
    if (elsewhere) remount();
  } catch (error) {
    saver.failed[blockId] = true;
    toast(error.message, true);
    await reloadBlocks([blockId]).catch(() => {});
    saver.dirty[blockId] = false; // an edit made while this went wrong was made to a copy that is gone now
    remount();
  }
}

/** No edit made here is waiting or on its way. */
const settled = (blockId) => !saver.dirty[blockId] && !saver.busy[blockId];

/** Everything still waiting is sent now. Whatever replaces settings waits for this, so that a late save cannot undo it. */
function saveNow() {
  return Promise.all(BLOCK_IDS.map(flush));
}
window.cyclone2SaveNow = saveNow; // window.py calls this before it closes the window

/** The connection is gone: forget what was waiting to be saved, and say so if there was anything. */
function dropUnsaved() {
  const waiting = BLOCK_IDS.filter((id) => saver.dirty[id]);
  for (const id of waiting) { clearTimeout(saver.timers[id]); saver.dirty[id] = false; }
  if (waiting.length) toast("Your last change was not saved: the connection to the controller was lost.", true);
}

const afterSaving = (call) => async (...args) => { await saveNow(); return call(...args); };
const pageApi = {
  ...api,
  resetBlock: afterSaving(api.resetBlock), resetButtons: afterSaving(api.resetButtons),
  restore: afterSaving(api.restore), makeBackup: afterSaving(api.makeBackup), reload: afterSaving(api.reload),
};

/** True if `mine` has everything `stored` has. The page may hold more, such as a wait after a macro's last step. */
function holds(mine, stored) {
  if (stored === null || typeof stored !== "object") return mine === stored;
  return mine !== null && typeof mine === "object" && Object.keys(stored).every((key) => holds(mine[key], stored[key]));
}

function takeBlock(id, fresh) {
  app.blocks[id] = fresh;
  saver.base[id] = JSON.stringify(fresh);
}

async function reloadBlocks(ids) {
  const fresh = await Promise.all(ids.map((id) => api.getBlock(id)));
  ids.forEach((id, index) => takeBlock(id, fresh[index]));
}

// ---- pages -----------------------------------------------------------------

function context() {
  const blockId = String(app.slot);
  return {
    app, api: pageApi, meta: app.meta, status: app.status,
    slot: app.slot, blockId,
    profile: app.blocks[blockId], shift: app.blocks.shift, light: app.blocks.light,
    save, saveProfile: () => save(blockId), remount, reloadBlocks, go, remember,
  };
}

function remount() {
  if (el.content) keepFocus(el.content, drawPage);
}

function drawPage() {
  const top = el.content.scrollTop;
  if (app.mounted && app.mounted.destroy) app.mounted.destroy();
  app.mounted = null;
  clear(el.content);
  if (!app.status.connected || !app.loaded) {
    el.content.append(offlinePanel());
    return;
  }
  const entry = PAGES.find((page) => page.id === app.pageId) || PAGES[0];
  try {
    app.mounted = entry.page.mount(el.content, context()) || {};
  } catch (error) {
    console.error(error);
    el.content.append(h("div", { class: "offline" }, h("h1", null, "This page could not be shown"), h("p", null, String(error))));
    return;
  }
  el.content.scrollTop = top;
  if (app.live && app.mounted.live) app.mounted.live(app.live);
}

function go(pageId) {
  if (!PAGES.some((page) => page.id === pageId)) pageId = "overview";
  app.pageId = pageId;
  if (location.hash !== `#${pageId}`) history.replaceState(null, "", `#${pageId}`);
  renderNav();
  if (el.content) el.content.scrollTop = 0;
  remount();
}

function offlinePanel() {
  const { problem, detail } = app.status;
  const art = h("svg", { viewBox: "0 0 120 80", fill: "none", stroke: "currentColor", "stroke-width": "3", "stroke-linejoin": "round" },
    h("path", { d: "M28 22c10-4 22-5 32-5s22 1 32 5c9 4 16 24 19 38 2 11-5 15-11 11-7-4-12-14-19-16H39c-7 2-12 12-19 16-6 4-13 0-11-11 3-14 10-34 19-38z" }));
  if (problem === "searching" || app.loading || (app.status.connected && !app.loaded)) {
    return h("div", { class: "offline" }, art, h("h1", null, "Looking for the controller…"));
  }
  const titles = {
    asleep: "The controller is off or asleep",
    wrong_mode: "The controller is in the wrong mode",
    no_access: "Permission needed",
    in_use: "The controller is busy",
    no_backups: "Backups cannot be saved",
    service: "The app lost its background service",
  };
  const extra = [];
  if (problem === "not_found") {
    extra.push(h("ol", { class: "steps" },
      h("li", null, h("b", null, "Plug the controller in"), " with a USB cable (or plug in its wireless dongle and turn the controller on)."),
      h("li", null, h("b", null, "Put it in Xbox (XInput) mode:"), " hold View + Menu for about 2 seconds. Repeat until the Home light is green. On Linux it usually starts in PS4 mode (blue), which has no settings channel."),
      h("li", null, "This page updates by itself once the controller is found.")));
  }
  if (problem === "no_access" && app.meta) {
    extra.push(h("p", null, "Linux only lets your account talk to the controller's settings channel once a small rule file is installed. Run this in a terminal, then unplug and replug the controller:"),
      h("code", null, `sudo install -m 644 "${app.meta.rules_file}" /etc/udev/rules.d/ && sudo udevadm control --reload && sudo udevadm trigger`));
  }
  return h("div", { class: "offline" }, art, h("h1", null, titles[problem] || "No controller connected"), h("p", null, detail || ""), extra);
}

// ---- shell -----------------------------------------------------------------

function buildNav() {
  el.pages = {};
  for (const entry of PAGES) {
    if (entry.heading) { el.nav.append(h("h3", null, entry.heading)); continue; }
    // The name is a tooltip beside the icon while the menu is collapsed.
    el.pages[entry.id] = h("button", { type: "button", onclick: () => go(entry.id) }, svgIcon(entry.icon), h("span", { class: "label" }, entry.label));
    el.nav.append(el.pages[entry.id]);
  }
}

function renderNav() {
  for (const [id, node] of Object.entries(el.pages)) {
    node.classList.toggle("on", id === app.pageId);
    if (id === app.pageId) node.setAttribute("aria-current", "page");
    else node.removeAttribute("aria-current");
  }
}

// The ☰ button folds the menu down to its icons. The app keeps the choice for next time.
function paintSidebar() {
  const open = el.root.dataset.sidebar !== "collapsed";
  el.burger.setAttribute("aria-expanded", String(open));
  el.burger.title = open ? "Collapse the menu" : "Expand the menu";
}

function toggleSidebar() {
  const next = el.root.dataset.sidebar === "collapsed" ? "open" : "collapsed";
  el.root.dataset.sidebar = next;
  paintSidebar();
  remember({ sidebar: next });
}

/**
 * Keep a choice about the app itself (the menu, the theme) for next time. The choice is in
 * use already; if it cannot be stored, say so once for each kind of choice.
 */
function remember(changes) {
  const kind = Object.keys(changes).join();
  // one at a time, so that the last choice made is also the last one stored
  app.stored = (app.stored || Promise.resolve()).then(() => api.setPrefs(changes)).catch((error) => {
    app.prefsWarned = app.prefsWarned || new Set();
    if (!app.prefsWarned.has(kind)) toast(`This will not be remembered next time. ${error.message}`, true);
    app.prefsWarned.add(kind);
  });
  return app.stored;
}

function renderDevice() {
  const status = app.status;
  clear(el.device);
  if (!status.connected) {
    el.device.append(h("div", { class: "row" }, h("span", { class: "row", title: "Not connected" }, h("span", { class: "dot bad" }), h("span", { class: "state muted" }, "Not connected"))));
    return;
  }
  const level = status.battery;
  el.device.append(
    h("div", { class: "row" }, h("span", { class: "row", title: `Connected: ${status.device.model}, firmware ${status.firmware.controller || "?"}` }, h("span", { class: "dot ok" }), h("b", { class: "state" }, "Connected")),
      level === null || level === undefined ? null :
        h("span", { class: `battery${level <= 15 && !status.charging ? " low" : ""}`, title: status.charging ? "Charging" : "Battery" },
          h("i", null, h("b", { style: `width:${Math.max(6, Math.min(100, level)) * 0.2}px` })), `${level}%${status.charging ? " ⚡" : ""}`)),
    h("div", { class: "about muted small" }, `${status.device.model} · firmware ${status.firmware.controller || "?"}`,
      status.compat && !status.compat.firmware_tested ? h("span", { class: "untested" }, " · untested") : null));
}

/** A bar under the profile tabs while the firmware or connection is one this app was never tried on. */
function renderNotice() {
  const compat = app.status.connected ? app.status.compat : null;
  // Drawn again only when it changes: a status arrives after every save, and would close "Details" or open it again.
  const now = JSON.stringify([compat, app.noticeHidden]);
  if (now === app.noticeShown) return;
  app.noticeShown = now;
  clear(el.notice);
  const show = compat && !compat.tested && app.noticeHidden !== compat.headline;
  el.notice.classList.toggle("hidden", !show);
  if (!show) return;
  const odd = compat.unexpected || [];
  el.notice.append(h("details", { open: odd.length > 0 },
    h("summary", null, h("b", null, compat.headline), h("span", { class: "more" }, "Details")),
    h("div", { class: "body" },
      compat.notes.map((note) => h("p", null, note)),
      odd.length ? h("ul", null, odd.slice(0, 6).map((item) => h("li", { class: "mono" }, item)), odd.length > 6 ? h("li", null, `and ${odd.length - 6} more`) : null) : null,
      h("div", { class: "row" }, button("Hide this until the app is restarted", () => { app.noticeHidden = compat.headline; renderNotice(); }, "ghost sm")))));
}

function profileName(slot) {
  const name = (app.status.names || [])[slot - 1];
  return name || `Profile ${slot}`;
}

function renderTabs() {
  // Drawn again only when it changes, or a click or the keyboard focus on a tab would be lost after every save.
  const now = JSON.stringify([app.status.connected, app.loaded, app.slot, app.status.names]);
  if (now === app.tabsShown) return;
  app.tabsShown = now;
  keepFocus(el.tabs, drawTabs);
}

function drawTabs() {
  clear(el.tabs);
  if (!app.status.connected || !app.loaded) { el.tools.classList.add("hidden"); el.tabsLabel.classList.add("hidden"); return; }
  el.tools.classList.remove("hidden");
  el.tabsLabel.classList.remove("hidden");
  for (const slot of [1, 2, 3, 4]) {
    el.tabs.append(h("button", {
      type: "button", class: `tab${slot === app.slot ? " on" : ""}`, role: "tab", "aria-selected": String(slot === app.slot),
      title: `${profileName(slot)}: ${slot === app.slot ? "active on the controller" : "switch the controller to this profile"}`,
      onclick: () => chooseSlot(slot),
    }, h("span", { class: "n" }, slot), h("span", { class: "nm" }, profileName(slot))));
  }
}

async function chooseSlot(slot) {
  if (slot === app.slot) return;
  try {
    await api.setActive(slot); // the status event that follows moves the tabs
  } catch (error) {
    toast(error.message, true);
  }
}

async function renameProfile() {
  const blockId = String(app.slot);
  const name = await promptDialog({
    title: `Rename profile ${app.slot}`,
    text: "Stored on the controller. Up to 31 letters (fewer with accents or emoji).",
    value: app.blocks[blockId].name, maxBytes: 31,
  });
  if (name === null) return;
  if (!app.blocks[blockId]) { toast("The name was not changed: the controller is not connected.", true); return; }
  app.blocks[blockId].name = name;
  save(blockId);
}

async function resetProfile() {
  const slot = app.slot; // the one asked about, even if the controller moves to another while the question is open
  const ok = await confirmDialog({
    title: `Reset profile ${slot}?`,
    text: `Everything in "${profileName(slot)}" goes back to factory settings: mappings, sticks, triggers, vibration and its name. A restore point is kept under Backups & settings.`,
    ok: "Reset profile", danger: true,
  });
  if (!ok) return;
  try {
    await pageApi.resetBlock(String(slot));
    toast(`Profile ${slot} reset.`);
  } catch (error) {
    toast(error.message, true);
  }
}

function buildShell() {
  el.root = document.getElementById("app");
  el.nav = h("nav", { class: "nav", id: "menu", "aria-label": "Pages" });
  el.burger = h("button", { type: "button", class: "burger", "aria-label": "Menu", "aria-controls": "menu", onclick: toggleSidebar }, svgIcon('<path d="M4 7h16M4 12h16M4 17h16"/>'));
  el.device = h("div", { class: "device" });
  // Choosing a tab switches the controller itself to that profile; the label says so.
  el.tabsLabel = h("span", { class: "tabs-label hidden", title: "The profile the controller is using now. Choosing another one switches the controller to it." }, "Active profile");
  el.tabs = h("div", { class: "tabs", role: "tablist", "aria-label": "Active profile on the controller" });
  el.save = h("div", { class: "save-state", "aria-live": "polite" });
  el.tools = h("div", { class: "row hidden" }, button("Rename", renameProfile, "ghost sm"), button("Reset profile", resetProfile, "ghost sm"));
  el.notice = h("div", { class: "notice hidden", role: "status" });
  el.content = h("main", { class: "content" });
  clear(el.root).append(
    h("aside", { class: "sidebar" },
      h("div", { class: "brand" }, el.burger, h("div", null, h("b", null, "Cyclone 2 Studio"), h("span", null, "Unofficial settings tool"))),
      el.nav, el.device),
    h("div", { class: "main" }, h("div", { class: "topbar" }, el.tabsLabel, el.tabs, h("div", { class: "spacer" }), el.save, el.tools), el.notice, el.content));
  buildNav();
  renderNav();
  paintSidebar();
  renderDevice();
  remount();
}

// ---- events from the service -----------------------------------------------

async function loadEverything() {
  if (app.loading) return;
  app.loading = true;
  try {
    const fresh = await Promise.all(BLOCK_IDS.map((id) => api.getBlock(id)));
    // A block with an edit on its way is left alone: the answer to that brings along whatever else has changed.
    BLOCK_IDS.forEach((id, index) => { if (!app.blocks[id] || settled(id)) takeBlock(id, fresh[index]); });
    if (!app.loaded) { saver.failed = {}; setSaveState("idle"); }
    app.loaded = true;
  } catch (error) {
    app.loaded = false;
    if (error.status !== 409) toast(error.message, true);
  } finally {
    app.loading = false;
  }
  renderTabs();
  remount();
}

function onStatus(status) {
  const before = app.status;
  const previousRevision = app.revision;
  app.status = status;
  app.revision = status.revision;
  renderDevice();
  if (status.connected && app.mounted && app.mounted.status) app.mounted.status(status);
  renderNotice();
  if (!status.connected) {
    dropUnsaved();
    const wasShown = before.connected || before.problem !== status.problem || before.detail !== status.detail;
    app.loaded = false;
    app.blocks = {};
    app.live = null;
    setSaveState("idle");
    renderTabs();
    if (wasShown) remount();
    return;
  }
  const slotMoved = status.active_profile && status.active_profile !== app.slot;
  if (slotMoved) app.slot = status.active_profile;
  const check = app.checkRevision;
  app.checkRevision = false; // before leaving below too, or the first change made here would look like someone else's
  if (!app.loaded) { loadEverything(); return; }
  const stale = check && previousRevision !== undefined && previousRevision !== status.revision;
  renderTabs();
  if (stale) loadEverything();
  else if (slotMoved) { if (el.save.textContent === "Saved to controller") setSaveState("idle"); remount(); }
}

async function onChanged(change) {
  app.revision = change.revision;
  if (!app.loaded) return;
  // While an edit made here is on its way, the answer to it brings the other change along: the service keeps both.
  const ids = change.blocks.filter(settled);
  let fresh;
  try {
    fresh = await Promise.all(ids.map((id) => api.getBlock(id)));
  } catch (error) {
    if (error.status !== 409) toast("The page could not be brought up to date. Use Reload under Backups & settings.", true);
    return;
  }
  const moved = ids.filter((id, index) => app.blocks[id] && settled(id) && !holds(app.blocks[id], fresh[index])); // what this page saved itself reads back the same
  if (!moved.length) return;
  for (const id of moved) takeBlock(id, fresh[ids.indexOf(id)]);
  if (change.by === "controller") toast("Settings were changed on the controller itself. Showing the new values.");
  remount();
}

function onState(state) {
  app.live = state;
  if (app.mounted && app.mounted.live) app.mounted.live(state);
}

async function start() {
  buildShell();
  try {
    app.meta = await api.meta();
  } catch (error) {
    toast(error.message, true);
  }
  openEvents({
    status: onStatus,
    state: onState,
    changed: onChanged,
    open: () => { app.checkRevision = true; },
    lost: () => {
      if (app.status.problem === "service") return;
      onStatus({ connected: false, problem: "service", detail: "Trying to reach it again… If this stays, close the app and start it again." });
    },
  });
  window.addEventListener("hashchange", () => go((location.hash || "#overview").slice(1)));
}

start();
