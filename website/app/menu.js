/* Our own drop-down. The system's is a square white list that ignores the window it opens from.
   openMenu(anchor, items, current, pick, options) opens it on the side with room and grows it from the button.
   pickBox(select) puts a button and that menu in place of a <select>, which stays as the value. */
"use strict";
(() => {
  const TICK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 12.500 4 4 8-9"/></svg>';
  const MORE = '<svg class="more" viewBox="0 0 24 24" aria-hidden="true"><path d="m8 10 4 4 4-4"/></svg>';
  let open = null, count = 0;

  function closeMenu(refocus) {
    if (!open) return;
    const { el, anchor } = open;
    open = null;
    anchor.setAttribute("aria-expanded", "false");
    el.removeAttribute("data-on");
    el.inert = true;
    setTimeout(() => el.remove(), 160);
    if (refocus) anchor.focus({ preventScroll: true });
  }

  function openMenu(anchor, items, current, pick, { search = false, label = "", note = "" } = {}) {
    closeMenu();
    const el = document.createElement("div"), list = document.createElement("div"), id = "menu" + ++count;
    el.className = "menu";
    list.className = "options";
    list.id = id;
    list.setAttribute("role", "listbox");
    list.setAttribute("aria-label", label);
    list.tabIndex = -1;
    let box = null, shown = [], at = -1, typed = "", typedAt = 0;
    if (search) {
      box = document.createElement("input");
      box.placeholder = "Search";
      box.spellcheck = false;
      for (const [k, v] of [["role", "combobox"], ["aria-label", "Search"], ["aria-controls", id], ["aria-expanded", "true"], ["aria-autocomplete", "list"]]) box.setAttribute(k, v);
      el.append(box);
    }
    el.append(list);
    const holder = box || list;
    const mark = (n, scroll = true) => {
      shown[at]?.el.removeAttribute("data-at");
      at = n;
      const now = shown[at];
      if (!now) return holder.removeAttribute("aria-activedescendant");
      now.el.setAttribute("data-at", "");
      holder.setAttribute("aria-activedescendant", now.el.id);
      if (scroll) now.el.scrollIntoView({ block: "nearest" });
    };
    const choose = (n) => { const it = shown[n]; if (it) { closeMenu(true); if (it.value !== current) pick(it.value); } };
    const fill = (words = "") => {
      const parts = words.toLowerCase().split(/\s+/).filter(Boolean);
      shown = items.filter((i) => parts.every((p) => i.label.toLowerCase().includes(p))).map((i) => ({ ...i }));
      at = -1;
      list.replaceChildren(...shown.map((i, n) => {
        const o = i.el = document.createElement("div"), text = document.createElement("span");
        o.id = id + "-" + n;
        o.className = "option";
        o.setAttribute("role", "option");
        o.setAttribute("aria-selected", String(i.value === current));
        text.textContent = i.label;
        o.append(text);
        o.insertAdjacentHTML("beforeend", TICK);
        o.onpointermove = () => { if (at !== n) mark(n, false); };
        o.onclick = () => choose(n);
        return o;
      }));
      if (!shown.length || note) {
        const p = document.createElement("p");
        p.textContent = shown.length ? note : "Nothing matches.";
        list.append(p);
      }
      mark(Math.max(0, shown.findIndex((i) => i.value === current)));
    };
    el.onkeydown = (e) => {
      const last = shown.length - 1, step = { ArrowDown: Math.min(last, at + 1), ArrowUp: Math.max(0, at - 1), PageDown: Math.min(last, at + 6), PageUp: Math.max(0, at - 6), ...(box ? {} : { Home: 0, End: last }) }[e.key];
      if (step !== undefined) { e.preventDefault(); mark(step); }
      else if (e.key === "Enter" || (e.key === " " && !box)) { e.preventDefault(); choose(at); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeMenu(true); }
      else if (e.key === "Tab") { e.preventDefault(); closeMenu(true); }
      else if (!box && e.key.length === 1) { // type the first letters
        typed = e.timeStamp - typedAt > 700 ? e.key : typed + e.key;
        typedAt = e.timeStamp;
        const n = shown.findIndex((i) => (" " + i.label.toLowerCase()).includes(" " + typed.toLowerCase()));
        if (n >= 0) mark(n);
      }
    };
    if (box) box.oninput = () => fill(box.value);
    document.body.append(el);
    fill();
    const r = anchor.getBoundingClientRect(), gap = 6, edge = 10;
    const width = Math.min(innerWidth - edge * 2, Math.max(r.width, 190, el.offsetWidth));
    el.style.width = width + "px";
    const below = innerHeight - r.bottom - gap - edge, above = r.top - gap - edge, want = Math.min(el.offsetHeight, 300);
    const up = below < want && above > below, left = Math.max(edge, Math.min(innerWidth - edge - width, r.left));
    el.style.maxHeight = Math.min(300, up ? above : below) + "px";
    el.style.left = left + "px";
    el.style[up ? "bottom" : "top"] = (up ? innerHeight - r.top + gap : r.bottom + gap) + "px";
    el.style.transformOrigin = `${Math.max(16, Math.min(width - 16, r.left + r.width / 2 - left))}px ${up ? "100%" : "0%"}`;
    open = { el, anchor };
    anchor.setAttribute("aria-expanded", "true");
    mark(at);
    void el.offsetWidth; // it opens from its small state
    el.setAttribute("data-on", "");
    holder.focus({ preventScroll: true });
  }

  function pickBox(select) {
    const b = document.createElement("button"), text = document.createElement("span");
    const name = select.getAttribute("aria-label") || select.parentNode.firstChild.textContent.trim();
    b.type = "button";
    b.className = "pickbox";
    b.setAttribute("aria-haspopup", "listbox");
    b.setAttribute("aria-expanded", "false");
    b.append(text);
    b.insertAdjacentHTML("beforeend", MORE);
    select.before(b);
    select.hidden = true;
    select.sync = () => { text.textContent = select.selectedOptions[0]?.text || ""; b.setAttribute("aria-label", `${name}: ${text.textContent}`); };
    const show = () => openMenu(b, [...select.options].map((o) => ({ value: o.value, label: o.text })), select.value, (v) => {
      select.value = v;
      select.sync();
      select.onchange?.();
    }, { label: name });
    b.onclick = () => (open?.anchor === b ? closeMenu(true) : show());
    b.onkeydown = (e) => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); show(); } };
    select.sync();
  }

  addEventListener("pointerdown", (e) => { if (open && !open.el.contains(e.target) && !(open.anchor.closest(".line") || open.anchor).contains(e.target)) closeMenu(); }, true);
  addEventListener("scroll", (e) => { if (open && !open.el.contains(e.target)) closeMenu(); }, true);
  addEventListener("resize", () => closeMenu());
  addEventListener("blur", (e) => { if (e.target === window) closeMenu(); });
  Object.assign(window, { openMenu, closeMenu, pickBox, menuOpen: (anchor) => open?.anchor === anchor });
})();
