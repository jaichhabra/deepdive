"use strict";
const $ = (id) => document.getElementById(id);
const all = (q) => [...document.querySelectorAll(q)];
const HINTS = {
  ask: { title: "What are we looking at?", text: () => "I look at your screen and answer. I won't touch anything.", box: "Ask about your screen",
    tries: [["alert", "What does this error mean?"], ["eye", "Explain what I'm looking at"], ["note", "Remember that I prefer short answers"]] },
  teach: { title: "What shall we learn?", text: () => "I mark the next step on your screen. You do the clicking.", box: "What do you want to learn?",
    tries: [["table", "Teach me to make a pivot table"], ["camera", "Show me how to take a screenshot"], ["find", "Help me find the settings here"]] },
  do: { title: "What can I take off your hands?", text: () => !state.live ? "Practice is on. I say what I would do, and touch nothing."
      : state.ask ? "I click and type for you, and ask before every step." : "I click and type for you. Press Esc twice to stop me.", box: "What should be done?",
    tries: [["sum", "Open calculator"], ["globe", "Open example.com"], ["scroll", "Scroll down"]] },
};
const ICON = { // one line drawing per suggestion
  alert: "M12 8v5M12 16.200v.1M10.600 4.700 3.300 17a1.600 1.600 0 0 0 1.400 2.400h14.600a1.600 1.600 0 0 0 1.400-2.400L13.400 4.700a1.600 1.600 0 0 0-2.800 0Z",
  eye: "M2.800 12S6 5.800 12 5.800 21.200 12 21.200 12 18 18.200 12 18.200 2.800 12 2.800 12ZM12 14.600a2.600 2.600 0 1 0 0-5.200 2.600 2.600 0 0 0 0 5.200Z",
  note: "M6 4.500h12V20l-6-4.200L6 20V4.500Z",
  table: "M4 5.500h16v13H4zM4 10h16M10 10v8.500",
  camera: "M4 8h3.500L9 5.500h6L16.500 8H20v11H4zM12 16a2.800 2.800 0 1 0 0-5.600 2.800 2.800 0 0 0 0 5.600Z",
  find: "M11 17.500a6.500 6.500 0 1 0 0-13 6.500 6.500 0 0 0 0 13ZM16 16l4 4",
  sum: "M6 4h12v16H6zM9 7.500h6v2.500H9zM9.500 13.500v.1M14.500 13.500v.1M9.500 16.500v.1M14.500 16.500v.1",
  globe: "M12 20.500a8.500 8.500 0 1 0 0-17 8.500 8.500 0 0 0 0 17ZM3.500 12h17M12 3.500c3 2.600 3 14.400 0 17M12 3.500c-3 2.600-3 14.400 0 17",
  scroll: "M12 4.500v15M7 14.500l5 5 5-5",
};
const draw = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[name]}"/></svg>`;
const STATUS = { listening: "Listening", thinking: "Looking at your screen", working: "Working", shy: "That window is private", oops: "Something went wrong" };
const PRIVATE = ["WhatsApp", "Gmail", "PayPal", "1Password", "Bitwarden", "Signal", "Photos", "Bank"];
const SVG = {
  go: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h13M12.500 6.500 18 12l-5.500 5.500"/></svg>',
  tick: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 12.500 4 4 8-9"/></svg>',
  x: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7l10 10M17 7 7 17"/></svg>',
};
const diver = document.querySelector("#diver dip-mark");
$("diver").mark = diver;
const sea = window.Sea($("sea"), $("diver"));
let api, state, busy = false, listening = false, moodTimer, testing = false, page = 0;
const make = (tag, cls, text) => Object.assign(document.createElement(tag), { className: cls || "", textContent: text || "" });

function mood(name) {
  clearTimeout(moodTimer);
  $("status").textContent = STATUS[name] || "";
  document.body.toggleAttribute("data-status", !!STATUS[name]);
  if (name === "happy") sea.hop();
  diver.mood = { thinking: "working", working: "working", happy: "happy", shy: "shy" }[name] || "idle";
  if (["oops", "shy", "happy"].includes(name)) moodTimer = setTimeout(() => mood("idle"), 2600);
}

const places = () => (state.blocked || "").split("\n").map((l) => l.trim()).filter(Boolean);
function empty() {
  const h = HINTS[state.mode], box = make("div", "empty"), tries = make("div", "tries");
  for (const [icon, t] of h.tries) {
    const b = make("button", "try");
    b.type = "button";
    b.innerHTML = draw(icon) + SVG.go;
    b.firstChild.after(make("span", "", t));
    b.onclick = () => api.run(t);
    tries.append(b);
  }
  box.append(make("h2", "", h.title), make("p", "", h.text()), tries);
  const old = document.querySelector(".empty");
  if (old && old.dataset.mode === state.mode) box.dataset.still = "";
  box.dataset.mode = state.mode;
  $("feed").replaceChildren(box);
}

/* the water and the mask follow what is on show */
function scene() {
  const view = !$("welcome").hidden ? "welcome" : document.body.hasAttribute("data-sheet") ? "settings"
    : busy || $("feed").querySelector(".msg, .steps") ? "talk" : "home";
  const was = document.body.dataset.view, from = $("app").offsetTop;
  document.body.dataset.view = view;
  sea.go(view, state.mode, page);
  const by = from - $("app").offsetTop; // the sheet slides to its new height
  if (was && by && !matchMedia("(prefers-reduced-motion: reduce)").matches)
    $("app").animate([{ transform: `translateY(${by}px)` }, { transform: "none" }], { duration: 420, easing: "cubic-bezier(.2, .9, .25, 1)" });
}

function down() { $("feed").scrollTo({ top: $("feed").scrollHeight, behavior: "smooth" }); }
function waiting(on) {
  document.querySelector(".wait")?.remove();
  if (!on) return;
  const el = make("div", "wait");
  el.setAttribute("aria-label", "Working on it");
  el.append(make("i"), make("i"), make("i"));
  $("feed").append(el);
  down();
}
// Text only, never HTML: replies come from a model that reads untrusted screens.
function add(kind, text) {
  waiting(false);
  document.querySelector(".empty")?.remove();
  const feed = $("feed");
  if (kind === "action" || kind === "practice") { // steps gather in one list
    let list = feed.lastElementChild;
    if (!list?.classList.contains("steps")) feed.append(list = make("div", "steps"));
    const line = make("div", "doing " + kind);
    line.innerHTML = kind === "action" ? SVG.tick : SVG.go;
    line.append(make("span", "", kind === "action" ? text : "Would " + text));
    list.append(line);
  } else feed.append(make("div", "msg " + kind, text));
  if (busy && kind !== "say" && kind !== "error") waiting(true);
  scene();
  down();
}

function chips() {
  const lines = places();
  $("secrettext").textContent = lines.length ? `${lines.length} kept private` : "Keep an app private";
  $("chips").replaceChildren(...lines.map((name) => {
    const chip = make("span", "chip", name), b = make("button");
    b.type = "button";
    b.innerHTML = SVG.x;
    b.setAttribute("aria-label", "Stop blocking " + name);
    b.onclick = () => save({ blocked: lines.filter((l) => l !== name).join("\n") }, true);
    chip.append(b);
    return chip;
  }));
  return lines;
}
async function facts() {
  const list = await api.memories();
  $("nofacts").hidden = list.length > 0;
  $("facts").replaceChildren(...list.map((text, i) => {
    const li = make("li", "", text), b = make("button", "", "Forget");
    b.type = "button";
    b.onclick = async () => { await api.forget(i); facts(); };
    li.append(b);
    return li;
  }));
}
function where(provider) {
  if (provider.startsWith("Demo")) return "The demo runs on this computer. Nothing is sent anywhere.";
  if (provider.startsWith("Ollama")) return "Ollama runs on this computer. Your screen stays here.";
  return `When you ask, a picture of your screen goes to ${provider}, with your key. Deepdive has no server in between.`;
}

function render() {
  document.body.dataset.mode = state.mode;
  for (const b of all("[data-mode]:not(body)")) {
    b.setAttribute("aria-checked", String(b.dataset.mode === state.mode));
    b.tabIndex = b.dataset.mode === state.mode ? 0 : -1;
  }
  $("task").placeholder = HINTS[state.mode].box;
  if (!$("feed").querySelector(".msg, .steps")) empty();
  $("dorow").hidden = state.mode !== "do";
  $("live").checked = state.live;
  $("livetext").textContent = "Live";
  $("seetext").textContent = state.share_only ? `Only ${state.share_only}` : "Main screen";
  document.querySelector(".see").toggleAttribute("data-only", !!state.share_only);
  for (const el of all("[data-set]")) {
    if (el === document.activeElement && el.type !== "checkbox") continue;
    el.type === "checkbox" ? (el.checked = state[el.id]) : (el.value = state[el.id] || "");
  }
  $("key").placeholder = state.has_key ? "A key is set" : "Paste it here";
  $("goes").textContent = where(state.provider);
  chips();
  scene();
}

let savedTimer;
async function save(changes, say) {
  state = await api.save(changes);
  render();
  if (!say) return;
  $("saved").textContent = "Saved";
  $("saved").toggleAttribute("data-on", true);
  clearTimeout(savedTimer);
  savedTimer = setTimeout(() => $("saved").removeAttribute("data-on"), 1300);
}
function sheet(open) {
  document.body.toggleAttribute("data-sheet", open);
  $("settings").inert = !open;
  $("app").inert = open;
  $("gear").setAttribute("aria-expanded", String(open));
  if (open) facts(); else if (testing) micTest(false);
  scene();
  (open ? $("back") : $("gear")).focus({ preventScroll: true });
}

window.deepdive = {
  event(kind, value) {
    if (kind === "busy") {
      busy = value;
      document.body.toggleAttribute("data-busy", value);
      $("go").setAttribute("aria-label", value ? "Stop" : "Send");
      if (value) { document.querySelector(".empty")?.remove(); mood("thinking"); }
      waiting(value);
      if (!value) $("step").hidden = $("confirm").hidden = true;
      sea.busy = value;
      scene();
    } else if (kind === "listening") {
      listening = value;
      document.body.toggleAttribute("data-listening", value);
      $("mic").setAttribute("aria-pressed", String(value));
      $("mic").setAttribute("aria-label", value ? "Finish talking" : "Talk");
      document.querySelector("#mic dip-mark").listening = value;
      diver.listening = value;
      $("status").textContent = value ? STATUS.listening : "";
      document.body.toggleAttribute("data-status", value);
      if (!value) { sea.level = 0; $("mic").style.removeProperty("--level"); }
      $("task").placeholder = value ? "Listening. Click again when you finish" : HINTS[state.mode].box;
    } else if (kind === "level") {
      for (const d of all("dip-mark")) d.level = value;
      sea.level = value;
      $("mic").style.setProperty("--level", value.toFixed(2));
    } else if (kind === "mood") mood(value);
    else if (kind === "confirm") {
      $("confirm").hidden = !value;
      if (value) { waiting(false); $("what").textContent = value.command; $("why").textContent = value.why; }
    } else if (kind === "step") { $("step").hidden = !value; if (value) waiting(false); }
    else if (kind !== "point" && kind !== "status") add(kind, value);
  },
};

async function micTest(on) {
  testing = on;
  const problem = await api.mic_test(on);
  if (problem) testing = false;
  $("mictest").textContent = testing ? "Stop" : "Test";
  $("w-mic").textContent = testing ? "Turn off the microphone" : "Turn on the microphone";
  $("w-mictext").textContent = problem || (testing ? "Listening. Nothing is recorded or sent." : "Turn it on and say something. My eyes follow your voice.");
  if (problem) $("saved").textContent = problem;
  diver.listening = testing;
}

/* first run */
function tour(to) {
  const pages = all(".page");
  if (testing) micTest(false);
  page = Math.max(0, to);
  if (page >= pages.length) {
    const key = $("w-key").value;
    const blocked = new Set((state.blocked || "").split("\n").filter(Boolean));
    for (const b of all(".pick[aria-pressed=true]")) blocked.add(b.textContent.trim());
    $("w-key").value = "";
    $("welcome").hidden = true;
    sea.hop();
    return save({ onboarded: true, provider: $("w-provider").value, model: $("w-model").value, key,
      blocked: [...blocked].join("\n") });
  }
  scene();
  pages.forEach((p, i) => { p.toggleAttribute("data-on", i === page); p.toggleAttribute("data-past", i < page); p.inert = i !== page; });
  $("w-count").textContent = `${page + 1} of ${pages.length}`;
  $("w-back").style.visibility = page ? "visible" : "hidden";
  $("w-next").textContent = page === pages.length - 1 ? "Start" : "Continue";
}
function welcome() {
  $("welcome").hidden = false;
  $("w-provider").value = state.provider;
  $("w-provider").onchange();
  tour(0);
}

function wire() {
  const names = Object.keys(state.providers);
  for (const select of [$("provider"), $("w-provider")]) for (const n of names) select.add(new Option(n));
  const modes = all("[data-mode]:not(body)");
  const choose = async (mode) => {
    if (busy) return;
    if (mode !== state.mode) { $("feed").replaceChildren(); mood("idle"); await save({ mode }); }
    if (mode === "ask") api.ask_dip(); // Ask needs no window: it leaves, and Dip listens
  };
  modes.forEach((b, i) => {
    b.onclick = () => choose(b.dataset.mode);
    b.onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (step) modes[(i + step + 3) % 3].focus();
    };
  });
  $("gear").onclick = () => sheet(true);
  $("back").onclick = () => sheet(false);
  $("secrets").onclick = () => { sheet(true); $("private-title").scrollIntoView({ block: "start" }); };
  $("fresh").onclick = () => { if (!busy) { $("feed").replaceChildren(); render(); $("task").focus(); } };
  $("diver").onclick = () => { if (!busy && !listening && !testing) mood("happy"); };
  // it doesn't look while you type a key
  addEventListener("focusin", (e) => { if (e.target.type === "password") diver.mood = "shy"; });
  addEventListener("focusout", (e) => { if (e.target.type === "password") diver.mood = "idle"; });
  $("tuck").onclick = () => api.tuck();
  $("quit").onclick = () => api.quit();
  $("again").onclick = () => { sheet(false); welcome(); };
  addEventListener("keydown", (e) => { if (e.key === "Escape" && document.body.hasAttribute("data-sheet")) sheet(false); });
  for (const el of all("[data-set]")) {
    el.onchange = () => {
      const change = { [el.id]: el.type === "checkbox" ? el.checked : el.value };
      if (el.id === "provider") change.model = state.providers[el.value];
      save(change, true);
    };
  }
  $("key").onchange = async () => { const key = $("key").value; $("key").value = ""; if (key) await save({ key }, true); };
  $("addblock").onsubmit = (e) => {
    e.preventDefault();
    const name = $("newblock").value.trim();
    $("newblock").value = "";
    if (name) save({ blocked: [...chips().filter((l) => l.toLowerCase() !== name.toLowerCase()), name].join("\n") }, true);
  };
  $("block_current").onclick = async () => { state = await api.block_current(); render(); };
  $("mictest").onclick = $("w-mic").onclick = () => micTest(!testing);
  $("live").onchange = () => save({ live: $("live").checked });
  const see = $("share_only");
  const fill = (apps) => {
    const names = [...new Set([...apps, state.share_only].filter(Boolean))];
    see.replaceChildren(new Option("Main screen", ""), ...names.map((n) => new Option("Only " + n, n)));
    see.value = state.share_only;
  };
  fill([]);
  see.onfocus = see.onpointerenter = async () => fill(await api.open_apps());
  see.onchange = () => save({ share_only: see.value });
  const typed = () => document.body.toggleAttribute("data-typed", !!$("task").value.trim());
  $("task").oninput = typed;
  $("composer").onsubmit = async (e) => {
    e.preventDefault();
    if (busy) return api.stop();
    const task = $("task").value;
    if (await api.run(task)) { $("task").value = ""; typed(); }
  };
  $("mic").onclick = () => (listening ? api.talk_stop() : state.mode === "ask" ? api.ask_dip() : api.talk_start(true));
  $("allow").onclick = () => api.answer(true);
  $("deny").onclick = () => api.answer(false);
  $("next").onclick = () => api.next_step();
  $("end").onclick = () => api.stop();
  // welcome
  $("w-provider").onchange = () => {
    const p = $("w-provider").value;
    $("w-model").value = p === state.provider && state.model ? state.model : state.providers[p];
    $("w-modelrow").hidden = p.startsWith("Demo");
    $("w-keyrow").hidden = p.startsWith("Demo") || p.startsWith("Ollama");
  };
  $("w-block").append(...PRIVATE.map((name) => {
    const b = make("button", "pick", name);
    b.type = "button";
    b.setAttribute("aria-pressed", "false");
    b.insertAdjacentHTML("beforeend", SVG.tick);
    b.onclick = () => b.setAttribute("aria-pressed", String(b.getAttribute("aria-pressed") !== "true"));
    return b;
  }));
  $("w-next").onclick = () => tour(page + 1);
  $("w-back").onclick = () => tour(page - 1);
}

// Without the desktop app (the website, or a browser preview) a scripted stand-in answers.
function stand_in() {
  const script = {
    ask: [["say", "That red bar means the file has changes you haven't saved yet. Press Ctrl+S to keep them."]],
    teach: [["say", "Click any cell inside your table, so Excel knows which data you mean."], ["step", true]],
    do: [["action", 'click "Insert"'], ["action", 'click "PivotTable"'], ["action", 'click "OK"'], ["say", "Done. Your pivot table is on a new sheet."]],
  };
  const query = new URLSearchParams(location.search);
  const s = { provider: "Demo (no key)", model: "", live: true, ask: false, speak: false, remember_key: false,
    mode: query.get("mode") || "ask", has_key: false, missing: [], blocked: "WhatsApp\npaypal.com", share_only: "",
    background: false, buddy: "glass", instructions: "", onboarded: !query.has("welcome"),
    providers: { "Demo (no key)": "", Claude: "claude-opus-5-5", OpenAI: "", OpenRouter: "", Gemini: "", "Ollama (local)": "" } };
  const emit = window.deepdive.event, wait = (ms) => new Promise((r) => setTimeout(r, ms));
  let run = 0, meter;
  const play = async (task) => {
    const mine = ++run;
    $("step").hidden = true;
    emit("you", task);
    emit("busy", true);
    for (const [kind, value] of script[s.mode]) {
      await wait(kind === "step" ? 250 : 750);
      if (mine !== run) return;
      emit(kind, value);
    }
    if (s.mode !== "teach") emit("mood", "happy");
    busy = sea.busy = false;
    document.body.removeAttribute("data-busy");
    waiting(false);
    if (s.mode === "teach") mood("idle");
  };
  const hear = (on) => {
    clearInterval(meter);
    emit("listening", on);
    if (on) meter = setInterval(() => emit("level", window.DipVoice(performance.now() / 1000)), 33);
  };
  return {
    state: async () => ({ ...s }),
    save: async (c) => (Object.assign(s, c), { ...s }),
    run: async (task) => (task.trim() ? (play(task), true) : false),
    stop() { run++; emit("busy", false); }, answer() {}, tuck() {}, quit() {},
    next_step() { $("step").hidden = true; add("say", "Nice. Now open the Insert tab."); },
    ask_dip() { if (!listening) { hear(true); setTimeout(() => { if (listening) { hear(false); play(HINTS.ask.tries[0][1]); } }, 2400); } },
    talk_start() { this.ask_dip(); }, talk_stop() { hear(false); }, mic_test: async (on) => (hear(on), ""),
    open_apps: async () => ["Excel", "Word", "Chrome"], memories: async () => [], forget() {},
    block_current: async () => ((s.blocked += "\nChrome"), { ...s }),
    demo: () => play(s.mode === "do" ? "Make a pivot table from this" : HINTS[s.mode].tries[0][1]),
  };
}

async function start(bridge) {
  if (api) return;
  api = bridge;
  state = await api.state();
  wire();
  render();
  if (!state.onboarded) welcome();
  if (api.demo && new URLSearchParams(location.search).has("play")) api.demo();
  if (state.missing.length)
    add("error", "Allow " + state.missing.join(" and ") + " in System Settings > Privacy & Security, then restart.");
}
addEventListener("pywebviewready", () => start(window.pywebview.api));
setTimeout(() => { if (!window.pywebview) start(stand_in()); }, 400);
