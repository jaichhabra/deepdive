//! Voice (SPEC 10): speaking a request, the microphone test, talking to the icon in phrases, the wake phrase,
//! turn-taking talk, and reading answers aloud. Live calls with OpenAI and Gemini are in `live.rs`.

use std::process::{Child, Command};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering::SeqCst};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::{Arc, Mutex, OnceLock};
use std::time::{Duration, Instant};

use deepdive_core::voice::{after_wake, Cut, Endpoint, Phrases, Verdict};
use serde_json::{json, Value};

use crate::audio::Recorder;
use crate::controller::Controller;
use crate::stt;

/// What one talk to the icon has heard so far, in order: sound still to transcribe, or words.
enum Said {
    Sound(Vec<i16>),
    Words(String),
}

struct Talk {
    listening: bool,
    /// Every recording has its own number, so the meter of an old one stops by itself.
    session: u64,
    phrases: Option<Sender<Option<Said>>>,
    cancelled: Option<Arc<AtomicBool>>,
    /// Live talk with a model that can't listen: listen again after each answer.
    chat: bool,
    heard_hint: bool,
    testing: bool,
}

static TALK: Mutex<Talk> =
    Mutex::new(Talk { listening: false, session: 0, phrases: None, cancelled: None, chat: false, heard_hint: false, testing: false });
static TRANSCRIBING: AtomicBool = AtomicBool::new(false);
/// The language Whisper heard first; passing it back makes later phrases about twice as fast.
static LANGUAGE: Mutex<Option<String>> = Mutex::new(None);
static WAKE_ON: AtomicBool = AtomicBool::new(false);
static WAKE_GEN: AtomicU64 = AtomicU64::new(0);

fn mic() -> &'static Recorder {
    static MIC: OnceLock<Recorder> = OnceLock::new();
    MIC.get_or_init(Recorder::default)
}

pub fn level(c: &Controller, level: f32) {
    let level = (level * 100.0).round() / 100.0;
    c.shell.pet(json!({"level": level}));
    c.emit("level", json!(level));
}

fn meter(c: &Controller, on: bool) {
    c.shell.pet(json!({"listening": on}));
    c.emit("listening", json!(on));
}

fn flag(args: &[Value]) -> bool {
    args.first().and_then(Value::as_bool).unwrap_or(false)
}

pub fn call(c: &Arc<Controller>, name: &str, args: &[Value]) -> Value {
    match name {
        "mic_test" => json!(mic_test(c, flag(args))),
        "talk_start" => {
            talk_start(c, flag(args), false);
            Value::Null
        }
        "talk_stop" => {
            talk_stop(c, false);
            Value::Null
        }
        "ask_dip" => json!(ask_dip(c)),
        "icon_talk" => {
            if c.tucked.load(SeqCst) {
                ask_dip(c);
            } else {
                talk_start(c, true, true);
            }
            Value::Null
        }
        "live_start" => json!(live_start(c)),
        "live_end" => {
            c.stop();
            Value::Null
        }
        "live_mute" => {
            crate::live::mute(flag(args));
            Value::Null
        }
        _ => Value::Null,
    }
}

/// Listening for a request (not a live call, which has its own microphone).
pub fn listening(_c: &Controller) -> bool {
    TALK.lock().unwrap().listening
}

/// In a call: live, or taking turns.
pub fn in_call(_c: &Controller) -> bool {
    crate::live::running() || chat()
}

fn chat() -> bool {
    TALK.lock().unwrap().chat
}

/// Shows the live level only: nothing is kept or sent. Returns a problem, or "".
fn mic_test(c: &Arc<Controller>, on: bool) -> String {
    if !on {
        talk_stop(c, true);
        return String::new();
    }
    let session = match open_mic() {
        Ok(Some(s)) => s,
        Ok(None) => return String::new(),
        Err(e) => return format!("The microphone isn't available. {e}"),
    };
    TALK.lock().unwrap().testing = true;
    meter(c, true);
    let c = c.clone();
    std::thread::spawn(move || listen(&c, false, session));
    String::new()
}

/// Opens the microphone, through one lock. None when it is open already.
fn open_mic() -> Result<Option<u64>, String> {
    let mut t = TALK.lock().unwrap();
    if t.listening {
        return Ok(None);
    }
    mic().start(None)?;
    t.listening = true;
    t.session += 1;
    Ok(Some(t.session))
}

/// Talking to the icon with the window hidden.
fn ask_dip(c: &Arc<Controller>) -> bool {
    if c.busy() || !c.tuck() {
        return false;
    }
    talk_start(c, true, true);
    true
}

/// auto: stop by itself when the person stops talking. phrases: carry out each instruction as it is said.
pub fn talk_start(c: &Arc<Controller>, auto: bool, phrases: bool) {
    if TALK.lock().unwrap().listening || c.busy() || crate::live::running() {
        return;
    }
    quiet(c);
    let session = match open_mic() {
        Ok(Some(s)) => s,
        Ok(None) => return,
        Err(e) => {
            chat_over(c);
            c.tell("error", &format!("The microphone isn't available. {e}"));
            return;
        }
    };
    if openai_key(c).is_none() {
        std::thread::spawn(stt::warm); // ready by the time you finish
    }
    meter(c, true);
    c.mood("listening");
    let tucked = c.tucked.load(SeqCst) && c.shell.pet_alive();
    {
        let mut t = TALK.lock().unwrap();
        if tucked && !t.heard_hint {
            t.heard_hint = true;
            c.shell.pet(json!({"bubble": "Listening. Click the icon when you finish."}));
        } else {
            c.shell.pet(json!({"bubble": null}));
        }
    }
    if phrases {
        let (tx, rx) = channel();
        let cancelled = Arc::new(AtomicBool::new(false));
        {
            let mut t = TALK.lock().unwrap();
            t.phrases = Some(tx);
            t.cancelled = Some(cancelled.clone());
        }
        let c2 = c.clone();
        std::thread::spawn(move || do_phrases(&c2, rx, cancelled));
        let c3 = c.clone();
        std::thread::spawn(move || listen_phrases(&c3, session));
    } else {
        let c2 = c.clone();
        std::thread::spawn(move || listen(&c2, auto, session));
    }
}

fn current(session: u64) -> bool {
    let t = TALK.lock().unwrap();
    t.listening && t.session == session
}

fn listen(c: &Arc<Controller>, auto: bool, session: u64) {
    let mut end = Endpoint::default();
    let start = Instant::now();
    while current(session) {
        let l = mic().level();
        level(c, l);
        let verdict = if auto { end.feed(l, start.elapsed().as_secs_f64()) } else { Verdict::Listen };
        match verdict {
            Verdict::Done => talk_stop(c, false),
            Verdict::Silent => {
                let was_chat = chat();
                talk_stop(c, true);
                c.tell("info", if was_chat { "Nobody spoke, so I ended the live talk." } else { "Nothing was heard. Click the icon to try again." });
                chat_over(c);
            }
            Verdict::Listen => {}
        }
        std::thread::sleep(Duration::from_millis(50));
    }
}

/// Each pause ends one instruction, which is written down and done while the next one is said.
fn listen_phrases(c: &Arc<Controller>, session: u64) {
    let mut cut = Phrases::default();
    let start = Instant::now();
    while current(session) {
        let l = mic().level();
        level(c, l);
        match cut.feed(l, start.elapsed().as_secs_f64()) {
            Cut::Phrase => {
                if let Some(pcm) = mic().cut() {
                    if let Some(tx) = TALK.lock().unwrap().phrases.as_ref() {
                        let _ = tx.send(Some(Said::Sound(pcm)));
                    }
                }
            }
            Cut::Quiet if !TRANSCRIBING.load(SeqCst) && !c.busy() => {
                talk_stop(c, true);
                if !cut.any {
                    c.tell("info", "Nothing was heard. Click the icon to try again.");
                }
            }
            _ => {}
        }
        std::thread::sleep(Duration::from_millis(50));
    }
}

/// The recording goes to OpenAI only when OpenAI is the provider.
fn openai_key(c: &Controller) -> Option<String> {
    (c.s().provider == "OpenAI").then(|| c.current_key()).filter(|k| !k.is_empty())
}

fn transcribe(c: &Controller, pcm: &[i16]) -> Result<String, String> {
    let key = openai_key(c);
    let language = LANGUAGE.lock().unwrap().clone();
    let (text, _, heard) = stt::transcribe(pcm, key.as_deref(), language.as_deref())?;
    let mut lang = LANGUAGE.lock().unwrap();
    if lang.is_none() {
        *lang = heard; // the first language heard is kept
    }
    Ok(text)
}

fn do_phrases(c: &Arc<Controller>, said: Receiver<Option<Said>>, cancelled: Arc<AtomicBool>) {
    while let Ok(Some(next)) = said.recv() {
        let text = match next {
            Said::Words(w) => w,
            Said::Sound(pcm) => {
                TRANSCRIBING.store(true, SeqCst);
                let heard = transcribe(c, &pcm);
                TRANSCRIBING.store(false, SeqCst);
                match heard {
                    Ok(text) => text,
                    Err(e) => {
                        c.mood("oops");
                        c.tell("error", &format!("I couldn't turn that into words. {e}"));
                        continue;
                    }
                }
            }
        };
        let text = text.trim().to_string();
        if text.chars().count() > 1 && c.tucked.load(SeqCst) {
            c.shell.pet(json!({"bubble": format!("“{text}”")})); // so you know it caught you, before it acts
        }
        while c.busy() && !cancelled.load(SeqCst) {
            std::thread::sleep(Duration::from_millis(50)); // the one before it finishes first
        }
        if text.chars().count() > 1 && !cancelled.load(SeqCst) {
            c.run(&text);
        }
    }
}

pub fn talk_stop(c: &Arc<Controller>, discard: bool) {
    let (phrases, cancelled, testing) = {
        let mut t = TALK.lock().unwrap(); // the meter and a click may both end it
        if !t.listening {
            return;
        }
        t.listening = false;
        (t.phrases.take(), t.cancelled.take(), std::mem::take(&mut t.testing))
    };
    let audio = mic().stop();
    meter(c, false);
    if testing {
        return;
    }
    if let Some(said) = phrases {
        // talking to the icon: the last instruction joins the others, in order
        if discard {
            if let Some(flag) = cancelled {
                flag.store(true, SeqCst); // stopped: what wasn't done yet is dropped
            }
            c.mood("idle");
        } else if let Some(pcm) = audio {
            let _ = said.send(Some(Said::Sound(pcm)));
        }
        let _ = said.send(None);
        return;
    }
    c.mood(if discard || audio.is_none() { "idle" } else { "thinking" });
    match audio {
        Some(pcm) if !discard => {
            let c = c.clone();
            std::thread::spawn(move || hear(&c, pcm));
        }
        _ if !discard => chat_over(c),
        _ => {}
    }
}

fn hear(c: &Arc<Controller>, pcm: Vec<i16>) {
    if openai_key(c).is_none() && stt::first_time() {
        c.tell("info", "Getting speech recognition ready. The first time, it downloads about 140 MB; after that it works offline.");
    }
    match transcribe(c, &pcm) {
        Ok(text) => {
            if !c.run(&text) {
                c.mood("oops");
                c.tell("info", "I couldn't make that out. Could you say it again?");
                if chat() {
                    listen_again(c);
                }
            }
        }
        Err(e) => {
            chat_over(c);
            c.mood("oops");
            c.tell("error", &format!("I couldn't turn that into words. {e}"));
        }
    }
}

// ----- talk back and forth

/// OpenAI and Gemini keep a line open; the rest take turns.
fn live_start(c: &Arc<Controller>) -> bool {
    if c.busy() || TALK.lock().unwrap().listening || in_call(c) {
        return false;
    }
    quiet(c);
    if crate::live::can(&c.s().provider) {
        crate::live::start(c);
        return true;
    }
    TALK.lock().unwrap().chat = true;
    live_state(c, "turns");
    talk_start(c, true, false);
    true
}

pub fn live_state(c: &Controller, name: &str) {
    c.shell.pet(json!({"listening": name == "on"}));
    c.emit("live", json!(name));
    c.mood(match name {
        "on" => "listening",
        "calling" => "thinking",
        _ => "idle",
    });
}

/// Taking turns: wait until the answer has been read out, then listen.
fn listen_again(c: &Arc<Controller>) {
    let c = c.clone();
    std::thread::spawn(move || {
        while c.busy() || speaking() {
            if !chat() {
                return;
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        if chat() {
            talk_start(&c, true, false);
        }
    });
}

fn chat_over(c: &Controller) {
    let was = std::mem::take(&mut TALK.lock().unwrap().chat);
    if was {
        live_state(c, "off");
    }
}

/// After each request: listen again in a turn-taking talk.
pub fn after_task(c: &Arc<Controller>, failed: bool) {
    if chat() {
        if failed {
            chat_over(c);
        } else {
            listen_again(c);
        }
    }
}

/// Everything stops: listening, a call, speech. What wasn't done yet is dropped.
pub fn stop_all(c: &Arc<Controller>) {
    talk_stop(c, true);
    chat_over(c);
    crate::live::end();
    quiet(c);
}

// ----- wake phrase

/// The wake phrase follows its setting.
pub fn wake_sync(c: &Arc<Controller>) {
    if c.s().wake {
        if !WAKE_ON.swap(true, SeqCst) {
            let gen = WAKE_GEN.fetch_add(1, SeqCst) + 1;
            let c = c.clone();
            std::thread::spawn(move || wake_loop(&c, gen));
        }
    } else {
        WAKE_ON.store(false, SeqCst);
    }
}

/// The microphone is free for the wake phrase: nothing else is listening and no task runs.
fn free(c: &Controller) -> bool {
    let t = TALK.lock().unwrap();
    !(t.listening || t.chat || t.phrases.is_some() || TRANSCRIBING.load(SeqCst) || crate::live::running() || c.busy())
}

fn fresh_cut() -> Phrases {
    let mut cut = Phrases::default();
    (cut.pause, cut.patience, cut.longest) = (0.5, 1e12, 6.0);
    cut
}

/// Listens on this computer only: sound becomes words by Whisper here, never by a provider, and nothing leaves
/// the computer until the phrase is heard. Pauses whenever the microphone is used for anything else.
fn wake_loop(c: &Arc<Controller>, gen: u64) {
    let rec = Recorder::default();
    let mut open = false;
    let mut cut = fresh_cut();
    let start = Instant::now();
    let alive = || WAKE_ON.load(SeqCst) && WAKE_GEN.load(SeqCst) == gen;
    while alive() {
        if !free(c) {
            if open {
                rec.stop();
                open = false;
            }
            std::thread::sleep(Duration::from_millis(300));
            continue;
        }
        if !open {
            if let Err(e) = rec.start(None) {
                WAKE_ON.store(false, SeqCst);
                c.tell("error", &format!("I can't listen for the wake phrase: the microphone isn't available. {e}"));
                return;
            }
            open = true;
            cut = fresh_cut();
        }
        match cut.feed(rec.level(), start.elapsed().as_secs_f64()) {
            Cut::Phrase => {
                if let Some(pcm) = rec.cut() {
                    let language = LANGUAGE.lock().unwrap().clone();
                    let heard = match stt::local(&pcm, language.as_deref()) {
                        Ok((text, _)) => text,
                        Err(e) if !stt::downloaded() => {
                            WAKE_ON.store(false, SeqCst);
                            c.tell("error", &format!("The wake phrase needs speech recognition on this computer. {e}"));
                            break;
                        }
                        Err(_) => String::new(),
                    };
                    if let Some(rest) = after_wake(&c.s().wake_phrase, &heard) {
                        if alive() && free(c) {
                            rec.stop();
                            open = false;
                            woke(c, rest);
                        }
                    }
                }
            }
            _ if cut.heard == 0 => rec.keep_last(8000), // the last half second, for the start of a word
            _ => {}
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    if open {
        rec.stop();
    }
}

/// The wake phrase was heard. Anything said after it in the same breath is the first instruction.
fn woke(c: &Arc<Controller>, rest: String) {
    if c.busy() || TALK.lock().unwrap().listening {
        return;
    }
    if c.shell.pet_alive() && (c.tucked.load(SeqCst) || rest.is_empty()) {
        let bubble = if rest.is_empty() { "Yes?".to_string() } else { format!("“{rest}”") };
        c.shell.pet(json!({"bubble": bubble}));
    }
    talk_start(c, true, true);
    if !rest.is_empty() {
        if let Some(tx) = TALK.lock().unwrap().phrases.as_ref() {
            let _ = tx.send(Some(Said::Words(rest)));
        }
    }
}

// ----- reading aloud

static SPEAKER: Mutex<Option<Child>> = Mutex::new(None);
static QUEUE: Mutex<Vec<String>> = Mutex::new(Vec::new());
static READING: AtomicBool = AtomicBool::new(false);

pub fn speaking() -> bool {
    READING.load(SeqCst)
}

/// Stop reading aloud.
pub fn quiet(_c: &Controller) {
    QUEUE.lock().unwrap().clear();
    if let Some(mut child) = SPEAKER.lock().unwrap().take() {
        let _ = child.kill();
    }
}

fn start_speech(text: &str) -> Option<Child> {
    if cfg!(target_os = "macos") {
        Command::new("say").arg(text).spawn().ok()
    } else if cfg!(target_os = "windows") {
        let script = "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak([Console]::In.ReadToEnd())";
        let mut cmd = Command::new("powershell");
        cmd.args(["-NoProfile", "-Command", script]).stdin(std::process::Stdio::piped());
        #[cfg(target_os = "windows")]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0800_0000); // no console window
        }
        let mut child = cmd.spawn().ok()?;
        if let Some(mut stdin) = child.stdin.take() {
            use std::io::Write;
            let _ = stdin.write_all(text.as_bytes());
        }
        Some(child)
    } else {
        None
    }
}

/// Each `say` line read with the system's own voice, one after another: when the setting is on, and always
/// while taking turns in a talk.
pub fn speak(c: &Controller, text: &str) {
    if !c.s().speak && !chat() {
        return;
    }
    QUEUE.lock().unwrap().push(text.to_string());
    if READING.swap(true, SeqCst) {
        return; // the reader that is running takes it next
    }
    std::thread::spawn(|| {
        loop {
            let next = {
                let mut q = QUEUE.lock().unwrap();
                if q.is_empty() {
                    break;
                }
                q.remove(0)
            };
            let Some(child) = start_speech(&next) else { break };
            *SPEAKER.lock().unwrap() = Some(child);
            loop {
                std::thread::sleep(Duration::from_millis(100));
                let mut guard = SPEAKER.lock().unwrap();
                match guard.as_mut() {
                    None => break, // stopped
                    Some(ch) => {
                        if !matches!(ch.try_wait(), Ok(None)) {
                            guard.take();
                            break;
                        }
                    }
                }
            }
        }
        QUEUE.lock().unwrap().clear();
        READING.store(false, SeqCst);
    });
}
