// Talking to the local service.

const token = document.querySelector('meta[name="cyclone2-token"]').content;

async function request(method, path, body) {
  let response;
  try {
    response = await fetch(`/api/${path}`, {
      method,
      headers: { "X-Cyclone2-Token": token, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("The app's background service is not responding. Close the app and start it again.");
  }
  let data = null;
  try { data = await response.json(); } catch { /* an empty or non-JSON reply is handled below */ }
  if (!response.ok) {
    const error = new Error((data && data.error) || `Request failed (${response.status}).`);
    error.status = response.status;
    throw error;
  }
  return data;
}

// Tells the service the page is still open, even while hidden. When the app runs
// in a web browser this is how the service knows to stop after the tab is closed.
setInterval(() => { request("GET", "ping").catch(() => {}); }, 20000);

export const api = {
  status: () => request("GET", "status"),
  meta: () => request("GET", "meta"),
  getBlock: (id) => request("GET", `block/${id}`),
  putBlock: (id, settings, base) => request("PUT", `block/${id}`, { ...settings, base }), // base: the copy the edit was made from
  resetBlock: (id) => request("POST", `block/${id}/reset`, {}),
  resetButtons: (id) => request("POST", `block/${id}/reset`, { part: "buttons" }),
  setActive: (slot) => request("POST", "active", { slot }),
  prefs: () => request("GET", "prefs"),
  setPrefs: (changes) => request("PUT", "prefs", changes),
  customTheme: (picks) => request("POST", "custom-theme", picks),
  vibrate: (left, right, ms) => request("POST", "vibrate", { left, right, ms }),
  lightPreview: (playing, frame = 0) => request("POST", "light-preview", { playing, frame }),
  macroRecord: (paddle, state) => request("POST", "macro-record", { paddle, state }),
  reload: () => request("POST", "reload", {}),
  backups: () => request("GET", "backups"),
  makeBackup: (note) => request("POST", "backups", { note }),
  restore: (id, blocks) => request("POST", "backups/restore", { id, blocks }),
};

/**
 * Live events from the service. Handlers: {status, state, changed, open, lost}.
 * The stream is closed while the window is hidden so the controller is not
 * kept streaming inputs for nobody.
 */
export function openEvents(handlers) {
  let source = null;
  const open = () => {
    if (source) return;
    source = new EventSource(`/api/events?token=${encodeURIComponent(token)}`);
    for (const kind of ["status", "state", "changed"]) {
      source.addEventListener(kind, (event) => handlers[kind] && handlers[kind](JSON.parse(event.data)));
    }
    source.onopen = () => handlers.open && handlers.open();
    source.onerror = () => handlers.lost && handlers.lost();
  };
  const close = () => { if (source) { source.close(); source = null; } };
  document.addEventListener("visibilitychange", () => (document.hidden ? close() : open()));
  if (!document.hidden) open();
  return { close };
}
