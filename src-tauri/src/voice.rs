//! Voice (SPEC 10). Reading answers aloud works now with the system voice; the microphone, speech to text,
//! the wake phrase and live talk come in a later milestone (see TODO.md), and say so plainly when asked for.

use std::process::{Child, Command};
use std::sync::{Arc, Mutex};

use serde_json::{json, Value};

use crate::controller::Controller;

static SPEAKER: Mutex<Option<Child>> = Mutex::new(None);
static QUEUE: Mutex<Vec<String>> = Mutex::new(Vec::new());

const NOT_YET: &str = "Talking to Deepdive isn't in this build yet. Type your request for now.";

pub fn call(c: &Arc<Controller>, name: &str, _args: &[Value]) -> Value {
    match name {
        "mic_test" => json!(NOT_YET),
        "talk_start" | "ask_dip" | "live_start" => {
            c.tell("info", NOT_YET);
            json!(false)
        }
        _ => Value::Null,
    }
}

pub fn listening(_c: &Controller) -> bool {
    false
}

pub fn in_call(_c: &Controller) -> bool {
    false
}

pub fn wake_sync(_c: &Controller) {}

pub fn after_task(_c: &Arc<Controller>, _failed: bool) {}

/// Everything stops: speech too.
pub fn stop_all(c: &Controller) {
    quiet(c);
}

/// Stop reading aloud.
pub fn quiet(_c: &Controller) {
    QUEUE.lock().unwrap().clear();
    if let Some(mut child) = SPEAKER.lock().unwrap().take() {
        let _ = child.kill();
    }
}

fn start(text: &str) -> Option<Child> {
    if cfg!(target_os = "macos") {
        Command::new("say").arg(text).spawn().ok()
    } else if cfg!(target_os = "windows") {
        let script = "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak([Console]::In.ReadToEnd())";
        let mut child = Command::new("powershell")
            .args(["-NoProfile", "-Command", script])
            .stdin(std::process::Stdio::piped())
            .spawn()
            .ok()?;
        if let Some(mut stdin) = child.stdin.take() {
            use std::io::Write;
            let _ = stdin.write_all(text.as_bytes());
        }
        Some(child)
    } else {
        None
    }
}

/// Each `say` line read with the system's own voice, one after another, when the setting is on.
pub fn speak(c: &Controller, text: &str) {
    if !c.s().speak {
        return;
    }
    QUEUE.lock().unwrap().push(text.to_string());
    let first = SPEAKER.lock().unwrap().is_none();
    if !first {
        return;
    }
    std::thread::spawn(|| loop {
        let next = {
            let mut q = QUEUE.lock().unwrap();
            if q.is_empty() {
                SPEAKER.lock().unwrap().take();
                return;
            }
            q.remove(0)
        };
        let Some(child) = start(&next) else {
            SPEAKER.lock().unwrap().take();
            return;
        };
        *SPEAKER.lock().unwrap() = Some(child);
        loop {
            std::thread::sleep(std::time::Duration::from_millis(100));
            let mut guard = SPEAKER.lock().unwrap();
            match guard.as_mut() {
                None => return, // stopped
                Some(ch) => {
                    if !matches!(ch.try_wait(), Ok(None)) {
                        break;
                    }
                }
            }
        }
    });
}
