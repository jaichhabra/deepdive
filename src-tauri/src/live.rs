//! Live talk with OpenAI and Gemini over their real-time APIs (SPEC 10.5).

use std::sync::atomic::{AtomicBool, Ordering::SeqCst};
use std::sync::Arc;

use crate::controller::Controller;

static RUNNING: AtomicBool = AtomicBool::new(false);
static MUTED: AtomicBool = AtomicBool::new(false);

/// This provider can keep a line open (else the talk takes turns).
pub fn can(_provider: &str) -> bool {
    false
}

pub fn running() -> bool {
    RUNNING.load(SeqCst)
}

pub fn mute(on: bool) {
    MUTED.store(on, SeqCst);
}

pub fn start(_c: &Arc<Controller>) {}

pub fn end() {}
