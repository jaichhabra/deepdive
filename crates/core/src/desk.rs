//! The screen as Deepdive may see and touch it (SPEC 6, 7, 8.5, 8.6), over a small set of OS primitives.
//! Everything that decides what is private, what is in scope and what is refused lives here, not per platform.

use std::io::Cursor;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use image::codecs::jpeg::JpegEncoder;
use image::imageops::{self, FilterType};
use image::{GrayImage, Luma, Rgb, RgbImage};

use crate::agent::{ActError, Shot, Stop};
use crate::command::Command;
use crate::element::{to_screen, Element, Rect, WinId, WinInfo, ELEMENT_LIMIT};
use crate::privacy;

pub const MAX_WIDTH: u32 = 1280;
pub const JPEG_QUALITY: u8 = 85;

/// What each OS must provide. Coordinates are screen coordinates of the main display.
pub trait Platform: Send + Sync {
    fn mac(&self) -> bool;
    fn screen_size(&self) -> (i32, i32);
    /// Visible windows, front to back. An error means the block list can't be checked: fail closed.
    fn windows(&self) -> Result<Vec<WinInfo>, String>;
    fn grab_screen(&self) -> Result<RgbImage, String>;
    /// A window's own pixels, even where something covers it.
    fn window_image(&self, w: &WinInfo) -> Result<RgbImage, String>;
    /// The window in front (on macOS: the front app's first window).
    fn front(&self) -> Option<WinId>;
    fn focus(&self, w: WinId);
    fn pointer(&self) -> (i32, i32);
    fn click(&self, x: i32, y: i32, right: bool, double: bool) -> Result<(), ActError>;
    fn drag(&self, from: (i32, i32), to: (i32, i32)) -> Result<(), ActError>;
    fn scroll(&self, x: i32, y: i32, notches: i64) -> Result<(), ActError>;
    fn type_text(&self, text: &str) -> Result<(), ActError>;
    fn press(&self, keys: &[String]) -> Result<(), ActError>;
    fn open_url(&self, url: &str, browser: &str);
    fn launch(&self, name: &str) -> Result<(), ActError>;
    /// Elements of a window, rects in screen coordinates; `at` is filled in here.
    fn elements(&self, _w: &WinInfo) -> Result<Vec<Element>, String> {
        Ok(vec![])
    }
    fn element_rect(&self, el: &Element) -> Result<Rect, ActError> {
        Ok(el.rect)
    }
    fn ax_press(&self, _el: &Element) -> bool {
        false
    }
    fn ax_fill(&self, _el: &Element, _text: &str) -> bool {
        false
    }
    fn ax_scroll(&self, _w: WinId, _notches: i64) -> bool {
        false
    }
    fn name_at(&self, _x: i32, _y: i32) -> String {
        String::new()
    }
    fn is_shell(&self, _w: WinId) -> bool {
        false
    }
    fn key_down(&self, name: &str) -> bool;
}

/// Where Deepdive's own windows are, kept up to date by the app.
#[derive(Default, Clone, Debug, serde::Serialize, serde::Deserialize)]
pub struct Own {
    pub window: Option<Rect>,
    pub pet: Vec<Rect>,
}

impl Own {
    pub fn rects(&self) -> Vec<Rect> {
        self.window.iter().chain(self.pet.iter()).copied().collect()
    }
}

pub type MakeWay = Box<dyn Fn(&[(i32, i32)]) + Send + Sync>;

pub struct Desk {
    pub p: Arc<dyn Platform>,
    pub own: Arc<Mutex<Own>>,
    /// The user's block list, as privacy::terms(); re-read before every capture and action.
    pub blocked: Vec<String>,
    /// Which entries were on screen at the last capture.
    pub hidden: Vec<String>,
    /// When set, the one app Deepdive may see and touch.
    pub only: String,
    /// Act through the accessibility service, without mouse or keyboard.
    pub background: bool,
    /// The window the work happens in.
    pub target: Option<WinId>,
    pub browser: String,
    /// Moves our own windows off these points.
    pub make_way: Option<MakeWay>,
}

fn refused(text: String) -> ActError {
    ActError::Failed(text)
}

fn black(img: &mut RgbImage, r: Rect, sx: f64, sy: f64) {
    let (w, h) = img.dimensions();
    let x0 = ((r.l as f64 * sx).floor().max(0.0) as u32).min(w);
    let y0 = ((r.t as f64 * sy).floor().max(0.0) as u32).min(h);
    let x1 = ((r.r as f64 * sx).ceil().max(0.0) as u32).min(w);
    let y1 = ((r.b as f64 * sy).ceil().max(0.0) as u32).min(h);
    for y in y0..y1 {
        for x in x0..x1 {
            img.put_pixel(x, y, Rgb([0, 0, 0]));
        }
    }
}

/// How much of two small grey pictures differs, 0 to 1.
pub fn changed(a: &GrayImage, b: &GrayImage) -> f64 {
    let total = a.len().max(1);
    let differ = a.pixels().zip(b.pixels()).filter(|(x, y)| x.0[0].abs_diff(y.0[0]) >= 12).count();
    differ as f64 / total as f64
}

pub fn jpeg(img: &RgbImage, quality: u8) -> Result<Vec<u8>, String> {
    let mut out = Cursor::new(Vec::new());
    JpegEncoder::new_with_quality(&mut out, quality).encode_image(img).map_err(|e| e.to_string())?;
    Ok(out.into_inner())
}

/// The (name, id) that fits best: the same name, then one that starts with it, then one with all its words.
pub fn best_app<'a>(name: &str, apps: &'a [(String, String)]) -> Option<&'a (String, String)> {
    let want = name.trim().to_lowercase();
    if want.is_empty() {
        return None;
    }
    let mut apps: Vec<&(String, String)> = apps.iter().filter(|a| !a.0.to_lowercase().starts_with("uninstall")).collect();
    apps.sort_by_key(|a| a.0.len());
    let words: Vec<&str> = want.split_whitespace().collect();
    let fits: [&dyn Fn(&str) -> bool; 3] = [
        &|n| n == want,
        &|n| n.starts_with(&want),
        &|n| {
            let have: Vec<&str> = n.split_whitespace().collect();
            words.iter().all(|w| have.contains(w))
        },
    ];
    fits.iter().find_map(|fit| apps.iter().find(|a| fit(&a.0.to_lowercase())).copied())
}

impl Desk {
    pub fn new(p: Arc<dyn Platform>) -> Self {
        Desk {
            p,
            own: Arc::default(),
            blocked: vec![],
            hidden: vec![],
            only: String::new(),
            background: false,
            target: None,
            browser: String::new(),
            make_way: None,
        }
    }

    fn windows(&self) -> Result<Vec<WinInfo>, ActError> {
        self.p.windows().map_err(|_| refused("Could not check your block list, so I did not look at the screen.".into()))
    }

    pub fn describe(&self, w: WinId) -> (String, String) {
        self.p
            .windows()
            .unwrap_or_default()
            .into_iter()
            .find(|x| x.id == w || (self.p.mac() && x.id.pid == w.pid))
            .map(|x| (x.title, x.app))
            .unwrap_or_default()
    }

    /// The block list entry that covers a window, or None.
    pub fn private(&self, title: &str, app: &str) -> Option<String> {
        privacy::matches(title, &self.blocked).or_else(|| privacy::matches(app, &self.blocked)).map(String::from)
    }

    pub fn in_scope(&self, app: &str) -> bool {
        self.only.is_empty() || app.eq_ignore_ascii_case(&self.only)
    }

    /// Windows of the shared app, front to back, without anything on the block list.
    pub fn scoped(&self) -> Result<Vec<WinInfo>, ActError> {
        Ok(self.windows()?.into_iter().filter(|w| self.in_scope(&w.app) && self.private(&w.title, &w.app).is_none()).collect())
    }

    /// (entry, rect) for every visible window the block list covers.
    pub fn blocked_windows(&self) -> Result<Vec<(String, Rect)>, ActError> {
        if self.blocked.is_empty() {
            return Ok(vec![]);
        }
        Ok(self.windows()?.into_iter().filter_map(|w| self.private(&w.title, &w.app).map(|e| (e, w.rect))).collect())
    }

    /// Names of apps with a titled window, for the share-one-app setting.
    pub fn open_apps(&self) -> Vec<String> {
        let mut apps: Vec<String> = self
            .p
            .windows()
            .unwrap_or_default()
            .into_iter()
            .filter(|w| !w.title.is_empty() && !w.app.is_empty() && w.app != "Deepdive")
            .map(|w| w.app)
            .collect();
        apps.sort_by_key(|a| a.to_lowercase());
        apps.dedup();
        apps
    }

    /// Choose what this request may see and where it works. Call once per request.
    pub fn aim(&mut self, only: &str, background: bool, target: Option<WinId>) -> Result<(), String> {
        self.background = background;
        let mut only = only.to_string();
        if background && only.is_empty() {
            only = target.map(|t| self.describe(t).1).unwrap_or_default();
            if only.is_empty() {
                return Err("Click the app you want me to work in, then ask again.".into());
            }
        }
        self.only = only;
        self.target = target;
        if !self.only.is_empty() {
            let windows = self.scoped().map_err(|e| match e {
                ActError::Failed(m) | ActError::Missed(m) => m,
            })?;
            let Some(first) = windows.first() else {
                return Err(format!("{} has no open window, or it is on your block list.", self.only));
            };
            self.target = Some(first.id);
        }
        Ok(())
    }

    pub fn our_rects(&self) -> Vec<Rect> {
        self.own.lock().unwrap().rects()
    }

    pub fn inside_own(&self, x: i32, y: i32) -> bool {
        self.our_rects().iter().any(|r| r.contains(x, y))
    }

    pub fn capture(&mut self) -> Result<Shot, String> {
        let msg = |e: ActError| match e {
            ActError::Failed(m) | ActError::Missed(m) => m,
        };
        let screen = self.p.screen_size();
        let (mut image, private) = if !self.only.is_empty() {
            // Each window is asked for its own picture, so nothing else can be in the shot,
            // not even something lying on top of it.
            let windows = self.scoped().map_err(msg)?;
            let Some(front) = windows.first() else {
                return Err(format!("{} has no open window, so there is nothing to look at.", self.only));
            };
            let first = self.p.window_image(front)?;
            let scale = first.width() as f64 / front.rect.width().max(1) as f64;
            let mut canvas = RgbImage::new((screen.0 as f64 * scale).round() as u32, (screen.1 as f64 * scale).round() as u32);
            for (i, w) in windows.iter().take(8).enumerate().rev() {
                let picture = if i == 0 { first.clone() } else { self.p.window_image(w)? };
                let x = (w.rect.l as f64 * scale).round() as i64;
                let y = (w.rect.t as f64 * scale).round() as i64;
                imageops::overlay(&mut canvas, &picture, x, y);
            }
            (canvas, vec![])
        } else {
            let before = self.blocked_windows().map_err(msg)?;
            let image = self.p.grab_screen()?;
            let mut private = before;
            private.extend(self.blocked_windows().map_err(msg)?); // a window that moved during the grab
            (image, private)
        };
        let mut hidden: Vec<String> = private.iter().map(|(e, _)| e.clone()).collect();
        hidden.sort();
        hidden.dedup();
        self.hidden = hidden;
        if image.width() > MAX_WIDTH {
            let h = (image.height() as f64 * MAX_WIDTH as f64 / image.width() as f64).round() as u32;
            image = imageops::resize(&image, MAX_WIDTH, h, FilterType::Triangle);
        }
        let sx = image.width() as f64 / screen.0.max(1) as f64;
        let sy = image.height() as f64 / screen.1.max(1) as f64;
        // The model never sees our own windows or anything on the block list.
        let mut cover: Vec<Rect> = if self.only.is_empty() { self.our_rects() } else { vec![] };
        cover.extend(private.iter().map(|(_, r)| *r));
        for r in cover {
            black(&mut image, r, sx, sy);
        }
        Ok(Shot { jpeg: jpeg(&image, JPEG_QUALITY)?, width: image.width(), height: image.height() })
    }

    /// A tiny grey picture of the screen without our own windows (the icon moves all the time).
    pub fn glance(&self) -> Result<GrayImage, String> {
        let image = self.p.grab_screen()?;
        let screen = self.p.screen_size();
        let mut grey = imageops::grayscale(&image);
        let sx = grey.width() as f64 / screen.0.max(1) as f64;
        let sy = grey.height() as f64 / screen.1.max(1) as f64;
        for r in self.our_rects() {
            let (w, h) = grey.dimensions();
            for y in ((r.t as f64 * sy).max(0.0) as u32).min(h)..((r.b as f64 * sy).max(0.0) as u32).min(h) {
                for x in ((r.l as f64 * sx).max(0.0) as u32).min(w)..((r.r as f64 * sx).max(0.0) as u32).min(w) {
                    grey.put_pixel(x, y, Luma([0]));
                }
            }
        }
        Ok(imageops::resize(&grey, 192, 108, FilterType::Triangle))
    }

    /// Wait until the screen stops changing: a page still loading is shown finished, a quick one isn't waited for.
    /// Gives up after 3 s (a video never stops). In the background, always 0.8 s.
    pub fn settle(&self, stop: &Stop) {
        if self.background {
            stop.wait(Duration::from_millis(800));
            return;
        }
        let start = Instant::now();
        let (mut last, mut calm): (Option<GrayImage>, u32) = (None, 0);
        while !stop.is_set() && start.elapsed() < Duration::from_secs(3) {
            let Ok(now) = self.glance() else {
                stop.wait(Duration::from_millis(800));
                return;
            };
            calm = if last.as_ref().is_some_and(|l| changed(l, &now) < 0.002) { calm + 1 } else { 0 };
            if calm >= 2 && start.elapsed() >= Duration::from_millis(350) {
                return;
            }
            last = Some(now);
            stop.wait(Duration::from_millis(120));
        }
    }

    /// What can be pressed or filled in the target app, named by the app itself.
    pub fn elements(&mut self, width: u32, height: u32) -> Vec<Element> {
        let front = if self.only.is_empty() { self.p.front() } else { self.target };
        let Some(front) = front else { return vec![] };
        if self.only.is_empty() {
            self.target = Some(front);
        }
        let Ok(windows) = self.p.windows() else { return vec![] };
        let Some(here) = windows.into_iter().find(|w| w.id == front) else { return vec![] };
        if self.private(&here.title, &here.app).is_some() || !self.in_scope(&here.app) {
            return vec![];
        }
        let Ok(found) = self.p.elements(&here) else { return vec![] }; // the picture still works
        let screen = self.p.screen_size();
        found
            .into_iter()
            .map(|mut el| {
                let (x, y) = el.rect.centre();
                el.at = (
                    (x as f64 * width as f64 / screen.0.max(1) as f64).round() as i32,
                    (y as f64 * height as f64 / screen.1.max(1) as f64).round() as i32,
                );
                el
            })
            .filter(|el| el.at.0 >= 0 && el.at.0 < width as i32 && el.at.1 >= 0 && el.at.1 < height as i32)
            .take(ELEMENT_LIMIT)
            .collect()
    }

    pub fn name_at(&self, x: i64, y: i64, width: u32, height: u32) -> String {
        let (sx, sy) = to_screen(x, y, (width, height), self.p.screen_size());
        self.p.name_at(sx, sy)
    }

    fn clear(&self, points: &[(i32, i32)]) {
        if let Some(way) = &self.make_way {
            if points.iter().any(|&(x, y)| self.inside_own(x, y)) {
                way(points);
            }
        }
    }

    fn app_at(&self, x: i32, y: i32) -> String {
        self.p.windows().unwrap_or_default().into_iter().find(|w| w.rect.contains_half_open(x, y)).map(|w| w.app).unwrap_or_default()
    }

    fn owns(&self, window: WinId, x: i32, y: i32) -> bool {
        self.p.windows().unwrap_or_default().into_iter().find(|w| w.rect.contains_half_open(x, y)).map(|w| w.id) == Some(window)
    }

    /// Errors unless Deepdive may click this spot on the screen.
    pub fn allowed_at(&self, x: i32, y: i32) -> Result<(), ActError> {
        if self.inside_own(x, y) {
            return Err(refused("Refused: that point is on Deepdive's own window.".into()));
        }
        for (entry, r) in self.blocked_windows()? {
            if r.contains(x, y) {
                return Err(refused(format!("Refused: {entry} is on your block list.")));
            }
        }
        if !self.only.is_empty() && !self.in_scope(&self.app_at(x, y)) {
            return Err(refused(format!("Refused: you are only sharing {}.", self.only)));
        }
        Ok(())
    }

    fn spot(&self, x: i64, y: i64, width: u32, height: u32) -> Result<(i32, i32), ActError> {
        let p = to_screen(x, y, (width, height), self.p.screen_size());
        self.clear(&[p]);
        self.allowed_at(p.0, p.1)?;
        Ok(p)
    }

    fn allowed_window_info(&self, title: &str, app: &str) -> Result<(), ActError> {
        if let Some(entry) = self.private(title, app) {
            return Err(refused(format!("Refused: {entry} is on your block list.")));
        }
        if !self.in_scope(app) {
            return Err(refused(format!("Refused: you are only sharing {}.", self.only)));
        }
        Ok(())
    }

    /// Errors unless Deepdive may type into the app in front.
    pub fn allowed_keys(&self) -> Result<(), ActError> {
        if self.blocked.is_empty() && self.only.is_empty() {
            return Ok(());
        }
        let front = self.p.front().ok_or_else(|| refused("Could not tell which app is in front, so I did not type.".into()))?;
        let (title, app) = self.describe(front);
        self.allowed_window_info(&title, &app)
    }

    pub fn allowed_window(&self, w: WinId) -> Result<(), ActError> {
        let (title, app) = self.describe(w);
        self.allowed_window_info(&title, &app)
    }

    pub fn press_element(&self, el: &Element) -> Result<(), ActError> {
        self.allowed_window(el.window)?;
        let rect = self.p.element_rect(el)?;
        if self.background {
            if !self.p.ax_press(el) {
                return Err(refused(format!("{el} cannot be pressed in the background. Turn that off and try again.")));
            }
            return Ok(());
        }
        let (x, y) = rect.centre();
        self.clear(&[(x, y)]);
        if !self.owns(el.window, x, y) {
            self.p.focus(el.window);
            std::thread::sleep(Duration::from_millis(200));
            if !self.owns(el.window, x, y) {
                return Err(ActError::Missed(format!("Another window covers {el}.")));
            }
        }
        self.allowed_at(x, y)?;
        self.p.click(x, y, false, false)
    }

    pub fn fill_element(&self, el: &Element, text: &str) -> Result<(), ActError> {
        self.allowed_window(el.window)?;
        if self.background {
            self.p.element_rect(el)?;
            if !self.p.ax_fill(el, text) {
                return Err(refused(format!("{el} cannot be filled in the background. Turn that off and try again.")));
            }
            return Ok(());
        }
        self.press_element(el)?;
        std::thread::sleep(Duration::from_millis(150));
        self.allowed_keys()?;
        let all = if self.p.mac() { "cmd" } else { "ctrl" };
        self.p.press(&[all.to_string(), "a".to_string()])?;
        self.p.type_text(text)
    }

    pub fn run(&self, cmd: &Command, width: u32, height: u32, stop: &Stop) -> Result<(), ActError> {
        let a = &cmd.args;
        if cmd.name == "wait" {
            stop.wait(Duration::from_millis(a[0].int().clamp(0, 10_000) as u64));
            return Ok(());
        }
        if cmd.name == "open" || cmd.name == "launch" {
            if let Some(entry) = privacy::matches(a[0].text(), &self.blocked) {
                return Err(refused(format!("Refused: {entry} is on your block list.")));
            }
            if !self.only.is_empty() {
                return Err(refused(format!("Refused: I am only working in {}.", self.only)));
            }
        }
        if self.background {
            if let Some(t) = self.target {
                self.allowed_window(t)?;
            }
            if cmd.name != "scroll" {
                return Err(refused(format!("In the background I can only use named buttons and fields, not: {cmd}")));
            }
            if !self.target.is_some_and(|t| self.p.ax_scroll(t, a[2].int())) {
                return Err(refused("This app cannot be scrolled in the background.".into()));
            }
            return Ok(());
        }
        if cmd.name == "type" || cmd.name == "press" {
            self.allowed_keys()?;
        }
        match cmd.name.as_str() {
            "click" => {
                let (x, y) = self.spot(a[0].int(), a[1].int(), width, height)?;
                let extra: Vec<&str> = a[2..].iter().map(|x| x.text()).collect();
                self.p.click(x, y, extra.contains(&"right"), extra.contains(&"double"))
            }
            "drag" => {
                let screen = self.p.screen_size();
                self.clear(&[
                    to_screen(a[0].int(), a[1].int(), (width, height), screen),
                    to_screen(a[2].int(), a[3].int(), (width, height), screen),
                ]);
                let from = self.spot(a[0].int(), a[1].int(), width, height)?;
                let to = self.spot(a[2].int(), a[3].int(), width, height)?;
                self.p.drag(from, to)
            }
            "scroll" => {
                let (x, y) = self.spot(a[0].int(), a[1].int(), width, height)?;
                self.p.scroll(x, y, a[2].int().clamp(-20, 20))
            }
            "type" => self.p.type_text(a[0].text()),
            "press" => {
                let keys: Vec<String> = a[0].text().to_lowercase().split('+').map(String::from).collect();
                self.p.press(&keys)
            }
            "open" => {
                let browser = a.get(1).map(|b| b.text().to_string()).unwrap_or_else(|| self.browser.clone());
                self.p.open_url(a[0].text(), &browser);
                Ok(())
            }
            "launch" => self.p.launch(a[0].text()),
            _ => Ok(()),
        }
    }
}

#[cfg(any(test, feature = "fake"))]
pub mod tests {
    use super::*;
    #[cfg(test)]
    use crate::command::parse;

    /// A pretend computer: a white 400x200 screen, windows as listed, input recorded.
    #[derive(Default)]
    pub struct Fake {
        pub wins: Mutex<Vec<WinInfo>>,
        /// windows to list on the second call (a window that moved mid-grab)
        pub moved: Mutex<Option<Vec<WinInfo>>>,
        pub calls: Mutex<usize>,
        pub done: Mutex<Vec<String>>,
        pub front: Mutex<Option<WinId>>,
        pub broken_list: bool,
    }

    pub fn win(title: &str, app: &str, rect: (i32, i32, i32, i32), num: i64) -> WinInfo {
        WinInfo { title: title.into(), app: app.into(), rect: Rect::new(rect.0, rect.1, rect.2, rect.3), id: WinId { pid: num, num } }
    }

    impl Platform for Fake {
        fn mac(&self) -> bool {
            false
        }
        fn screen_size(&self) -> (i32, i32) {
            (400, 200)
        }
        fn windows(&self) -> Result<Vec<WinInfo>, String> {
            if self.broken_list {
                return Err("no".into());
            }
            let mut n = self.calls.lock().unwrap();
            *n += 1;
            if *n >= 2 {
                if let Some(m) = self.moved.lock().unwrap().clone() {
                    return Ok(m);
                }
            }
            Ok(self.wins.lock().unwrap().clone())
        }
        fn grab_screen(&self) -> Result<RgbImage, String> {
            Ok(RgbImage::from_pixel(400, 200, Rgb([255, 255, 255])))
        }
        fn window_image(&self, w: &WinInfo) -> Result<RgbImage, String> {
            Ok(RgbImage::from_pixel(w.rect.width() as u32, w.rect.height() as u32, Rgb([200, 0, 0])))
        }
        fn front(&self) -> Option<WinId> {
            *self.front.lock().unwrap()
        }
        fn focus(&self, w: WinId) {
            self.done.lock().unwrap().push(format!("focus {}", w.num));
        }
        fn pointer(&self) -> (i32, i32) {
            (0, 0)
        }
        fn click(&self, x: i32, y: i32, right: bool, double: bool) -> Result<(), ActError> {
            self.done.lock().unwrap().push(format!("click {x} {y} {right} {double}"));
            Ok(())
        }
        fn drag(&self, f: (i32, i32), t: (i32, i32)) -> Result<(), ActError> {
            self.done.lock().unwrap().push(format!("drag {f:?} {t:?}"));
            Ok(())
        }
        fn scroll(&self, x: i32, y: i32, n: i64) -> Result<(), ActError> {
            self.done.lock().unwrap().push(format!("scroll {x} {y} {n}"));
            Ok(())
        }
        fn type_text(&self, text: &str) -> Result<(), ActError> {
            self.done.lock().unwrap().push(format!("type {text}"));
            Ok(())
        }
        fn press(&self, keys: &[String]) -> Result<(), ActError> {
            self.done.lock().unwrap().push(format!("press {}", keys.join("+")));
            Ok(())
        }
        fn open_url(&self, url: &str, browser: &str) {
            self.done.lock().unwrap().push(format!("open {url} {browser}"));
        }
        fn launch(&self, name: &str) -> Result<(), ActError> {
            self.done.lock().unwrap().push(format!("launch {name}"));
            Ok(())
        }
        fn key_down(&self, _: &str) -> bool {
            false
        }
    }

    #[cfg(test)]
    fn pixel(shot: &Shot, x: u32, y: u32) -> [u8; 3] {
        let img = image::load_from_memory(&shot.jpeg).unwrap().to_rgb8();
        img.get_pixel(x, y).0
    }

    #[cfg(test)]
    fn dark(p: [u8; 3]) -> bool {
        p.iter().all(|&c| c < 40)
    }

    #[cfg(test)]
    fn desk(fake: Fake) -> (Desk, Arc<Fake>) {
        let fake = Arc::new(fake);
        (Desk::new(fake.clone()), fake)
    }

    #[test]
    fn blacks_out_private_and_own_windows() {
        let (mut d, _) = desk(Fake {
            wins: Mutex::new(vec![win("PayPal - Log in", "Safari", (0, 0, 100, 100), 1), win("Notes", "Notes", (200, 0, 400, 200), 2)]),
            ..Default::default()
        });
        d.blocked = privacy::terms("paypal.com");
        d.own.lock().unwrap().window = Some(Rect::new(300, 150, 400, 200));
        let shot = d.capture().unwrap();
        assert_eq!((shot.width, shot.height), (400, 200));
        assert!(dark(pixel(&shot, 50, 50)));
        assert!(!dark(pixel(&shot, 250, 50)));
        assert!(dark(pixel(&shot, 350, 180)));
        assert_eq!(d.hidden, vec!["paypal".to_string()]);
    }

    #[test]
    fn covers_a_window_that_moved_during_the_grab() {
        let (mut d, fake) = desk(Fake {
            wins: Mutex::new(vec![win("Bank", "Bank", (0, 0, 50, 50), 1)]),
            ..Default::default()
        });
        *fake.moved.lock().unwrap() = Some(vec![win("Bank", "Bank", (300, 100, 380, 180), 1)]);
        d.blocked = privacy::terms("bank");
        let shot = d.capture().unwrap();
        assert!(dark(pixel(&shot, 20, 20)));
        assert!(dark(pixel(&shot, 340, 140)));
    }

    #[test]
    fn fails_closed_without_a_window_list() {
        let (mut d, _) = desk(Fake { broken_list: true, ..Default::default() });
        d.blocked = privacy::terms("bank");
        assert!(d.capture().unwrap_err().contains("block list"));
    }

    #[test]
    fn share_one_app_shows_only_it() {
        let (mut d, _) = desk(Fake {
            wins: Mutex::new(vec![win("Other", "Mail", (0, 0, 400, 200), 1), win("Player", "Spotify", (100, 50, 200, 150), 2)]),
            ..Default::default()
        });
        d.aim("Spotify", false, None).unwrap();
        assert_eq!(d.target, Some(WinId { pid: 2, num: 2 }));
        let shot = d.capture().unwrap();
        assert!(dark(pixel(&shot, 20, 20)), "Mail lies on top but is never in the picture");
        assert!(pixel(&shot, 150, 100)[0] > 150);
        let p = parse(r#"click 10 10 "x""#).unwrap();
        assert!(matches!(d.run(&p, 400, 200, &Stop::default()), Err(ActError::Failed(m)) if m.contains("only sharing Spotify")));
        let o = parse(r#"open "https://a.com""#).unwrap();
        assert!(matches!(d.run(&o, 400, 200, &Stop::default()), Err(ActError::Failed(m)) if m.contains("only working in Spotify")));
        assert!(d.aim("Photos", false, None).unwrap_err().contains("no open window"));
    }

    #[test]
    fn refuses_private_targets() {
        let (mut d, fake) = desk(Fake {
            wins: Mutex::new(vec![win("PayPal", "Safari", (0, 0, 100, 100), 1), win("Notes", "Notes", (100, 0, 400, 200), 2)]),
            ..Default::default()
        });
        d.blocked = privacy::terms("paypal");
        let s = Stop::default();
        assert!(d.run(&parse(r#"click 50 50 "Pay""#).unwrap(), 400, 200, &s).is_err());
        assert!(d.run(&parse(r#"open "https://paypal.com""#).unwrap(), 400, 200, &s).is_err());
        d.run(&parse(r#"click 150 50 "Note""#).unwrap(), 400, 200, &s).unwrap();
        *fake.front.lock().unwrap() = Some(WinId { pid: 1, num: 1 });
        assert!(d.run(&parse(r#"type "x""#).unwrap(), 400, 200, &s).is_err());
        *fake.front.lock().unwrap() = Some(WinId { pid: 2, num: 2 });
        d.run(&parse(r#"type "x""#).unwrap(), 400, 200, &s).unwrap();
        d.run(&parse("scroll 150 50 99").unwrap(), 400, 200, &s).unwrap();
        d.own.lock().unwrap().window = Some(Rect::new(300, 0, 400, 200));
        assert!(d.run(&parse(r#"click 350 50 "x""#).unwrap(), 400, 200, &s).is_err());
        assert_eq!(*fake.done.lock().unwrap(), vec!["click 150 50 false false", "type x", "scroll 150 50 20"]);
    }

    #[test]
    fn background_uses_named_things_only() {
        let (mut d, fake) = desk(Fake { wins: Mutex::new(vec![win("Doc", "Pages", (0, 0, 400, 200), 1)]), ..Default::default() });
        assert!(d.aim("", true, None).unwrap_err().contains("Click the app"));
        d.aim("", true, Some(WinId { pid: 1, num: 1 })).unwrap();
        assert_eq!(d.only, "Pages");
        let s = Stop::default();
        assert!(matches!(d.run(&parse(r#"click 1 1 "x""#).unwrap(), 400, 200, &s), Err(ActError::Failed(m)) if m.contains("named buttons")));
        assert!(d.run(&parse("scroll 1 1 3").unwrap(), 400, 200, &s).is_err());
        assert!(fake.done.lock().unwrap().is_empty());
    }

    #[test]
    fn launch_best_match() {
        let apps: Vec<(String, String)> = ["Uninstall Spotify", "Spotify", "Microsoft Word", "Calculator Plus", "Calculator"]
            .iter()
            .map(|a| (a.to_string(), a.to_string()))
            .collect();
        assert_eq!(best_app("spotify", &apps).unwrap().0, "Spotify");
        assert_eq!(best_app("calc", &apps).unwrap().0, "Calculator");
        assert_eq!(best_app("word microsoft", &apps).unwrap().0, "Microsoft Word");
        assert!(best_app("photoshop", &apps).is_none());
        assert!(best_app("", &apps).is_none());
    }

    #[test]
    fn settle_returns_on_a_still_screen() {
        let (d, _) = desk(Fake::default());
        let t = Instant::now();
        d.settle(&Stop::default());
        assert!(t.elapsed() >= Duration::from_millis(340) && t.elapsed() < Duration::from_secs(2));
    }
}
