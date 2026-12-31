"use strict";
const $ = (id) => document.getElementById(id);
const all = (q) => [...document.querySelectorAll(q)];
const pretending = () => state.provider.startsWith("Demo") && !api.demo; // in the app, not on the website
const HINTS = {
  ask: { title: "What are we looking at?", text: () => `I look at ${state.part ? "that part" : "your screen"} and answer. I won't touch anything.`, box: "Ask about your screen",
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
  copy: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 9h10.500v10.500H9zM15 9V4.500H4.500V15H9"/></svg>',
  again: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12a7 7 0 1 0 2.300-5.200M5 4.500v4h4"/></svg>',
  pin: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 4.500 2.300 4.800 5.200.7-3.800 3.600.9 5.200L12 16.300l-4.600 2.500.9-5.200L4.500 10l5.200-.7L12 4.500Z"/></svg>',
  dot: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 12h8"/></svg>',
  x: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7l10 10M17 7 7 17"/></svg>',
};
const diver = document.querySelector("#diver dip-mask");
$("diver").mark = diver;
const sea = window.Sea($("sea"), $("diver"));
let asked = "", said = [];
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
  const saved = state.shortcuts.filter((s) => s.mode === state.mode).map((s) => ["", s.text]);
  for (const [icon, t] of [...saved, ...h.tries.slice(0, Math.max(0, 3 - saved.length))].slice(0, state.part || pretending() ? 2 : undefined)) {
    const row = make("div", "tryrow"), b = make("button", "try");
    b.type = "button";
    b.title = t;
    b.innerHTML = (icon ? draw(icon) : SVG.pin) + SVG.go;
    b.firstChild.after(make("span", "", t));
    b.onclick = () => api.run(t);
    row.append(b);
    if (!icon) row.append(tool("x", "Remove this shortcut", () => save({ shortcuts: state.shortcuts.filter((s) => s.mode !== state.mode || s.text !== t) })));
    tries.append(row);
  }
  box.append(make("h2", "", h.title), make("p", "", h.text()), tries);
  if (pretending()) { // said before anything is asked, with the way out
    const note = make("div", "group pretend"), row = make("div", "line"), text = make("span", "", "You're on the demo"), b = make("button", "btn", "Choose a model");
    text.append(make("small", "", "It only pretends to answer."));
    b.type = "button";
    b.onclick = () => { sheet("settings"); $("provider").previousElementSibling?.focus(); };
    row.append(text, b);
    note.append(row);
    tries.before(note);
  }
  const old = document.querySelector(".empty");
  if (old && old.dataset.mode === state.mode) box.dataset.still = "";
  box.dataset.mode = state.mode;
  $("feed").replaceChildren(box);
}

function tool(icon, label, act, words) {
  const b = make("button", "tool");
  b.type = "button";
  b.innerHTML = SVG[icon];
  if (words) b.append(make("span", "", words)); else b.title = label;
  b.setAttribute("aria-label", label);
  b.onclick = () => act(b);
  return b;
}
async function copy(text, b) {
  try { await navigator.clipboard.writeText(text); } catch { // older web views
    const t = document.body.appendChild(make("textarea"));
    t.value = text;
    t.select();
    document.execCommand("copy");
    t.remove();
  }
  confirmed(b, "Copied");
}
function confirmed(b, words) {
  b.innerHTML = SVG.tick;
  b.append(make("span", "", words));
  b.setAttribute("aria-label", words);
  b.dataset.done = "";
}
const isShortcut = (mode, text) => state.shortcuts.some((s) => s.mode === mode && s.text === text);
async function shortcut(mode, text, b) {
  await save({ shortcuts: [...state.shortcuts, { mode, text }] });
  confirmed(b, "Shortcut saved");
}
function after() { // what to do with an answer
  document.querySelector("#feed .after")?.remove();
  if (!said.length || !asked) return;
  const row = make("div", "after"), q = asked, a = said.join("\n"), mode = state.mode;
  row.append(tool("copy", "Copy the answer", (b) => copy(a, b), "Copy"), tool("again", "Ask the same again", () => api.run(q), "Again"));
  if (!isShortcut(mode, q)) row.append(tool("pin", "Save this request as a shortcut", (b) => shortcut(mode, q, b), "Save as shortcut"));
  $("feed").append(row);
  down();
}

/* earlier answers */
let pastItems = [];
const day = (at) => {
  const d = new Date(at * 1000), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5);
  const time = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return days === 0 ? `Today, ${time}` : days === 1 ? `Yesterday, ${time}` : d.toLocaleDateString([], { day: "numeric", month: "long", year: days > 300 ? "numeric" : undefined });
};
function drawPast() {
  const words = $("past-find").value.toLowerCase().split(/\s+/).filter(Boolean);
  const found = pastItems.filter((i) => words.every((w) => (i.q + " " + i.a).toLowerCase().includes(w)));
  $("past-clear").hidden = !pastItems.length;
  if (!found.length) return $("past-list").replaceChildren(make("p", "none", pastItems.length ? "Nothing matches." : state.history ? "Your questions and answers will be listed here." : "Keeping earlier answers is turned off in Settings."));
  $("past-list").replaceChildren(...found.map((i) => {
    const d = make("details", "old"), s = make("summary"), tools = make("div", "after");
    s.append(make("strong", "", i.q), make("small", "", `${{ ask: "Ask", teach: "Teach", do: "Do" }[i.mode] || ""}. ${day(i.at)}`));
    tools.append(tool("copy", "Copy the answer", (b) => copy(i.a, b), "Copy"), tool("again", "Ask the same again", async () => {
      if (busy) return;
      sheet("");
      if (state.mode !== i.mode) { $("feed").replaceChildren(); await save({ mode: i.mode }); }
      api.run(i.q);
    }, "Ask again"));
    if (!isShortcut(i.mode, i.q)) tools.append(tool("pin", "Save as a shortcut", (b) => shortcut(i.mode, i.q, b), "Shortcut"));
    tools.append(tool("x", "Delete", async () => { await api.past_remove(i.at, i.q); pastItems = await api.past(); drawPast(); }));
    d.append(s, make("p", "", i.a), tools);
    return d;
  }));
}

/* the models a key can use */
async function chooseModel(prefix, provider, key, done) {
  const b = $(prefix + "model-list"), note = $(prefix + "model-problem"), input = $(prefix + "model");
  if (window.menuOpen(b)) return window.closeMenu(true);
  b.textContent = "Looking";
  b.disabled = true;
  const { models, problem } = await api.available(provider, key);
  b.textContent = "Choose";
  b.disabled = false;
  note.hidden = !problem;
  note.textContent = problem;
  if (problem) return;
  window.openMenu(b, models.map((m) => ({ value: m, label: m })), input.value, (m) => { input.value = m; done?.(m); }, { search: models.length > 8, label: "Models" });
}

/* the water and the mask follow what is on show */
function scene() {
  const view = !$("welcome").hidden ? "welcome" : document.body.hasAttribute("data-sheet") ? "settings"
    : line !== "off" ? "home" : busy || $("feed").querySelector(".msg, .steps") ? "talk" : "home";
  const was = document.body.dataset.view, from = $("app").offsetTop;
  document.body.dataset.view = view;
  const pages = all(".page").length;
  sea.go(view, state.mode, page >= pages - 1 ? 6 : page); // the last page is the deepest, with or without the Mac's page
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
  const feed = $("feed"), growing = feed.querySelector(".msg[data-growing]");
  if (kind === "say" && growing) { // all of it is here now
    growing.textContent = text;
    growing.removeAttribute("data-growing");
    return down();
  }
  growing?.removeAttribute("data-growing");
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
  if (provider.startsWith("Demo")) return "The demo only pretends to answer, and sends nothing anywhere. Choose a model for real answers.";
  if (provider.startsWith("Ollama")) return "Ollama runs on this computer. Your screen stays here.";
  return `When you ask, a picture of your screen goes to ${provider}, with your key. Deepdive has no server in between.`;
}

function render() {
  document.body.dataset.mode = state.mode;
  for (const b of all("[data-mode]:not(body)")) {
    b.setAttribute("aria-checked", String(b.dataset.mode === state.mode));
    b.tabIndex = b.dataset.mode === state.mode ? 0 : -1;
  }
  $("task").placeholder = state.part ? "What about it?" : HINTS[state.mode].box;
  if (!$("feed").querySelector(".msg, .steps")) empty();
  $("dorow").hidden = state.mode !== "do";
  $("live").checked = state.live;
  $("call_trust").checked = state.call_trust;
  $("wakerow").hidden = !state.wake;
  $("livetext").textContent = state.live ? "For real" : "Practice";
  $("seetext").textContent = state.part ? "Part of the screen" : state.share_only ? `Only ${state.share_only}` : "Main screen";
  $("part").hidden = !state.part;
  if (state.part) $("partshot").src = state.part; else $("partshot").removeAttribute("src");
  $("see").setAttribute("aria-label", "What Deepdive can see: " + $("seetext").textContent);
  document.querySelector(".see").toggleAttribute("data-only", !!(state.part || state.share_only));
  $("keytaken").hidden = !state.key_taken;
  $("startup").checked = state.startup;
  $("w-openkey").textContent = state.open_key === "Off" ? "" : `, and so does ${keyName(state.open_key)} in any app`;
  for (const el of all("[data-set]")) {
    if (el === document.activeElement && el.type !== "checkbox") continue;
    el.type === "checkbox" ? (el.checked = state[el.id]) : (el.value = state[el.id] || "");
  }
  $("key").placeholder = state.has_key ? "A key is set" : "Paste it here";
  for (const el of all("select")) el.sync?.();
  const demo = state.provider.startsWith("Demo"), here = state.provider.startsWith("Ollama");
  $("modelrow").hidden = demo;
  $("keyrow").hidden = $("saverow").hidden = demo || here;
  $("liverow").hidden = !LIVE[state.provider];
  $("live_model").placeholder = LIVE[state.provider] || "";
  $("goes").textContent = where(state.provider);
  newVersion();
  chips();
  scene();
}

let gone = ""; // the version that was downloaded; the button at the top returns with the next start
function newVersion(says = state.newer ? `${state.newer} is out` : "") {
  $("newer").hidden = !state.newer || state.newer === gone;
  $("newer").title = `Deepdive ${state.newer} is out`;
  $("versionrow").hidden = !state.version;
  $("version").textContent = "Deepdive " + state.version;
  $("newertext").textContent = says;
  $("newertext").hidden = !says;
  $("getnewer").textContent = state.newer ? "Update" : "Check for updates";
  $("getnewer").classList.toggle("quiet", !state.newer);
}
async function update() {
  gone = state.newer;
  const says = await api.get_newer()
    ? `Deepdive ${gone} is downloading in your browser. If the browser asks, allow it. When it's done, quit Deepdive and ` + (state.mac ? "open the file, then drag Deepdive to Applications and choose Replace." : "open the file.")
    : "The download page is open in your browser.";
  newVersion(says);
  if (!document.body.hasAttribute("data-sheet")) add("info", says);
}
async function lookForNewer() {
  $("getnewer").disabled = true;
  $("getnewer").textContent = "Checking";
  const found = await api.check_newer();
  $("getnewer").disabled = false;
  if (found !== null) state.newer = found;
  newVersion(found === null ? "Can't reach getdeepy.netlify.app right now" : found ? `${found} is out` : "You have the newest version");
}

const keyName = (key) => key.replace("Ctrl+Alt", MOD);
const MOD = /Mac/.test(navigator.platform) ? "Control+Option" : "Ctrl+Alt";
const LIVE = { OpenAI: "gpt-realtime-2.1", Gemini: "gemini-live-1" }; // these can listen by themselves
let line = "off";
function live(now) { // off, calling, on, or turns: we listen again after each answer
  line = now;
  const on = now !== "off", name = state.provider.split(" (")[0];
  document.body.toggleAttribute("data-live", on);
  $("livebar").hidden = !on;
  $("mute").hidden = now !== "on";
  $("trustrow").hidden = !(now === "on" || now === "calling") || state.mode !== "do";
  $("hangup").title = `End the call (${MOD}+E)`;
  mute(false);
  $("livewords").textContent = now === "calling" ? "Connecting" : "Live";
  $("livewhere").textContent = now === "on" ? name === "Demo" ? "A scripted example. Your microphone is off." : `${name === "Gemini" ? "Google" : name} hears you and sees your screen. ${MOD}+E ends the call.`
    : now === "turns" ? "Just talk. I listen again after each answer." : `Calling ${name}`;
  if (now !== "turns") { diver.talking = false; diver.listening = now === "on"; }
  if (!on) sea.level = 0;
  $("task").placeholder = on ? "Or type it" : HINTS[state.mode].box;
  if (!$("feed").querySelector(".msg, .steps")) {
    empty();
    if (on) $("feed").replaceChildren(Object.assign(make("div", "empty"), { innerHTML: "<h2></h2><p></p>" }));
    if (on) { document.querySelector(".empty h2").textContent = now === "calling" ? "One moment" : "Go ahead"; document.querySelector(".empty p").textContent = now === "calling" ? "I'm getting on the line." : "Ask about anything on your screen. You can talk over me."; }
  }
  scene();
}
function mute(on) {
  $("mute").setAttribute("aria-pressed", String(on));
  $("mute").setAttribute("aria-label", on ? "Turn the microphone on" : "Mute the microphone");
  if (on) $("livewords").textContent = "Muted"; else if (line === "on") $("livewords").textContent = "Live";
  if (line === "on") api.live_mute(on);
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
  const was = document.body.dataset.sheet;
  if (open) document.body.dataset.sheet = open; else delete document.body.dataset.sheet;
  $("settings").inert = open !== "settings";
  $("past").inert = open !== "past";
  $("app").inert = !!open;
  $("gear").setAttribute("aria-expanded", String(open === "settings"));
  if (open === "settings") facts(); else if (testing) micTest(false);
  if (open === "past") { $("past-find").value = ""; api.past().then((items) => { pastItems = items; drawPast(); }); }
  scene();
  $(open === "settings" ? "back" : open ? "past-back" : was === "past" ? "past-open" : "gear").focus({ preventScroll: true });
}

window.deepdive = {
  event(kind, value) {
    if (kind === "busy") {
      busy = value;
      document.body.toggleAttribute("data-busy", value);
      $("go").setAttribute("aria-label", value ? "Stop" : "Send");
      if (value) { document.querySelector(".empty")?.remove(); document.querySelector("#feed .after")?.remove(); said = []; mood("thinking"); }
      waiting(value);
      if (!value) { $("feed").querySelector(".msg[data-growing]")?.removeAttribute("data-growing"); after(); }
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
      for (const d of all("dip-mark, dip-mask")) d.level = value;
      sea.level = value;
      $("mic").style.setProperty("--level", value.toFixed(2));
    } else if (kind === "state") { // it changed on its own: a part of the screen was picked
      if (!state) return;
      if (value.mode !== state.mode) $("feed").replaceChildren();
      state = value;
      render();
    } else if (kind === "newer") { if (state) { state.newer = value; newVersion(); } }
    else if (kind === "live") live(value);
    else if (kind === "saying") { // an answer that is still being written: its words appear as they come
      const growing = $("feed").querySelector(".msg[data-growing]");
      if (growing) { growing.textContent = value; down(); }
      else { add("say", value); $("feed").lastElementChild.setAttribute("data-growing", ""); }
    }
    else if (kind === "permit") askPermissions(value.missing, value.why);
    else if (kind === "mood") mood(value);
    else if (kind === "confirm") {
      $("confirm").hidden = !value;
      if (value) {
        waiting(false); $("what").textContent = value.command; $("why").textContent = value.why;
        const all = value.routine; // paying, sending, deleting and signing in ask every time
        $("allow").textContent = all ? "Allow all steps" : "Allow once";
        $("allow").onclick = () => api.answer(all ? "rest" : true);
        $("once").hidden = !all;
        $("keyhint").textContent = `${all ? "Paying, sending, deleting and signing in still ask. " : ""}${MOD}+A allows from any app.`;
      }
    } else if (kind === "step") { $("step").hidden = !value; if (value) waiting(false); }
    else if (kind === "focus") { if (!document.body.hasAttribute("data-sheet")) $("task").focus({ preventScroll: true }); }
    else if (kind !== "point" && kind !== "status") {
      if (kind === "you") { asked = value; document.querySelector("#feed .after")?.remove(); }
      if (kind === "say") said.push(value);
      add(kind, value);
    }
  },
};

/* is everything in order? */
async function check() {
  const b = $("check");
  b.disabled = true;
  b.textContent = "Checking";
  const { lines, text } = await api.check();
  b.disabled = false;
  b.textContent = "Check again";
  $("checks").replaceChildren(...lines.map(([ok, what, detail]) => {
    const li = make("li", ok === false ? "bad" : ok ? "good" : ""), words = make("span", "", what);
    li.innerHTML = ok === false ? SVG.x : ok ? SVG.tick : SVG.dot;
    words.append(make("small", "", detail));
    li.append(words);
    return li;
  }));
  $("checks").hidden = $("checkrow").hidden = $("reportnote").hidden = false;
  const c = tool("copy", "Copy the result", (b) => copy(text, b), "Copy");
  c.id = "checkcopy";
  $("checkcopy").replaceWith(c);
  $("report").onclick = async () => { await copy(text, $("checkcopy")); api.report(); };
  $("reportnote").scrollIntoView({ block: "end" }); // it opens below what can be seen
}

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
function tour(to, resumed) {
  const pages = all(".page"), on = to > page;
  if (testing) micTest(false);
  page = Math.max(0, to);
  if (page >= pages.length) {
    watchPermissions(false);
    const chosen = choices(), again = reopens();
    $("w-key").value = "";
    $("welcome").hidden = true;
    sea.hop();
    return save({ ...chosen, onboarded: true, welcome_page: 0 }).then(() => again && api.reopen());
  }
  // Switching on a permission, macOS offers to quit and reopen Deepdive: the introduction then goes on at the same page
  if (on && !resumed && !state.onboarded) save({ ...choices(), welcome_page: page });
  scene();
  watchPermissions(pages[page].id === "w-perm");
  pages.forEach((p, i) => { p.toggleAttribute("data-on", i === page); p.toggleAttribute("data-past", i < page); p.inert = i !== page; });
  $("w-count").textContent = `${page + 1} of ${pages.length}`;
  $("w-back").style.visibility = page ? "visible" : "hidden";
  const last = page === pages.length - 1;
  $("w-next").textContent = !last ? "Continue" : reopens() ? "Reopen and start" : "Start";
  $("w-again").hidden = !reopens();
}
function choices() { // made in the introduction so far
  const blocked = new Set((state.blocked || "").split("\n").filter(Boolean));
  for (const b of all(".pick[aria-pressed=true]")) blocked.add(b.textContent.trim());
  return { provider: $("w-provider").value, model: $("w-model").value, key: $("w-key").value, remember_key: $("w-remember").checked,
    blocked: [...blocked].join("\n"), wake: $("w-wake").checked, wake_phrase: $("w-wake-phrase").value.trim() || "Hey Deepy" };
}
// Allow was pressed there, and macOS keeps saying no until Deepdive is opened again
const reopens = () => !!$("w-later") && !$("w-later").hidden && !!$("w-perms").dataset.missing;
// macOS permissions: what each is for, a button that asks for it, and a check every moment until it is on
const NEEDS = { "Screen Recording": "So Deepdive can see what you see.", Accessibility: "So Deepdive can click and type for you." };
let permTimer;
function permissionRows(box, missing) {
  if (box.dataset.missing === missing.join()) return; // a new button under a press would swallow it
  box.dataset.missing = missing.join();
  box.replaceChildren(...Object.entries(NEEDS).map(([name, why]) => {
    const row = make("div", "line"), text = make("span", "", name);
    text.append(make("small", "", why));
    const on = !missing.includes(name), b = make("button", on ? "btn quiet" : "btn", on ? "Allowed" : "Allow");
    b.type = "button";
    b.disabled = on;
    b.onclick = async () => permissionRows(box, await api.permit(name));
    row.append(text, b);
    return row;
  }));
}
function watchPermissions(on) {
  clearInterval(permTimer);
  if (!on) return;
  const check = async () => permissionRows($("w-perms"), await api.permissions());
  check();
  permTimer = setInterval(check, 1500);
}
function askPermissions(missing, why) { // after the introduction: a note in the conversation, with the same buttons
  document.querySelector("#feed .perms")?.closest(".msg").remove();
  add("error", why || "Deepdive needs " + missing.join(" and ") + ". Press Allow, switch Deepdive on in the list, then reopen it. A switch that is already on was for an earlier version.");
  const box = make("div", "group perms"), rows = make("div"), row = make("div", "line"), text = make("span", "", "Then reopen Deepdive"), b = make("button", "btn quiet", "Reopen");
  text.append(make("small", "", "macOS uses a new permission only after that."));
  b.type = "button";
  b.onclick = () => api.reopen();
  row.append(text, b);
  box.append(rows, row);
  $("feed").lastElementChild.append(box);
  const show = (left) => { permissionRows(rows, left); row.hidden = !left.length; };
  show(missing);
  const timer = setInterval(async () => {
    if (!box.isConnected) return clearInterval(timer);
    const left = await api.permissions();
    show(left);
    if (!left.length) clearInterval(timer);
  }, 1500);
  down();
}

function welcome() {
  $("welcome").hidden = false;
  $("w-provider").value = state.onboarded || state.welcome_page || api.demo ? state.provider : "Gemini"; // the demo only when they choose it
  $("w-provider").onchange();
  $("w-getkey").onclick = () => api.get_key();
  $("w-remember").checked = state.remember_key || !(state.onboarded || state.welcome_page); // on for who is new, and there to see
  $("w-wake").checked = state.wake;
  $("w-wake-phrase").value = state.wake_phrase;
  if ($("w-later")) $("w-later").hidden = true;
  tour(state.onboarded ? 0 : Math.min(state.welcome_page, all(".page").length - 1), true);
}

function wire() {
  if (!state.mac) $("w-perm").remove(); // only macOS asks for these
  const names = Object.keys(state.providers);
  for (const select of [$("provider"), $("w-provider")]) for (const n of names) select.add(new Option(n));
  for (const key of ["Ctrl+Alt+D", "Ctrl+Alt+Space", "Off"]) $("open_key").add(new Option(keyName(key), key));
  for (const select of all("select")) window.pickBox(select);
  const modes = all("[data-mode]:not(body)");
  const choose = async (mode) => {
    if (busy || line !== "off") return;
    if (mode !== state.mode) { $("feed").replaceChildren(); mood("idle"); await save({ mode }); }
  };
  modes.forEach((b, i) => {
    b.onclick = () => choose(b.dataset.mode);
    b.onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (step) modes[(i + step + 3) % 3].focus();
    };
  });
  $("gear").onclick = () => sheet("settings");
  $("past-open").onclick = () => sheet("past");
  $("past-back").onclick = () => sheet("");
  $("past-find").oninput = drawPast;
  $("past-clear").onclick = async () => { // asks once, on the same button
    const b = $("past-clear");
    if (b.dataset.sure === undefined) {
      b.dataset.sure = "";
      b.textContent = "Delete them all?";
      setTimeout(() => { delete b.dataset.sure; b.textContent = "Delete all"; }, 3000);
      return;
    }
    await api.past_clear();
    pastItems = [];
    drawPast();
  };
  $("back").onclick = () => sheet("");
  $("secrets").onclick = () => { sheet("settings"); $("private-title").scrollIntoView({ block: "start" }); };
  $("fresh").onclick = () => { if (!busy) { api.fresh(); asked = ""; said = []; $("feed").replaceChildren(); render(); $("task").focus(); } };
  $("diver").onclick = () => { if (!busy && !listening && !testing) mood("happy"); };
  // it doesn't look while you type a key
  addEventListener("focusin", (e) => { if (e.target.type === "password") diver.mood = "shy"; });
  addEventListener("focusout", (e) => { if (e.target.type === "password") diver.mood = "idle"; });
  $("tuck").onclick = () => api.tuck();
  $("quit").onclick = $("close").onclick = () => api.quit();
  $("newer").onclick = update;
  $("getnewer").onclick = () => (state.newer ? update() : lookForNewer());
  $("again").onclick = () => { sheet(""); welcome(); };
  addEventListener("keydown", (e) => { if (e.key === "Escape" && document.body.hasAttribute("data-sheet")) sheet(""); });
  for (const el of all("[data-set]")) {
    el.onchange = () => {
      const change = { [el.id]: el.type === "checkbox" ? el.checked : el.value };
      if (el.id === "provider") { change.model = state.providers[el.value]; $("model-problem").hidden = true; }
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
  $("see").onclick = async () => {
    if (window.menuOpen($("see"))) return window.closeMenu(true);
    const names = [...new Set([...await api.open_apps(), state.share_only].filter(Boolean))];
    const part = "a part"; // no app is called that
    window.openMenu($("see"), [{ value: "", label: "Main screen" }, ...(state.mode === "ask" ? [{ value: part, label: "Part of the screen" }] : []), ...names.map((n) => ({ value: n, label: "Only " + n }))],
      state.part ? part : state.share_only, async (v) => {
        if (v === part) return api.pick();
        if (state.part) await api.unpick();
        save({ share_only: v });
      }, { label: "What Deepdive can see", note: names.length ? "" : "Open an app to share only that one." });
  };
  $("partoff").onclick = () => api.unpick();
  $("startup").onchange = async () => {
    const problem = await api.start_with($("startup").checked);
    state = await api.state();
    render();
    $("startproblem").textContent = problem;
    $("startproblem").hidden = !problem;
  };
  $("check").onclick = check;
  $("model-list").onclick = () => chooseModel("", state.provider, "", (model) => save({ model }, true));
  $("w-model-list").onclick = () => chooseModel("w-", $("w-provider").value, $("w-key").value);
  const typed = () => document.body.toggleAttribute("data-typed", !!$("task").value.trim());
  $("task").oninput = typed;
  $("composer").onsubmit = async (e) => {
    e.preventDefault();
    if (busy) return api.stop();
    const task = $("task").value;
    if (await api.run(task)) { $("task").value = ""; typed(); }
  };
  $("mic").onclick = () => (listening ? api.talk_stop() : api.talk_start(true)); // listens here: the window stays
  $("talklive").onclick = () => api.live_start();
  $("hangup").onclick = () => api.live_end();
  $("mute").onclick = () => mute($("mute").getAttribute("aria-pressed") !== "true");
  $("call_trust").onchange = () => save({ call_trust: $("call_trust").checked });
  $("deny").onclick = () => api.answer(false);
  $("once").onclick = () => api.answer(true);
  $("next").onclick = () => api.next_step();
  $("end").onclick = () => api.stop();
  // welcome
  $("w-provider").onchange = () => {
    const p = $("w-provider").value;
    $("w-model").value = p === state.provider && state.model ? state.model : state.providers[p];
    $("w-provider").sync?.();
    $("w-model-problem").hidden = true;
    $("w-modelrow").hidden = p.startsWith("Demo");
    $("w-saverow").hidden = $("w-keyrow").hidden = p.startsWith("Demo") || p.startsWith("Ollama");
    $("w-freerow").hidden = p !== "Gemini";
  };
  $("w-block").append(...PRIVATE.map((name) => {
    const b = make("button", "pick", name);
    b.type = "button";
    b.setAttribute("aria-pressed", "false");
    b.insertAdjacentHTML("beforeend", SVG.tick);
    b.onclick = () => b.setAttribute("aria-pressed", String(b.getAttribute("aria-pressed") !== "true"));
    return b;
  }));
  $("w-perms")?.addEventListener("click", (e) => { if (e.target.closest("button")) $("w-later").hidden = false; });
  $("w-next").onclick = () => tour(page + 1);
  $("w-back").onclick = () => tour(page - 1);
}

// On the website, or in a browser with ?demo, a scripted stand-in answers.
function stand_in() {
  const script = {
    ask: [["say", "That red bar means the file has changes you haven't saved yet. Press Ctrl+S to keep them."]],
    teach: [["say", "Click any cell inside your table, so Excel knows which data you mean."], ["step", true]],
    do: [["action", 'click "Insert"'], ["action", 'click "PivotTable"'], ["action", 'click "OK"'], ["say", "Done. Your pivot table is on a new sheet."]],
  };
  const told = { // what the website's examples say
    "What does this error mean?": [["say", "The file is open in another program. Close it there, then save again."]],
    "Sum up this page in three lines": [["say", "The museum opens at nine. Tickets are cheaper online.\nThe tower is closed until March."]],
    "Show me how to freeze the top row": [["say", "Open the View tab. I circled it for you."], ["step", true]],
    "Move Thursday's meetings to Friday": [["action", 'drag "Workshop" to Friday'], ["action", 'drag "Call with Ana" to Friday'], ["say", "Done. Both are on Friday, around your team lunch."]],
    "Rename these photos by date": [["action", 'select "Photos, 24 files"'], ["action", 'press F2'], ["say", "Done. They are named by the day you took them."]],
  };
  const query = new URLSearchParams(location.search);
  const s = { provider: "Demo (no key)", model: "", live: true, ask: false, speak: false, remember_key: false,
    mode: query.get("mode") || "ask", has_key: false, missing: query.has("blind") ? Object.keys(NEEDS) : [], mac: query.has("blind"), blocked: "WhatsApp\npaypal.com", share_only: "",
    history: true, live_model: "", shortcuts: [], wake: false, wake_phrase: "Hey Deepy", call_trust: true, browser: "",
    background: false, buddy: "glass", open_key: "Ctrl+Alt+D", key_taken: query.has("taken"), startup: false, part: "", instructions: "", welcome_page: +query.get("page") || 0, onboarded: !query.has("welcome"), updates: true,
    version: query.has("newer") ? "0.0.1" : "", newer: query.get("newer") || "",
    providers: { "Demo (no key)": "", Claude: "claude-opus-5-5", OpenAI: "", OpenRouter: "", Gemini: "gemini-flash-lite-latest", "Ollama (local)": "" } };
  const emit = window.deepdive.event, wait = (ms) => new Promise((r) => setTimeout(r, ms));
  let run = 0, meter;
  const now = Math.round(Date.now() / 1000);
  let past = [{ at: now - 180000, mode: "teach", q: "Show me how to freeze the top row", a: "Open the View tab, choose Freeze Panes, then Freeze Top Row." },
    { at: now - 90000, mode: "ask", q: "Why can't I save this file?", a: "It is open in another program. Close it there, then save again." }];
  const play = async (task) => {
    const mine = ++run;
    $("step").hidden = true;
    emit("you", task);
    emit("busy", true);
    for (const [kind, value] of told[task] || script[s.mode]) {
      await wait(kind === "step" ? 250 : 750);
      if (mine !== run) return;
      emit(kind, value);
    }
    if (s.mode !== "teach") emit("mood", "happy");
    busy = sea.busy = false;
    document.body.removeAttribute("data-busy");
    waiting(false);
    if (said.length) past.push({ at: Math.round(Date.now() / 1000), mode: s.mode, q: task, a: said.join("\n") });
    if (s.mode === "teach") mood("idle"); else after();
  };
  const hear = (on) => {
    clearInterval(meter);
    emit("listening", on);
    if (on) meter = setInterval(() => emit("level", window.DipVoice(performance.now() / 1000)), 33);
  };
  window.deepdive.show = async (mode, task) => { // the website presses these for a visitor
    run++; hear(false); $("step").hidden = true; emit("live", "off"); emit("busy", false); sheet("");
    if (mode !== s.mode) { $("feed").replaceChildren(); await save({ mode }); }
    play(task);
  };
  window.deepdive.talk = async () => {
    run++; hear(false); $("step").hidden = true; emit("live", "off"); emit("busy", false); sheet("");
    await save({ mode: "ask" }); $("feed").replaceChildren(); api.live_start();
  };
  return {
    state: async () => ({ ...s }),
    save: async (c) => (Object.assign(s, c), { ...s }),
    run: async (task) => (task.trim() ? (play(task), true) : false),
    stop() { run++; emit("busy", false); }, answer() {}, tuck() {}, quit() {}, reopen() {},
    permissions: async () => s.missing, permit: async (name) => (s.missing = s.missing.filter((m) => m !== name)),
    next_step() { $("step").hidden = true; add("say", "Nice. Now open the Insert tab."); },
    ask_dip() { if (!listening) { hear(true); setTimeout(() => { if (listening) { hear(false); play(HINTS.ask.tries[0][1]); } }, 2400); } },
    talk_start() { this.ask_dip(); }, talk_stop() { hear(false); }, mic_test: async (on) => (hear(on), ""),
    async live_start() { // a scripted talk: you hear nothing, it only shows how it goes
      const mine = ++run, here = () => mine === run;
      emit("live", "calling"); await wait(900); if (!here()) return;
      emit("live", "on");
      clearInterval(meter);
      meter = setInterval(() => emit("level", window.DipVoice(performance.now() / 1000)), 33);
      for (const [kind, value] of [["you", "Which of these flights gets in first?"], ["say", "The second one. It lands at 14:10, forty minutes before the others."], ["you", "And the cheapest?"], ["say", "The last row, at 89 euros. I put a ring around it."]]) {
        await wait(kind === "you" ? 2400 : 1500); if (!here()) return;
        emit(kind, value);
      }
    },
    live_end() { run++; clearInterval(meter); emit("live", "off"); },
    live_mute() {},
    async pick() { // there is no screen to look at here: a drawing stands for it
      await wait(300);
      const c = Object.assign(document.createElement("canvas"), { width: 260, height: 110 }), g = c.getContext("2d");
      g.fillStyle = "#fff"; g.fillRect(0, 0, 260, 110); g.fillStyle = "#c0392b"; g.fillRect(0, 0, 260, 26);
      g.fillStyle = "#8fa3ab"; for (const [y, w] of [[42, 210], [58, 180], [74, 120]]) g.fillRect(16, y, w, 7);
      emit("state", { ...Object.assign(s, { part: c.toDataURL(), mode: "ask" }) });
    },
    async unpick() { emit("state", { ...Object.assign(s, { part: "" }) }); },
    start_with: async (want) => (s.startup = want, ""), report() {},
    check: async () => (await wait(700), { text: "", lines: query.has("checks")
      ? [[null, "Deepdive", "0.7.0 on Windows 11"], [true, "Seeing the screen", "works (1280x720 picture)"], [false, "Key", "none saved for Gemini. Paste it in Settings and turn on Remember."]]
      : [[null, "This is the preview", "The app checks the screen, the microphone, your model and your key here."]] }),
    get_newer: async () => true, check_newer: async () => (await wait(600), query.has("offline") ? null : query.get("found") || ""), fresh() {}, past: async () => past.slice().reverse(),
    past_remove: async (at, q) => { past = past.filter((i) => i.at !== at || i.q !== q); }, past_clear: async () => { past = []; },
    available: async (p) => (p === "Claude" ? { models: ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"], problem: "" }
      : { models: [], problem: "This preview can't ask for a list of models. The app can." }),
    open_apps: async () => ["Excel", "Word", "Chrome"], memories: async () => [], forget() {},
    block_current: async () => ((s.blocked += "\nChrome"), { ...s }),
    get_key: () => open("https://aistudio.google.com/apikey", "_blank", "noopener"),
    demo: () => play(s.mode === "do" ? "Make a pivot table from this" : HINTS[s.mode].tries[0][1]),
  };
}

let full;
window.filled = new Promise((done) => { full = done; }); // the 3D parts wait for this: on a slow computer they hold up everything else
async function start(bridge) {
  if (api) return;
  api = bridge;
  state = await api.state();
  wire();
  render();
  if (!state.onboarded) welcome();
  full();
  window.afterPaint(() => api.seen?.(), 0); // the window shows a picture of its own until now
  if (api.demo && new URLSearchParams(location.search).has("play")) api.demo();
  if (state.missing.length && state.onboarded) askPermissions(state.missing); // the introduction asks for them itself
}
// The stand-in runs only where the page says it is a demo. It used to start whenever the app took longer than 0.4 seconds
// to connect, and then invented answers in the real app.
if (document.documentElement.hasAttribute("data-demo") || new URLSearchParams(location.search).has("demo")) start(stand_in());
else {
  addEventListener("pywebviewready", () => start(window.pywebview.api));
  setTimeout(() => { if (!api) location.reload(); }, 15000); // the connection got lost: loading the page asks for it again
}
