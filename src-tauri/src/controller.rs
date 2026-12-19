//! Everything the window can do, and the glue to the agent (SPEC 3, 8, 9, 15, 16).

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering::SeqCst};
use std::sync::mpsc::{channel, Sender};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant as Clock};

use deepdive_core::agent::{ActError, Agent, AgentError, Desktop, Shot, Stop, Ui};
use deepdive_core::command::Command;
use deepdive_core::desk::Desk;
use deepdive_core::element::{to_screen, Element, WinId};
use deepdive_core::errors::explain;
use deepdive_core::history::History;
use deepdive_core::instant::Instant;
use deepdive_core::memory::Memory;
use deepdive_core::privacy;
use deepdive_core::risk::{serious, BROWSER};
use deepdive_core::settings::Settings;
use serde_json::{json, Map, Value};

use crate::keys;
use crate::models;
use crate::platform::Os;
use crate::shell::Shell;

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Answer {
    No,
    Once,
    Rest,
}

pub struct Controller {
    pub shell: Arc<dyn Shell>,
    pub os: Arc<dyn Os>,
    pub home: PathBuf,
    pub desk: Mutex<Desk>,
    pub settings: Mutex<Settings>,
    pub memory: Arc<Mutex<Memory>>,
    pub instant: Arc<Mutex<Instant>>,
    pub history: Mutex<History>,
    key: Mutex<String>,
    pub stop_flag: Stop,
    busy: AtomicBool,
    said: Mutex<Vec<String>>,
    reply: Mutex<Vec<String>>,
    /// The app the user was last in (not Deepdive, not the shell).
    pub target: Mutex<Option<WinId>>,
    pub expected_pointer: Mutex<Option<(i32, i32)>>,
    approval: Mutex<Option<Sender<Answer>>>,
    step: Mutex<Option<Sender<bool>>>,
    trusted: AtomicBool,
    pub tucked: AtomicBool,
    started: Clock,
}

pub fn home() -> PathBuf {
    dirs::home_dir().unwrap_or_else(|| PathBuf::from(".")).join(".deepdive")
}

impl Controller {
    pub fn new(shell: Arc<dyn Shell>, os: Arc<dyn Os>, home: PathBuf) -> Arc<Self> {
        let desk = Desk::new(os.clone());
        Arc::new(Controller {
            shell,
            os,
            settings: Mutex::new(Settings::load(&home.join("settings.json"))),
            memory: Arc::new(Mutex::new(Memory::open(home.join("memory.json")))),
            history: Mutex::new(History::open(home.join("history.json"))),
            instant: Arc::default(),
            home,
            desk: Mutex::new(desk),
            key: Mutex::default(),
            stop_flag: Stop::default(),
            busy: AtomicBool::new(false),
            said: Mutex::default(),
            reply: Mutex::default(),
            target: Mutex::default(),
            expected_pointer: Mutex::default(),
            approval: Mutex::default(),
            step: Mutex::default(),
            trusted: AtomicBool::new(false),
            tucked: AtomicBool::new(false),
            started: Clock::now(),
        })
    }

    pub fn s(&self) -> Settings {
        self.settings.lock().unwrap().clone()
    }

    fn settings_path(&self) -> PathBuf {
        self.home.join("settings.json")
    }

    pub fn emit(&self, kind: &str, value: Value) {
        self.shell.emit(kind, value);
    }

    pub fn busy(&self) -> bool {
        self.busy.load(SeqCst)
    }

    /// The key for the current provider: pasted this session, else from the keychain.
    pub fn current_key(&self) -> String {
        let s = self.s();
        let k = self.key.lock().unwrap().clone();
        if !k.is_empty() {
            return k;
        }
        if s.remember_key {
            keys::get(&s.provider)
        } else {
            String::new()
        }
    }

    // ----- called by the window

    pub fn call(self: &Arc<Self>, name: &str, args: &[Value]) -> Result<Value, String> {
        let a = |i: usize| args.get(i).cloned().unwrap_or(Value::Null);
        let text = |i: usize| a(i).as_str().unwrap_or("").to_string();
        Ok(match name {
            "state" => self.state(),
            "save" => self.save(a(0).as_object().cloned().unwrap_or_default()),
            "run" => json!(self.run(&text(0))),
            "stop" => {
                self.stop();
                Value::Null
            }
            "answer" => {
                let v = a(0);
                self.answer(if v == "rest" { Answer::Rest } else if v.as_bool() == Some(true) { Answer::Once } else { Answer::No });
                Value::Null
            }
            "next_step" => {
                if let Some(tx) = self.step.lock().unwrap().take() {
                    let _ = tx.send(true);
                }
                Value::Null
            }
            "fresh" => {
                if !self.busy() {
                    self.memory.lock().unwrap().turns.clear();
                    crate::claude_code::forget();
                }
                Value::Null
            }
            "past" => json!(self.history.lock().unwrap().newest_first()),
            "past_remove" => {
                self.history.lock().unwrap().remove(a(0).as_i64().unwrap_or(0), &text(1));
                Value::Null
            }
            "past_clear" => {
                self.history.lock().unwrap().clear();
                Value::Null
            }
            "available" => self.available(&text(0), &text(1)),
            "permissions" => json!(self.os.missing()),
            "permit" => {
                self.os.request(&text(0));
                json!(self.os.missing())
            }
            "block_current" => self.block_current(),
            "open_apps" => json!(self.desk.lock().unwrap().open_apps()),
            "memories" => json!(self.memory.lock().unwrap().facts),
            "forget" => {
                self.memory.lock().unwrap().forget(a(0).as_u64().unwrap_or(u64::MAX) as usize);
                Value::Null
            }
            "tuck" => json!(self.tuck()),
            "ask_dip" | "talk_start" | "talk_stop" | "live_start" | "live_end" | "live_mute" => {
                crate::voice::call(self, name, args)
            }
            "mic_test" => crate::voice::call(self, name, args),
            "quit" => {
                self.stop();
                self.shell.quit();
                Value::Null
            }
            _ => return Err(format!("Unknown call: {name}")),
        })
    }

    pub fn state(&self) -> Value {
        let s = self.s();
        let mut m = s.to_map();
        let providers: Map<String, Value> = models::PROVIDERS.iter().map(|p| (p.0.to_string(), json!(p.1))).collect();
        m.insert("providers".into(), Value::Object(providers));
        m.insert("has_key".into(), json!(!self.current_key().is_empty()));
        m.insert("mac".into(), json!(cfg!(target_os = "macos")));
        m.insert("missing".into(), json!(self.os.missing()));
        Value::Object(m)
    }

    pub fn save(self: &Arc<Self>, changes: Map<String, Value>) -> Value {
        let (old_provider, new) = {
            let mut s = self.settings.lock().unwrap();
            let old = s.provider.clone();
            s.merge(&changes);
            if models::provider(&s.provider).is_none() {
                s.provider = Settings::default().provider;
            }
            (old, s.clone())
        };
        if changes.get("history") == Some(&json!(false)) {
            self.history.lock().unwrap().clear();
        }
        if changes.contains_key("buddy") {
            self.shell.pet(json!({"buddy": new.buddy}));
        }
        if new.provider != old_provider {
            self.key.lock().unwrap().clear();
        }
        let pasted = changes.get("key").and_then(Value::as_str).unwrap_or("").trim().to_string();
        if !pasted.is_empty() {
            *self.key.lock().unwrap() = pasted.clone();
        }
        if changes.get("remember_key") == Some(&json!(false)) {
            keys::delete(&new.provider);
        } else if new.remember_key {
            let key = self.key.lock().unwrap().clone();
            if !key.is_empty() {
                keys::set(&new.provider, &key);
                if !pasted.is_empty() && keys::get(&new.provider) != pasted {
                    self.emit(
                        "error",
                        json!("Your key works for now, but this computer's keychain didn't keep it. You'll need to paste it again next time."),
                    );
                }
            }
        }
        if let Err(e) = new.save(&self.settings_path()) {
            self.emit("error", json!(format!("Settings could not be saved: {e}")));
        }
        if changes.contains_key("wake") {
            crate::voice::wake_sync(self);
        }
        self.state()
    }

    fn available(&self, provider: &str, key: &str) -> Value {
        let s = self.s();
        let own = provider == s.provider;
        let mut key = key.trim().to_string();
        if key.is_empty() && own {
            key = self.key.lock().unwrap().clone();
        }
        if key.is_empty() && s.remember_key {
            key = keys::get(provider);
        }
        match models::available(provider, &key) {
            Ok(found) => {
                let problem = if found.is_empty() { "No models were found there." } else { "" };
                json!({"models": found, "problem": problem})
            }
            Err(e) => json!({"models": [], "problem": explain(&e, provider)}),
        }
    }

    fn block_current(self: &Arc<Self>) -> Value {
        let target = *self.target.lock().unwrap();
        let app = target.map(|t| self.desk.lock().unwrap().describe(t).1).unwrap_or_default();
        if app.is_empty() {
            return self.state();
        }
        let blocked = self.s().blocked;
        let mut lines: Vec<String> = blocked.lines().filter(|l| !l.trim().is_empty()).map(String::from).collect();
        if !lines.iter().any(|l| l.trim().eq_ignore_ascii_case(&app)) {
            lines.push(app);
        }
        let mut m = Map::new();
        m.insert("blocked".into(), json!(lines.join("\n")));
        self.save(m)
    }

    pub fn show_window(&self) {
        self.tucked.store(false, SeqCst);
        self.shell.show_main(true);
        self.shell.pet(json!({"bubble": null}));
    }

    /// Leave only the icon on the screen.
    pub fn tuck(&self) -> bool {
        if !self.shell.pet_alive() {
            return false;
        }
        self.tucked.store(true, SeqCst);
        self.shell.show_main(false);
        true
    }

    /// A click on the icon: finish listening, or show the window, or hide it again. Never stops work.
    pub fn tap(self: &Arc<Self>) {
        if crate::voice::listening(self) {
            crate::voice::call(self, "talk_stop", &[]);
        } else if self.tucked.load(SeqCst) {
            self.show_window();
        } else {
            self.tuck();
        }
    }

    pub fn stop(self: &Arc<Self>) {
        self.stop_flag.set();
        crate::voice::stop_all(self);
        self.shell.overlay(json!({"hide": true}));
        if let Some(tx) = self.approval.lock().unwrap().take() {
            let _ = tx.send(Answer::No);
        }
        if let Some(tx) = self.step.lock().unwrap().take() {
            let _ = tx.send(false);
        }
    }

    pub fn answer(&self, a: Answer) {
        if a == Answer::Rest {
            self.trusted.store(true, SeqCst);
        }
        if let Some(tx) = self.approval.lock().unwrap().take() {
            let _ = tx.send(a);
        }
    }

    pub fn waiting_for_approval(&self) -> bool {
        self.approval.lock().unwrap().is_some()
    }

    /// Keeps the browser the user names ("open it in Chrome"), so later requests use it too.
    pub fn notice(&self, words: &str) {
        if let Some(m) = BROWSER.captures(words) {
            let name = m[1].to_lowercase();
            let mut s = self.settings.lock().unwrap();
            if s.browser != name {
                s.browser = name;
                let _ = s.save(&self.settings_path());
            }
        }
    }

    pub fn run(self: &Arc<Self>, task: &str) -> bool {
        let task = task.trim().to_string();
        if !task.is_empty() && crate::live::running() {
            return crate::live::say(&task); // typed during a live call: it goes to the call
        }
        if task.is_empty() || self.busy.swap(true, SeqCst) {
            return false;
        }
        self.stop_flag.clear();
        crate::voice::quiet(self);
        *self.expected_pointer.lock().unwrap() = None;
        self.reply.lock().unwrap().clear();
        self.said.lock().unwrap().clear();
        self.trusted.store(false, SeqCst);
        self.notice(&task);
        self.emit("you", json!(task));
        self.emit("busy", json!(true));
        let me = self.clone();
        std::thread::spawn(move || me.work(&task));
        true
    }

    fn work(self: &Arc<Self>, task: &str) {
        let s = self.s();
        let mut failed = false;
        self.mood("thinking");
        let wanted = task.to_lowercase().strip_prefix("open ").and_then(|rest| {
            let blocked = privacy::terms(&s.blocked);
            privacy::matches(rest, &blocked).map(String::from)
        });
        if let Some(entry) = wanted {
            self.mood("shy");
            self.tell("info", &format!("{entry} is on your block list, so I won't open it."));
        } else if crate::claude_code::is(&s.provider) {
            self.aim_for_claude_code();
            if let Err(e) = crate::claude_code::run(self, task) {
                failed = true;
                self.tell("error", &e);
            }
        } else {
            let model = match models::make(&s.provider, &s.model, &self.current_key()) {
                Ok(m) => Some(m),
                Err(e) => {
                    self.tell("info", &e);
                    None
                }
            };
            let mut guarded = Guarded { c: self.clone(), aimed: false };
            let ui = AgentUi { c: self.clone() };
            let mut agent = Agent::new(&mut guarded, model.as_deref(), &ui, self.stop_flag.clone(), &s.mode);
            agent.live = s.live;
            agent.ask_every_step = s.ask;
            agent.memory = self.memory.clone();
            agent.instant = self.instant.clone();
            agent.instructions = s.instructions.chars().take(4000).collect();
            agent.today = chrono::Local::now().format("%A, %d %B %Y, %H:%M").to_string();
            agent.now = self.started.elapsed().as_secs_f64();
            if let Err(e) = agent.run(task) {
                failed = true;
                let text = match e {
                    AgentError::Model(m) => explain(&m, &s.provider),
                    AgentError::Failed(m) => m,
                };
                self.tell("error", &text);
            }
        }
        let private = !self.desk.lock().unwrap().hidden.is_empty();
        let stopped = self.stop_flag.is_set();
        self.mood(if failed { "oops" } else if stopped { "idle" } else if private { "shy" } else { "happy" });
        if stopped || s.mode != "ask" {
            self.shell.overlay(json!({"hide": true}));
        }
        let said = self.said.lock().unwrap().clone();
        let forgot = said == ["Forgotten."] && self.memory.lock().unwrap().facts.is_empty();
        if forgot {
            self.history.lock().unwrap().clear(); // "forget everything" means this too
        } else if self.s().history {
            let at = chrono::Local::now().timestamp();
            let _ = self.history.lock().unwrap().add(at, &s.mode, task, &said.join("\n")); // a full disk must not break the answer
        }
        self.busy.store(false, SeqCst);
        self.emit("busy", json!(false));
        crate::voice::after_task(self, failed);
    }

    /// Say something in the window, or in the icon's card when only the icon is there.
    pub fn tell(&self, kind: &str, text: &str) {
        self.emit(kind, json!(text));
        if self.tucked.load(SeqCst) {
            self.shell.pet(json!({"bubble": text}));
        }
    }

    pub fn mood(&self, name: &str) {
        self.shell.pet(json!({"mood": name}));
        self.emit("mood", json!(name));
    }

    pub fn agent_log(&self, kind: &str, text: &str) {
        self.log(kind, text);
    }

    /// Claude Code looks through a server of its own, so the app the user was in is put in front first.
    fn aim_for_claude_code(&self) {
        let s = self.s();
        if s.share_only.is_empty() && !(s.background && s.mode == "do") {
            if let Some(t) = *self.target.lock().unwrap() {
                self.os.focus(t);
            }
        }
    }

    fn log(&self, kind: &str, text: &str) {
        self.emit(kind, json!(text));
        if kind == "say" {
            self.said.lock().unwrap().push(text.to_string());
        }
        if kind == "action" {
            self.mood("working");
        }
        let tucked = self.tucked.load(SeqCst);
        if kind == "say" && tucked && self.shell.pet_alive() {
            let mut reply = self.reply.lock().unwrap();
            reply.push(text.to_string());
            self.shell.pet(json!({"bubble": reply.join("\n")}));
        } else if kind == "say" && tucked {
            self.show_window(); // an answer nobody can see is no answer
        } else if (kind == "info" || kind == "error") && tucked && self.reply.lock().unwrap().is_empty() {
            self.shell.pet(json!({"bubble": text}));
        }
        if kind == "say" {
            crate::voice::speak(self, text);
        }
    }

    fn approve(&self, shown: &str, why: Option<&str>) -> bool {
        let talking = crate::voice::in_call(self);
        if (self.trusted.load(SeqCst) || (talking && self.s().call_trust)) && !serious(why) {
            return true; // the user said to go on; spending, sending, deleting and signing in still ask
        }
        let (tx, rx) = channel();
        *self.approval.lock().unwrap() = Some(tx);
        // The work goes on in whatever is in front now (a browser it just opened, say), not where it began.
        if let Some(front) = self.os.front() {
            if !self.shell.is_own_pid(front.pid) && !self.os.is_shell(front) {
                *self.target.lock().unwrap() = Some(front);
            }
        }
        self.show_window();
        let why_text = why.unwrap_or("you asked to approve every action");
        self.emit("confirm", json!({"command": shown, "why": why_text, "routine": !serious(why)}));
        let mut answer = Answer::No;
        loop {
            if self.stop_flag.is_set() {
                break;
            }
            match rx.recv_timeout(Duration::from_millis(100)) {
                Ok(a) => {
                    answer = a;
                    break;
                }
                Err(std::sync::mpsc::RecvTimeoutError::Timeout) => continue,
                Err(_) => break,
            }
        }
        self.approval.lock().unwrap().take();
        self.emit("confirm", Value::Null);
        self.shell.overlay(json!({"hide": true}));
        let allowed = answer != Answer::No && !self.stop_flag.is_set();
        if allowed {
            let desk = self.desk.lock().unwrap();
            if !desk.background {
                // clicking Allow took the focus away
                let to = if desk.only.is_empty() { *self.target.lock().unwrap() } else { desk.target };
                if let Some(t) = to {
                    self.os.focus(t);
                }
            }
            *self.expected_pointer.lock().unwrap() = None; // the user moved the mouse to answer
        }
        allowed
    }

    fn wait_for_user(&self) -> bool {
        let (tx, rx) = channel();
        *self.step.lock().unwrap() = Some(tx);
        self.show_window();
        self.emit("step", json!(true));
        let mut was_down = false; // only a press seen here, then released, counts
        let mut done = false;
        while !self.stop_flag.is_set() {
            match rx.recv_timeout(Duration::from_millis(50)) {
                Ok(ok) => {
                    done = ok;
                    break;
                }
                Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => break,
                Err(_) => {}
            }
            let down = self.os.key_down("mouse");
            let (x, y) = self.os.pointer();
            // A click outside our window counts as doing the step (on a Mac, also when Deepdive was in front).
            if was_down && !down && !self.desk.lock().unwrap().inside_own(x, y) {
                done = true;
                break;
            }
            was_down = down;
        }
        self.step.lock().unwrap().take();
        self.emit("step", json!(false));
        self.shell.overlay(json!({"hide": true}));
        done && !self.stop_flag.is_set()
    }

    /// Screenshot pixels -> CSS pixels of the overlay, which covers the main display.
    fn overlay_point(&self, x: i64, y: i64, width: u32, height: u32) -> (i32, i32) {
        to_screen(x, y, (width, height), self.os.screen_size())
    }

    fn point(&self, x: i64, y: i64, label: &str, width: u32, height: u32) {
        let (sx, sy) = self.overlay_point(x, y, width, height);
        self.make_way(&[(sx, sy)]);
        self.shell.overlay(json!({"shape": "ring", "at": [sx, sy], "label": label}));
        self.emit("point", json!(label));
    }

    fn draw(&self, shape: &str, n: &[i64], label: &str, width: u32, height: u32) {
        let screen = self.os.screen_size();
        let at: Vec<i64> = if shape == "circle" && n.len() >= 3 {
            let (x, y) = self.overlay_point(n[0], n[1], width, height);
            let r = (n[2] as f64 * screen.0 as f64 / width.max(1) as f64).round() as i64;
            vec![x as i64, y as i64, r.clamp(16, (screen.1 / 2) as i64)]
        } else if n.len() >= 4 {
            let (a, b) = self.overlay_point(n[0], n[1], width, height);
            let (c, d) = self.overlay_point(n[2], n[3], width, height);
            vec![a as i64, b as i64, c as i64, d as i64]
        } else {
            return;
        };
        self.shell.overlay(json!({"shape": shape, "at": at, "label": label}));
    }

    /// Our windows float above everything, so they step aside from what is pointed at or pressed.
    pub fn make_way(&self, points: &[(i32, i32)]) {
        self.shell.make_way(points, self.os.screen_size());
    }
}

pub struct AgentUi {
    pub c: Arc<Controller>,
}

impl Ui for AgentUi {
    fn log(&self, kind: &str, text: &str) {
        self.c.log(kind, text);
    }
    fn approve(&self, shown: &str, why: Option<&str>) -> bool {
        self.c.approve(shown, why)
    }
    fn point(&self, x: i64, y: i64, label: &str, w: u32, h: u32) {
        self.c.point(x, y, label, w, h);
    }
    fn draw(&self, shape: &str, n: &[i64], label: &str, w: u32, h: u32) {
        self.c.draw(shape, n, label, w, h);
    }
    fn wait_for_user(&self) -> bool {
        self.c.wait_for_user()
    }
}

/// The desktop as the agent sees it: marks hidden first, and it stops if the user takes the mouse.
pub struct Guarded {
    pub c: Arc<Controller>,
    pub aimed: bool,
}

impl Guarded {
    fn refresh(&self) {
        let s = self.c.s();
        let mut desk = self.c.desk.lock().unwrap();
        desk.blocked = privacy::terms(&s.blocked); // may change while it works
        desk.browser = s.browser;
    }

    fn act(&mut self, f: impl FnOnce(&Desk, &Stop) -> Result<(), ActError>) -> Result<(), ActError> {
        let c = &self.c;
        let background = c.desk.lock().unwrap().background;
        if let Some((ex, ey)) = *c.expected_pointer.lock().unwrap() {
            if !background {
                let (x, y) = c.os.pointer();
                if (x - ex).abs() + (y - ey).abs() > 40 {
                    c.stop_flag.set();
                    c.tell("info", "You moved the mouse, so I stopped.");
                    return Ok(());
                }
            }
        }
        c.shell.overlay(json!({"hide": true}));
        self.refresh();
        let out = {
            let desk = c.desk.lock().unwrap();
            f(&desk, &c.stop_flag)
        };
        *c.expected_pointer.lock().unwrap() = Some(c.os.pointer()); // a step that missed has moved the mouse too
        out
    }
}

impl Desktop for Guarded {
    fn capture(&mut self) -> Result<Shot, String> {
        let c = self.c.clone();
        let s = c.s();
        c.shell.overlay(json!({"hide": true}));
        self.refresh();
        if !self.aimed {
            self.aimed = true;
            let target = *c.target.lock().unwrap();
            let mut desk = c.desk.lock().unwrap();
            desk.aim(&s.share_only, s.background && s.mode == "do", target)?;
            if !desk.background {
                if let Some(t) = desk.target {
                    c.os.focus(t);
                }
            }
        }
        std::thread::sleep(Duration::from_millis(150));
        let shot = c.desk.lock().unwrap().capture()?;
        let hidden = c.desk.lock().unwrap().hidden.clone();
        if !hidden.is_empty() {
            c.mood("shy");
            c.emit("info", json!(format!("Covered my eyes for: {}", hidden.join(", "))));
        }
        Ok(shot)
    }

    fn elements(&mut self, width: u32, height: u32) -> Vec<Element> {
        self.c.desk.lock().unwrap().elements(width, height)
    }

    fn name_at(&mut self, x: i64, y: i64, width: u32, height: u32) -> String {
        self.c.desk.lock().unwrap().name_at(x, y, width, height)
    }

    fn front_app(&mut self) -> String {
        let c = &self.c;
        let desk = c.desk.lock().unwrap();
        let mut front = c.os.front();
        if front.is_some_and(|f| c.shell.is_own_pid(f.pid)) {
            front = desk.target.or(*c.target.lock().unwrap());
        }
        front.map(|f| desk.describe(f).1).unwrap_or_default()
    }

    fn mac(&self) -> bool {
        self.c.os.mac()
    }

    fn run(&mut self, cmd: &Command, width: u32, height: u32) -> Result<(), ActError> {
        self.act(|d, stop| d.run(cmd, width, height, stop))
    }

    fn press_element(&mut self, el: &Element) -> Result<(), ActError> {
        self.act(|d, _| d.press_element(el))
    }

    fn fill_element(&mut self, el: &Element, text: &str) -> Result<(), ActError> {
        self.act(|d, _| d.fill_element(el, text))
    }

    fn settle(&mut self, stop: &Stop) {
        self.c.shell.overlay(json!({"hide": true})); // a ring on the screen is ours, not the page's
        self.c.desk.lock().unwrap().settle(stop);
    }
}
