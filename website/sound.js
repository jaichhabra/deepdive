/* Water sounds, all computed here: no recordings, nothing to download.
   Sound.play("pop") only makes noise after the visitor has pressed something, and never when they turned it off. */
"use strict";
window.Sound = (() => {
  const KEY = "deepdive-sound";
  let on = true, context, out;
  try { on = localStorage.getItem(KEY) !== "off"; } catch { /* private window: on until they say otherwise */ }

  // a bubble is a sine that climbs as it fades
  function bubble(c, to, t, { from = 420, up = 1.7, long = .11, loud = .3, pan = 0 } = {}) {
    const o = c.createOscillator(), g = c.createGain(), p = c.createStereoPanner();
    o.frequency.setValueAtTime(from, t);
    o.frequency.exponentialRampToValueAtTime(from * up, t + long);
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(loud, t + .006);
    g.gain.exponentialRampToValueAtTime(loud * .001, t + long * 1.9);
    g.gain.linearRampToValueAtTime(0, t + long * 1.9 + .01);
    p.pan.value = pan;
    o.connect(g).connect(p).connect(to);
    o.start(t); o.stop(t + long * 1.9 + .02);
  }
  // moving water is dark noise whose colour slides
  function wash(c, to, t, { from, peak, end, at = .35, long = .7, loud = .12 }) {
    const n = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain(), size = Math.ceil(c.sampleRate * long), b = c.createBuffer(1, size, c.sampleRate), d = b.getChannelData(0);
    for (let i = 0, low = 0; i < size; i++) { low += (Math.random() * 2 - 1 - low) * .22; d[i] = low * 2.2; }
    n.buffer = b;
    f.type = "lowpass"; f.Q.value = .8;
    f.frequency.setValueAtTime(from, t);
    f.frequency.exponentialRampToValueAtTime(peak, t + long * at);
    f.frequency.exponentialRampToValueAtTime(end, t + long);
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(loud, t + long * at);
    g.gain.exponentialRampToValueAtTime(loud * .004, t + long * .96);
    g.gain.linearRampToValueAtTime(0, t + long);
    n.connect(f).connect(g).connect(to);
    n.start(t);
  }
  // a soft mallet note, for good news
  function note(c, to, t, pitch, loud = .16) {
    for (const [times, part, long] of [[1, 1, .5], [2, .22, .26], [3.01, .07, .12]]) {
      const o = c.createOscillator(), g = c.createGain();
      o.frequency.value = pitch * times;
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(loud * part, t + .005);
      g.gain.exponentialRampToValueAtTime(loud * part * .001, t + long);
      g.gain.linearRampToValueAtTime(0, t + long + .01);
      o.connect(g).connect(to);
      o.start(t); o.stop(t + long + .02);
    }
  }
  const any = (a, b) => a + Math.random() * (b - a);

  const SOUNDS = {
    pop: (c, to, t) => bubble(c, to, t, { from: any(470, 590), long: .075, loud: .36 }),
    tick: (c, to, t) => bubble(c, to, t, { from: any(760, 980), up: 1.35, long: .04, loud: .17, pan: any(-.3, .3) }),
    plop: (c, to, t) => { bubble(c, to, t, { from: any(270, 310), up: 2.4, long: .12, loud: .4 }); wash(c, to, t, { from: 900, peak: 1600, end: 300, at: .1, long: .12, loud: .05 }); },
    cover: (c, to, t) => { bubble(c, to, t, { from: 430, up: .55, long: .14, loud: .36 }); wash(c, to, t, { from: 300, peak: 800, end: 160, long: .28, loud: .07 }); },
    uncover: (c, to, t) => { bubble(c, to, t, { from: 360, up: 1.9, long: .12, loud: .32 }); wash(c, to, t, { from: 260, peak: 1400, end: 600, at: .6, long: .26, loud: .06 }); },
    dive: (c, to, t) => {
      bubble(c, to, t, { from: 310, up: .45, long: .22, loud: .42 });
      wash(c, to, t, { from: 1500, peak: 2100, end: 170, at: .12, long: .8, loud: .14 });
      for (let i = 0; i < 6; i++) bubble(c, to, t + .2 + i * any(.05, .085), { from: any(300, 520) * (1 - i * .05), long: .06, loud: .09 - i * .008, pan: any(-.5, .5) });
    },
    surface: (c, to, t) => {
      wash(c, to, t, { from: 220, peak: 1900, end: 900, at: .72, long: .6, loud: .12 });
      for (let i = 0; i < 4; i++) bubble(c, to, t + .12 + i * .075, { from: 330 * 1.19 ** i, long: .06, loud: .13, pan: any(-.35, .35) });
    },
    listen: (c, to, t) => { bubble(c, to, t, { from: 392, up: 1.06, long: .09, loud: .22 }); bubble(c, to, t + .085, { from: 587, up: 1.06, long: .13, loud: .22 }); },
    hush: (c, to, t) => { bubble(c, to, t, { from: 587, up: .95, long: .09, loud: .2 }); bubble(c, to, t + .085, { from: 392, up: .95, long: .13, loud: .2 }); },
    done: (c, to, t) => { note(c, to, t, 587.33); note(c, to, t + .095, 880, .17); bubble(c, to, t + .2, { from: 1175, up: 1.2, long: .05, loud: .05 }); },
  };

  // one room for everything: a little of the top taken off, and a short wet tail
  function room(c) {
    const enter = c.createGain(), soft = c.createBiquadFilter(), tail = c.createConvolver(), wet = c.createGain(), limit = c.createDynamicsCompressor();
    const size = Math.ceil(c.sampleRate * .32), ir = c.createBuffer(2, size, c.sampleRate);
    for (let ch = 0; ch < 2; ch++) { const d = ir.getChannelData(ch); for (let i = 0, low = 0; i < size; i++) { low += (Math.random() * 2 - 1 - low) * .3; d[i] = low * (1 - i / size) ** 3; } }
    tail.buffer = ir; wet.gain.value = .3; enter.gain.value = 1.35;
    soft.type = "lowpass"; soft.frequency.value = 5200;
    limit.threshold.value = -14; limit.ratio.value = 4; limit.attack.value = .003; limit.release.value = .12;
    enter.connect(soft); soft.connect(limit); soft.connect(tail).connect(wet).connect(limit); limit.connect(c.destination);
    return enter;
  }

  return {
    names: Object.keys(SOUNDS), room, build: (name, c, to, t) => SOUNDS[name](c, to, t),
    get on() { return on; },
    set on(yes) { on = yes; try { localStorage.setItem(KEY, yes ? "on" : "off"); } catch { /* not remembered */ } },
    play(name) {
      if (!on || document.hidden || (navigator.userActivation && !navigator.userActivation.hasBeenActive)) return;
      try {
        if (!context) { context = new AudioContext({ latencyHint: "interactive" }); out = room(context); }
        if (context.state === "suspended") context.resume();
        SOUNDS[name](context, out, context.currentTime + .005);
      } catch { /* no sound card: the page works the same */ }
    },
  };
})();
