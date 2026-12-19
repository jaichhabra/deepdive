//! Loudness, end of speech, phrases and the wake phrase (SPEC 10). Pure functions over levels and text.

pub const RATE: u32 = 16_000;

/// 0 (silence) to 1 (loud) for a piece of 16-bit audio, on a scale that suits a meter (-52 dB .. -12 dB).
pub fn loudness(samples: &[i16]) -> f32 {
    if samples.is_empty() {
        return 0.0;
    }
    let sum: f64 = samples.iter().map(|&s| (s as f64) * (s as f64)).sum();
    let rms = (sum / samples.len() as f64).sqrt() / 32768.0;
    (((20.0 * (rms + 1e-6).log10() + 52.0) / 40.0) as f32).clamp(0.0, 1.0)
}

#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum Verdict {
    Listen,
    /// After speech and a pause
    Done,
    /// Nothing came
    Silent,
}

/// Decides when someone has finished talking (SPEC 10.1).
pub struct Endpoint {
    pub speech: f32,
    pub pause: f64,
    pub patience: f64,
    pub longest: f64,
    start: Option<f64>,
    last: f64,
    pub heard: u32,
}

impl Default for Endpoint {
    fn default() -> Self {
        Endpoint { speech: 0.28, pause: 1.4, patience: 8.0, longest: 45.0, start: None, last: 0.0, heard: 0 }
    }
}

impl Endpoint {
    pub fn feed(&mut self, level: f32, now: f64) -> Verdict {
        if self.start.is_none() {
            self.start = Some(now);
            self.last = now;
        }
        let start = self.start.unwrap();
        if level > self.speech {
            self.heard += 1;
            self.last = now;
        }
        if self.heard < 3 {
            // a click or a cough is not a question
            return if now - start > self.patience { Verdict::Silent } else { Verdict::Listen };
        }
        if now - self.last > self.pause || now - start > self.longest {
            return Verdict::Done;
        }
        Verdict::Listen
    }
}

#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum Cut {
    Listen,
    /// One instruction ended
    Phrase,
    /// A long silence
    Quiet,
}

/// Cuts talking into instructions at short pauses, so each can be carried out while the next is said (SPEC 10.3).
pub struct Phrases {
    pub speech: f32,
    pub pause: f64,
    pub patience: f64,
    pub longest: f64,
    start: Option<f64>,
    last: f64,
    began: f64,
    pub heard: u32,
    pub any: bool,
}

impl Default for Phrases {
    fn default() -> Self {
        Phrases { speech: 0.28, pause: 0.6, patience: 8.0, longest: 12.0, start: None, last: 0.0, began: 0.0, heard: 0, any: false }
    }
}

impl Phrases {
    pub fn reset(&mut self, now: f64) {
        self.heard = 0;
        self.start = Some(now);
    }

    pub fn feed(&mut self, level: f32, now: f64) -> Cut {
        if self.start.is_none() {
            self.start = Some(now);
            self.last = now;
        }
        if level > self.speech {
            if self.heard == 0 {
                self.began = now;
            }
            self.heard += 1;
            self.last = now;
        }
        if self.heard >= 3 && (now - self.last > self.pause || now - self.began > self.longest) {
            self.heard = 0;
            self.any = true;
            self.start = Some(now);
            return Cut::Phrase;
        }
        if self.heard < 3 && now - self.start.unwrap().max(self.last) > self.patience {
            return Cut::Quiet;
        }
        Cut::Listen
    }
}

fn plain(word: &str) -> String {
    word.to_lowercase().chars().filter(|c| c.is_alphanumeric() || *c == '_').collect()
}

/// Matching characters by Ratcliff/Obershelp, as Python's difflib counts them.
fn matching(a: &[char], b: &[char]) -> usize {
    let (mut best, mut ai, mut bi) = (0, 0, 0);
    for i in 0..a.len() {
        for j in 0..b.len() {
            let mut k = 0;
            while i + k < a.len() && j + k < b.len() && a[i + k] == b[j + k] {
                k += 1;
            }
            if k > best {
                (best, ai, bi) = (k, i, j);
            }
        }
    }
    if best == 0 {
        return 0;
    }
    best + matching(&a[..ai], &b[..bi]) + matching(&a[ai + best..], &b[bi + best..])
}

/// How alike two strings are, 0 to 1.
pub fn similarity(a: &str, b: &str) -> f64 {
    let (a, b): (Vec<char>, Vec<char>) = (a.chars().collect(), b.chars().collect());
    if a.is_empty() && b.is_empty() {
        return 1.0;
    }
    2.0 * matching(&a, &b) as f64 / (a.len() + b.len()) as f64
}

/// What was said after the wake phrase: Some("") for the phrase alone, None if it didn't start with it.
/// Whisper may join or split words, so the first N, N±1 words are tried.
pub fn after_wake(phrase: &str, text: &str) -> Option<String> {
    let want: Vec<String> = phrase.split_whitespace().map(plain).filter(|w| !w.is_empty()).collect();
    let said: Vec<&str> = text.split_whitespace().collect();
    if want.is_empty() || said.is_empty() {
        return None;
    }
    let target = want.concat();
    let n = want.len();
    let mut sizes = vec![n.saturating_sub(1), n, n + 1];
    sizes.sort();
    sizes.dedup();
    for size in sizes {
        if size == 0 || size > said.len() {
            continue;
        }
        let heard: String = said[..size].iter().map(|w| plain(w)).collect();
        let need = if size >= n { 0.75 } else { 0.85 }; // two words heard as one must be closer
        if similarity(&target, &heard) >= need {
            let rest = said[size..].join(" ");
            return Some(rest.trim_start_matches([' ', ',', '.', '!', '?', ';', ':', '-']).trim().to_string());
        }
    }
    None
}

/// Keeps a live call from hearing itself on loudspeakers (SPEC 10.5). While it talks, only a voice clearly louder
/// than the echo the microphone has been picking up counts as the user interrupting.
pub struct Gate {
    pub above: f32,
    pub needed: u32,
    echo: Option<f32>,
    loud: u32,
}

impl Default for Gate {
    fn default() -> Self {
        Gate { above: 0.18, needed: 3, echo: None, loud: 0 }
    }
}

impl Gate {
    /// Whether this piece of the microphone goes to the model.
    pub fn open(&mut self, level: f32, speaking: bool) -> bool {
        if !speaking {
            self.echo = None;
            self.loud = 0;
            return true;
        }
        let echo = *self.echo.get_or_insert(level.max(0.3));
        self.loud = if level > echo + self.above { self.loud + 1 } else { 0 };
        if self.loud >= self.needed {
            return true;
        }
        if self.loud == 0 {
            self.echo = Some((echo * 0.9 + level * 0.1).max(0.3)); // follows the echo slowly
        }
        false
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn gate_lets_a_louder_voice_through_only() {
        let mut g = Gate::default();
        assert!(g.open(0.1, false));
        assert!(!g.open(0.4, true)); // its own echo
        assert!(!g.open(0.45, true));
        assert!(!g.open(0.7, true));
        assert!(!g.open(0.7, true));
        assert!(g.open(0.7, true)); // three loud pieces in a row
        assert!(!g.open(0.4, true));
        assert!(g.open(0.0, false));
    }

    #[test]
    fn loudness_scale() {
        assert_eq!(loudness(&[]), 0.0);
        assert_eq!(loudness(&[0; 100]), 0.0);
        assert!(loudness(&[30000; 100]) > 0.99);
        let mid = loudness(&[1000; 100]);
        assert!(mid > 0.3 && mid < 0.7, "{mid}");
    }

    #[test]
    fn end_of_speech() {
        let mut e = Endpoint::default();
        assert_eq!(e.feed(0.0, 0.0), Verdict::Listen);
        for i in 1..=5 {
            assert_eq!(e.feed(0.5, i as f64 * 0.1), Verdict::Listen);
        }
        assert_eq!(e.feed(0.0, 1.0), Verdict::Listen);
        assert_eq!(e.feed(0.0, 2.0), Verdict::Done);
        let mut quiet = Endpoint::default();
        quiet.feed(0.5, 0.0); // a cough
        assert_eq!(quiet.feed(0.0, 8.5), Verdict::Silent);
    }

    #[test]
    fn phrases_at_pauses() {
        let mut p = Phrases::default();
        for i in 0..5 {
            p.feed(0.5, i as f64 * 0.1);
        }
        assert_eq!(p.feed(0.0, 1.2), Cut::Phrase);
        assert!(p.any);
        assert_eq!(p.feed(0.0, 5.0), Cut::Listen);
        assert_eq!(p.feed(0.0, 9.5), Cut::Quiet);
    }

    #[test]
    fn difflib_ratio() {
        assert!((similarity("abcd", "bcde") - 0.75).abs() < 1e-9);
        assert_eq!(similarity("heydeepy", "heydeepy"), 1.0);
    }

    #[test]
    fn wake_phrase() {
        assert_eq!(after_wake("Hey Deepy", "Hey Deepy, open Chrome.").as_deref(), Some("open Chrome."));
        assert_eq!(after_wake("Hey Deepy", "hey deepy").as_deref(), Some(""));
        assert_eq!(after_wake("Hey Deepy", "Hey, Deepi! what's this").as_deref(), Some("what's this"));
        assert_eq!(after_wake("Hey Deepy", "Heydeepy open mail").as_deref(), Some("open mail"));
        assert_eq!(after_wake("Hey Deepy", "Hello there everyone"), None);
        assert_eq!(after_wake("Hey Deepy", "the weather is nice"), None);
        assert_eq!(after_wake("", "hey"), None);
    }
}
