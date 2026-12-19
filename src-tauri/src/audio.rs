//! The microphone (SPEC 10.1): one stream at a time, mixed down to 16 kHz mono 16-bit, with a live level.
//! Recordings stay in memory until they become text.

use std::sync::mpsc::{channel, Sender};
use std::sync::{Arc, Mutex};

use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use cpal::{FromSample, SampleFormat, SizedSample};
use deepdive_core::voice::{loudness, RATE};

/// What a running stream hands over: each piece as it comes, to `give` if set, else kept.
pub type Give = Box<dyn FnMut(&[i16], f32) + Send>;

#[derive(Default)]
struct Shared {
    frames: Vec<i16>,
    level: f32,
    give: Option<Give>,
}

/// The microphone. `start` and `stop` may be called from any thread; a stream that is forgotten keeps
/// recording, so there is only ever one, owned by its own thread and closed when told.
/// Opens a stream on the thread that will own it; dropping what it returns closes the stream.
type Opener = fn(Arc<Mutex<Shared>>, u32) -> Result<Box<dyn std::any::Any>, String>;

pub struct Recorder {
    shared: Arc<Mutex<Shared>>,
    /// One start or stop at a time, so overlapping clicks can never leave a stream open.
    gate: Mutex<()>,
    close: Mutex<Option<(Sender<()>, std::thread::JoinHandle<()>)>>,
    opener: Opener,
}

impl Default for Recorder {
    fn default() -> Self {
        Recorder { shared: Arc::default(), gate: Mutex::default(), close: Mutex::default(), opener: |s, r| Ok(Box::new(open(s, r)?)) }
    }
}

/// Turns the device's rate and channels into 16 kHz mono, one callback at a time.
struct Down {
    step: f64, // input frames per output sample
    at: f64,   // where the next output sample falls, in input frames from the start of this piece
    prev: f32,
}

impl Down {
    fn feed(&mut self, mono: &[f32], out: &mut Vec<i16>) {
        let n = mono.len() as f64;
        while self.at < n {
            let i = self.at.floor();
            let f = (self.at - i) as f32;
            let a = if i < 0.0 { self.prev } else { mono[i as usize] };
            let b = mono[((i + 1.0) as usize).min(mono.len() - 1)];
            out.push(((a + (b - a) * f).clamp(-1.0, 1.0) * 32767.0) as i16);
            self.at += self.step;
        }
        self.at -= n;
        self.prev = *mono.last().unwrap_or(&0.0);
    }
}

fn mono<T>(data: &[T], channels: usize) -> Vec<f32>
where
    T: SizedSample,
    f32: FromSample<T>,
{
    data.chunks(channels.max(1))
        .map(|frame| frame.iter().map(|&s| s.to_sample::<f32>()).sum::<f32>() / frame.len() as f32)
        .collect()
}

impl Recorder {
    pub fn level(&self) -> f32 {
        self.shared.lock().unwrap().level
    }

    /// Opens the default microphone at 16 kHz. `give(pcm, level)` gets each piece as it comes; then nothing is kept.
    pub fn start(&self, give: Option<Give>) -> Result<(), String> {
        self.start_at(RATE, give)
    }

    /// The same at another rate (live calls with OpenAI take 24 kHz).
    pub fn start_at(&self, rate: u32, give: Option<Give>) -> Result<(), String> {
        let _one = self.gate.lock().unwrap();
        self.close_stream();
        {
            let mut s = self.shared.lock().unwrap();
            s.frames.clear();
            s.level = 0.0;
            s.give = give;
        }
        let (ready_tx, ready_rx) = channel::<Result<(), String>>();
        let (close_tx, close_rx) = channel::<()>();
        let (shared, opener) = (self.shared.clone(), self.opener);
        // cpal's stream may not move between threads, so it lives and dies on this one.
        let thread = std::thread::spawn(move || {
            let stream = match opener(shared, rate) {
                Ok(s) => s,
                Err(e) => {
                    let _ = ready_tx.send(Err(e));
                    return;
                }
            };
            let _ = ready_tx.send(Ok(()));
            let _ = close_rx.recv(); // until told, or the Recorder is gone
            drop(stream);
        });
        match ready_rx.recv() {
            Ok(Ok(())) => {
                *self.close.lock().unwrap() = Some((close_tx, thread));
                Ok(())
            }
            Ok(Err(e)) => Err(e),
            Err(_) => Err("the microphone stopped".into()),
        }
    }

    /// Closes the stream and waits until it is really closed.
    fn close_stream(&self) {
        let open = self.close.lock().unwrap().take();
        if let Some((tx, thread)) = open {
            let _ = tx.send(());
            let _ = thread.join();
        }
    }

    /// What was heard since the last cut, and keep recording. None if too short to be speech.
    pub fn cut(&self) -> Option<Vec<i16>> {
        let pcm = std::mem::take(&mut self.shared.lock().unwrap().frames);
        long_enough(pcm)
    }

    /// Forget all but the last `samples` (kept for the start of a word).
    pub fn keep_last(&self, samples: usize) {
        let mut s = self.shared.lock().unwrap();
        let n = s.frames.len();
        if n > samples {
            s.frames.drain(..n - samples);
        }
    }

    /// Closes the microphone and returns what it heard, or None for a clip too short to be speech.
    pub fn stop(&self) -> Option<Vec<i16>> {
        let _one = self.gate.lock().unwrap();
        self.close_stream();
        let mut s = self.shared.lock().unwrap();
        s.give = None;
        s.level = 0.0;
        long_enough(std::mem::take(&mut s.frames))
    }
}

fn long_enough(pcm: Vec<i16>) -> Option<Vec<i16>> {
    (pcm.len() >= RATE as usize / 4).then_some(pcm) // a quarter of a second
}

fn open(shared: Arc<Mutex<Shared>>, rate: u32) -> Result<cpal::Stream, String> {
    let host = cpal::default_host();
    let device = host.default_input_device().ok_or("no microphone was found")?;
    let supported = device.default_input_config().map_err(|e| e.to_string())?;
    let format = supported.sample_format();
    let config: cpal::StreamConfig = supported.config();
    let channels = config.channels as usize;
    let mut down = Down { step: config.sample_rate as f64 / rate as f64, at: 0.0, prev: 0.0 };
    let mut take = move |mono: Vec<f32>| {
        let mut pcm = Vec::with_capacity(mono.len());
        down.feed(&mono, &mut pcm);
        let level = loudness(&pcm);
        let mut s = shared.lock().unwrap();
        s.level = level;
        if let Some(give) = s.give.as_mut() {
            give(&pcm, level);
        } else {
            s.frames.extend_from_slice(&pcm);
        }
    };
    let err = |e: cpal::Error| eprintln!("microphone: {e}");
    let stream = match format {
        SampleFormat::F32 => device.build_input_stream(config, move |d: &[f32], _: &_| take(mono(d, channels)), err, None),
        SampleFormat::I16 => device.build_input_stream(config, move |d: &[i16], _: &_| take(mono(d, channels)), err, None),
        SampleFormat::I32 => device.build_input_stream(config, move |d: &[i32], _: &_| take(mono(d, channels)), err, None),
        SampleFormat::U16 => device.build_input_stream(config, move |d: &[u16], _: &_| take(mono(d, channels)), err, None),
        SampleFormat::F64 => device.build_input_stream(config, move |d: &[f64], _: &_| take(mono(d, channels)), err, None),
        other => return Err(format!("the microphone's format ({other}) isn't supported")),
    }
    .map_err(|e| e.to_string())?;
    stream.play().map_err(|e| e.to_string())?;
    Ok(stream)
}

#[derive(Default)]
struct Play {
    queue: std::collections::VecDeque<i16>,
    /// Samples played since this reply began, to tell the model how much was really heard.
    sent: usize,
    level: f32,
}

/// Plays a live reply as it arrives (24 kHz mono 16-bit), and can be cut off at once.
pub struct Player {
    rate: u32,
    play: Arc<Mutex<Play>>,
    close: Mutex<Option<Sender<()>>>,
}

impl Player {
    pub fn new(rate: u32) -> Self {
        Player { rate, play: Arc::default(), close: Mutex::default() }
    }

    pub fn start(&self) -> Result<(), String> {
        let (ready_tx, ready_rx) = channel::<Result<(), String>>();
        let (close_tx, close_rx) = channel::<()>();
        let (play, rate) = (self.play.clone(), self.rate);
        std::thread::spawn(move || {
            let stream = match speaker(play, rate) {
                Ok(s) => s,
                Err(e) => {
                    let _ = ready_tx.send(Err(e));
                    return;
                }
            };
            let _ = ready_tx.send(Ok(()));
            let _ = close_rx.recv();
            drop(stream);
        });
        ready_rx.recv().map_err(|_| "the speaker stopped".to_string())??;
        *self.close.lock().unwrap() = Some(close_tx);
        Ok(())
    }

    pub fn add(&self, pcm: &[i16]) {
        let mut p = self.play.lock().unwrap();
        if p.queue.is_empty() {
            p.sent = 0;
        }
        p.queue.extend(pcm);
    }

    /// Stop talking. Returns how many milliseconds of the reply had been heard.
    pub fn cut(&self) -> f64 {
        let mut p = self.play.lock().unwrap();
        p.queue.clear();
        let heard = std::mem::take(&mut p.sent);
        heard as f64 * 1000.0 / self.rate as f64
    }

    pub fn speaking(&self) -> bool {
        !self.play.lock().unwrap().queue.is_empty()
    }

    pub fn level(&self) -> f32 {
        self.play.lock().unwrap().level
    }

    pub fn stop(&self) {
        if let Some(tx) = self.close.lock().unwrap().take() {
            let _ = tx.send(());
        }
        self.play.lock().unwrap().queue.clear();
    }
}

fn speaker(play: Arc<Mutex<Play>>, rate: u32) -> Result<cpal::Stream, String> {
    let device = cpal::default_host().default_output_device().ok_or("no speaker was found")?;
    let supported = device.default_output_config().map_err(|e| e.to_string())?;
    if supported.sample_format() != SampleFormat::F32 {
        return Err(format!("the speaker's format ({}) isn't supported", supported.sample_format()));
    }
    let config: cpal::StreamConfig = supported.config();
    let channels = config.channels as usize;
    let step = rate as f64 / config.sample_rate as f64; // source samples per output frame
    let (mut at, mut prev, mut next) = (0.0f64, 0.0f32, 0.0f32);
    let fill = move |out: &mut [f32], _: &cpal::OutputCallbackInfo| {
        let mut p = play.lock().unwrap();
        let mut taken = vec![];
        for frame in out.chunks_mut(channels.max(1)) {
            at += step;
            while at >= 1.0 {
                at -= 1.0;
                prev = next;
                next = match p.queue.pop_front() {
                    Some(s) => {
                        p.sent += 1;
                        taken.push(s);
                        s as f32 / 32768.0
                    }
                    None => 0.0,
                };
            }
            let v = prev + (next - prev) * at as f32;
            frame.iter_mut().for_each(|s| *s = v);
        }
        p.level = if taken.is_empty() { 0.0 } else { loudness(&taken) };
    };
    let stream = device
        .build_output_stream(config, fill, |e| eprintln!("speaker: {e}"), None)
        .map_err(|e| e.to_string())?;
    stream.play().map_err(|e| e.to_string())?;
    Ok(stream)
}

/// 16-bit samples as a WAV file, for services that want a file.
pub fn wav(pcm: &[i16]) -> Vec<u8> {
    let data = (pcm.len() * 2) as u32;
    let mut out = Vec::with_capacity(44 + data as usize);
    out.extend_from_slice(b"RIFF");
    out.extend_from_slice(&(36 + data).to_le_bytes());
    out.extend_from_slice(b"WAVEfmt ");
    out.extend_from_slice(&16u32.to_le_bytes());
    out.extend_from_slice(&1u16.to_le_bytes()); // PCM
    out.extend_from_slice(&1u16.to_le_bytes()); // mono
    out.extend_from_slice(&RATE.to_le_bytes());
    out.extend_from_slice(&(RATE * 2).to_le_bytes());
    out.extend_from_slice(&2u16.to_le_bytes());
    out.extend_from_slice(&16u16.to_le_bytes());
    out.extend_from_slice(b"data");
    out.extend_from_slice(&data.to_le_bytes());
    for s in pcm {
        out.extend_from_slice(&s.to_le_bytes());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn down_samples_48k_to_16k() {
        let mut d = Down { step: 3.0, at: 0.0, prev: 0.0 };
        let mut out = vec![];
        d.feed(&[0.5; 4800], &mut out);
        d.feed(&[0.5; 4800], &mut out);
        assert_eq!(out.len(), 3200);
        assert!(out.iter().all(|&s| (s - 16383).abs() <= 1));
    }

    use std::sync::atomic::{AtomicUsize, Ordering::SeqCst};

    static OPEN: AtomicUsize = AtomicUsize::new(0);
    static MOST: AtomicUsize = AtomicUsize::new(0);

    /// A stand-in microphone that counts how many of its streams are open at once.
    struct Token;
    impl Drop for Token {
        fn drop(&mut self) {
            OPEN.fetch_sub(1, SeqCst);
        }
    }
    fn stand_in(_: Arc<Mutex<Shared>>, _: u32) -> Result<Box<dyn std::any::Any>, String> {
        let now = OPEN.fetch_add(1, SeqCst) + 1;
        MOST.fetch_max(now, SeqCst);
        std::thread::sleep(std::time::Duration::from_millis(2)); // opening takes a moment
        Ok(Box::new(Token))
    }

    #[test]
    fn the_microphone_opens_once_and_always_closes_under_rapid_clicks() {
        let rec = Arc::new(Recorder { opener: stand_in, ..Recorder::default() });
        let clicks: Vec<_> = (0..8)
            .map(|i| {
                let rec = rec.clone();
                std::thread::spawn(move || {
                    for j in 0..25 {
                        if (i + j) % 2 == 0 {
                            let _ = rec.start(None);
                        } else {
                            rec.stop();
                        }
                    }
                })
            })
            .collect();
        for c in clicks {
            c.join().unwrap();
        }
        rec.stop();
        assert_eq!(MOST.load(SeqCst), 1, "never two streams at once");
        assert_eq!(OPEN.load(SeqCst), 0, "closed in the end");
    }

    #[test]
    fn mono_averages_channels() {
        assert_eq!(mono(&[1.0f32, 0.0, 0.5, 0.5], 2), vec![0.5, 0.5]);
    }

    #[test]
    fn wav_header() {
        let w = wav(&[0, 1, -1]);
        assert_eq!(&w[..4], b"RIFF");
        assert_eq!(w.len(), 44 + 6);
        assert_eq!(u32::from_le_bytes(w[24..28].try_into().unwrap()), 16_000);
    }
}
