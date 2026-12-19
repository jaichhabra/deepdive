// No console window on Windows in release builds
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod app;
mod audio;
mod claude_code;
mod controller;
mod doctor;
mod keys;
mod live;
mod mcp;
mod models;
mod platform;
mod shell;
mod stt;
mod voice;

/// Errors from this run only go to `log` (SPEC 18): it is emptied at start, and a crash writes what happened.
fn keep_errors(log: std::path::PathBuf, tell: bool) {
    let _ = std::fs::create_dir_all(log.parent().unwrap());
    let _ = std::fs::write(&log, "");
    let default = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        let at = chrono::Local::now().format("%Y-%m-%d %H:%M:%S");
        let text = format!("{at} {info}\n{}\n", std::backtrace::Backtrace::force_capture());
        if let Ok(mut f) = std::fs::OpenOptions::new().append(true).create(true).open(&log) {
            use std::io::Write;
            let _ = f.write_all(text.as_bytes());
        }
        default(info);
        if tell && std::thread::current().name() == Some("main") {
            crash_message(); // the app is ending: say where the details are
        }
    }));
}

fn crash_message() {
    let text = "Deepdive stopped because of an error. The details are in .deepdive/deepdive.log in your home folder.";
    #[cfg(target_os = "windows")]
    platform::windows::message_box(text, "Deepdive");
    #[cfg(target_os = "macos")]
    let _ = std::process::Command::new("osascript")
        .args(["-e", "on run argv\ndisplay alert \"Deepdive\" message (item 1 of argv)\nend run", text])
        .output();
}

fn main() {
    let arg = std::env::args().nth(1).unwrap_or_default();
    match arg.as_str() {
        "--uninstall" => {
            let _ = std::fs::remove_dir_all(controller::home());
            keys::delete_all();
            println!("Deepdive's data folder and saved keys are gone. You can delete the app now.");
        }
        "--doctor" => doctor::main(),
        "--mcp" => {
            keep_errors(mcp::log_path(), false);
            app::run_mcp();
        }
        _ => {
            keep_errors(controller::home().join("deepdive.log"), true);
            app::run();
        }
    }
}
