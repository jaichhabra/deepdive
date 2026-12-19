// No console window on Windows in release builds
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod models;
mod platform;

fn main() {
    let _ = platform::get();
}
