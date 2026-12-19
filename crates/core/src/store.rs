//! Small files in ~/.deepdive, written so that a crash or a full disk midway leaves the old one whole (SPEC 9, 18).

use std::fs;
use std::io;
use std::path::Path;

pub fn keep(path: &Path, text: &str) -> io::Result<()> {
    if let Some(dir) = path.parent() {
        fs::create_dir_all(dir)?;
    }
    let mut part = path.as_os_str().to_owned();
    part.push(".part");
    fs::write(&part, text)?;
    fs::rename(&part, path)
}

pub fn read(path: &Path) -> Option<String> {
    fs::read_to_string(path).ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn replaces_whole() {
        let dir = std::env::temp_dir().join(format!("dd-store-{}", std::process::id()));
        let file = dir.join("a").join("x.json");
        keep(&file, "one").unwrap();
        keep(&file, "two").unwrap();
        assert_eq!(read(&file).as_deref(), Some("two"));
        assert!(!dir.join("a").join("x.json.part").exists());
        let _ = fs::remove_dir_all(dir);
    }
}
