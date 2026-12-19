//! The OS behind one interface (SPEC 2, 14). Everything that decides privacy and scope is in deepdive_core::desk.

use std::sync::Arc;

use deepdive_core::desk::Platform;

#[cfg(target_os = "macos")]
pub mod mac;
#[cfg(target_os = "macos")]
mod sck;
#[cfg(target_os = "windows")]
pub mod windows;

/// Permissions macOS asks for; empty elsewhere.
pub trait Permissions {
    fn missing(&self) -> Vec<String>;
    fn request(&self, name: &str);
}

pub trait Os: Platform + Permissions {}
impl<T: Platform + Permissions> Os for T {}

#[cfg(target_os = "macos")]
pub fn get() -> Arc<mac::Mac> {
    Arc::new(mac::Mac::new())
}

#[cfg(target_os = "windows")]
pub fn get() -> Arc<windows::Win> {
    Arc::new(windows::Win::new())
}

/// The browsers `open` can name: (key, Windows exe, macOS app).
pub const BROWSERS: [(&str, &str, &str); 7] = [
    ("chrome", "chrome.exe", "Google Chrome"),
    ("edge", "msedge.exe", "Microsoft Edge"),
    ("firefox", "firefox.exe", "Firefox"),
    ("brave", "brave.exe", "Brave Browser"),
    ("opera", "opera.exe", "Opera"),
    ("safari", "", "Safari"),
    ("arc", "", "Arc"),
];

pub fn browser(name: &str) -> Option<(&'static str, &'static str, &'static str)> {
    let name = name.to_lowercase();
    BROWSERS.iter().find(|b| name.contains(b.0)).copied()
}
