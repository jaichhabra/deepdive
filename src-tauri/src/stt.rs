//! Speech to text (SPEC 10.1): OpenAI's transcription API when OpenAI is the provider, else Whisper "base" on
//! this computer (downloaded once from Hugging Face), else Windows' own recogniser.

use std::io::{Read, Write};
use std::path::PathBuf;
use std::sync::Mutex;
use std::time::Duration;

use whisper_rs::{FullParams, SamplingStrategy, WhisperContext, WhisperContextParameters};

use crate::audio::wav;

const MODEL_URL: &str = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin";
const MODEL_BYTES: u64 = 140_000_000; // a smaller file is a broken download

static WHISPER: Mutex<Option<WhisperContext>> = Mutex::new(None);
static LOADING: Mutex<()> = Mutex::new(());

pub fn model_path() -> PathBuf {
    crate::controller::home().join("whisper").join("ggml-base.bin")
}

/// Whisper's model is on this computer.
pub fn downloaded() -> bool {
    std::fs::metadata(model_path()).map(|m| m.len() >= MODEL_BYTES).unwrap_or(false)
}

/// The first local transcription downloads the model (~140 MB).
pub fn first_time() -> bool {
    WHISPER.lock().unwrap().is_none() && !downloaded()
}

fn download() -> Result<(), String> {
    let path = model_path();
    std::fs::create_dir_all(path.parent().unwrap()).map_err(|e| e.to_string())?;
    let part = path.with_extension("part");
    let client = reqwest::blocking::Client::builder().timeout(Duration::from_secs(900)).build().map_err(|e| e.to_string())?;
    let mut res = client.get(MODEL_URL).send().map_err(|e| format!("couldn't download speech recognition: {e}"))?;
    if !res.status().is_success() {
        return Err(format!("couldn't download speech recognition ({})", res.status()));
    }
    let mut file = std::fs::File::create(&part).map_err(|e| e.to_string())?;
    let mut buf = vec![0u8; 1 << 16];
    loop {
        let n = res.read(&mut buf).map_err(|e| format!("the download stopped: {e}"))?;
        if n == 0 {
            break;
        }
        file.write_all(&buf[..n]).map_err(|e| e.to_string())?;
    }
    file.sync_all().map_err(|e| e.to_string())?;
    if std::fs::metadata(&part).map(|m| m.len()).unwrap_or(0) < MODEL_BYTES {
        let _ = std::fs::remove_file(&part);
        return Err("the speech recognition download was incomplete".into());
    }
    std::fs::rename(&part, &path).map_err(|e| e.to_string())
}

fn load(fetch: bool) -> Result<(), String> {
    let _one = LOADING.lock().unwrap(); // one thread at a time downloads and loads it
    if WHISPER.lock().unwrap().is_some() {
        return Ok(());
    }
    if !downloaded() {
        if !fetch {
            return Err("not downloaded".into());
        }
        download()?;
    }
    whisper_rs::install_logging_hooks();
    let ctx = WhisperContext::new_with_params(model_path(), WhisperContextParameters::default())
        .map_err(|e| format!("speech recognition couldn't start: {e}"))?;
    *WHISPER.lock().unwrap() = Some(ctx);
    Ok(())
}

/// Load Whisper ahead of time (while someone is still talking). Quietly does nothing if it isn't downloaded.
pub fn warm() {
    let _ = load(false);
}

/// Whisper on this computer. `language`: one it heard before in this talk, to skip guessing again.
/// Returns the text and the language it heard.
pub fn local(pcm: &[i16], language: Option<&str>) -> Result<(String, Option<String>), String> {
    load(true)?;
    let samples: Vec<f32> = pcm.iter().map(|&s| s as f32 / 32768.0).collect();
    let guard = WHISPER.lock().unwrap();
    let ctx = guard.as_ref().ok_or("speech recognition isn't ready")?;
    let mut state = ctx.create_state().map_err(|e| e.to_string())?;
    let mut params = FullParams::new(SamplingStrategy::Greedy { best_of: 1 });
    params.set_language(Some(language.unwrap_or("auto")));
    params.set_no_context(true);
    params.set_no_timestamps(true);
    params.set_suppress_nst(true);
    params.set_print_progress(false);
    params.set_print_realtime(false);
    params.set_print_special(false);
    params.set_n_threads(std::thread::available_parallelism().map(|n| n.get().min(8) as i32).unwrap_or(4));
    state.full(params, &samples).map_err(|e| e.to_string())?;
    let text: Vec<String> = state.as_iter().filter_map(|s| s.to_str_lossy().ok().map(|t| t.trim().to_string())).collect();
    let heard = whisper_rs::get_lang_str(state.full_lang_id_from_state()).map(String::from);
    Ok((clean(&text.join(" ")), heard))
}

/// Whisper writes "[BLANK_AUDIO]" and "(music)" for sounds that aren't words.
fn clean(text: &str) -> String {
    let mut out = String::new();
    let mut depth = 0;
    for c in text.chars() {
        match c {
            '[' | '(' => depth += 1,
            ']' | ')' => depth = (depth - 1).max(0),
            _ if depth == 0 => out.push(c),
            _ => {}
        }
    }
    out.split_whitespace().collect::<Vec<_>>().join(" ")
}

pub fn openai(pcm: &[i16], key: &str) -> Result<String, String> {
    let part = reqwest::blocking::multipart::Part::bytes(wav(pcm)).file_name("a.wav").mime_str("audio/wav").map_err(|e| e.to_string())?;
    let form = reqwest::blocking::multipart::Form::new().text("model", "whisper-1").part("file", part);
    let res = reqwest::blocking::Client::new()
        .post("https://api.openai.com/v1/audio/transcriptions")
        .bearer_auth(key)
        .multipart(form)
        .timeout(Duration::from_secs(60))
        .send()
        .map_err(|e| e.to_string())?;
    let status = res.status();
    let body: serde_json::Value = res.json().map_err(|e| e.to_string())?;
    if !status.is_success() {
        let msg = body["error"]["message"].as_str().unwrap_or("").to_string();
        return Err(format!("OpenAI couldn't transcribe it ({status}). {msg}").trim().to_string());
    }
    Ok(body["text"].as_str().unwrap_or("").trim().to_string())
}

#[cfg(target_os = "windows")]
fn windows(pcm: &[i16]) -> Result<String, String> {
    use std::os::windows::process::CommandExt;
    const SCRIPT: &str = r#"
Add-Type -AssemblyName System.Speech
$r = New-Object System.Speech.Recognition.SpeechRecognitionEngine
$r.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
$r.SetInputToWaveFile($env:DEEPDIVE_WAV)
while ($true) { $x = $r.Recognize(); if ($x -eq $null) { break }; $x.Text }
$r.Dispose()
"#;
    let dir = std::env::temp_dir().join(format!("deepdive-{}", std::process::id()));
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let path = dir.join("clip.wav");
    std::fs::write(&path, wav(pcm)).map_err(|e| e.to_string())?;
    let out = std::process::Command::new("powershell")
        .args(["-NoProfile", "-NonInteractive", "-Command", SCRIPT])
        .env("DEEPDIVE_WAV", &path)
        .creation_flags(0x0800_0000) // no console window
        .output();
    let _ = std::fs::remove_dir_all(&dir);
    let out = out.map_err(|e| e.to_string())?;
    if !out.status.success() {
        return Err(format!("Windows speech recognition failed: {}", String::from_utf8_lossy(&out.stderr).chars().take(200).collect::<String>()));
    }
    Ok(String::from_utf8_lossy(&out.stdout).split_whitespace().collect::<Vec<_>>().join(" "))
}

/// What was said, the engine's name and the language heard. `openai_key` only when OpenAI is the provider.
pub fn transcribe(pcm: &[i16], openai_key: Option<&str>, language: Option<&str>) -> Result<(String, &'static str, Option<String>), String> {
    if let Some(key) = openai_key.filter(|k| !k.is_empty()) {
        return Ok((openai(pcm, key)?, "OpenAI", None));
    }
    match local(pcm, language) {
        Ok((text, lang)) => Ok((text, "Whisper on this computer", lang)),
        #[cfg(target_os = "windows")]
        Err(_) => Ok((windows(pcm)?, "Windows speech", None)),
        #[cfg(not(target_os = "windows"))]
        Err(e) => Err(e),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Downloads Whisper's model once. `cargo test -p deepdive -- --ignored whisper_hears`
    #[test]
    #[ignore]
    #[cfg(target_os = "macos")]
    fn whisper_hears_the_system_voice() {
        let dir = std::env::temp_dir().join(format!("deepdive-test-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("a.wav");
        let ok = std::process::Command::new("say")
            .args(["-o", path.to_str().unwrap(), "--data-format=LEI16@16000", "Open the calculator please"])
            .status()
            .unwrap();
        assert!(ok.success());
        let bytes = std::fs::read(&path).unwrap();
        let at = bytes.windows(4).position(|w| w == b"data").unwrap() + 8;
        let pcm: Vec<i16> = bytes[at..].as_chunks::<2>().0.iter().map(|b| i16::from_le_bytes([b[0], b[1]])).collect();
        let (text, lang) = local(&pcm, None).unwrap();
        let _ = std::fs::remove_dir_all(&dir);
        assert!(text.to_lowercase().contains("calculator"), "{text}");
        assert_eq!(lang.as_deref(), Some("en"));
    }

    #[test]
    fn sounds_are_not_words() {
        assert_eq!(clean(" [BLANK_AUDIO] "), "");
        assert_eq!(clean("Open (music) Chrome"), "Open Chrome");
    }
}
