//! Start-up: the three windows, the page's one command, and the watcher for hotkeys and the app in front.

use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use deepdive_core::desk::Own;
use deepdive_core::store;
use serde_json::{json, Value};
use tauri::{
    AppHandle, LogicalPosition, LogicalSize, Manager, State, WebviewUrl, WebviewWindowBuilder, WindowEvent,
};

use crate::controller::{home, Answer, Controller};
use crate::platform;
use crate::shell::{screen_rect, Shell, Tauri};

const PET: (f64, f64) = (132.0, 156.0);

#[tauri::command]
async fn api(name: String, args: Vec<Value>, c: State<'_, Arc<Controller>>) -> Result<Value, String> {
    let c = c.inner().clone();
    tauri::async_runtime::spawn_blocking(move || c.call(&name, &args)).await.map_err(|e| e.to_string())?
}

/// What the desktop icon reports: tap, open, hide, talk, stop, quit, moved.
#[tauri::command]
async fn pet_event(event: String, app: AppHandle, c: State<'_, Arc<Controller>>) -> Result<(), String> {
    let c = c.inner().clone();
    tauri::async_runtime::spawn_blocking(move || match event.as_str() {
        "tap" => c.tap(),
        "open" => c.show_window(),
        "hide" => {
            c.tuck();
        }
        "talk" => {
            crate::voice::call(&c, "icon_talk", &[]);
        }
        "stop" => c.stop(),
        "quit" => {
            c.stop();
            c.shell.quit();
        }
        "moved" => save_pet_spot(&app),
        _ => {}
    })
    .await
    .map_err(|e| e.to_string())
}

/// The icon's card grows and shrinks; the icon itself stays where it is (bottom right of its window).
#[tauri::command]
fn pet_size(width: f64, height: f64, app: AppHandle) {
    let Some(w) = app.get_webview_window("pet") else { return };
    let k = w.scale_factor().unwrap_or(1.0);
    let (Ok(pos), Ok(size)) = (w.outer_position(), w.outer_size()) else { return };
    let right = pos.x as f64 / k + size.width as f64 / k;
    let bottom = pos.y as f64 / k + size.height as f64 / k;
    let _ = w.set_size(LogicalSize::new(width, height));
    let _ = w.set_position(LogicalPosition::new(right - width, bottom - height));
}

fn pet_file() -> std::path::PathBuf {
    home().join("pet.json")
}

/// Where the icon is: its bottom-right corner, in logical pixels.
fn save_pet_spot(app: &AppHandle) {
    if crate::shell::STEPPED_ASIDE.lock().unwrap().is_some_and(|t| t.elapsed() < Duration::from_secs(2)) {
        return; // it moved out of the way by itself: keep the spot the user chose
    }
    let Some(w) = app.get_webview_window("pet") else { return };
    let k = w.scale_factor().unwrap_or(1.0);
    if let (Ok(p), Ok(s)) = (w.outer_position(), w.outer_size()) {
        let spot = json!({"right": (p.x as f64 + s.width as f64) / k, "bottom": (p.y as f64 + s.height as f64) / k});
        let _ = store::keep(&pet_file(), &spot.to_string());
    }
}

fn make_windows(app: &AppHandle) -> tauri::Result<()> {
    let mac = cfg!(target_os = "macos");
    let main = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("main/index.html".into()))
        .title("Deepdive")
        .inner_size(if mac { 420.0 } else { 436.0 }, if mac { 700.0 } else { 739.0 })
        .min_inner_size(360.0, 560.0)
        .decorations(false)
        .always_on_top(true)
        .resizable(true)
        .background_color(tauri::window::Color(0xe3, 0xf2, 0xf7, 0xff))
        .visible(true);
    #[cfg(target_os = "macos")]
    let main = main.accept_first_mouse(true); // the window floats over other apps: the first click counts
    let main = main.build()?;

    let monitor = main.primary_monitor()?.or(main.current_monitor()?);
    let (sw, sh, k) = monitor
        .map(|m| (m.size().width as f64, m.size().height as f64, m.scale_factor()))
        .unwrap_or((1440.0, 900.0, 1.0));
    let (sw, sh) = (sw / k, sh / k);

    let spot: Option<Value> = store::read(&pet_file()).and_then(|t| serde_json::from_str(&t).ok());
    let (right, bottom) = spot
        .and_then(|v| Some((v["right"].as_f64()?, v["bottom"].as_f64()?)))
        .filter(|&(r, b)| r > PET.0 && b > PET.1 && r <= sw + 1.0 && b <= sh + 1.0) // off screen: back to the corner
        .unwrap_or((sw - 40.0, sh - 90.0));
    let pet = WebviewWindowBuilder::new(app, "pet", WebviewUrl::App("pet/index.html".into()))
        .title("Deepdive icon")
        .inner_size(PET.0, PET.1)
        .position(right - PET.0, bottom - PET.1)
        .decorations(false)
        .transparent(true)
        .shadow(false)
        .always_on_top(true)
        .skip_taskbar(true)
        .resizable(false)
        .focused(false)
        .visible_on_all_workspaces(true);
    #[cfg(target_os = "macos")]
    let pet = pet.accept_first_mouse(true);
    pet.build()?;

    make_overlay(app, sw, sh)
}

/// The full-screen, click-through layer that rings and arrows are drawn on (SPEC 17).
fn make_overlay(app: &AppHandle, sw: f64, sh: f64) -> tauri::Result<()> {
    let overlay = WebviewWindowBuilder::new(app, "overlay", WebviewUrl::App("overlay/index.html".into()))
        .title("Deepdive marks")
        .inner_size(sw, sh)
        .position(0.0, 0.0)
        .decorations(false)
        .transparent(true)
        .shadow(false)
        .always_on_top(true)
        .skip_taskbar(true)
        .resizable(false)
        .focused(false)
        .visible(false)
        .visible_on_all_workspaces(true)
        .build()?;
    overlay.set_ignore_cursor_events(true)?;
    Ok(())
}

/// Hotkeys, our windows' places and the app the user was last in (SPEC 8.3, 8.4, 14).
fn watch(c: Arc<Controller>, app: AppHandle, own: Arc<Mutex<Own>>) {
    let (mut esc_was, mut last_esc) = (false, Instant::now() - Duration::from_secs(5));
    let (mut a_was, mut e_was, mut space_was) = (false, false, false);
    let mut tick: u64 = 0;
    loop {
        std::thread::sleep(Duration::from_millis(30));
        tick += 1;
        if tick.is_multiple_of(10) {
            let main = app.get_webview_window("main").and_then(|w| screen_rect(&w));
            let pet = app.get_webview_window("pet").and_then(|w| screen_rect(&w));
            let mut o = own.lock().unwrap();
            o.window = main;
            o.pet = pet.into_iter().collect();
            if crate::claude_code::running() {
                let _ = store::keep(&crate::claude_code::own_file(), &json!(*o).to_string()); // for its agent server
            }
        }
        if tick.is_multiple_of(33) && !c.busy() {
            if let Some(front) = c.os.front() {
                if !c.shell.is_own_pid(front.pid) && !c.os.is_shell(front) {
                    *c.target.lock().unwrap() = Some(front);
                }
            }
        }
        let esc = c.os.key_down("esc");
        if esc && !esc_was {
            if last_esc.elapsed() < Duration::from_secs(1) {
                c.stop(); // Esc twice, from any app
            }
            last_esc = Instant::now();
        }
        esc_was = esc;
        let held = |k: &str| c.os.key_down("ctrl") && c.os.key_down("alt") && c.os.key_down(k);
        let (a, e) = (held("a"), held("e"));
        if a && !a_was && c.waiting_for_approval() {
            c.answer(Answer::Once); // Ctrl+Alt+A (Control+Option+A) allows, from any app
        }
        if e && !e_was && crate::voice::in_call(&c) {
            crate::voice::call(&c, "live_end", &[]);
        }
        (a_was, e_was) = (a, e);
        // Hold Ctrl+Shift+Space in any app to talk; let go to send (SPEC 10.1).
        let space = c.os.key_down("ctrl") && c.os.key_down("shift") && c.os.key_down("space");
        if space && !space_was {
            crate::voice::talk_start(&c, false, false);
        } else if !space && space_was && crate::voice::listening(&c) {
            crate::voice::talk_stop(&c, false);
        }
        space_was = space;
    }
}

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(c) = app.try_state::<Arc<Controller>>() {
                c.show_window(); // only one copy runs; starting it again brings it forward
            }
        }))
        .invoke_handler(tauri::generate_handler![api, pet_event, pet_size])
        .setup(|app| {
            let handle = app.handle().clone();
            let own: Arc<Mutex<Own>> = Arc::default();
            let shell = Arc::new(Tauri { app: handle.clone(), own: own.clone() });
            let os = platform::get();
            let c = Controller::new(shell.clone(), os.clone(), home());
            {
                let mut desk = c.desk.lock().unwrap();
                desk.own = own.clone();
                let (way, os2) = (shell.clone(), os.clone());
                desk.make_way = Some(Box::new(move |points| {
                    use deepdive_core::desk::Platform;
                    way.make_way(points, os2.screen_size())
                }));
            }
            app.manage(c.clone());
            make_windows(&handle)?;
            let buddy = c.s().buddy;
            let h2 = handle.clone();
            std::thread::spawn(move || {
                std::thread::sleep(Duration::from_millis(800)); // the icon's page is listening by then
                let _ = tauri::Emitter::emit_to(&h2, "pet", "pet", json!({"buddy": buddy}));
            });
            let (c2, h3) = (c.clone(), handle.clone());
            std::thread::spawn(move || watch(c2, h3, own));
            crate::voice::wake_sync(&c);
            Ok(())
        })
        .on_window_event(|window, event| {
            if window.label() != "main" {
                return;
            }
            if let WindowEvent::CloseRequested { api, .. } = event {
                let c = window.state::<Arc<Controller>>();
                if c.tuck() {
                    api.prevent_close(); // the icon stays on the desktop; click it to come back
                } else {
                    c.stop();
                    window.app_handle().exit(0);
                }
            }
        })
        .run(context())
        .expect("Deepdive could not start");
}

/// The app's config and pages, built in once (the macro may only be used one time).
fn context() -> tauri::Context<tauri::Wry> {
    tauri::generate_context!()
}

/// `--mcp`: no window and no Dock icon, only the overlay for `point`; the server reads stdin until it closes.
pub fn run_mcp() {
    tauri::Builder::default()
        .setup(|app| {
            #[cfg(target_os = "macos")]
            app.set_activation_policy(tauri::ActivationPolicy::Accessory);
            let handle = app.handle().clone();
            let (sw, sh) = app
                .primary_monitor()?
                .map(|m| (m.size().width as f64 / m.scale_factor(), m.size().height as f64 / m.scale_factor()))
                .unwrap_or((1440.0, 900.0));
            make_overlay(&handle, sw, sh)?;
            std::thread::spawn(move || {
                let os = platform::get();
                let desk = deepdive_core::desk::Desk::new(os.clone());
                if let Some(file) = std::env::var_os(crate::claude_code::OWN_ENV) {
                    // Started by the app for Claude Code: its windows are on the screen too, and stay out of the pictures.
                    let own = desk.own.clone();
                    std::thread::spawn(move || loop {
                        let found = store::read(file.as_ref()).and_then(|t| serde_json::from_str::<Own>(&t).ok());
                        *own.lock().unwrap() = found.unwrap_or_default();
                        std::thread::sleep(Duration::from_millis(200));
                    });
                }
                let settings = || deepdive_core::settings::Settings::load(&home().join("settings.json"));
                let h = handle.clone();
                let pointer: crate::mcp::Pointer = Box::new(move |x, y, label| {
                    if let Some(w) = h.get_webview_window("overlay") {
                        let _ = w.show();
                        let _ = w.set_ignore_cursor_events(true);
                    }
                    let _ = tauri::Emitter::emit_to(&h, "overlay", "overlay", json!({"shape": "ring", "at": [x, y], "label": label}));
                });
                let h2 = handle.clone();
                let hide: crate::mcp::Hide = Arc::new(move || {
                    let _ = tauri::Emitter::emit_to(&h2, "overlay", "overlay", json!({"hide": true}));
                });
                let marks = crate::mcp::Marks::new(pointer, hide);
                let mut server = crate::mcp::Server::new(desk, Box::new(settings), Box::new(crate::mcp::ask_user), Some(marks));
                let (halted, stop, p) = (server.halted.clone(), server.stop.clone(), os.clone());
                std::thread::spawn(move || crate::mcp::watch_esc(p, halted, stop));
                server.serve(std::io::stdin().lock(), std::io::stdout());
                handle.exit(0);
            });
            Ok(())
        })
        .run(context())
        .expect("Deepdive's MCP server could not start");
}
