//! Buttons and fields named by the OS accessibility service (SPEC 7), and screen geometry.

use std::fmt;

use serde::{Deserialize, Serialize};

pub const ELEMENT_LIMIT: usize = 120;

/// (left, top, right, bottom) in screen coordinates (points on macOS, pixels on Windows).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct Rect {
    pub l: i32,
    pub t: i32,
    pub r: i32,
    pub b: i32,
}

impl Rect {
    pub fn new(l: i32, t: i32, r: i32, b: i32) -> Self {
        Rect { l, t, r, b }
    }
    pub fn contains(&self, x: i32, y: i32) -> bool {
        self.l <= x && x <= self.r && self.t <= y && y <= self.b
    }
    pub fn contains_half_open(&self, x: i32, y: i32) -> bool {
        self.l <= x && x < self.r && self.t <= y && y < self.b
    }
    pub fn centre(&self) -> (i32, i32) {
        ((self.l + self.r) / 2, (self.t + self.b) / 2)
    }
    pub fn width(&self) -> i32 {
        self.r - self.l
    }
    pub fn height(&self) -> i32 {
        self.b - self.t
    }
}

/// A window, as the platform identifies it: a handle on Windows; (pid, window number) on macOS.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct WinId {
    pub pid: i64,
    pub num: i64,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct WinInfo {
    pub title: String,
    pub app: String,
    pub rect: Rect,
    pub id: WinId,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Element {
    pub role: String,
    pub name: String,
    pub rect: Rect,
    pub window: WinId,
    pub has_text: bool,
    /// The platform's own handle for it, valid until the next listing.
    pub handle: u64,
    /// Centre, in screenshot pixels.
    pub at: (i32, i32),
}

impl Element {
    pub fn test(role: &str, name: &str, has_text: bool) -> Self {
        Element {
            role: role.into(),
            name: name.into(),
            rect: Rect::default(),
            window: WinId::default(),
            has_text,
            handle: 0,
            at: (0, 0),
        }
    }
}

impl fmt::Display for Element {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        if self.name.is_empty() {
            write!(f, "{}", self.role)
        } else {
            write!(f, "{} \"{}\"", self.role, self.name)
        }
    }
}

/// Names come from whatever is on screen: one short line, no quotes to break out of.
pub fn clean_name(text: &str) -> String {
    let one: Vec<&str> = text.split_whitespace().collect();
    one.join(" ").replace('"', "'").chars().take(60).collect()
}

/// Screenshot pixels -> screen coordinates, clamped to the screen.
pub fn to_screen(x: i64, y: i64, image: (u32, u32), screen: (i32, i32)) -> (i32, i32) {
    let sx = (x as f64 * screen.0 as f64 / image.0.max(1) as f64).round() as i64;
    let sy = (y as f64 * screen.1 as f64 / image.1.max(1) as f64).round() as i64;
    (sx.clamp(0, screen.0 as i64 - 1) as i32, sy.clamp(0, screen.1 as i64 - 1) as i32)
}

/// Where a window can go so that it covers none of these points -> (left, top), or None to stay put.
pub fn aside(rect: Rect, points: &[(i32, i32)], screen: (i32, i32), margin: i32) -> Option<(i32, i32)> {
    let (wide, tall, gap) = (rect.width(), rect.height(), 24);
    let covers = |x: i32, y: i32| {
        points.iter().any(|&(px, py)| x - margin <= px && px <= x + wide + margin && y - margin <= py && py <= y + tall + margin)
    };
    if !covers(rect.l, rect.t) {
        return None;
    }
    let right = (screen.0 - wide - gap).max(0);
    let low = (screen.1 - tall - gap * 3).max(0); // above the taskbar
    [(right, low), (right, gap), (gap, low), (gap, gap), ((screen.0 - wide) / 2, low)]
        .into_iter()
        .filter(|&(x, y)| !covers(x, y))
        .min_by_key(|&(x, y)| (x - rect.l).abs() + (y - rect.t).abs())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn screen_mapping_clamps() {
        assert_eq!(to_screen(640, 400, (1280, 800), (2560, 1600)), (1280, 800));
        assert_eq!(to_screen(5000, -3, (1280, 800), (1440, 900)), (1439, 0));
    }

    #[test]
    fn steps_aside() {
        let rect = Rect::new(1000, 500, 1400, 1200);
        assert_eq!(aside(rect, &[(100, 100)], (1920, 1080), 44), None);
        let place = aside(rect, &[(1100, 600)], (1920, 1080), 44).unwrap();
        assert!(!(place.0 - 44 <= 1100 && 1100 <= place.0 + 400 + 44 && place.1 - 44 <= 600 && 600 <= place.1 + 700 + 44));
    }

    #[test]
    fn names_are_one_clean_line() {
        assert_eq!(clean_name("  Say \"hi\"\n now "), "Say 'hi' now");
        assert_eq!(clean_name(&"x".repeat(100)).len(), 60);
    }
}
