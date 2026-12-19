//! The app's own windows: the main window, the desktop icon ("pet") and the overlay (SPEC 2, 15, 16, 17).
//! In Tauri these are three webview windows of one process; each webview runs in its own web content process,
//! so a slow frame in one doesn't freeze the others.

use std::sync::{Arc, Mutex};

use deepdive_core::desk::Own;
use deepdive_core::element::{aside, Rect};
use serde_json::Value;
use tauri::{AppHandle, Emitter, Manager, PhysicalPosition, WebviewWindow};

pub trait Shell: Send + Sync {
    /// News for the main window: window.deepdive.event(kind, value)
    fn emit(&self, kind: &str, value: Value);
    /// A message for the desktop icon: mood, listening, level, bubble, buddy, clear
    fn pet(&self, msg: Value);
    /// A message for the overlay: {shape, at, label} or {hide: true}
    fn overlay(&self, msg: Value);
    fn show_main(&self, show: bool);
    fn pet_alive(&self) -> bool;
    fn is_own_pid(&self, pid: i64) -> bool;
    fn make_way(&self, points: &[(i32, i32)], screen: (i32, i32));
    fn quit(&self);
}

/// When the icon last moved by itself: that is not a new spot the user chose.
pub static STEPPED_ASIDE: Mutex<Option<std::time::Instant>> = Mutex::new(None);

pub struct Tauri {
    pub app: AppHandle,
    pub own: Arc<Mutex<Own>>,
}

/// A window's rectangle in the screen coordinates the platform uses (points on macOS, pixels on Windows).
pub fn screen_rect(w: &WebviewWindow) -> Option<Rect> {
    if !w.is_visible().unwrap_or(false) {
        return None;
    }
    let p = w.outer_position().ok()?;
    let s = w.outer_size().ok()?;
    let k = if cfg!(target_os = "macos") { w.scale_factor().unwrap_or(1.0) } else { 1.0 };
    let (x, y) = ((p.x as f64 / k) as i32, (p.y as f64 / k) as i32);
    Some(Rect::new(x, y, x + (s.width as f64 / k) as i32, y + (s.height as f64 / k) as i32))
}

impl Shell for Tauri {
    fn emit(&self, kind: &str, value: Value) {
        let _ = self.app.emit_to("main", "dd", (kind, value));
    }

    fn pet(&self, msg: Value) {
        let _ = self.app.emit_to("pet", "pet", msg);
    }

    fn overlay(&self, msg: Value) {
        if let Some(w) = self.app.get_webview_window("overlay") {
            let hide = msg.get("hide").is_some();
            if !hide {
                let _ = w.show();
                let _ = w.set_ignore_cursor_events(true);
            }
            let _ = self.app.emit_to("overlay", "overlay", msg);
        }
    }

    fn show_main(&self, show: bool) {
        let Some(w) = self.app.get_webview_window("main") else { return };
        if show {
            let _ = w.show();
            let _ = w.unminimize();
            let _ = w.set_focus();
            self.emit("focus", Value::Bool(true));
        } else {
            let _ = w.hide();
        }
        self.own.lock().unwrap().window = if show { screen_rect(&w) } else { None };
    }

    fn pet_alive(&self) -> bool {
        self.app.get_webview_window("pet").is_some_and(|w| w.is_visible().unwrap_or(false))
    }

    fn is_own_pid(&self, pid: i64) -> bool {
        pid == std::process::id() as i64
    }

    /// The window and the icon float above everything, so each steps aside from what is pointed at or pressed.
    fn make_way(&self, points: &[(i32, i32)], screen: (i32, i32)) {
        for label in ["main", "pet"] {
            let Some(w) = self.app.get_webview_window(label) else { continue };
            let Some(rect) = screen_rect(&w) else { continue };
            if let Some((x, y)) = aside(rect, points, screen, 44) {
                let k = if cfg!(target_os = "macos") { w.scale_factor().unwrap_or(1.0) } else { 1.0 };
                let _ = w.set_position(PhysicalPosition::new((x as f64 * k) as i32, (y as f64 * k) as i32));
                let moved = Rect::new(x, y, x + rect.width(), y + rect.height());
                let mut own = self.own.lock().unwrap();
                if label == "main" {
                    own.window = Some(moved);
                } else {
                    own.pet = vec![moved];
                    *STEPPED_ASIDE.lock().unwrap() = Some(std::time::Instant::now());
                }
            }
        }
    }

    fn quit(&self) {
        self.app.exit(0);
    }
}
