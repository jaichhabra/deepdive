// No console window on Windows in release builds
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod app;
mod audio;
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
fn keep_errors(log: std::path::PathBuf) {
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
    }));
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
            keep_errors(mcp::log_path());
            app::run_mcp();
        }
        _ => {
            keep_errors(controller::home().join("deepdive.log"));
            app::run();
        }
    }
}
