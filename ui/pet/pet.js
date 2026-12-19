"use strict";
/* The desktop icon (SPEC 16): the glass mark or Dip, its moods and voice meter, and a card with the answer.
   Messages from the app arrive as the "pet" event: {mood} {listening} {level} {bubble: text|null} {buddy} {clear}. */
(() => {
  const T = window.__TAURI__;
  if (!T) return;
  const { invoke } = T.core, me = T.window.getCurrentWindow();
  const who = document.getElementById("who"), card = document.getElementById("card");
  const tell = (event) => invoke("pet_event", { event });
  const ICON = [132, 156], WIDE = 312;
  let icon = who.firstElementChild, mood = "idle", hideAt = 0, over = false;

  // the glass mark knows fewer faces than Dip
  const MARK = { thinking: "working", working: "working", happy: "happy", love: "happy", shy: "shy" };
  const show = (m) => { mood = m; icon.mood = icon.localName === "dip-mark" ? MARK[m] || "idle" : m; };

  function become(buddy) {
    const next = buddy ? document.createElement("dip-buddy") : document.createElement("dip-mark");
    if (buddy) next.setAttribute("track", ""); else next.setAttribute("alive", "");
    icon.replaceWith(next);
    icon = next;
    show(mood);
  }

  function fit() {
    const b = card.hidden ? null : card.getBoundingClientRect();
    const w = b ? Math.max(ICON[0], Math.ceil(b.width) + 32) : ICON[0];
    const h = b ? ICON[1] + Math.ceil(b.height) + 10 : ICON[1];
    invoke("pet_size", { width: Math.min(w, WIDE + 32), height: h });
  }

  function say(text) {
    if (!text) {
      if (card.hidden) return;
      card.classList.add("out");
      setTimeout(() => { if (card.classList.contains("out")) { card.hidden = true; card.classList.remove("out"); fit(); } }, 200);
      return;
    }
    card.classList.remove("out");
    card.textContent = text;
    card.hidden = false;
    hideAt = Date.now() + 6000 + text.length * 70;
    requestAnimationFrame(fit);
  }
  setInterval(() => { if (!card.hidden && !over && hideAt && Date.now() > hideAt) say(null); }, 500);
  card.addEventListener("mouseenter", () => { over = true; });
  card.addEventListener("mouseleave", () => { over = false; hideAt = Math.max(hideAt, Date.now() + 3000); });
  card.addEventListener("click", () => { say(null); tell("open"); });

  T.event.listen("pet", ({ payload: m }) => {
    if ("buddy" in m) become(!!m.buddy);
    if (m.mood) show(m.mood);
    if ("listening" in m) {
      if (icon.localName === "dip-mark") icon.listening = !!m.listening;
      else show(m.listening ? "listening" : "idle");
    }
    if ("level" in m) icon.level = +m.level || 0;
    if ("bubble" in m) say(m.bubble);
  });

  // a press that moves drags the icon; one that doesn't is a click
  let down = null, dragged = false;
  who.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || e.ctrlKey) return;
    down = [e.screenX, e.screenY];
    dragged = false;
  });
  who.addEventListener("pointermove", (e) => {
    if (!down || dragged) return;
    if (Math.abs(e.screenX - down[0]) + Math.abs(e.screenY - down[1]) > 4) {
      dragged = true;
      down = null;
      me.startDragging();
    }
  });
  who.addEventListener("pointerup", (e) => {
    if (e.button === 0 && down && !dragged) tell("tap");
    down = null;
  });
  who.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); tell("tap"); } });
  let settle = 0;
  me.onMoved(() => { clearTimeout(settle); settle = setTimeout(() => tell("moved"), 400); });

  // right-click (or Control-click): the same menu as before
  document.addEventListener("contextmenu", async (e) => {
    e.preventDefault();
    const { Menu, MenuItem, PredefinedMenuItem } = T.menu;
    const item = (text, event) => MenuItem.new({ text, action: () => tell(event) });
    const menu = await Menu.new({ items: [
      await item("Open Deepdive", "open"), await item("Talk", "talk"), await item("Hide the window", "hide"),
      await item("Stop what it's doing", "stop"), await PredefinedMenuItem.new({ item: "Separator" }), await item("Quit Deepdive", "quit"),
    ] });
    menu.popup();
  });
})();
