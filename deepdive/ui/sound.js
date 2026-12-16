/* The sounds of Deepdive, in the app and on the website. All computed here: no recordings, nothing to download.
   Sound.play("tap") only makes noise after the visitor has pressed something, and never when they turned it off. */
"use strict";
window.Sound = (() => {
  const KEY = "deepdive-sound";
  let on = true, context, out, last = 0;
  try { on = localStorage.getItem(KEY) !== "off"; } catch { /* private window: on until they say otherwise */ }

  // a touch: a few milliseconds of soft noise knocking on something solid. Nothing slides in pitch.
  function tap(c, to, t, { body = 320, long = .05, loud = .3, air = 1800, bite = .5 } = {}) {
    const size = Math.ceil(c.sampleRate * .012), b = c.createBuffer(1, size, c.sampleRate), d = b.getChannelData(0);
    for (let i = 0; i < size; i++) d[i] = (Math.random() * 2 - 1) * Math.sin(Math.PI * i / size);
    const n = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain();
    n.buffer = b; f.type = "lowpass"; f.frequency.value = air; g.gain.value = loud * bite;
    n.connect(f).connect(g).connect(to); n.start(t);
    for (const [times, part] of [[1, 1], [1.58, .35], [2.41, .12]]) { // uneven overtones: wood, not a whistle
      const o = c.createOscillator(), v = c.createGain(), end = t + long * (1.4 - part * .2) * 2;
      o.frequency.value = body * times;
      v.gain.setValueAtTime(0, t);
      v.gain.linearRampToValueAtTime(loud * part, t + .004);
      v.gain.exponentialRampToValueAtTime(loud * part * .001, end);
      v.gain.linearRampToValueAtTime(0, end + .01);
      o.connect(v).connect(to); o.start(t); o.stop(end + .02);
    }
  }
  // water heard from below: slow dark noise that swells and goes
  function swell(c, to, t, { low = 180, high = 700, at = .35, long = .9, loud = .3 }) {
    const n = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain(), size = Math.ceil(c.sampleRate * long), b = c.createBuffer(2, size, c.sampleRate);
    for (let ch = 0; ch < 2; ch++) { const d = b.getChannelData(ch); for (let i = 0, l = 0; i < size; i++) { l += (Math.random() * 2 - 1 - l) * .08; d[i] = l * 3; } }
    n.buffer = b; f.type = "lowpass"; f.Q.value = .3;
    f.frequency.setValueAtTime(low, t); f.frequency.linearRampToValueAtTime(high, t + long * at); f.frequency.linearRampToValueAtTime(low, t + long);
    const curve = Float32Array.from({ length: 64 }, (_, i) => { const x = i / 63; return loud * Math.sin(Math.PI * x ** (Math.log(.5) / Math.log(at))) ** 2; });
    g.gain.setValueCurveAtTime(curve, t, long);
    n.connect(f).connect(g).connect(to); n.start(t);
  }
  // a held tone with a slow edge, like a glass being touched
  function tone(c, to, t, pitch, loud = .1, long = .9) {
    for (const [times, part] of [[1, 1], [2, .1]]) {
      const o = c.createOscillator(), g = c.createGain();
      o.frequency.value = pitch * times;
      g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(loud * part, t + .03);
      g.gain.exponentialRampToValueAtTime(loud * part * .001, t + long); g.gain.linearRampToValueAtTime(0, t + long + .02);
      o.connect(g).connect(to); o.start(t); o.stop(t + long + .03);
    }
  }

  const SOUNDS = {
    tap: (c, to, t) => tap(c, to, t),
    brush: (c, to, t) => tap(c, to, t, { body: 410, long: .018, loud: .055, air: 2400, bite: .8 }), // passing over a button: felt more than heard
    wink: (c, to, t) => { tap(c, to, t, { body: 520, long: .022, loud: .044, air: 2600, bite: .7 }); tap(c, to, t + .075, { body: 690, long: .03, loud: .052, air: 2800, bite: .6 }); },
    pet: (c, to, t) => { tap(c, to, t, { body: 260, long: .06, loud: .2, air: 1100 }); tone(c, to, t + .02, 523.25, .045, .7); tone(c, to, t + .09, 659.25, .035, .8); },
    send: (c, to, t) => { tap(c, to, t, { body: 300, long: .04, loud: .22, air: 1400 }); swell(c, to, t, { high: 900, at: .18, long: .5, loud: .1 }); },
    wait: (c, to, t) => { tone(c, to, t, 440, .07, .6); tone(c, to, t + .16, 440, .05, .6); }, // it needs your yes
    oops: (c, to, t) => { tone(c, to, t, 311.13, .075, .5); tone(c, to, t + .13, 233.08, .07, .7); },
    cover: (c, to, t) => tap(c, to, t, { body: 230, long: .07, loud: .34, air: 900 }),
    uncover: (c, to, t) => tap(c, to, t, { body: 300, long: .05, loud: .26, air: 1500 }),
    water: (c, to, t) => swell(c, to, t, { high: 620, at: .22, long: .8, loud: .17 }),
    dive: (c, to, t) => { tap(c, to, t, { body: 230, long: .07, loud: .22, air: 900 }); swell(c, to, t, { high: 800, at: .25, long: 1.2, loud: .2 }); },
    listen: (c, to, t) => tone(c, to, t, 440, .11, .55),
    hush: (c, to, t) => tone(c, to, t, 330, .11, .5),
    done: (c, to, t) => { tone(c, to, t, 392, .085, 1); tone(c, to, t + .12, 587.33, .07, 1.1); },
  };

  // one room for everything: a little of the top taken off, and a short wet tail
  function room(c) {
    const enter = c.createGain(), soft = c.createBiquadFilter(), tail = c.createConvolver(), wet = c.createGain(), limit = c.createDynamicsCompressor();
    const size = Math.ceil(c.sampleRate * .32), ir = c.createBuffer(2, size, c.sampleRate);
    for (let ch = 0; ch < 2; ch++) { const d = ir.getChannelData(ch); for (let i = 0, low = 0; i < size; i++) { low += (Math.random() * 2 - 1 - low) * .3; d[i] = low * (1 - i / size) ** 3; } }
    tail.buffer = ir; wet.gain.value = .22; enter.gain.value = .8;
    soft.type = "lowpass"; soft.frequency.value = 3200;
    limit.threshold.value = -14; limit.ratio.value = 4; limit.attack.value = .003; limit.release.value = .12;
    enter.connect(soft); soft.connect(limit); soft.connect(tail).connect(wet).connect(limit); limit.connect(c.destination);
    return enter;
  }

  addEventListener("storage", (e) => { if (e.key === KEY) on = e.newValue !== "off"; }); // the app inside the website follows the website's switch

  return {
    names: Object.keys(SOUNDS), room, build: (name, c, to, t) => SOUNDS[name](c, to, t),
    get on() { return on; },
    set on(yes) { on = yes; try { localStorage.setItem(KEY, yes ? "on" : "off"); } catch { /* not remembered */ } },
    play(name) {
      const now = performance.now();
      if (name === "brush" && now - last < 70) return; // a quick sweep over many buttons stays quiet
      last = now;
      if (!on || document.hidden || (navigator.userActivation && !navigator.userActivation.hasBeenActive)) return;
      try {
        if (!context) { context = new AudioContext({ latencyHint: "interactive" }); out = room(context); }
        if (context.state === "suspended") context.resume();
        SOUNDS[name](context, out, context.currentTime + .005);
      } catch { /* no sound card: the page works the same */ }
    },
  };
})();
