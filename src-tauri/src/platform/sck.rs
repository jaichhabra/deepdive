//! ScreenCaptureKit screenshots (macOS 14+), which replace the deprecated CGWindowListCreateImage (SPEC 14).
//! Its answers come back on a queue of its own; each call here waits for one, at most a few seconds.

use std::ptr::NonNull;
use std::sync::mpsc::channel;
use std::time::Duration;

use block2::RcBlock;
use objc2::rc::Retained;
use objc2::AllocAnyThread;
use objc2_core_foundation::CFRetained;
use objc2_core_graphics::{CGImage, CGMainDisplayID};
use objc2_foundation::{NSArray, NSError, NSOperatingSystemVersion, NSProcessInfo};
use objc2_screen_capture_kit::{SCContentFilter, SCScreenshotManager, SCShareableContent, SCStreamConfiguration, SCWindow};

const WAIT: Duration = Duration::from_secs(4);

/// Answers handed from ScreenCaptureKit's queue to the thread that asked. Only one thread holds each at a time.
struct Handed<T>(T);
unsafe impl<T> Send for Handed<T> {}

fn problem(e: *mut NSError) -> String {
    if e.is_null() {
        return "macOS gave no answer.".into();
    }
    unsafe { (*e).localizedDescription() }.to_string()
}

/// Screenshots by ScreenCaptureKit need macOS 14.
pub fn available() -> bool {
    let at_least = NSOperatingSystemVersion { majorVersion: 14, minorVersion: 0, patchVersion: 0 };
    NSProcessInfo::processInfo().isOperatingSystemAtLeastVersion(at_least)
}

fn content() -> Result<Retained<SCShareableContent>, String> {
    let (tx, rx) = channel::<Result<Handed<Retained<SCShareableContent>>, String>>();
    let block = RcBlock::new(move |c: *mut SCShareableContent, e: *mut NSError| {
        let answer = match unsafe { Retained::retain(c) } {
            Some(c) => Ok(Handed(c)),
            None => Err(problem(e)),
        };
        let _ = tx.send(answer);
    });
    unsafe { SCShareableContent::getShareableContentWithCompletionHandler(&block) };
    rx.recv_timeout(WAIT).map_err(|_| "macOS took too long to list the screen.".to_string())?.map(|h| h.0)
}

fn shoot(filter: &SCContentFilter, width: usize, height: usize, window: bool) -> Result<CFRetained<CGImage>, String> {
    let config = unsafe { SCStreamConfiguration::new() };
    unsafe {
        config.setWidth(width.max(1));
        config.setHeight(height.max(1));
        config.setShowsCursor(false);
        if window {
            config.setIgnoreShadowsSingleWindow(true);
        }
    }
    let (tx, rx) = channel::<Result<Handed<CFRetained<CGImage>>, String>>();
    let block = RcBlock::new(move |img: *mut CGImage, e: *mut NSError| {
        let answer = match NonNull::new(img) {
            Some(p) => Ok(Handed(unsafe { CFRetained::retain(p) })),
            None => Err(problem(e)),
        };
        let _ = tx.send(answer);
    });
    unsafe { SCScreenshotManager::captureImageWithFilter_configuration_completionHandler(filter, &config, Some(&block)) };
    rx.recv_timeout(WAIT).map_err(|_| "macOS took too long to take the picture.".to_string())?.map(|h| h.0)
}

/// The main display, at its full pixel size.
pub fn screen() -> Result<CFRetained<CGImage>, String> {
    let content = content()?;
    let main = CGMainDisplayID();
    let displays = unsafe { content.displays() };
    let display = displays.iter().find(|d| unsafe { d.displayID() } == main).ok_or("The main display wasn't listed.")?;
    let none: Retained<NSArray<SCWindow>> = NSArray::new();
    let filter = unsafe { SCContentFilter::initWithDisplay_excludingWindows(SCContentFilter::alloc(), &display, &none) };
    let scale = unsafe { filter.pointPixelScale() }.max(1.0) as f64;
    let (w, h) = unsafe { (display.width() as f64 * scale, display.height() as f64 * scale) };
    shoot(&filter, w.round() as usize, h.round() as usize, false)
}

/// One window's own pixels, even where something covers it.
pub fn window(id: u32) -> Result<CFRetained<CGImage>, String> {
    let content = content()?;
    let windows = unsafe { content.windows() };
    let win = windows.iter().find(|w| unsafe { w.windowID() } == id).ok_or("That window wasn't listed.")?;
    let filter = unsafe { SCContentFilter::initWithDesktopIndependentWindow(SCContentFilter::alloc(), &win) };
    let scale = unsafe { filter.pointPixelScale() }.max(1.0) as f64;
    let frame = unsafe { win.frame() };
    shoot(&filter, (frame.size.width * scale).round() as usize, (frame.size.height * scale).round() as usize, true)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Needs Screen Recording. `cargo test -p deepdive -- --ignored sck_`
    #[test]
    #[ignore]
    fn sck_takes_the_screen() {
        assert!(available());
        let image = screen().unwrap();
        let (w, h) = (CGImage::width(Some(&image)), CGImage::height(Some(&image)));
        assert!(w > 100 && h > 100, "{w}x{h}");
    }
}
