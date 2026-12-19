"use strict";
/* The window's link to the app. The page was written for a bridge that offers window.pywebview.api.<name>(...)
   returning promises, and calls window.deepdive.event(kind, value) for news; this gives it both over Tauri.
   Loaded after app.js, which starts as soon as "pywebviewready" fires. */
(() => {
  const tauri = window.__TAURI__;
  if (!tauri) return; // a plain browser: app.js falls back to its scripted stand-in
  const { invoke } = tauri.core;
  const api = new Proxy({}, {
    // "then" stays undefined so the object is never mistaken for a promise
    get: (_, name) => (name === "then" ? undefined : (...args) => invoke("api", { name: String(name), args })),
  });
  window.pywebview = { api };
  tauri.event.listen("dd", (e) => {
    const [kind, value] = e.payload;
    window.deepdive.event(kind, value);
  });
  dispatchEvent(new Event("pywebviewready"));
})();
