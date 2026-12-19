"""Its own voice from a loudspeaker must not reach the model; a person talking over it must."""
import unittest
from unittest import mock

import numpy as np

from deepdive import echo


def speech(seconds, rate, seed):
    """Made-up talking: noise whose loudness and tone change a few times a second, with pauses."""
    r = np.random.default_rng(seed)
    out = []
    while sum(map(len, out)) < seconds * rate:
        n = int(rate * r.uniform(.08, .25))
        f = np.fft.rfft(r.normal(size=n))
        hz = np.fft.rfftfreq(n, 1 / rate)
        f *= np.exp(-((np.log(hz + 50) - np.log(r.uniform(300, 3500))) / .6) ** 2)
        x = np.fft.irfft(f, n) * np.hanning(n)
        out.append(x / np.abs(x).max() * r.uniform(.2, .6))
        if r.random() < .25:
            out.append(np.zeros(int(rate * r.uniform(.05, .3))))
    return np.concatenate(out)[:int(seconds * rate)]


def call(late, loud, person=0.0, rate=16000):
    """Twelve seconds: it talks from 1 to 10; a person may talk from 6 to 8. Returns the seconds that got through."""
    played = np.zeros(24000 * 12)
    played[24000:240000] = speech(9, 24000, 1)
    t = np.arange(rate * 12) / rate
    mic = np.interp(t - late, np.arange(len(played)) / 24000, played) * loud
    mic += np.random.default_rng(3).normal(size=len(mic)) * .0005
    mic[6 * rate:8 * rate] += speech(2, rate, 2) * person
    clock, passed = [0.0], []
    with mock.patch.object(echo.time, "monotonic", lambda: clock[0]):
        e = echo.Echo(rate)
        steps = sorted([(i * .04, 0, i) for i in range(300)] + [((i + 1) * .05, 1, i) for i in range(240)])
        for now, mine, i in steps:
            clock[0] = now + 50
            if not mine:
                e.playing((played[i * 960:(i + 1) * 960] * 32767).astype(np.int16).tobytes())
                continue
            n = rate // 20
            got = e.hear((np.clip(mic[i * n:(i + 1) * n], -1, 1) * 32767).astype(np.int16).tobytes())
            passed += [(i - len(got) + 1 + j) / 20 for j in range(len(got))]
    return passed


class EchoTests(unittest.TestCase):
    def test_its_own_voice_stays_out(self):
        for late in (.05, .35, .6):
            for loud in (.05, .3, 1):
                for rate in (16000, 24000):
                    with self.subTest(late=late, loud=loud, rate=rate):
                        through = [s for s in call(late, loud, rate=rate) if 1 + late <= s < 10 + late]
                        self.assertEqual(through, [])

    def test_a_person_gets_through_from_the_first_word(self):
        for loud in (0, .1):  # headphones, then a loudspeaker
            with self.subTest(loud=loud):
                through = [s for s in call(.2, loud, person=1.0) if 6 <= s < 8]
                self.assertGreater(len(through), 34)
                self.assertLess(min(through), 6.3)

    def test_everything_passes_when_it_is_silent(self):
        through = call(.2, .3)
        self.assertEqual([s for s in through if s < .8], [i / 20 for i in range(16)])  # it gets ready a moment early
        self.assertTrue(any(s > 11 for s in through))


if __name__ == "__main__":
    unittest.main()
