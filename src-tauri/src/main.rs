// No console window on Windows in release builds
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod app;
mod audio;
mod controller;
mod keys;
mod live;
mod models;
mod platform;
mod shell;
mod stt;
mod voice;

fn main() {
    let arg = std::env::args().nth(1).unwrap_or_default();
    match arg.as_str() {
        "--uninstall" => {
            let _ = std::fs::remove_dir_all(controller::home());
            keys::delete_all();
            println!("Deepdive's data folder and saved keys are gone. You can delete the app now.");
        }
        "--doctor" | "--mcp" => {
            eprintln!("{arg} comes in a later build of the Tauri version.");
            std::process::exit(2);
        }
        _ => app::run(),
    }
}
