//! One request, start to finish (SPEC 3). The mode is enforced here, not only in the prompt.

use std::sync::{Arc, Condvar, Mutex};
use std::time::Duration;

use crate::command::{parse, Command, Lines};
use crate::element::Element;
use crate::instant::Instant;
use crate::memory::Memory;
use crate::prompts;
use crate::risk::{element_risk, risk, risky_name};

pub const MAX_TURNS: usize = 40;

/// A flag every wait can be woken by: the user can always stop it (SPEC principle 3).
#[derive(Clone, Default)]
pub struct Stop(Arc<(Mutex<bool>, Condvar)>);

impl Stop {
    pub fn set(&self) {
        *self.0 .0.lock().unwrap() = true;
        self.0 .1.notify_all();
    }
    pub fn clear(&self) {
        *self.0 .0.lock().unwrap() = false;
    }
    pub fn is_set(&self) -> bool {
        *self.0 .0.lock().unwrap()
    }
    /// Sleeps up to `d`; true when stopped.
    pub fn wait(&self, d: Duration) -> bool {
        let guard = self.0 .0.lock().unwrap();
        let (guard, _) = self.0 .1.wait_timeout_while(guard, d, |stopped| !*stopped).unwrap();
        *guard
    }
}

#[derive(Debug)]
pub struct Shot {
    pub jpeg: Vec<u8>,
    pub width: u32,
    pub height: u32,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ActError {
    /// One step didn't work, but nothing is wrong: the model may try another way.
    Missed(String),
    /// The request can't go on (refused, not allowed, broken).
    Failed(String),
}

#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct ModelError {
    pub status: Option<u16>,
    pub network: bool,
    pub message: String,
}

impl ModelError {
    pub fn text(message: impl Into<String>) -> Self {
        ModelError { message: message.into(), ..Default::default() }
    }
}

pub trait Desktop {
    fn capture(&mut self) -> Result<Shot, String>;
    fn elements(&mut self, _width: u32, _height: u32) -> Vec<Element> {
        vec![]
    }
    /// What the app itself calls the spot a click would land on.
    fn name_at(&mut self, _x: i64, _y: i64, _width: u32, _height: u32) -> String {
        String::new()
    }
    fn front_app(&mut self) -> String {
        String::new()
    }
    fn mac(&self) -> bool;
    fn run(&mut self, cmd: &Command, width: u32, height: u32) -> Result<(), ActError>;
    fn press_element(&mut self, el: &Element) -> Result<(), ActError>;
    fn fill_element(&mut self, el: &Element, text: &str) -> Result<(), ActError>;
    /// Wait for the screen to stop changing.
    fn settle(&mut self, stop: &Stop) {
        stop.wait(Duration::from_millis(800));
    }
}

pub trait Model: Send + Sync {
    /// Streams the reply. `sink` gets each text chunk and returns false to stop reading.
    fn stream(&self, system: &str, text: &str, jpeg: &[u8], sink: &mut dyn FnMut(&str) -> bool) -> Result<(), ModelError>;
}

pub trait Ui {
    /// kind: say, info, error, action, practice
    fn log(&self, kind: &str, text: &str);
    fn approve(&self, shown: &str, why: Option<&str>) -> bool;
    fn point(&self, x: i64, y: i64, label: &str, width: u32, height: u32);
    /// shape: circle (x, y, radius) or arrow (x1, y1, x2, y2), in screenshot pixels.
    fn draw(&self, shape: &str, numbers: &[i64], label: &str, width: u32, height: u32);
    /// Teach mode: true when the user has done the step.
    fn wait_for_user(&self) -> bool;
}

#[derive(Debug)]
pub enum AgentError {
    Model(ModelError),
    Failed(String),
}

/// Why one live step did not happen.
#[derive(Debug, PartialEq)]
pub enum Step {
    /// The user stopped it or declined it
    Stopped(String),
    Failed(String),
}

enum Halt {
    Stopped(String),
    Missed(String),
    Error(AgentError),
}

pub struct Agent<'a> {
    pub desktop: &'a mut dyn Desktop,
    pub model: Option<&'a dyn Model>,
    pub ui: &'a dyn Ui,
    pub stop: Stop,
    pub mode: String,
    /// Really click and type
    pub live: bool,
    pub ask_every_step: bool,
    pub memory: Arc<Mutex<Memory>>,
    pub instant: Arc<Mutex<Instant>>,
    pub instructions: String,
    pub max_turns: usize,
    /// Today's date and time, in words; seconds since start, for "again".
    pub today: String,
    pub now: f64,
    elements: Vec<Element>,
    said: Vec<String>,
}

/// The last steps, and everything it said before them, which is where its findings are.
pub fn recent(history: &[String], keep: usize) -> Vec<String> {
    let cut = history.len().saturating_sub(keep);
    history[..cut].iter().filter(|h| h.starts_with("say ")).chain(history[cut..].iter()).cloned().collect()
}

impl<'a> Agent<'a> {
    pub fn new(desktop: &'a mut dyn Desktop, model: Option<&'a dyn Model>, ui: &'a dyn Ui, stop: Stop, mode: &str) -> Self {
        Agent {
            desktop,
            model,
            ui,
            stop,
            mode: mode.into(),
            live: false,
            ask_every_step: true,
            memory: Arc::default(),
            instant: Arc::default(),
            instructions: String::new(),
            max_turns: MAX_TURNS,
            today: String::new(),
            now: 0.0,
            elements: vec![],
            said: vec![],
        }
    }

    /// Everything it said during the request.
    pub fn said(&self) -> &[String] {
        &self.said
    }

    /// Live talk (SPEC 10.5): look now. The numbered elements are valid until the next look.
    pub fn look(&mut self) -> Result<Shot, String> {
        let shot = self.desktop.capture()?;
        self.elements = self.desktop.elements(shot.width, shot.height);
        Ok(shot)
    }

    pub fn elements(&self) -> &[Element] {
        &self.elements
    }

    /// Live talk: one command, through the same checks as a typed request (mode, practice, approvals).
    /// Err(Step::Stopped) when the user stopped or declined it.
    pub fn step(&mut self, cmd: &Command, width: u32, height: u32) -> Result<String, Step> {
        match self.act(cmd, width, height) {
            Ok(line) => Ok(line),
            Err(Halt::Stopped(why)) => Err(Step::Stopped(why)),
            Err(Halt::Missed(m)) | Err(Halt::Error(AgentError::Failed(m))) => Err(Step::Failed(m)),
            Err(Halt::Error(AgentError::Model(m))) => Err(Step::Failed(m.message)),
        }
    }

    fn check(&self) -> Result<(), Halt> {
        if self.stop.is_set() {
            Err(Halt::Stopped("Stopped.".into()))
        } else {
            Ok(())
        }
    }

    /// Run one command. Returns a history line.
    fn act(&mut self, cmd: &Command, width: u32, height: u32) -> Result<String, Halt> {
        self.check()?;
        if cmd.name == "say" || cmd.name == "done" {
            if let Some(a) = cmd.args.first() {
                self.said.push(a.text().to_string());
                self.ui.log("say", a.text());
            }
            return Ok(cmd.to_string());
        }
        let mut el = None;
        if cmd.is_element() {
            let n = cmd.args[0].int();
            if n < 1 || n as usize > self.elements.len() {
                self.ui.log("info", &format!("There is no element #{n} on screen now."));
                return Ok(format!("#{n} does not exist"));
            }
            el = Some(self.elements[n as usize - 1].clone());
        }
        let label = cmd.label().to_string();
        if let (Some(el), "show") = (&el, cmd.name.as_str()) {
            let shown = if label.is_empty() { el.name.clone() } else { label };
            self.ui.point(el.at.0 as i64, el.at.1 as i64, &shown, width, height);
            return Ok(format!("point {el}"));
        }
        if cmd.name == "point" {
            self.ui.point(cmd.args[0].int(), cmd.args[1].int(), &label, width, height);
            return Ok(cmd.to_string());
        }
        if cmd.is_drawing() {
            self.ui.draw(&cmd.name, &cmd.ints(), &label, width, height);
            return Ok(cmd.to_string());
        }
        let shown = match (&el, cmd.name.as_str()) {
            (Some(el), "fill") => format!("fill {el} with \"{}\"", cmd.args[1].text()),
            (Some(el), _) => format!("click {el}"),
            _ => cmd.to_string(),
        };
        if self.mode != "do" {
            let mode = if self.mode == "teach" { "Teach" } else { "Ask" };
            self.ui.log("info", &format!("Ignored an action in {mode} mode: {shown}"));
            return Ok(format!("refused: {shown}"));
        }
        let mut why = match &el {
            Some(el) => element_risk(&cmd.name, el, if cmd.name == "fill" { cmd.args[1].text() } else { "" }),
            None => risk(cmd),
        };
        if cmd.name == "click" {
            // What the app itself calls this spot, in case the model named it wrongly.
            let real = self.desktop.name_at(cmd.args[0].int(), cmd.args[1].int(), width, height);
            if !real.is_empty() && risky_name(&real) {
                why = Some(format!("clicks \"{real}\""));
            }
        }
        let spot = match (&el, cmd.name.as_str()) {
            (Some(el), _) => Some((el.at.0 as i64, el.at.1 as i64)),
            (None, "click") => Some((cmd.args[0].int(), cmd.args[1].int())),
            _ => None,
        };
        if !self.live {
            let note = why.as_ref().map(|w| format!("   (would ask: {w})")).unwrap_or_default();
            self.ui.log("practice", &format!("{shown}{note}"));
            if let Some((x, y)) = spot {
                self.ui.point(x, y, "would click here", width, height);
            }
            return Ok(shown);
        }
        if cmd.name != "wait" && (why.is_some() || self.ask_every_step) {
            if let Some((x, y)) = spot {
                self.ui.point(x, y, "click here?", width, height);
            }
            if !self.ui.approve(&shown, why.as_deref()) {
                return Err(Halt::Stopped(format!("You declined: {shown}")));
            }
            self.check()?;
        }
        self.ui.log("action", &shown);
        let done = match (&el, cmd.name.as_str()) {
            (Some(el), "fill") => self.desktop.fill_element(el, cmd.args[1].text()),
            (Some(el), _) => self.desktop.press_element(el),
            _ => self.desktop.run(cmd, width, height),
        };
        match done {
            Ok(()) => Ok(shown),
            Err(ActError::Missed(m)) => Err(Halt::Missed(m)),
            Err(ActError::Failed(m)) => Err(Halt::Error(AgentError::Failed(m))),
        }
    }

    /// Runs the request. Info and answers go to the UI; a failure comes back to be explained.
    pub fn run(&mut self, task: &str) -> Result<(), AgentError> {
        let out = self.work(task);
        let said = self.said.join(" ");
        self.memory.lock().unwrap().add(task, &said);
        match out {
            Ok(()) => Ok(()),
            Err(Halt::Stopped(why)) => {
                self.ui.log("info", &why);
                Ok(())
            }
            Err(Halt::Missed(m)) => Err(AgentError::Failed(m)),
            Err(Halt::Error(e)) => Err(e),
        }
    }

    fn capture(&mut self) -> Result<Shot, Halt> {
        self.desktop.capture().map_err(|e| Halt::Error(AgentError::Failed(e)))
    }

    fn work(&mut self, task: &str) -> Result<(), Halt> {
        let reply = self.memory.lock().unwrap().command(task);
        if let Some(reply) = reply {
            self.said.push(reply.clone());
            self.ui.log("say", &reply);
            return Ok(());
        }
        let mut shot = self.capture()?;
        if self.mode == "do" {
            let mac = self.desktop.mac();
            let quick = self.instant.lock().unwrap().commands(task, shot.width, shot.height, mac, self.now);
            if !quick.is_empty() {
                for cmd in quick {
                    self.act(&cmd, shot.width, shot.height)?;
                }
                return Ok(());
            }
        }
        let Some(model) = self.model else {
            self.ui.log("info", "That needs a model. Open Settings, pick one and add its key.");
            return Ok(());
        };
        let system = prompts::system(&self.mode);
        let mut history: Vec<String> = vec![];
        let mut missed = 0;
        let mut before: Option<Vec<u8>> = None;
        for turn in 0..self.max_turns {
            self.check()?;
            if turn > 0 {
                shot = self.capture()?;
            }
            let (width, height) = (shot.width, shot.height);
            let app = self.desktop.front_app();
            let mut context = self.memory.lock().unwrap().context(&app);
            if !self.instructions.trim().is_empty() {
                context = format!("The user's standing instructions:\n{}\n\n{context}", self.instructions.trim()).trim().to_string();
            }
            if before.as_deref() == Some(shot.jpeg.as_slice()) {
                history.push("(the screen looks exactly as it did before that)".into());
            }
            self.elements = self.desktop.elements(width, height);
            let listed: Vec<String> =
                self.elements.iter().enumerate().map(|(i, el)| format!("#{} {el} at {},{}", i + 1, el.at.0, el.at.1)).collect();
            let so_far = recent(&history, 30);
            let mut text = format!("{context}\n\nToday is {}.\nRequest: {task}\nScreenshot size: {width}x{height}\n", self.today);
            if !listed.is_empty() {
                text += &format!("Elements on screen:\n{}\n", listed.join("\n"));
            }
            text += "So far in this request:\n";
            text += &if so_far.is_empty() { "(nothing)".to_string() } else { so_far.join("\n") };
            let text = text.trim().to_string();

            let (mut ran, mut finished) = (0, false);
            let mut halt: Option<Halt> = None;
            let mut lines = Lines::default();
            let jpeg = std::mem::take(&mut shot.jpeg);
            // Each complete line runs as soon as it arrives.
            let mut handle = |this: &mut Self, line: &str, history: &mut Vec<String>| -> bool {
                if let Err(h) = this.check() {
                    halt = Some(h);
                    return false;
                }
                let Some(cmd) = parse(line) else {
                    let l = line.trim();
                    if !l.is_empty() && !l.starts_with("```") {
                        this.ui.log("info", &format!("Ignored: {}", l.chars().take(120).collect::<String>()));
                    }
                    return true;
                };
                ran += 1;
                match this.act(&cmd, width, height) {
                    Ok(h) => {
                        history.push(h);
                        missed = 0;
                    }
                    Err(Halt::Missed(m)) => {
                        missed += 1;
                        if missed == 3 {
                            halt = Some(Halt::Missed(m));
                            return false;
                        }
                        this.ui.log("info", &format!("{m} Trying another way."));
                        history.push(format!("FAILED: {cmd}: {m}"));
                        return false; // what it planned next counted on this step
                    }
                    Err(h) => {
                        halt = Some(h);
                        return false;
                    }
                }
                if cmd.name == "done" {
                    finished = true;
                    return false;
                }
                true
            };
            let mut open = true;
            let streamed = model.stream(&system, &text, &jpeg, &mut |chunk| {
                for line in lines.feed(chunk) {
                    if !handle(self, &line, &mut history) {
                        open = false;
                        return false;
                    }
                }
                true
            });
            if open {
                if let Some(rest) = lines.finish() {
                    handle(self, &rest, &mut history);
                }
            }
            if let Some(h) = halt {
                return Err(h);
            }
            if let Err(e) = streamed {
                self.check()?;
                return Err(Halt::Error(AgentError::Model(e)));
            }
            before = Some(jpeg);
            if finished || self.mode == "ask" {
                return Ok(());
            }
            if ran == 0 {
                self.ui.log("info", "The model sent no command, so I stopped.");
                return Ok(());
            }
            if self.mode == "teach" {
                if !self.ui.wait_for_user() {
                    return Err(Halt::Stopped(if self.stop.is_set() { "Stopped.".into() } else { "Lesson ended.".into() }));
                }
                history.push("(the user says they did that step)".into());
            } else if !self.live {
                self.ui.log("info", "Practice shows one step. Turn on \"Really click and type\" to act.");
                return Ok(());
            }
            self.desktop.settle(&self.stop);
        }
        self.ui.log("info", &format!("Stopped after {} turns.", self.max_turns));
        Ok(())
    }
}

#[cfg(test)]
pub mod tests {
    use super::*;
    use std::cell::RefCell;

    /// A model that replies from a script, one reply per turn, and records what it was sent.
    pub struct Scripted {
        pub replies: Mutex<Vec<String>>,
        pub seen: Mutex<Vec<String>>,
    }

    impl Scripted {
        pub fn new(replies: &[&str]) -> Self {
            Scripted { replies: Mutex::new(replies.iter().rev().map(|s| s.to_string()).collect()), seen: Mutex::default() }
        }
    }

    impl Model for Scripted {
        fn stream(&self, _: &str, text: &str, _: &[u8], sink: &mut dyn FnMut(&str) -> bool) -> Result<(), ModelError> {
            self.seen.lock().unwrap().push(text.to_string());
            let reply = self.replies.lock().unwrap().pop().unwrap_or_default();
            for ch in reply.split_inclusive(' ') {
                if !sink(ch) {
                    break;
                }
            }
            Ok(())
        }
    }

    #[derive(Default)]
    pub struct Pretend {
        pub ran: Vec<String>,
        pub elements: Vec<Element>,
        pub miss: usize,
        pub same_picture: bool,
        pub shots: usize,
    }

    impl Desktop for Pretend {
        fn capture(&mut self) -> Result<Shot, String> {
            self.shots += 1;
            let jpeg = if self.same_picture { vec![1] } else { vec![self.shots as u8] };
            Ok(Shot { jpeg, width: 1280, height: 800 })
        }
        fn elements(&mut self, _: u32, _: u32) -> Vec<Element> {
            self.elements.clone()
        }
        fn mac(&self) -> bool {
            false
        }
        fn run(&mut self, cmd: &Command, _: u32, _: u32) -> Result<(), ActError> {
            if self.miss > 0 {
                self.miss -= 1;
                return Err(ActError::Missed("A window covers it.".into()));
            }
            self.ran.push(cmd.to_string());
            Ok(())
        }
        fn press_element(&mut self, el: &Element) -> Result<(), ActError> {
            self.ran.push(format!("press {el}"));
            Ok(())
        }
        fn fill_element(&mut self, el: &Element, text: &str) -> Result<(), ActError> {
            self.ran.push(format!("fill {el} {text}"));
            Ok(())
        }
        fn settle(&mut self, _: &Stop) {}
    }

    #[derive(Default)]
    pub struct Seen {
        pub log: RefCell<Vec<(String, String)>>,
        pub allow: bool,
        pub asked: RefCell<Vec<String>>,
        pub steps: RefCell<usize>,
    }

    impl Ui for Seen {
        fn log(&self, kind: &str, text: &str) {
            self.log.borrow_mut().push((kind.into(), text.into()));
        }
        fn approve(&self, shown: &str, _: Option<&str>) -> bool {
            self.asked.borrow_mut().push(shown.into());
            self.allow
        }
        fn point(&self, _: i64, _: i64, label: &str, _: u32, _: u32) {
            self.log.borrow_mut().push(("point".into(), label.into()));
        }
        fn draw(&self, shape: &str, _: &[i64], _: &str, _: u32, _: u32) {
            self.log.borrow_mut().push(("draw".into(), shape.into()));
        }
        fn wait_for_user(&self) -> bool {
            *self.steps.borrow_mut() += 1;
            true
        }
    }

    impl Seen {
        fn has(&self, kind: &str, part: &str) -> bool {
            self.log.borrow().iter().any(|(k, t)| k == kind && t.contains(part))
        }
    }

    fn agent<'a>(d: &'a mut Pretend, m: &'a Scripted, ui: &'a Seen, mode: &str, live: bool) -> Agent<'a> {
        let mut a = Agent::new(d, Some(m), ui, Stop::default(), mode);
        a.live = live;
        a
    }

    #[test]
    fn ask_and_teach_never_act() {
        for mode in ["ask", "teach"] {
            let (mut d, ui) = (Pretend::default(), Seen { allow: true, ..Default::default() });
            let m = Scripted::new(&["click 1 2 \"Go\"\ntype \"x\"\nclick #1\nsay hi\ndone", "done"]);
            d.elements = vec![Element::test("button", "Go", false)];
            agent(&mut d, &m, &ui, mode, true).run("go").unwrap();
            assert!(d.ran.is_empty(), "{mode}");
            assert!(ui.has("info", "Ignored an action"));
            assert!(ui.has("say", "hi"));
        }
    }

    #[test]
    fn live_steps_go_through_the_same_checks() {
        let (mut d, ui) = (Pretend::default(), Seen::default());
        d.elements = vec![Element::test("button", "Go", false)];
        let m = Scripted::new(&[]);
        let mut a = agent(&mut d, &m, &ui, "do", true);
        let shot = a.look().unwrap();
        assert_eq!(a.elements().len(), 1);
        let click = parse("click #1").unwrap();
        assert!(matches!(a.step(&click, shot.width, shot.height), Err(Step::Stopped(w)) if w.contains("declined")));
        a.mode = "ask".into();
        assert!(a.step(&click, shot.width, shot.height).unwrap().starts_with("refused"));
        drop(a);
        assert!(d.ran.is_empty());
    }

    #[test]
    fn practice_never_acts() {
        let (mut d, ui) = (Pretend::default(), Seen { allow: true, ..Default::default() });
        let m = Scripted::new(&["click 1 2 \"Send\"\ntype \"x\"", "done"]);
        agent(&mut d, &m, &ui, "do", false).run("go").unwrap();
        assert!(d.ran.is_empty());
        assert!(ui.has("practice", "would ask: clicks \"Send\""));
        assert!(ui.has("point", "would click here"));
        assert!(ui.has("info", "Practice shows one step"));
        assert_eq!(m.seen.lock().unwrap().len(), 1);
    }

    #[test]
    fn asks_and_acts_then_finishes() {
        let (mut d, ui) = (Pretend::default(), Seen { allow: true, ..Default::default() });
        let m = Scripted::new(&["click 1 2 \"Search\"\ntype \"cats\"", "say Found 3 cats\ndone"]);
        agent(&mut d, &m, &ui, "do", true).run("find cats").unwrap();
        assert_eq!(d.ran, vec![r#"click 1 2 "Search""#, r#"type "cats""#]);
        assert_eq!(ui.asked.borrow().len(), 2);
        let seen = m.seen.lock().unwrap();
        assert!(seen[1].contains("type \"cats\""), "history goes back to the model");
    }

    #[test]
    fn declining_ends_it() {
        let (mut d, ui) = (Pretend::default(), Seen::default());
        let m = Scripted::new(&["click 1 2 \"Search\"", "done"]);
        agent(&mut d, &m, &ui, "do", true).run("x").unwrap();
        assert!(d.ran.is_empty());
        assert!(ui.has("info", "You declined: click 1 2"));
    }

    #[test]
    fn only_risky_steps_ask_when_told_not_to_ask() {
        let (mut d, ui) = (Pretend::default(), Seen { allow: true, ..Default::default() });
        let m = Scripted::new(&["click 1 2 \"Search\"\nwait 1\nclick 3 4 \"Delete\"", "done"]);
        let mut a = agent(&mut d, &m, &ui, "do", true);
        a.ask_every_step = false;
        a.run("x").unwrap();
        assert_eq!(*ui.asked.borrow(), vec![r#"click 3 4 "Delete""#]);
    }

    #[test]
    fn misses_three_times_then_gives_up() {
        let (mut d, ui) = (Pretend { miss: 5, ..Default::default() }, Seen { allow: true, ..Default::default() });
        let m = Scripted::new(&["click 1 2 \"A\"\nclick 9 9 \"B\"", "click 1 2 \"A\"", "click 1 2 \"A\"", "done"]);
        let err = agent(&mut d, &m, &ui, "do", true).run("x").unwrap_err();
        assert!(matches!(err, AgentError::Failed(ref s) if s.contains("covers")));
        assert!(m.seen.lock().unwrap()[1].contains("FAILED: click 1 2"));
        assert!(!m.seen.lock().unwrap()[1].contains("click 9 9"), "the rest of a missed reply is dropped");
    }

    #[test]
    fn elements_and_instant_commands() {
        let (mut d, ui) = (Pretend::default(), Seen { allow: true, ..Default::default() });
        d.elements = vec![Element::test("field", "Search", true), Element::test("button", "Go", false)];
        let m = Scripted::new(&["fill #1 \"x\"\nclick #2\nclick #7\ndone"]);
        agent(&mut d, &m, &ui, "do", true).run("search").unwrap();
        assert_eq!(d.ran, vec![r#"fill field "Search" x"#, r#"press button "Go""#]);
        assert!(ui.has("info", "There is no element #7"));
        assert!(m.seen.lock().unwrap()[0].contains(r#"#1 field "Search" at 0,0"#));

        let (mut d, ui) = (Pretend::default(), Seen { allow: true, ..Default::default() });
        let m = Scripted::new(&[]);
        agent(&mut d, &m, &ui, "do", true).run("scroll down").unwrap();
        assert_eq!(d.ran, vec!["scroll 640 400 5"]);
        assert!(m.seen.lock().unwrap().is_empty());
    }

    #[test]
    fn teach_waits_for_each_step() {
        let (mut d, ui) = (Pretend::default(), Seen::default());
        let m = Scripted::new(&["say Click File\npoint 10 10 \"File\"", "say Now Save\narrow 1 1 5 5", "say Well done\ndone"]);
        agent(&mut d, &m, &ui, "teach", false).run("save").unwrap();
        assert_eq!(*ui.steps.borrow(), 2);
        assert!(m.seen.lock().unwrap()[1].contains("(the user says they did that step)"));
        assert!(ui.has("draw", "arrow"));
    }

    #[test]
    fn notices_an_unchanged_screen_and_stops() {
        let (mut d, ui) = (Pretend { same_picture: true, ..Default::default() }, Seen { allow: true, ..Default::default() });
        let m = Scripted::new(&["click 1 2 \"A\"", "click 1 2 \"A\"", "no commands here"]);
        agent(&mut d, &m, &ui, "do", true).run("x").unwrap();
        assert!(m.seen.lock().unwrap()[1].contains("exactly as it did before"));
        assert!(ui.has("info", "Ignored: no commands here"));
        assert!(ui.has("info", "The model sent no command"));
    }

    #[test]
    fn memory_and_no_model() {
        let (mut d, ui) = (Pretend::default(), Seen::default());
        let mut a = Agent::new(&mut d, None, &ui, Stop::default(), "ask");
        a.run("remember I like tea").unwrap();
        a.run("what is this").unwrap();
        assert!(ui.has("say", "I'll remember that."));
        assert!(ui.has("info", "That needs a model"));
    }

    #[test]
    fn stops_after_max_turns_and_when_stopped() {
        let (mut d, ui) = (Pretend::default(), Seen { allow: true, ..Default::default() });
        let m = Scripted::new(&["wait 1"; 5]);
        let mut a = agent(&mut d, &m, &ui, "do", true);
        a.max_turns = 3;
        a.run("x").unwrap();
        assert!(ui.has("info", "Stopped after 3 turns."));

        let (mut d, ui) = (Pretend::default(), Seen { allow: true, ..Default::default() });
        let m = Scripted::new(&["click 1 2 \"A\""]);
        let a = agent(&mut d, &m, &ui, "do", true);
        a.stop.set();
        let mut a = a;
        a.run("x").unwrap();
        assert!(d.ran.is_empty());
        assert!(ui.has("info", "Stopped."));
    }

    #[test]
    fn recent_keeps_findings() {
        let h: Vec<String> = (0..40).map(|i| if i == 2 { "say found it".into() } else { format!("step {i}") }).collect();
        let r = recent(&h, 30);
        assert_eq!(r.len(), 31);
        assert_eq!(r[0], "say found it");
    }
}
