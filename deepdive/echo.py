"""Keeps Deepdive from hearing itself on loudspeakers during a live talk.

It knows exactly what it plays. From the first words on it learns how late and how loud that comes back into the
microphone (a Bluetooth speaker can be a third of a second late), then expects it. Sound it can explain that way is
its own voice and is kept from the model; sound it can't explain is somebody talking, and gets through, along with the
moment before, so the first word isn't lost. Nothing is recorded or stored.
"""
import collections
import time

STEP = 0.02  # seconds in one frame
BEFORE, AFTER = 10, 70  # frames the echo may come early (the clocks differ) or late
KEEP = 200  # frames of microphone it learns from: four seconds
FLOOR = -62.0  # dB; quieter than this is nothing
OVER = 8.0  # dB above the expected echo before a band counts as somebody else
FADE = 1.2  # dB a frame: how fast a room goes quiet


class Echo:
    def __init__(self, rate, played=24000):
        import numpy
        self.np, self.sound = numpy, collections.deque()
        self.mic, self.out = _Ear(numpy, rate), _Ear(numpy, played)
        self.ref = numpy.zeros((0, _Ear.BANDS)) + FLOOR  # what was played, frame by frame
        self.soft = self.ref  # the same with the room's echo behind it
        self.gone = 0  # frames dropped from the front of ref
        self.began = self.offset = None
        self.late = self.gain = None  # learned: how many frames late, and how many dB in each band
        self.past = collections.deque(maxlen=KEEP)  # (frame number, microphone bands, whether somebody talked)
        self.noise = numpy.full(_Ear.BANDS, FLOOR)
        self.votes = collections.deque(maxlen=10)
        self.held = collections.deque(maxlen=7)  # the last third of a second that was kept back
        self.count = self.heard_for = self.until = self.learned = 0

    def playing(self, pcm):
        """Called by the speaker with every piece it plays, silence too."""
        self.sound.append((time.monotonic(), pcm))

    def hear(self, pcm, now=None):
        """The pieces of microphone sound to pass on: none while it only hears itself."""
        np = self.np
        self._take_played()
        talking = guarded = False
        for bands in self.mic.frames(pcm):
            if self.began is None:
                return [pcm]  # nothing has been played yet
            if self.offset is None:
                now = time.monotonic() if now is None else now
                self.offset = round((now - self.began) / STEP)  # this frame's place in what is played
            at, self.count = self.offset + self.count, self.count + 1
            near = self._around(at)
            echoing = near is not None and near.max() > FLOOR + 6
            somebody = False
            if echoing:
                guarded = True
                self.heard_for += 1
                somebody = self._somebody(at, bands)
            else:
                self.noise += np.clip(bands - self.noise, -2, .05)  # follows the quiet, not the talking
            self.votes.append(somebody)
            if sum(self.votes) >= 6:
                self.until = at + 35  # people pause between words
            self.past.append((at, bands, somebody or at < self.until or not echoing))
            talking = talking or at < self.until
            if echoing and at - self.learned >= 10:
                self.learned = at
                self._learn()
        if not guarded or talking:
            pieces = [*self.held, pcm] if talking else [pcm]
            self.held.clear()
            return pieces
        self.held.append(pcm)
        return []

    def _take_played(self):
        new = []
        while self.sound:
            at, pcm = self.sound.popleft()
            if self.began is None:
                self.began = at
            new += self.out.frames(pcm)
        if not new:
            return
        np = self.np
        soft, last = [], self.soft[-1] if len(self.soft) else np.full(_Ear.BANDS, FLOOR)
        for bands in new:
            last = np.maximum(bands, last - FADE)
            soft.append(last)
        self.ref = np.vstack([self.ref, new])
        self.soft = np.vstack([self.soft, soft])
        if (extra := len(self.ref) - 1000) > 200:
            self.ref, self.soft, self.gone = self.ref[extra:], self.soft[extra:], self.gone + extra

    def _around(self, at):
        """What was played at any time that this moment could still hear."""
        if self.late is None:
            a, b = at - 45, at + BEFORE  # not known yet: up to 0.9 seconds late
        else:
            a, b = at - self.late - 3, at - self.late + 4
        a, b = max(0, a - self.gone), b - self.gone
        return self.soft[a:b] if b > a and a < len(self.soft) else None

    def _somebody(self, at, bands):
        np = self.np
        quiet = np.maximum(self.noise, FLOOR) + 10
        if self.late is not None:
            expected = self._around(at).max(0) + self.gain
            return int((bands > np.maximum(expected + OVER, quiet)).sum()) >= 3
        if self.heard_for < 75:
            return False  # a second and a half to find out what comes back
        if self.heard_for < 150 and any((b > quiet).sum() >= 3 for _, b, _ in list(self.past)[-100:-20]):
            return False  # something does come back: wait until it is understood
        return int((bands > quiet).sum()) >= 4  # headphones: nothing comes back, so this is a person

    def _learn(self):
        """Find the delay at which what was played best matches what was heard, then how loud it comes back."""
        np = self.np
        own = [(a, b) for a, b, other in self.past if not other]
        if len(own) < 40:
            return
        at = np.array([a for a, _ in own]) - self.gone
        heard = np.array([b for _, b in own])
        best = (0.0, None)
        for late in range(-BEFORE, AFTER + 1):
            where = at - late
            good = (where >= 0) & (where < len(self.ref))
            if good.sum() < 40:
                continue
            x, y = self.ref[where[good]], heard[good]
            x, y = x - x.mean(0), y - y.mean(0)
            size = np.sqrt((x * x).sum() * (y * y).sum())
            if size > 0:
                best = max(best, (float((x * y).sum() / size), late), key=lambda b: b[0])
        score, late = best
        if score < 0.45:
            return
        self.late = late
        where = at - late
        good = (where >= 0) & (where < len(self.soft))
        loud = self.ref[where[good]] > FLOOR + 12
        back = np.where(loud, heard[good] - self.soft[where[good]], np.nan)
        for band in range(_Ear.BANDS):
            values = back[:, band][loud[:, band]]
            if len(values) >= 8:
                found = float(np.percentile(values, 90))
                if self.gain is None:
                    self.gain = np.full(_Ear.BANDS, found)
                self.gain[band] = found
        if self.gain is None:
            self.late = None


class _Ear:
    """Turns sound into frames of loudness in a few bands, in dB."""
    BANDS = 10

    def __init__(self, np, rate):
        self.np, self.size, self.rest = np, round(rate * STEP), b""
        self.window = np.hanning(self.size)
        edges = np.geomspace(200, 7000, self.BANDS + 1) * self.size / rate
        low = np.floor(edges[:-1]).astype(int)
        self.parts = [(a, max(a + 1, int(b))) for a, b in zip(low, edges[1:])]

    def frames(self, pcm):
        np, want = self.np, self.size * 2
        data = self.rest + pcm
        whole = len(data) // want
        self.rest = data[whole * want:]
        if not whole:
            return []
        x = np.frombuffer(data[:whole * want], dtype=np.int16).reshape(whole, self.size) / 32768
        power = np.abs(np.fft.rfft(x * self.window, axis=1)) ** 2 / (self.size * self.window.sum() / 4)
        bands = np.stack([power[:, a:b].sum(1) for a, b in self.parts], 1)
        return list(np.maximum(10 * np.log10(bands + 1e-12), FLOOR))
