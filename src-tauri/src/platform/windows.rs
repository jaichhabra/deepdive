//! Windows (SPEC 14): EnumWindows, GDI / PrintWindow capture, SendInput, UI Automation, the Start menu's apps.
//! Coordinates are physical pixels; the app is per-monitor DPI aware.

use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::Mutex;
use std::thread::sleep;
use std::time::Duration;

use deepdive_core::agent::ActError;
use deepdive_core::desk::{best_app, Platform};
use deepdive_core::element::{clean_name, Element, Rect, WinId, WinInfo, ELEMENT_LIMIT};
use image::RgbImage;
use windows::core::{BOOL, BSTR, PCWSTR, PWSTR};
use windows::Win32::Foundation::{CloseHandle, HWND, LPARAM, POINT, RECT};
use windows::Win32::Graphics::Dwm::{DwmGetWindowAttribute, DWMWA_CLOAKED, DWMWA_EXTENDED_FRAME_BOUNDS};
use windows::Win32::Graphics::Gdi::{
    BitBlt, CreateCompatibleBitmap, CreateCompatibleDC, DeleteDC, DeleteObject, GetDC, GetDIBits, ReleaseDC, SelectObject,
    BITMAPINFO, BITMAPINFOHEADER, BI_RGB, CAPTUREBLT, DIB_RGB_COLORS, HDC, SRCCOPY,
};
use windows::Win32::Storage::Xps::{PrintWindow, PRINT_WINDOW_FLAGS};
use windows::Win32::System::Com::{CoCreateInstance, CoInitializeEx, CLSCTX_INPROC_SERVER, COINIT_MULTITHREADED};
use windows::Win32::System::Threading::{
    OpenProcess, QueryFullProcessImageNameW, PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION,
};
use windows::Win32::UI::Accessibility::*;
use windows::Win32::UI::Input::KeyboardAndMouse::*;
use windows::Win32::UI::Shell::ShellExecuteW;
use windows::Win32::UI::WindowsAndMessaging::*;

use super::Permissions;

/// A UI Automation element. COM objects from the multithreaded apartment may be used from any thread.
struct Uia(IUIAutomationElement);
unsafe impl Send for Uia {}

pub struct Win {
    refs: Mutex<HashMap<u64, Uia>>,
    next: Mutex<u64>,
}

thread_local! {
    static AUTOMATION: Option<IUIAutomation> = unsafe {
        let _ = CoInitializeEx(None, COINIT_MULTITHREADED);
        CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER).ok()
    };
}

fn automation() -> Option<IUIAutomation> {
    AUTOMATION.with(|a| a.clone())
}

fn hwnd(w: WinId) -> HWND {
    HWND(w.num as isize as *mut _)
}

fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

fn window_text(h: HWND) -> String {
    let mut buf = [0u16; 512];
    let n = unsafe { GetWindowTextW(h, &mut buf) };
    String::from_utf16_lossy(&buf[..n.max(0) as usize])
}

fn class_name(h: HWND) -> String {
    let mut buf = [0u16; 256];
    let n = unsafe { GetClassNameW(h, &mut buf) };
    String::from_utf16_lossy(&buf[..n.max(0) as usize])
}

fn process_name(pid: u32) -> String {
    unsafe {
        let Ok(p) = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid) else { return String::new() };
        let mut buf = [0u16; 1024];
        let mut len = buf.len() as u32;
        let ok = QueryFullProcessImageNameW(p, PROCESS_NAME_WIN32, PWSTR(buf.as_mut_ptr()), &mut len).is_ok();
        let _ = CloseHandle(p);
        if !ok {
            return String::new();
        }
        let path = PathBuf::from(String::from_utf16_lossy(&buf[..len as usize]));
        path.file_stem().map(|s| s.to_string_lossy().to_string()).unwrap_or_default()
    }
}

/// The window's visible frame (without the invisible resize border).
fn frame(h: HWND) -> Option<Rect> {
    let mut r = RECT::default();
    let ok = unsafe {
        DwmGetWindowAttribute(h, DWMWA_EXTENDED_FRAME_BOUNDS, &mut r as *mut _ as *mut _, std::mem::size_of::<RECT>() as u32).is_ok()
    } || unsafe { GetWindowRect(h, &mut r).is_ok() };
    ok.then(|| Rect::new(r.left, r.top, r.right, r.bottom))
}

fn cloaked(h: HWND) -> bool {
    let mut c: u32 = 0;
    unsafe { DwmGetWindowAttribute(h, DWMWA_CLOAKED, &mut c as *mut _ as *mut _, 4).is_ok() && c != 0 }
}

unsafe extern "system" fn collect(h: HWND, data: LPARAM) -> BOOL {
    let list = &mut *(data.0 as *mut Vec<HWND>);
    list.push(h);
    BOOL(1)
}

/// BGRA rows from a device context, as RGB.
fn read_dc(dc: HDC, x: i32, y: i32, w: i32, h: i32, print: Option<HWND>) -> Result<RgbImage, String> {
    if w <= 0 || h <= 0 {
        return Err("nothing to capture".into());
    }
    unsafe {
        let mem = CreateCompatibleDC(Some(dc));
        let bmp = CreateCompatibleBitmap(dc, w, h);
        let old = SelectObject(mem, bmp.into());
        let copied = match print {
            // PW_RENDERFULLCONTENT: the window's own pixels, even under other windows, GPU content included
            Some(win) => PrintWindow(win, mem, PRINT_WINDOW_FLAGS(2)).as_bool(),
            None => BitBlt(mem, 0, 0, w, h, Some(dc), x, y, SRCCOPY | CAPTUREBLT).is_ok(),
        };
        let mut info = BITMAPINFO {
            bmiHeader: BITMAPINFOHEADER {
                biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32,
                biWidth: w,
                biHeight: -h, // top-down
                biPlanes: 1,
                biBitCount: 32,
                biCompression: BI_RGB.0,
                ..Default::default()
            },
            ..Default::default()
        };
        let mut buf = vec![0u8; (w * h * 4) as usize];
        let lines = GetDIBits(mem, bmp, 0, h as u32, Some(buf.as_mut_ptr() as *mut _), &mut info, DIB_RGB_COLORS);
        SelectObject(mem, old);
        let _ = DeleteObject(bmp.into());
        let _ = DeleteDC(mem);
        if !copied || lines == 0 {
            return Err("the screen could not be captured".into());
        }
        let rgb: Vec<u8> = buf.chunks_exact(4).flat_map(|p| [p[2], p[1], p[0]]).collect();
        RgbImage::from_raw(w as u32, h as u32, rgb).ok_or_else(|| "bad picture".into())
    }
}

fn vk(name: &str) -> Option<VIRTUAL_KEY> {
    let n = name.to_lowercase();
    if n.len() == 1 {
        let c = n.chars().next().unwrap();
        if c.is_ascii_alphanumeric() {
            return Some(VIRTUAL_KEY(c.to_ascii_uppercase() as u16));
        }
    }
    if let Some(f) = n.strip_prefix('f').and_then(|d| d.parse::<u16>().ok()).filter(|d| (1..=24).contains(d)) {
        return Some(VIRTUAL_KEY(VK_F1.0 + f - 1));
    }
    Some(match n.as_str() {
        "enter" | "return" => VK_RETURN,
        "tab" => VK_TAB,
        "space" => VK_SPACE,
        "backspace" => VK_BACK,
        "esc" | "escape" => VK_ESCAPE,
        "delete" | "del" => VK_DELETE,
        "home" => VK_HOME,
        "end" => VK_END,
        "pageup" => VK_PRIOR,
        "pagedown" => VK_NEXT,
        "left" => VK_LEFT,
        "right" => VK_RIGHT,
        "up" => VK_UP,
        "down" => VK_DOWN,
        "ctrl" | "control" => VK_CONTROL,
        "shift" => VK_SHIFT,
        "alt" | "option" => VK_MENU,
        "win" | "cmd" | "command" => VK_LWIN,
        "-" => VK_OEM_MINUS,
        "=" | "plus" => VK_OEM_PLUS,
        "," => VK_OEM_COMMA,
        "." => VK_OEM_PERIOD,
        "/" => VK_OEM_2,
        "mouse" => VK_LBUTTON,
        _ => return None,
    })
}

fn send(inputs: &[INPUT]) -> Result<(), ActError> {
    let sent = unsafe { SendInput(inputs, std::mem::size_of::<INPUT>() as i32) };
    if sent as usize == inputs.len() {
        Ok(())
    } else {
        // blocked by UIPI: the app in front runs as administrator
        Err(ActError::Failed("Windows blocked the input. The app in front may be running as administrator, which Deepdive can't control.".into()))
    }
}

fn key(code: VIRTUAL_KEY, up: bool) -> INPUT {
    let extended = matches!(
        code,
        VK_LEFT | VK_RIGHT | VK_UP | VK_DOWN | VK_HOME | VK_END | VK_PRIOR | VK_NEXT | VK_DELETE | VK_INSERT
    );
    let mut flags = KEYBD_EVENT_FLAGS(0);
    if up {
        flags |= KEYEVENTF_KEYUP;
    }
    if extended {
        flags |= KEYEVENTF_EXTENDEDKEY;
    }
    INPUT {
        r#type: INPUT_KEYBOARD,
        Anonymous: INPUT_0 { ki: KEYBDINPUT { wVk: code, wScan: 0, dwFlags: flags, time: 0, dwExtraInfo: 0 } },
    }
}

fn unicode(unit: u16, up: bool) -> INPUT {
    let mut flags = KEYEVENTF_UNICODE;
    if up {
        flags |= KEYEVENTF_KEYUP;
    }
    INPUT {
        r#type: INPUT_KEYBOARD,
        Anonymous: INPUT_0 { ki: KEYBDINPUT { wVk: VIRTUAL_KEY(0), wScan: unit, dwFlags: flags, time: 0, dwExtraInfo: 0 } },
    }
}

fn mouse(flags: MOUSE_EVENT_FLAGS, data: i32) -> INPUT {
    INPUT {
        r#type: INPUT_MOUSE,
        Anonymous: INPUT_0 { mi: MOUSEINPUT { dx: 0, dy: 0, mouseData: data as u32, dwFlags: flags, time: 0, dwExtraInfo: 0 } },
    }
}

fn move_to(x: i32, y: i32) -> Result<(), ActError> {
    unsafe { SetCursorPos(x, y) }.map_err(|e| ActError::Failed(e.to_string()))
}

/// Start menu shortcuts: (name, path to the .lnk).
fn apps() -> Vec<(String, String)> {
    let mut roots = vec![];
    if let Ok(p) = std::env::var("ProgramData") {
        roots.push(PathBuf::from(p).join(r"Microsoft\Windows\Start Menu\Programs"));
    }
    if let Ok(p) = std::env::var("APPDATA") {
        roots.push(PathBuf::from(p).join(r"Microsoft\Windows\Start Menu\Programs"));
    }
    let mut found = vec![];
    let mut stack = roots;
    while let Some(dir) = stack.pop() {
        for entry in std::fs::read_dir(&dir).into_iter().flatten().flatten() {
            let path = entry.path();
            if path.is_dir() {
                stack.push(path);
            } else if path.extension().is_some_and(|e| e.eq_ignore_ascii_case("lnk")) {
                let name = path.file_stem().unwrap_or_default().to_string_lossy().to_string();
                if !name.to_lowercase().contains("uninstall") {
                    found.push((name, path.to_string_lossy().to_string()));
                }
            }
        }
    }
    found
}

fn shell_open(file: &str, args: Option<&str>) -> bool {
    let (verb, file) = (wide("open"), wide(file));
    let args = args.map(wide);
    let r = unsafe {
        ShellExecuteW(
            None,
            PCWSTR(verb.as_ptr()),
            PCWSTR(file.as_ptr()),
            args.as_ref().map(|a| PCWSTR(a.as_ptr())).unwrap_or(PCWSTR::null()),
            PCWSTR::null(),
            SW_SHOWNORMAL,
        )
    };
    r.0 as isize > 32
}

#[allow(non_upper_case_globals)] // the API names its constants this way
fn role(control: UIA_CONTROLTYPE_ID) -> Option<&'static str> {
    Some(match control {
        UIA_ButtonControlTypeId | UIA_SplitButtonControlTypeId => "button",
        UIA_CheckBoxControlTypeId => "checkbox",
        UIA_ComboBoxControlTypeId => "dropdown",
        UIA_EditControlTypeId => "field",
        UIA_DocumentControlTypeId => "document",
        UIA_HyperlinkControlTypeId => "link",
        UIA_MenuItemControlTypeId => "menu item",
        UIA_RadioButtonControlTypeId => "option",
        UIA_SliderControlTypeId => "slider",
        UIA_TabItemControlTypeId => "tab",
        UIA_ListItemControlTypeId | UIA_TreeItemControlTypeId | UIA_DataItemControlTypeId => "item",
        _ => return None,
    })
}

fn uia_rect(el: &IUIAutomationElement) -> Option<Rect> {
    let r = unsafe { el.CurrentBoundingRectangle() }.ok()?;
    (r.right > r.left && r.bottom > r.top).then(|| Rect::new(r.left, r.top, r.right, r.bottom))
}

fn uia_name(el: &IUIAutomationElement) -> String {
    clean_name(&unsafe { el.CurrentName() }.map(|b| b.to_string()).unwrap_or_default())
}

impl Win {
    pub fn new() -> Self {
        unsafe {
            let _ = windows::Win32::UI::HiDpi::SetProcessDpiAwarenessContext(
                windows::Win32::UI::HiDpi::DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2,
            );
        }
        Win { refs: Mutex::default(), next: Mutex::new(1) }
    }

    fn keep(&self, el: IUIAutomationElement) -> u64 {
        let mut n = self.next.lock().unwrap();
        *n += 1;
        self.refs.lock().unwrap().insert(*n, Uia(el));
        *n
    }

    fn with_ref<T>(&self, el: &Element, f: impl FnOnce(&IUIAutomationElement) -> T) -> Option<T> {
        self.refs.lock().unwrap().get(&el.handle).map(|r| f(&r.0))
    }
}

impl Platform for Win {
    fn mac(&self) -> bool {
        false
    }

    fn screen_size(&self) -> (i32, i32) {
        unsafe { (GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN)) }
    }

    fn windows(&self) -> Result<Vec<WinInfo>, String> {
        let mut handles: Vec<HWND> = vec![];
        unsafe { EnumWindows(Some(collect), LPARAM(&mut handles as *mut _ as isize)) }.map_err(|e| e.to_string())?;
        let mut out = vec![];
        for h in handles {
            unsafe {
                if !IsWindowVisible(h).as_bool() || IsIconic(h).as_bool() || cloaked(h) {
                    continue;
                }
                let ex = GetWindowLongW(h, GWL_EXSTYLE) as u32;
                if ex & WS_EX_TOOLWINDOW.0 != 0 && window_text(h).is_empty() {
                    continue;
                }
            }
            let Some(rect) = frame(h) else { continue };
            if rect.width() < 2 || rect.height() < 2 {
                continue;
            }
            let mut pid = 0u32;
            unsafe { GetWindowThreadProcessId(h, Some(&mut pid)) };
            out.push(WinInfo { title: window_text(h), app: process_name(pid), rect, id: WinId { pid: pid as i64, num: h.0 as isize as i64 } });
        }
        Ok(out)
    }

    fn grab_screen(&self) -> Result<RgbImage, String> {
        let (w, h) = self.screen_size();
        unsafe {
            let dc = GetDC(None);
            let out = read_dc(dc, 0, 0, w, h, None);
            ReleaseDC(None, dc);
            out
        }
    }

    fn window_image(&self, w: &WinInfo) -> Result<RgbImage, String> {
        let h = hwnd(w.id);
        let mut r = RECT::default();
        unsafe { GetWindowRect(h, &mut r) }.map_err(|e| e.to_string())?;
        let full = unsafe {
            let dc = GetDC(None);
            let out = read_dc(dc, 0, 0, r.right - r.left, r.bottom - r.top, Some(h));
            ReleaseDC(None, dc);
            out?
        };
        // PrintWindow draws the whole window, invisible border included; keep the visible frame only
        let (dx, dy) = ((w.rect.l - r.left).max(0) as u32, (w.rect.t - r.top).max(0) as u32);
        let (cw, ch) = (w.rect.width().min(full.width() as i32 - dx as i32), w.rect.height().min(full.height() as i32 - dy as i32));
        if cw <= 0 || ch <= 0 {
            return Ok(full);
        }
        Ok(image::imageops::crop_imm(&full, dx, dy, cw as u32, ch as u32).to_image())
    }

    fn front(&self) -> Option<WinId> {
        let h = unsafe { GetForegroundWindow() };
        if h.0.is_null() {
            return None;
        }
        let mut pid = 0u32;
        unsafe { GetWindowThreadProcessId(h, Some(&mut pid)) };
        Some(WinId { pid: pid as i64, num: h.0 as isize as i64 })
    }

    fn focus(&self, w: WinId) {
        let h = hwnd(w);
        unsafe {
            if IsIconic(h).as_bool() {
                let _ = ShowWindow(h, SW_RESTORE);
            }
            // Windows only lets the app in front hand the focus on; a tap of Alt counts as input of ours
            let _ = send(&[key(VK_MENU, false), key(VK_MENU, true)]);
            let _ = SetForegroundWindow(h);
        }
        sleep(Duration::from_millis(120));
    }

    fn pointer(&self) -> (i32, i32) {
        let mut p = POINT::default();
        let _ = unsafe { GetCursorPos(&mut p) };
        (p.x, p.y)
    }

    fn click(&self, x: i32, y: i32, right: bool, double: bool) -> Result<(), ActError> {
        move_to(x, y)?;
        sleep(Duration::from_millis(30));
        let (down, up) = if right { (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP) } else { (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP) };
        for _ in 0..if double { 2 } else { 1 } {
            send(&[mouse(down, 0), mouse(up, 0)])?;
            sleep(Duration::from_millis(40));
        }
        Ok(())
    }

    fn drag(&self, from: (i32, i32), to: (i32, i32)) -> Result<(), ActError> {
        move_to(from.0, from.1)?;
        send(&[mouse(MOUSEEVENTF_LEFTDOWN, 0)])?;
        for i in 1..=12 {
            let (x, y) = (from.0 + (to.0 - from.0) * i / 12, from.1 + (to.1 - from.1) * i / 12);
            move_to(x, y)?;
            sleep(Duration::from_millis(15));
        }
        send(&[mouse(MOUSEEVENTF_LEFTUP, 0)])
    }

    fn scroll(&self, x: i32, y: i32, notches: i64) -> Result<(), ActError> {
        move_to(x, y)?;
        send(&[mouse(MOUSEEVENTF_WHEEL, -(notches as i32) * WHEEL_DELTA as i32)]) // positive is down
    }

    fn type_text(&self, text: &str) -> Result<(), ActError> {
        for line in text.split_inclusive('\n') {
            let (words, enter) = match line.strip_suffix('\n') {
                Some(w) => (w, true),
                None => (line, false),
            };
            let mut inputs = vec![];
            for unit in words.encode_utf16() {
                inputs.push(unicode(unit, false));
                inputs.push(unicode(unit, true));
            }
            if enter {
                inputs.push(key(VK_RETURN, false));
                inputs.push(key(VK_RETURN, true));
            }
            for chunk in inputs.chunks(64) {
                send(chunk)?;
                sleep(Duration::from_millis(5));
            }
        }
        Ok(())
    }

    fn press(&self, keys: &[String]) -> Result<(), ActError> {
        let codes: Vec<VIRTUAL_KEY> =
            keys.iter().map(|k| vk(k).ok_or_else(|| ActError::Failed(format!("I don't know the key {k}.")))).collect::<Result<_, _>>()?;
        let mut inputs: Vec<INPUT> = codes.iter().map(|&c| key(c, false)).collect();
        inputs.extend(codes.iter().rev().map(|&c| key(c, true)));
        send(&inputs)
    }

    fn open_url(&self, url: &str, browser: &str) {
        if let Some((_, exe, _)) = super::browser(browser).filter(|b| !b.1.is_empty()) {
            if shell_open(exe, Some(&format!("\"{url}\""))) {
                return;
            }
        }
        shell_open(url, None); // the default browser
    }

    fn launch(&self, name: &str) -> Result<(), ActError> {
        let all = apps();
        let Some((_, path)) = best_app(name, &all) else {
            return Err(ActError::Missed(format!("I could not find an app called {name}.")));
        };
        if shell_open(path, None) {
            Ok(())
        } else {
            Err(ActError::Missed(format!("I could not open {name}.")))
        }
    }

    fn elements(&self, w: &WinInfo) -> Result<Vec<Element>, String> {
        self.refs.lock().unwrap().clear();
        let ua = automation().ok_or("UI Automation isn't available")?;
        let root = unsafe { ua.ElementFromHandle(hwnd(w.id)) }.map_err(|e| e.to_string())?;
        let walker = unsafe { ua.ControlViewWalker() }.map_err(|e| e.to_string())?;
        let mut out = vec![];
        let mut queue = std::collections::VecDeque::from([root]);
        let started = std::time::Instant::now();
        while let Some(el) = queue.pop_front() {
            if out.len() >= ELEMENT_LIMIT || started.elapsed() > Duration::from_secs(2) {
                break;
            }
            let mut child = unsafe { walker.GetFirstChildElement(&el) }.ok();
            while let Some(c) = child {
                child = unsafe { walker.GetNextSiblingElement(&c) }.ok();
                queue.push_back(c);
            }
            let Some(kind) = unsafe { el.CurrentControlType() }.ok().and_then(role) else { continue };
            unsafe {
                if el.CurrentIsPassword().is_ok_and(|p| p.as_bool()) || !el.CurrentIsEnabled().is_ok_and(|e| e.as_bool()) {
                    continue; // never password fields
                }
                if el.CurrentIsOffscreen().is_ok_and(|o| o.as_bool()) {
                    continue;
                }
            }
            let Some(rect) = uia_rect(&el) else { continue };
            let name = uia_name(&el);
            if rect.width() < 4 || (name.is_empty() && !matches!(kind, "field" | "document" | "dropdown")) {
                continue;
            }
            let has_text = unsafe { el.GetCurrentPatternAs::<IUIAutomationValuePattern>(UIA_ValuePatternId) }
                .and_then(|v| unsafe { v.CurrentValue() })
                .is_ok_and(|v: BSTR| !v.to_string().trim().is_empty());
            let handle = self.keep(el);
            out.push(Element { role: kind.into(), name, rect, window: w.id, has_text, handle, at: (0, 0) });
        }
        Ok(out)
    }

    fn element_rect(&self, el: &Element) -> Result<Rect, ActError> {
        let gone = || ActError::Missed(format!("{el} changed or went away, so I left it alone."));
        self.with_ref(el, |r| (uia_rect(r), uia_name(r))).and_then(|(rect, name)| rect.filter(|_| name == el.name)).ok_or_else(gone)
    }

    fn ax_press(&self, el: &Element) -> bool {
        self.with_ref(el, |r| unsafe {
            if let Ok(p) = r.GetCurrentPatternAs::<IUIAutomationInvokePattern>(UIA_InvokePatternId) {
                return p.Invoke().is_ok();
            }
            if let Ok(p) = r.GetCurrentPatternAs::<IUIAutomationTogglePattern>(UIA_TogglePatternId) {
                return p.Toggle().is_ok();
            }
            if let Ok(p) = r.GetCurrentPatternAs::<IUIAutomationSelectionItemPattern>(UIA_SelectionItemPatternId) {
                return p.Select().is_ok();
            }
            if let Ok(p) = r.GetCurrentPatternAs::<IUIAutomationExpandCollapsePattern>(UIA_ExpandCollapsePatternId) {
                return p.Expand().is_ok();
            }
            false
        })
        .unwrap_or(false)
    }

    fn ax_fill(&self, el: &Element, text: &str) -> bool {
        self.with_ref(el, |r| unsafe {
            r.GetCurrentPatternAs::<IUIAutomationValuePattern>(UIA_ValuePatternId)
                .and_then(|p| p.SetValue(&BSTR::from(text)))
                .is_ok()
        })
        .unwrap_or(false)
    }

    fn ax_scroll(&self, w: WinId, notches: i64) -> bool {
        let Some(ua) = automation() else { return false };
        let Ok(root) = (unsafe { ua.ElementFromHandle(hwnd(w)) }) else { return false };
        let Ok(cond) = (unsafe { ua.CreatePropertyCondition(UIA_IsScrollPatternAvailablePropertyId, &true.into()) }) else { return false };
        let Ok(found) = (unsafe { root.FindFirst(TreeScope_Subtree, &cond) }) else { return false };
        let Ok(p) = (unsafe { found.GetCurrentPatternAs::<IUIAutomationScrollPattern>(UIA_ScrollPatternId) }) else { return false };
        let amount = if notches > 0 { ScrollAmount_LargeIncrement } else { ScrollAmount_LargeDecrement };
        unsafe { p.Scroll(ScrollAmount_NoAmount, amount) }.is_ok()
    }

    fn name_at(&self, x: i32, y: i32) -> String {
        let Some(ua) = automation() else { return String::new() };
        unsafe { ua.ElementFromPoint(POINT { x, y }) }.map(|el| uia_name(&el)).unwrap_or_default()
    }

    fn is_shell(&self, w: WinId) -> bool {
        matches!(class_name(hwnd(w)).as_str(), "Progman" | "WorkerW" | "Shell_TrayWnd" | "Shell_SecondaryTrayWnd")
    }

    fn key_down(&self, name: &str) -> bool {
        vk(name).is_some_and(|code| unsafe { GetAsyncKeyState(code.0 as i32) } as u16 & 0x8000 != 0)
    }
}

/// Windows asks for nothing: there is no permission list.
impl Permissions for Win {
    fn missing(&self) -> Vec<String> {
        vec![]
    }
    fn request(&self, _name: &str) {}
}

/// A yes/no question on top of everything, "No" the default.
pub fn ask_yes_no(question: &str, title: &str) -> bool {
    let (q, t) = (wide(question), wide(title));
    let style = MB_YESNO | MB_ICONQUESTION | MB_TOPMOST | MB_SETFOREGROUND | MB_DEFBUTTON2;
    unsafe { MessageBoxW(None, PCWSTR(q.as_ptr()), PCWSTR(t.as_ptr()), style) == IDYES }
}

pub fn message_box(text: &str, title: &str) {
    let (q, t) = (wide(text), wide(title));
    unsafe { MessageBoxW(None, PCWSTR(q.as_ptr()), PCWSTR(t.as_ptr()), MB_OK | MB_ICONINFORMATION) };
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keys() {
        assert_eq!(vk("a"), Some(VIRTUAL_KEY(b'A' as u16)));
        assert_eq!(vk("F5"), Some(VK_F5));
        assert_eq!(vk("ctrl"), Some(VK_CONTROL));
        assert_eq!(vk("nope"), None);
    }
}
