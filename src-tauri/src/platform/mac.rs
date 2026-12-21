//! macOS: CoreGraphics for pictures and input, Accessibility (AX) for named elements, AppKit for apps (SPEC 14).

use std::collections::HashMap;
use std::ffi::c_void;
use std::process::Command as Proc;
use std::ptr::NonNull;
use std::sync::Mutex;
use std::thread::sleep;
use std::time::{Duration, Instant};

use deepdive_core::agent::ActError;
use deepdive_core::desk::{best_app, Platform};
use deepdive_core::element::{clean_name, Element, Rect, WinId, WinInfo, ELEMENT_LIMIT};
use image::RgbImage;
use objc2_av_foundation::{AVAuthorizationStatus, AVCaptureDevice, AVMediaTypeAudio};
use objc2_app_kit::{NSApplicationActivationOptions, NSRunningApplication, NSWorkspace};
use objc2_application_services::{AXError, AXIsProcessTrusted, AXIsProcessTrustedWithOptions, AXUIElement, AXValue, AXValueType};
use objc2_core_foundation::{
    CFArray, CFBoolean, CFDictionary, CFNumber, CFNumberType, CFRetained, CFString, CFType, CGPoint, CGRect, CGSize,
};
#[allow(deprecated)] // CGWindowListCreateImage: the fallback before macOS 14, or if ScreenCaptureKit fails
use objc2_core_graphics::{
    CGDataProvider, CGDisplayBounds, CGEvent, CGEventField, CGEventFlags, CGEventSource, CGEventSourceStateID,
    CGEventTapLocation, CGEventType, CGImage, CGMainDisplayID, CGMouseButton, CGPreflightListenEventAccess,
    CGPreflightScreenCaptureAccess, CGRectMakeWithDictionaryRepresentation, CGRequestListenEventAccess,
    CGRequestScreenCaptureAccess, CGScrollEventUnit, CGWindowImageOption, CGWindowListCopyWindowInfo,
    CGWindowListCreateImage, CGWindowListOption,
};

use super::Permissions;

/// Virtual key codes of a US layout; letters typed as text go through Unicode instead.
fn key_code(name: &str) -> Option<u16> {
    let letters = "asdfhgzxcv";
    if let Some(i) = letters.find(name).filter(|_| name.len() == 1) {
        return Some(i as u16);
    }
    Some(match name {
        "b" => 11, "q" => 12, "w" => 13, "e" => 14, "r" => 15, "y" => 16, "t" => 17, "1" => 18, "2" => 19,
        "3" => 20, "4" => 21, "6" => 22, "5" => 23, "=" | "plus" => 24, "9" => 25, "7" => 26, "-" => 27,
        "8" => 28, "0" => 29, "o" => 31, "u" => 32, "i" => 34, "p" => 35, "enter" | "return" => 36,
        "l" => 37, "j" => 38, "k" => 40, "," => 43, "/" => 44, "n" => 45, "m" => 46, "." => 47, "tab" => 48,
        "space" => 49, "backspace" => 51, "esc" | "escape" => 53, "cmd" | "win" | "command" => 55, "shift" => 56,
        "alt" | "option" => 58, "ctrl" | "control" => 59, "home" => 115, "pageup" => 116, "delete" | "del" => 117,
        "end" => 119, "pagedown" => 121, "left" => 123, "right" => 124, "down" => 125, "up" => 126,
        "f1" => 122, "f2" => 120, "f3" => 99, "f4" => 118, "f5" => 96, "f6" => 97, "f7" => 98, "f8" => 100,
        "f9" => 101, "f10" => 109, "f11" => 103, "f12" => 111,
        _ => return None,
    })
}

fn modifier(code: u16) -> CGEventFlags {
    match code {
        55 => CGEventFlags::MaskCommand,
        56 => CGEventFlags::MaskShift,
        58 => CGEventFlags::MaskAlternate,
        59 => CGEventFlags::MaskControl,
        _ => CGEventFlags(0),
    }
}

/// An AX reference that is only ever used behind the platform's lock.
struct Ax(CFRetained<AXUIElement>);
unsafe impl Send for Ax {}

pub struct Mac {
    refs: Mutex<HashMap<u64, Ax>>,
    next: Mutex<u64>,
}

// ---- Core Foundation helpers

fn dict_get(d: &CFDictionary, key: &str) -> *const c_void {
    let key = CFString::from_str(key);
    unsafe { d.value((&*key as *const CFString).cast()) }
}

fn dict_i64(d: &CFDictionary, key: &str) -> Option<i64> {
    let v = dict_get(d, key) as *const CFNumber;
    if v.is_null() {
        return None;
    }
    let mut out: i64 = 0;
    unsafe { (*v).value(CFNumberType::SInt64Type, (&mut out as *mut i64).cast()) }.then_some(out)
}

fn dict_f64(d: &CFDictionary, key: &str) -> Option<f64> {
    let v = dict_get(d, key) as *const CFNumber;
    if v.is_null() {
        return None;
    }
    let mut out: f64 = 0.0;
    unsafe { (*v).value(CFNumberType::Float64Type, (&mut out as *mut f64).cast()) }.then_some(out)
}

fn dict_string(d: &CFDictionary, key: &str) -> String {
    let v = dict_get(d, key) as *const CFString;
    if v.is_null() {
        String::new()
    } else {
        unsafe { (*v).to_string() }
    }
}

fn dict_rect(d: &CFDictionary, key: &str) -> Option<CGRect> {
    let v = dict_get(d, key) as *const CFDictionary;
    if v.is_null() {
        return None;
    }
    let mut r = CGRect::default();
    unsafe { CGRectMakeWithDictionaryRepresentation(Some(&*v), &mut r) }.then_some(r)
}

fn to_rgb(image: &CGImage) -> Result<RgbImage, String> {
    let (w, h) = (CGImage::width(Some(image)), CGImage::height(Some(image)));
    let row = CGImage::bytes_per_row(Some(image));
    let provider = CGImage::data_provider(Some(image)).ok_or("macOS gave no picture.")?;
    let data = CGDataProvider::data(Some(&provider)).ok_or("macOS gave no picture.")?.to_vec();
    if w == 0 || h == 0 || row < w * 4 {
        return Err("macOS gave an empty picture. Is Screen Recording allowed?".into());
    }
    let mut out = Vec::with_capacity(w * h * 3);
    for line in data.chunks_exact(row).take(h) {
        for px in line[..w * 4].as_chunks::<4>().0 {
            out.extend_from_slice(&[px[2], px[1], px[0]]); // BGRA
        }
    }
    RgbImage::from_raw(w as u32, h as u32, out).ok_or_else(|| "The picture had the wrong size.".into())
}

fn post(e: Option<CFRetained<CGEvent>>) -> Result<(), ActError> {
    let e = e.ok_or_else(|| ActError::Failed("macOS could not create the input event.".into()))?;
    CGEvent::post(CGEventTapLocation::HIDEventTap, Some(&e));
    sleep(Duration::from_millis(10));
    Ok(())
}

fn mouse(kind: CGEventType, x: f64, y: f64, button: CGMouseButton, clicks: i64) -> Result<(), ActError> {
    let e = CGEvent::new_mouse_event(None, kind, CGPoint::new(x, y), button);
    if let Some(e) = &e {
        CGEvent::set_integer_value_field(Some(e), CGEventField::MouseEventClickState, clicks);
    }
    post(e)
}

// ---- Accessibility helpers

fn ax_get(el: &AXUIElement, name: &str) -> Option<CFRetained<CFType>> {
    let attr = CFString::from_str(name);
    let mut out: *const CFType = std::ptr::null();
    let err = unsafe { el.copy_attribute_value(&attr, NonNull::from(&mut out)) };
    if err != AXError::Success || out.is_null() {
        return None;
    }
    Some(unsafe { CFRetained::from_raw(NonNull::new_unchecked(out as *mut CFType)) })
}

fn ax_string(el: &AXUIElement, name: &str) -> String {
    ax_get(el, name).and_then(|v| v.downcast_ref::<CFString>().map(|s| s.to_string())).unwrap_or_default()
}

fn ax_bool(el: &AXUIElement, name: &str) -> Option<bool> {
    ax_get(el, name).and_then(|v| v.downcast_ref::<CFBoolean>().map(|b| b.value()))
}

fn ax_rect(el: &AXUIElement) -> Option<Rect> {
    let (p, s) = (ax_get(el, "AXPosition")?, ax_get(el, "AXSize")?);
    let (p, s) = (p.downcast_ref::<AXValue>()?, s.downcast_ref::<AXValue>()?);
    let mut point = CGPoint::ZERO;
    let mut size = CGSize::ZERO;
    unsafe {
        if !p.value(AXValueType::CGPoint, NonNull::from(&mut point).cast()) || !s.value(AXValueType::CGSize, NonNull::from(&mut size).cast()) {
            return None;
        }
    }
    Some(Rect::new(point.x as i32, point.y as i32, (point.x + size.width) as i32, (point.y + size.height) as i32))
}

fn ax_name(el: &AXUIElement) -> String {
    let title = ax_string(el, "AXTitle");
    let name = if title.trim().is_empty() { ax_string(el, "AXDescription") } else { title };
    clean_name(&name)
}

fn ax_children(el: &AXUIElement) -> Vec<CFRetained<AXUIElement>> {
    let Some(v) = ax_get(el, "AXChildren") else { return vec![] };
    let Some(list) = v.downcast_ref::<CFArray>() else { return vec![] };
    (0..list.count())
        .filter_map(|i| {
            let p = unsafe { list.value_at_index(i) } as *mut AXUIElement;
            NonNull::new(p).map(|p| unsafe { CFRetained::retain(p) })
        })
        .collect()
}

fn ax_role(role: &str) -> Option<&'static str> {
    Some(match role {
        "AXButton" | "AXMenuButton" | "AXDisclosureTriangle" => "button",
        "AXCheckBox" => "checkbox",
        "AXPopUpButton" => "dropdown",
        "AXTextField" | "AXComboBox" | "AXSearchField" => "field",
        "AXTextArea" => "document",
        "AXLink" => "link",
        "AXMenuItem" => "menu item",
        "AXRadioButton" => "option",
        "AXSlider" => "slider",
        "AXTab" => "tab",
        "AXRow" => "row",
        "AXCell" => "item",
        _ => return None,
    })
}

fn app_root(pid: i64) -> CFRetained<AXUIElement> {
    let app = unsafe { AXUIElement::new_application(pid as i32) };
    unsafe { app.set_messaging_timeout(2.0) }; // a frozen app must not freeze us
    for name in ["AXFocusedWindow", "AXMainWindow"] {
        if let Some(w) = ax_get(&app, name) {
            if let Ok(w) = w.downcast::<AXUIElement>() {
                return w;
            }
        }
    }
    app
}

/// Breadth first through a window's elements, for at most two seconds.
fn walk(root: CFRetained<AXUIElement>, mut each: impl FnMut(&CFRetained<AXUIElement>) -> bool) {
    let end = Instant::now() + Duration::from_secs(2);
    let mut queue = std::collections::VecDeque::from([root]);
    while let Some(el) = queue.pop_front() {
        if Instant::now() > end || !each(&el) {
            return;
        }
        queue.extend(ax_children(&el));
    }
}

fn apps() -> Vec<(String, String)> {
    let mut found = vec![];
    let home = dirs::home_dir().map(|h| h.join("Applications"));
    let dirs = ["/Applications", "/Applications/Utilities", "/System/Applications", "/System/Applications/Utilities"]
        .iter()
        .map(std::path::PathBuf::from)
        .chain(home);
    for dir in dirs {
        for entry in std::fs::read_dir(dir).into_iter().flatten().flatten() {
            let path = entry.path();
            if path.extension().is_some_and(|e| e == "app") {
                let name = path.file_stem().unwrap_or_default().to_string_lossy().to_string();
                found.push((name, path.to_string_lossy().to_string()));
            }
        }
    }
    found
}

impl Mac {
    pub fn new() -> Self {
        Mac { refs: Mutex::default(), next: Mutex::new(1) }
    }

    fn keep(&self, el: CFRetained<AXUIElement>) -> u64 {
        let mut n = self.next.lock().unwrap();
        *n += 1;
        self.refs.lock().unwrap().insert(*n, Ax(el));
        *n
    }

    fn with_ref<T>(&self, el: &Element, f: impl FnOnce(&AXUIElement) -> T) -> Option<T> {
        self.refs.lock().unwrap().get(&el.handle).map(|a| f(&a.0))
    }

    fn front_pid(&self) -> Option<i64> {
        let app = NSWorkspace::sharedWorkspace().frontmostApplication()?;
        Some(app.processIdentifier() as i64)
    }
}

impl Platform for Mac {
    fn mac(&self) -> bool {
        true
    }

    fn screen_size(&self) -> (i32, i32) {
        let b = CGDisplayBounds(CGMainDisplayID());
        (b.size.width as i32, b.size.height as i32)
    }

    fn windows(&self) -> Result<Vec<WinInfo>, String> {
        let list = CGWindowListCopyWindowInfo(CGWindowListOption::OptionOnScreenOnly | CGWindowListOption::ExcludeDesktopElements, 0)
            .ok_or("no window list")?; // fail closed: no list, no screenshot
        let mut out = vec![];
        for i in 0..list.count() {
            let d = unsafe { list.value_at_index(i) } as *const CFDictionary;
            if d.is_null() {
                continue;
            }
            let d = unsafe { &*d };
            if dict_i64(d, "kCGWindowLayer").unwrap_or(0) > 25 || dict_f64(d, "kCGWindowAlpha").unwrap_or(1.0) == 0.0 {
                continue; // the menu bar and other system layers
            }
            let Some(b) = dict_rect(d, "kCGWindowBounds") else { continue };
            let (x, y) = (b.origin.x as i32, b.origin.y as i32);
            out.push(WinInfo {
                title: dict_string(d, "kCGWindowName"),
                app: dict_string(d, "kCGWindowOwnerName"),
                rect: Rect::new(x, y, x + b.size.width as i32, y + b.size.height as i32),
                id: WinId { pid: dict_i64(d, "kCGWindowOwnerPID").unwrap_or(0), num: dict_i64(d, "kCGWindowNumber").unwrap_or(0) },
            });
        }
        Ok(out)
    }

    #[allow(deprecated)]
    fn grab_screen(&self) -> Result<RgbImage, String> {
        if super::sck::available() {
            if let Ok(image) = super::sck::screen() {
                return to_rgb(&image);
            }
        }
        let bounds = CGDisplayBounds(CGMainDisplayID());
        let image = CGWindowListCreateImage(bounds, CGWindowListOption::OptionOnScreenOnly, 0, CGWindowImageOption::Default)
            .ok_or("macOS would not give a picture of the screen. Is Screen Recording allowed?")?;
        to_rgb(&image)
    }

    #[allow(deprecated)]
    fn window_image(&self, w: &WinInfo) -> Result<RgbImage, String> {
        if super::sck::available() {
            if let Ok(image) = super::sck::window(w.id.num as u32) {
                return to_rgb(&image);
            }
        }
        let null = CGRect::new(CGPoint::new(f64::INFINITY, f64::INFINITY), CGSize::ZERO);
        let image = CGWindowListCreateImage(
            null,
            CGWindowListOption::OptionIncludingWindow,
            w.id.num as u32,
            CGWindowImageOption::BoundsIgnoreFraming,
        )
        .ok_or_else(|| format!("{} would not let me take its picture.", w.app))?;
        to_rgb(&image)
    }

    fn front(&self) -> Option<WinId> {
        let pid = self.front_pid()?;
        let first = self.windows().ok()?.into_iter().find(|w| w.id.pid == pid).map(|w| w.id);
        Some(first.unwrap_or(WinId { pid, num: 0 }))
    }

    fn focus(&self, w: WinId) {
        if w.pid <= 0 {
            return;
        }
        if let Some(app) = NSRunningApplication::runningApplicationWithProcessIdentifier(w.pid as i32) {
            #[allow(deprecated)]
            app.activateWithOptions(NSApplicationActivationOptions::ActivateAllWindows);
            sleep(Duration::from_millis(200));
        }
    }

    fn pointer(&self) -> (i32, i32) {
        let e = CGEvent::new(None);
        let p = CGEvent::location(e.as_deref());
        (p.x.round() as i32, p.y.round() as i32)
    }

    fn click(&self, x: i32, y: i32, right: bool, double: bool) -> Result<(), ActError> {
        let (x, y) = (x as f64, y as f64);
        mouse(CGEventType::MouseMoved, x, y, CGMouseButton::Left, 0)?;
        let (down, up, button) = if right {
            (CGEventType::RightMouseDown, CGEventType::RightMouseUp, CGMouseButton::Right)
        } else {
            (CGEventType::LeftMouseDown, CGEventType::LeftMouseUp, CGMouseButton::Left)
        };
        for n in 1..=(if double { 2 } else { 1 }) {
            mouse(down, x, y, button, n)?;
            mouse(up, x, y, button, n)?;
        }
        Ok(())
    }

    fn drag(&self, from: (i32, i32), to: (i32, i32)) -> Result<(), ActError> {
        let (fx, fy, tx, ty) = (from.0 as f64, from.1 as f64, to.0 as f64, to.1 as f64);
        mouse(CGEventType::MouseMoved, fx, fy, CGMouseButton::Left, 0)?;
        mouse(CGEventType::LeftMouseDown, fx, fy, CGMouseButton::Left, 1)?;
        let (mut x, mut y) = (fx, fy);
        for i in 1..=10 {
            x = fx + (tx - fx) * i as f64 / 10.0;
            y = fy + (ty - fy) * i as f64 / 10.0;
            if let Err(e) = mouse(CGEventType::LeftMouseDragged, x, y, CGMouseButton::Left, 1) {
                let _ = mouse(CGEventType::LeftMouseUp, x, y, CGMouseButton::Left, 1);
                return Err(e);
            }
            sleep(Duration::from_millis(15));
        }
        mouse(CGEventType::LeftMouseUp, x, y, CGMouseButton::Left, 1)
    }

    fn scroll(&self, x: i32, y: i32, notches: i64) -> Result<(), ActError> {
        mouse(CGEventType::MouseMoved, x as f64, y as f64, CGMouseButton::Left, 0)?;
        post(CGEvent::new_scroll_wheel_event2(None, CGScrollEventUnit::Line, 1, (-3 * notches) as i32, 0, 0))
    }

    fn type_text(&self, text: &str) -> Result<(), ActError> {
        for ch in text.chars() {
            if ch == '\n' {
                self.press(&["enter".to_string()])?;
                continue;
            }
            let mut units = [0u16; 2];
            let units = ch.encode_utf16(&mut units);
            for down in [true, false] {
                let e = CGEvent::new_keyboard_event(None, 0, down)
                    .ok_or_else(|| ActError::Failed("macOS could not create the input event.".into()))?;
                unsafe { CGEvent::keyboard_set_unicode_string(Some(&e), units.len() as _, units.as_ptr()) };
                CGEvent::set_flags(Some(&e), CGEventFlags(0));
                post(Some(e))?;
            }
        }
        Ok(())
    }

    fn press(&self, keys: &[String]) -> Result<(), ActError> {
        let codes: Vec<u16> = keys
            .iter()
            .map(|k| key_code(k).ok_or_else(|| ActError::Missed(format!("Unknown key: {k}"))))
            .collect::<Result<_, _>>()?;
        let mut flags = CGEventFlags(0);
        let mut held = vec![];
        let send = |code: u16, down: bool, flags: CGEventFlags| -> Result<(), ActError> {
            let e = CGEvent::new_keyboard_event(None, code, down);
            if let Some(e) = &e {
                CGEvent::set_flags(Some(e), flags);
            }
            post(e)
        };
        let mut result = Ok(());
        for code in codes {
            flags = CGEventFlags(flags.0 | modifier(code).0);
            if let Err(e) = send(code, true, flags) {
                result = Err(e);
                break;
            }
            held.push(code);
        }
        for code in held.into_iter().rev() {
            flags = CGEventFlags(flags.0 & !modifier(code).0);
            let _ = send(code, false, flags);
        }
        result
    }

    fn open_url(&self, url: &str, browser: &str) {
        if let Some((_, _, app)) = super::browser(browser) {
            if Proc::new("open").args(["-a", app, url]).output().is_ok_and(|o| o.status.success()) {
                return;
            }
        }
        let _ = Proc::new("open").arg(url).output(); // not installed: the default browser still gets it
    }

    fn launch(&self, name: &str) -> Result<(), ActError> {
        let all = apps();
        let Some((_, path)) = best_app(name, &all) else {
            return Err(ActError::Missed(format!("I could not find an app called {name}.")));
        };
        match Proc::new("open").arg(path).output() {
            Ok(o) if o.status.success() => Ok(()),
            _ => Err(ActError::Missed(format!("I could not open {name}."))),
        }
    }

    fn elements(&self, w: &WinInfo) -> Result<Vec<Element>, String> {
        self.refs.lock().unwrap().clear();
        let mut out = vec![];
        walk(app_root(w.id.pid), |el| {
            let role = ax_string(el, "AXRole");
            let Some(kind) = ax_role(&role) else { return true };
            if ax_string(el, "AXSubrole") == "AXSecureTextField" || ax_bool(el, "AXEnabled") == Some(false) {
                return true; // never password fields
            }
            let Some(rect) = ax_rect(el) else { return true };
            let name = ax_name(el);
            if rect.width() < 4 || (name.is_empty() && !matches!(kind, "field" | "document" | "dropdown")) {
                return true;
            }
            let has_text = !ax_string(el, "AXValue").trim().is_empty();
            let handle = self.keep(el.clone());
            out.push(Element { role: kind.into(), name, rect, window: w.id, has_text, handle, at: (0, 0) });
            out.len() < ELEMENT_LIMIT
        });
        Ok(out)
    }

    fn element_rect(&self, el: &Element) -> Result<Rect, ActError> {
        let gone = || ActError::Missed(format!("{el} changed or went away, so I left it alone."));
        self.with_ref(el, |r| (ax_rect(r), ax_name(r))).and_then(|(rect, name)| rect.filter(|_| name == el.name)).ok_or_else(gone)
    }

    fn ax_press(&self, el: &Element) -> bool {
        self.with_ref(el, |r| unsafe { r.perform_action(&CFString::from_str("AXPress")) } == AXError::Success).unwrap_or(false)
    }

    fn ax_fill(&self, el: &Element, text: &str) -> bool {
        self.with_ref(el, |r| {
            let value = CFString::from_str(text);
            unsafe { r.set_attribute_value(&CFString::from_str("AXValue"), &value) == AXError::Success }
        })
        .unwrap_or(false)
    }

    fn ax_scroll(&self, w: WinId, notches: i64) -> bool {
        let mut done = false;
        walk(app_root(w.pid), |el| {
            if ax_string(el, "AXRole") == "AXScrollArea" {
                let action = if notches > 0 { "AXScrollDownByPage" } else { "AXScrollUpByPage" };
                done = unsafe { el.perform_action(&CFString::from_str(action)) } == AXError::Success;
                return false;
            }
            true
        });
        done
    }

    fn name_at(&self, x: i32, y: i32) -> String {
        let system = unsafe { AXUIElement::new_system_wide() };
        unsafe { system.set_messaging_timeout(2.0) };
        let mut out: *const AXUIElement = std::ptr::null();
        let err = unsafe { system.copy_element_at_position(x as f32, y as f32, NonNull::from(&mut out)) };
        if err != AXError::Success || out.is_null() {
            return String::new();
        }
        let el = unsafe { CFRetained::from_raw(NonNull::new_unchecked(out as *mut AXUIElement)) };
        ax_name(&el)
    }

    fn is_shell(&self, w: WinId) -> bool {
        // Finder's desktop and the Dock are the shell
        self.windows().unwrap_or_default().iter().any(|x| x.id.pid == w.pid && (x.app == "Dock" || (x.app == "Finder" && x.title.is_empty())))
    }

    fn key_down(&self, name: &str) -> bool {
        let state = CGEventSourceStateID::CombinedSessionState;
        if name == "mouse" {
            return CGEventSource::button_state(state, CGMouseButton::Left);
        }
        key_code(name).is_some_and(|code| CGEventSource::key_state(state, code))
    }
}

fn mic_status() -> AVAuthorizationStatus {
    match unsafe { AVMediaTypeAudio } {
        Some(audio) => unsafe { AVCaptureDevice::authorizationStatusForMediaType(audio) },
        None => AVAuthorizationStatus::Denied,
    }
}

const PANES: [(&str, &str); 4] = [
    ("Screen Recording", "Privacy_ScreenCapture"),
    ("Accessibility", "Privacy_Accessibility"),
    ("Input Monitoring", "Privacy_ListenEvent"),
    ("Microphone", "Privacy_Microphone"),
];

impl Permissions for Mac {
    fn missing(&self) -> Vec<String> {
        let mut out = vec![];
        if !CGPreflightScreenCaptureAccess() {
            out.push("Screen Recording".to_string());
        }
        if !unsafe { AXIsProcessTrusted() } {
            out.push("Accessibility".to_string());
        }
        if !CGPreflightListenEventAccess() {
            out.push("Input Monitoring".to_string());
        }
        if mic_status() != AVAuthorizationStatus::Authorized {
            out.push("Microphone".to_string());
        }
        out
    }

    /// Put Deepdive on the permission's list (macOS shows its own prompt the first time), then open that page of
    /// System Settings, where it is switched on.
    fn request(&self, name: &str) {
        let Some((_, pane)) = PANES.iter().find(|p| p.0 == name) else { return };
        match name {
            "Screen Recording" => {
                CGRequestScreenCaptureAccess();
            }
            "Input Monitoring" => {
                CGRequestListenEventAccess();
            }
            "Accessibility" => unsafe {
                let key = objc2_application_services::kAXTrustedCheckOptionPrompt;
                let options = CFDictionary::<CFString, CFBoolean>::from_slices(&[key], &[CFBoolean::new(true)]);
                AXIsProcessTrustedWithOptions(Some(options.as_opaque()));
            },
            "Microphone" if mic_status() == AVAuthorizationStatus::NotDetermined => {
                // opening the microphone once is what makes macOS ask
                let rec = crate::audio::Recorder::default();
                if rec.start(None).is_ok() {
                    std::thread::sleep(std::time::Duration::from_millis(300));
                    rec.stop();
                }
                return;
            }
            _ => {}
        }
        if self.missing().iter().any(|m| m == name) || name == "Microphone" {
            let _ = Proc::new("open").arg(format!("x-apple.systempreferences:com.apple.preference.security?{pane}")).spawn();
        }
    }
}
