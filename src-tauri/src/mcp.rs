//! `deepdive --mcp` (SPEC 13): lets a coding agent see the screen and act through Deepdive, over MCP on stdin and
//! stdout, one JSON-RPC message per line. The same rules as the app apply, read fresh from the settings file on
//! every call: the block list and "share one app", practice mode, "ask before every step", and a question on the
//! user's own screen before anything risky, which the agent cannot answer. Esc twice turns acting off until the
//! server is started again.

use std::io::{BufRead, Write};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering::SeqCst};
use std::sync::Arc;
use std::time::{Duration, Instant};

use base64::Engine;
use deepdive_core::agent::{ActError, Stop};
use deepdive_core::command::{parse, Command};
use deepdive_core::desk::Desk;
use deepdive_core::element::{to_screen, Element};
use deepdive_core::privacy;
use deepdive_core::risk::{element_risk, risk, risky_name};
use deepdive_core::settings::Settings;
use serde_json::{json, Value};

const PROTOCOL: &str = "2025-06-18";
const INSTRUCTIONS: &str =
    "Look, then act one step at a time, then look again. The user can stop you with Esc twice and must allow risky steps on their own screen.";

fn tools() -> Value {
    json!([
        {"name": "look",
         "description": "A picture of the screen, the window in front, and the buttons and fields in it, numbered (#3). Numbers and coordinates are valid until the next look. Apps on the user's block list are blacked out.",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "act",
         "description": "Do one step, written in Deepdive's command language. Coordinates are pixels of the last look's picture.\nclick #N | fill #N \"text\" | click X Y \"what you are clicking\" [right|double] | type \"text\" (\\n presses Enter) | press KEY[+KEY] | scroll X Y NOTCHES | drag X1 Y1 X2 Y2 | launch \"app\" | open \"https://...\" | wait MS.\nRisky steps (sending, paying, deleting, Enter, opening things...) wait for the user to allow them on their own screen. Look again afterwards: the screen will have changed.",
         "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
        {"name": "point",
         "description": "Show the user something: a ring with a label around a numbered element or a spot of the last look. It stays until your next look or act, or 8 seconds.",
         "inputSchema": {"type": "object", "properties": {
             "element": {"type": "integer"}, "x": {"type": "integer"}, "y": {"type": "integer"}, "label": {"type": "string"}}}}
    ])
}

pub type Confirm = Box<dyn Fn(&str) -> bool + Send + Sync>;
pub type Pointer = Box<dyn Fn(i32, i32, &str) + Send + Sync>;
pub type Hide = Arc<dyn Fn() + Send + Sync>;

/// Rings on the user's screen. Each is pinned to a spot, not to the thing it marks, so it lasts until the agent's next
/// look or act, or `linger` at most: it must not point at the wrong thing once the screen has moved on.
pub struct Marks {
    show: Pointer,
    hide: Hide,
    /// Counts marks and clears; a timer only hides the mark it was started for.
    count: Arc<AtomicU64>,
    shown: Arc<AtomicBool>,
    pub linger: Duration,
}

impl Marks {
    pub fn new(show: Pointer, hide: Hide) -> Self {
        Marks { show, hide, count: Arc::default(), shown: Arc::default(), linger: Duration::from_secs(8) }
    }

    fn ring(&self, x: i32, y: i32, label: &str) {
        let mine = self.count.fetch_add(1, SeqCst) + 1;
        self.shown.store(true, SeqCst);
        (self.show)(x, y, label);
        let (hide, count, shown, linger) = (self.hide.clone(), self.count.clone(), self.shown.clone(), self.linger);
        std::thread::spawn(move || {
            std::thread::sleep(linger);
            if count.load(SeqCst) == mine && shown.swap(false, SeqCst) {
                hide();
            }
        });
    }

    fn clear(&self) {
        self.count.fetch_add(1, SeqCst);
        if self.shown.swap(false, SeqCst) {
            (self.hide)();
        }
    }
}

pub struct Server {
    pub desk: Desk,
    pub settings: Box<dyn Fn() -> Settings + Send + Sync>,
    pub confirm: Confirm,
    pub marks: Option<Marks>,
    elements: Vec<Element>,
    size: Option<(u32, u32)>,
    /// Esc twice: acting is off until the server starts again.
    pub halted: Arc<AtomicBool>,
    /// Only ends waits.
    pub stop: Stop,
}

type Content = Result<Vec<Value>, String>;

fn text(t: impl Into<String>) -> Vec<Value> {
    vec![json!({"type": "text", "text": t.into()})]
}

impl Server {
    pub fn new(desk: Desk, settings: Box<dyn Fn() -> Settings + Send + Sync>, confirm: Confirm, marks: Option<Marks>) -> Self {
        Server { desk, settings, confirm, marks, elements: vec![], size: None, halted: Arc::default(), stop: Stop::default() }
    }

    fn clear_marks(&self) {
        if let Some(m) = &self.marks {
            m.clear();
        }
    }

    fn look(&mut self) -> Content {
        self.clear_marks(); // a new look: the old rings may point at the wrong things now
        let s = (self.settings)();
        self.desk.blocked = privacy::terms(&s.blocked);
        self.desk.aim(&s.share_only, false, None)?; // background mode does not apply here
        let shot = self.desk.capture()?;
        self.size = Some((shot.width, shot.height));
        self.elements = self.desk.elements(shot.width, shot.height);
        let (title, app) = self.desk.p.front().map(|w| self.desk.describe(w)).unwrap_or_default();
        let title = if title.is_empty() { "(no title)".to_string() } else { title };
        let app = if app.is_empty() { "unknown app".to_string() } else { app };
        let mut lines = vec![format!("Screen picture {}x{}. In front: {title} ({app}).", shot.width, shot.height)];
        if !self.desk.hidden.is_empty() {
            lines.push(format!("Blacked out for privacy: {}", self.desk.hidden.join(", ")));
        }
        if !self.elements.is_empty() {
            lines.push("Elements (valid until the next look):".into());
            lines.extend(self.elements.iter().enumerate().map(|(i, el)| format!("#{} {el} at {},{}", i + 1, el.at.0, el.at.1)));
        }
        let data = base64::engine::general_purpose::STANDARD.encode(&shot.jpeg);
        Ok(vec![json!({"type": "image", "data": data, "mimeType": "image/jpeg"}), json!({"type": "text", "text": lines.join("\n")})])
    }

    fn element(&self, n: i64) -> Result<Element, String> {
        if n < 1 || n as usize > self.elements.len() {
            return Err(format!("There is no element #{n}. Look again."));
        }
        Ok(self.elements[n as usize - 1].clone())
    }

    fn act(&mut self, args: &Value) -> Content {
        self.clear_marks();
        if self.halted.load(SeqCst) {
            return Err("The user pressed Esc twice, so acting is off until Deepdive's MCP server is started again.".into());
        }
        let line = args["command"].as_str().unwrap_or("");
        let cmd: Command = match parse(line) {
            Some(c) if !matches!(c.name.as_str(), "say" | "done") && !c.is_drawing() => c,
            _ => return Err("That isn't a step I can do. Use the forms listed in this tool's description.".into()),
        };
        let Some((width, height)) = self.size else {
            return Err("Call look first: coordinates and element numbers come from its picture.".into());
        };
        let s = (self.settings)();
        self.desk.blocked = privacy::terms(&s.blocked);
        let el = if cmd.is_element() { Some(self.element(cmd.args[0].int())?) } else { None };
        let (mut why, shown) = match &el {
            Some(el) if cmd.name == "fill" => (element_risk("fill", el, cmd.args[1].text()), format!("fill {el} with \"{}\"", cmd.args[1].text())),
            Some(el) => (element_risk(&cmd.name, el, ""), format!("click {el}")),
            None => (risk(&cmd), cmd.to_string()),
        };
        if cmd.name == "click" {
            let real = self.desk.name_at(cmd.args[0].int(), cmd.args[1].int(), width, height);
            if !real.is_empty() && risky_name(&real) {
                why = Some(format!("clicks \"{real}\""));
            }
        }
        if !s.live {
            let ask = why.as_ref().map(|w| format!(" (and ask first: {w})")).unwrap_or_default();
            return Ok(text(format!("Practice mode is on in Deepdive's settings, so nothing was done. It would: {shown}{ask}")));
        }
        if cmd.name != "wait" && (why.is_some() || s.ask) {
            let front = self.desk.p.front();
            let because = match &why {
                Some(w) => format!("Deepdive asks because it {w}."),
                None => "You asked to approve every step.".into(),
            };
            if !(self.confirm)(&format!("A coding agent wants Deepdive to:\n\n{shown}\n\n{because}")) {
                return Err(format!("The user didn't allow: {shown}"));
            }
            if let Some(f) = front {
                self.desk.p.focus(f); // the question took the focus
            }
        }
        if self.halted.load(SeqCst) {
            return Err("The user pressed Esc twice, so I stopped.".into());
        }
        let done = match (&el, cmd.name.as_str()) {
            (Some(el), "fill") => self.desk.fill_element(el, cmd.args[1].text()),
            (Some(el), _) => self.desk.press_element(el),
            _ => self.desk.run(&cmd, width, height, &self.stop),
        };
        match done {
            Ok(()) => {}
            Err(ActError::Missed(m)) | Err(ActError::Failed(m)) => return Err(m),
        }
        if cmd.name != "wait" {
            self.desk.settle(&self.stop);
        }
        self.size = None; // numbers and coordinates are stale now
        Ok(text(format!("Done: {shown}. Look again to see the result.")))
    }

    fn point(&mut self, args: &Value) -> Content {
        let Some(size) = self.size else { return Err("Call look first.".into()) };
        let (x, y) = match args["element"].as_i64() {
            Some(n) => {
                let el = self.element(n)?;
                (el.at.0 as i64, el.at.1 as i64)
            }
            None => match (args["x"].as_i64(), args["y"].as_i64()) {
                (Some(x), Some(y)) => (x, y),
                _ => return Err("Give an element, or x and y.".into()),
            },
        };
        let (sx, sy) = to_screen(x, y, size, self.desk.p.screen_size());
        let label: String = args["label"].as_str().unwrap_or("").chars().take(80).collect();
        if let Some(m) = &self.marks {
            m.ring(sx, sy, &label);
        }
        Ok(text("Shown."))
    }

    /// One request, its response; None for a notification.
    pub fn handle(&mut self, m: &Value) -> Option<Value> {
        let id = m.get("id").filter(|v| !v.is_null())?.clone();
        let method = m["method"].as_str().unwrap_or("");
        let result = match method {
            "initialize" => {
                let asked = m["params"]["protocolVersion"].as_str().unwrap_or(PROTOCOL);
                json!({"protocolVersion": asked, "capabilities": {"tools": {}},
                       "serverInfo": {"name": "deepdive", "version": env!("CARGO_PKG_VERSION")},
                       "instructions": INSTRUCTIONS})
            }
            "ping" => json!({}),
            "tools/list" => json!({"tools": tools()}),
            "tools/call" => {
                let args = if m["params"]["arguments"].is_object() { m["params"]["arguments"].clone() } else { json!({}) };
                let out = match m["params"]["name"].as_str().unwrap_or("") {
                    "look" => self.look(),
                    "act" => self.act(&args),
                    "point" => self.point(&args),
                    _ => return Some(json!({"jsonrpc": "2.0", "id": id, "error": {"code": -32602, "message": "Unknown tool."}})),
                };
                match out {
                    Ok(content) => json!({"content": content, "isError": false}),
                    // the agent should read what went wrong and try another way
                    Err(e) => json!({"content": text(e), "isError": true}),
                }
            }
            _ => return Some(json!({"jsonrpc": "2.0", "id": id, "error": {"code": -32601, "message": format!("No method {method}.")}})),
        };
        Some(json!({"jsonrpc": "2.0", "id": id, "result": result}))
    }

    pub fn serve(&mut self, reader: impl BufRead, mut writer: impl Write) {
        for line in reader.lines() {
            let Ok(line) = line else { break };
            if line.trim().is_empty() {
                continue;
            }
            let reply = match serde_json::from_str::<Value>(&line) {
                Ok(m) => self.handle(&m),
                Err(_) => Some(json!({"jsonrpc": "2.0", "id": null, "error": {"code": -32700, "message": "Not JSON."}})),
            };
            if let Some(r) = reply {
                if writeln!(writer, "{r}").and_then(|_| writer.flush()).is_err() {
                    break;
                }
            }
        }
    }
}

/// Esc twice within a second turns acting off, as in the app.
pub fn watch_esc(p: Arc<dyn deepdive_core::desk::Platform>, halted: Arc<AtomicBool>, stop: Stop) {
    let (mut was, mut last) = (false, Instant::now() - Duration::from_secs(5));
    loop {
        let down = p.key_down("esc");
        if down && !was {
            if last.elapsed() < Duration::from_secs(1) {
                halted.store(true, SeqCst);
                stop.set();
            }
            last = Instant::now();
        }
        was = down;
        std::thread::sleep(Duration::from_millis(30));
    }
}

/// A yes/no question on the user's own screen, "Don't allow" the default. Only a person at the computer can answer.
pub fn ask_user(question: &str) -> bool {
    #[cfg(target_os = "macos")]
    {
        let script = "on run argv\ndisplay dialog item 1 of argv with title \"Deepdive: allow this?\" buttons {\"Don't allow\", \"Allow\"} default button \"Don't allow\"\nend run";
        std::process::Command::new("osascript")
            .args(["-e", script, question])
            .output()
            .map(|o| String::from_utf8_lossy(&o.stdout).contains("Allow") && !String::from_utf8_lossy(&o.stdout).contains("Don't allow"))
            .unwrap_or(false)
    }
    #[cfg(target_os = "windows")]
    {
        crate::platform::windows::ask_yes_no(question, "Deepdive: allow this?")
    }
    #[cfg(not(any(target_os = "macos", target_os = "windows")))]
    {
        let _ = question;
        false
    }
}

pub fn log_path() -> PathBuf {
    crate::controller::home().join("mcp.log")
}

#[cfg(test)]
mod tests {
    use super::*;
    use deepdive_core::desk::tests::Fake;
    use std::sync::Mutex;

    fn server(live: bool, ask: bool, allow: bool) -> (Server, Arc<Fake>, Arc<Mutex<Vec<String>>>) {
        let fake = Arc::new(Fake::default());
        let asked: Arc<Mutex<Vec<String>>> = Arc::default();
        let a2 = asked.clone();
        let settings = move || Settings { live, ask, blocked: "Secret App".into(), ..Default::default() };
        let confirm: Confirm = Box::new(move |q| {
            a2.lock().unwrap().push(q.to_string());
            allow
        });
        (Server::new(Desk::new(fake.clone()), Box::new(settings), confirm, None), fake, asked)
    }

    fn call(s: &mut Server, name: &str, args: Value) -> Value {
        s.handle(&json!({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})).unwrap()["result"].clone()
    }

    #[test]
    fn initialize_echoes_the_version() {
        let (mut s, _, _) = server(true, false, true);
        let r = s.handle(&json!({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})).unwrap();
        assert_eq!(r["result"]["protocolVersion"], "2025-03-26");
        assert!(r["result"]["instructions"].as_str().unwrap().contains("Esc twice"));
        assert!(s.handle(&json!({"jsonrpc": "2.0", "method": "notifications/initialized"})).is_none());
        let tools = s.handle(&json!({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})).unwrap();
        assert_eq!(tools["result"]["tools"].as_array().unwrap().len(), 3);
    }

    #[test]
    fn act_needs_a_look_first() {
        let (mut s, fake, _) = server(true, false, true);
        let r = call(&mut s, "act", json!({"command": "click 10 10 \"x\""}));
        assert_eq!(r["isError"], true);
        assert!(r["content"][0]["text"].as_str().unwrap().contains("look first"));
        let look = call(&mut s, "look", json!({}));
        assert_eq!(look["content"][0]["type"], "image");
        let r = call(&mut s, "act", json!({"command": "scroll 10 10 2"}));
        assert_eq!(r["isError"], false, "{r}");
        assert!(fake.done.lock().unwrap().iter().any(|d| d.starts_with("scroll")));
        let again = call(&mut s, "act", json!({"command": "scroll 10 10 2"}));
        assert!(again["content"][0]["text"].as_str().unwrap().contains("look first"), "coordinates are stale after an action");
    }

    #[test]
    fn practice_does_nothing() {
        let (mut s, fake, _) = server(false, false, true);
        call(&mut s, "look", json!({}));
        let r = call(&mut s, "act", json!({"command": "type \"hi\\n\""}));
        assert!(r["content"][0]["text"].as_str().unwrap().starts_with("Practice mode is on"));
        assert!(fake.done.lock().unwrap().iter().all(|d| !d.starts_with("type")));
    }

    #[test]
    fn risky_steps_ask_the_user_and_a_no_stops_them() {
        let (mut s, fake, asked) = server(true, false, false);
        call(&mut s, "look", json!({}));
        let r = call(&mut s, "act", json!({"command": "press enter"}));
        assert_eq!(r["isError"], true);
        assert_eq!(asked.lock().unwrap().len(), 1);
        assert!(fake.done.lock().unwrap().iter().all(|d| !d.starts_with("press")));
    }

    #[test]
    fn esc_twice_turns_acting_off() {
        let (mut s, _, _) = server(true, false, true);
        call(&mut s, "look", json!({}));
        s.halted.store(true, SeqCst);
        let r = call(&mut s, "act", json!({"command": "wait 10"}));
        assert!(r["content"][0]["text"].as_str().unwrap().contains("Esc twice"));
    }

    #[test]
    fn drawing_is_not_a_step() {
        let (mut s, _, _) = server(true, false, true);
        call(&mut s, "look", json!({}));
        assert_eq!(call(&mut s, "act", json!({"command": "point 1 1 \"x\""}))["isError"], true);
        assert_eq!(call(&mut s, "point", json!({"x": 5, "y": 5, "label": "here"}))["isError"], false);
    }

    /// A server whose rings are recorded: "ring" and "hide", in order.
    fn with_marks(linger: Duration) -> (Server, Arc<Mutex<Vec<String>>>) {
        let (mut s, _, _) = server(true, false, true);
        let seen: Arc<Mutex<Vec<String>>> = Arc::default();
        let (a, b) = (seen.clone(), seen.clone());
        let mut marks = Marks::new(Box::new(move |_, _, label| a.lock().unwrap().push(format!("ring {label}"))), Arc::new(move || b.lock().unwrap().push("hide".into())));
        marks.linger = linger;
        s.marks = Some(marks);
        (s, seen)
    }

    #[test]
    fn rings_clear_at_the_next_look_or_act() {
        let (mut s, seen) = with_marks(Duration::from_secs(60));
        call(&mut s, "look", json!({}));
        call(&mut s, "point", json!({"x": 5, "y": 5, "label": "here"}));
        call(&mut s, "look", json!({}));
        call(&mut s, "point", json!({"x": 6, "y": 6, "label": "there"}));
        call(&mut s, "act", json!({"command": "wait 1"}));
        call(&mut s, "act", json!({"command": "wait 1"})); // nothing shown: no needless hide
        assert_eq!(*seen.lock().unwrap(), ["ring here", "hide", "ring there", "hide"]);
    }

    #[test]
    fn rings_clear_by_themselves_when_the_agent_is_idle() {
        let (mut s, seen) = with_marks(Duration::from_millis(1000));
        call(&mut s, "look", json!({}));
        call(&mut s, "point", json!({"x": 5, "y": 5, "label": "a"}));
        std::thread::sleep(Duration::from_millis(600));
        call(&mut s, "point", json!({"x": 6, "y": 6, "label": "b"})); // the first ring's timer must not hide this one early
        std::thread::sleep(Duration::from_millis(600));
        assert_eq!(*seen.lock().unwrap(), ["ring a", "ring b"]);
        std::thread::sleep(Duration::from_millis(1000));
        assert_eq!(*seen.lock().unwrap(), ["ring a", "ring b", "hide"]);
    }

    #[test]
    fn serves_lines() {
        let (mut s, _, _) = server(true, false, true);
        let input = "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"ping\"}\nnot json\n";
        let mut out = vec![];
        s.serve(input.as_bytes(), &mut out);
        let lines: Vec<Value> = String::from_utf8(out).unwrap().lines().map(|l| serde_json::from_str(l).unwrap()).collect();
        assert_eq!(lines[0]["result"], json!({}));
        assert_eq!(lines[1]["error"]["code"], -32700);
    }
}
