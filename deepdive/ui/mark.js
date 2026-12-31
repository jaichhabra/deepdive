"use strict";
/* The Deepdive mark: a diving mask, which is also a face. Its two eyes are the voice meter.
   <dip-mark></dip-mark> on a square of glass; <dip-mark bare> is the mask alone, in the text colour.
   el.listening = true; el.level = 0..1; (or el.talking = true for a made-up voice) el.mood = idle | happy | shy | working; el.wink(). <dip-mark alive> blinks
   and watches the pointer. --pane and --bend change the glass where there is something to see through it.
   deepdive/tile.py draws the same shape for the desktop. */
/* Somewhere to draw with WebGL, and a way to put it on canvas. On some Macs (seen on macOS 26) a WebGL canvas is drawn
   but never reaches the screen, while an ordinary one does: there the drawing is made out of sight and copied over. */
window.easel = (canvas) => {
  if (!/Apple/.test(navigator.vendor)) return [canvas, () => {}];
  const away = document.createElement("canvas"), here = canvas.getContext("2d");
  return [away, () => { here.clearRect(0, 0, canvas.width, canvas.height); here.drawImage(away, 0, 0); }];
};
/* Preparing a drawing takes some graphics seconds, and longer after a sleep. Waited for on the spot, it held back the
   whole page, and the window stayed empty until then. So it begins once the page itself has been seen, and is asked about
   now and then instead of waited for. */
window.afterPaint = (go, wait = 300) => { // loaded, filled (the app's page fills itself in later) and shown: the browser says when. One that can't gets a moment instead
  const tells = window.PerformanceObserver?.supportedEntryTypes?.includes("paint");
  let shown = false, loaded = false, gone = false;
  const next = () => { if (shown && loaded && !gone) { gone = true; setTimeout(go, wait); } };
  const late = async () => { await window.filled; loaded = true; next(); requestAnimationFrame(() => setTimeout(() => { shown = true; next(); }, tells ? 4000 : 400)); };
  if (tells) new PerformanceObserver((seen) => { if (seen.getEntriesByName("first-contentful-paint").length) { shown = true; next(); } }).observe({ type: "paint", buffered: true });
  document.readyState === "complete" ? late() : addEventListener("load", late, { once: true });
};
window.whenBuilt = (gl, program, go) => {
  const side = gl.getExtension("KHR_parallel_shader_compile");
  const look = () => !side || gl.isContextLost() || gl.getProgramParameter(program, side.COMPLETION_STATUS_KHR) ? go() : setTimeout(look, 25);
  look();
};
(() => {
  // two lens circles and a nose circle that touch, so every curve runs into the next without a corner
  const R = 31, N = 13, CX = 37, TOP = 57, LOW = 107, CORNER = 35, EYE = 25, MID = 94;
  const drop = Math.sqrt((R + N) ** 2 - CX ** 2), k = R / (R + N), tx = CX * (1 - k), ty = LOW + drop * k;
  const LEFT = 100 - CX - R, RIGHT = 100 + CX + R, n = (v) => +v.toFixed(2);
  const MASK = `M${LEFT + CORNER} ${TOP}H${RIGHT - CORNER}A${CORNER} ${CORNER} 0 0 1 ${RIGHT} ${TOP + CORNER}V${LOW}A${R} ${R} 0 0 1 ${n(100 + tx)} ${n(ty)}A${N} ${N} 0 0 0 ${n(100 - tx)} ${n(ty)}A${R} ${R} 0 0 1 ${LEFT} ${LOW}V${TOP + CORNER}A${CORNER} ${CORNER} 0 0 1 ${LEFT + CORNER} ${TOP}Z`;
  const eye = (x, half, bow = 0, w = 0) => bow > 1 ? `M${n(x - w)} ${n(MID + bow * .5)}Q${x} ${n(MID - bow * 1.1)} ${n(x + w)} ${n(MID + bow * .5)}` : `M${n(x - w)} ${n(MID - half)}L${n(x + w)} ${n(MID + half + .01)}`;
  const glyph = (width = 13) => `<g class="line" fill="none" stroke="currentColor" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round"><path d="${MASK}"/><g class="eyes"><path d="${eye(100 - EYE, 10)}"/><path d="${eye(100 + EYE, 10)}"/></g></g>`;
  const BOX = "-8 -9 216 216";

  // for the icon files, where nothing can be blurred behind it, the glass is drawn
  window.DipMark = (box = BOX, width = 13) => `<svg viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg"><defs>
<linearGradient id="m-pane" x1=".2" y1="0" x2=".75" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset=".55" stop-color="#f3f7f8"/><stop offset="1" stop-color="#d9e4e7"/></linearGradient></defs>
<rect x="1" y="1" width="198" height="198" rx="45" fill="url(#m-pane)" stroke="#0c0f10" stroke-opacity=".2"/><rect x="3.500" y="3.500" width="193" height="193" rx="42.500" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="3"/>
<svg viewBox="${box}" width="200" height="200" color="#0c0f10">${glyph(width)}</svg></svg>`;

  // how loud somebody talking is: syllables inside words inside phrases. For demos, where nobody is
  window.DipVoice = (s) => Math.max(0, Math.sin(s * 2.1) * .35 + .75) * (.22 + .78 * Math.abs(Math.sin(s * 11.5 + Math.sin(s * 3.3) * 1.4)) ** 1.5) * (Math.sin(s * 4.7 + 1) > -.82 ? 1 : .12);

  class DipMarkElement extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" }).innerHTML = `<style>
:host{display:inline-block;aspect-ratio:1;line-height:0;container-type:inline-size;color:light-dark(#0c0f10,#f5fafb)}
:host([bare]){color:inherit}
.pane{position:relative;width:100%;height:100%;border-radius:22.5%}
.pane::before,.pane::after{content:"";position:absolute;inset:0;border-radius:inherit}
.pane::before{-webkit-backdrop-filter:blur(var(--bend,9cqw)) saturate(1.6);backdrop-filter:blur(var(--bend,9cqw)) saturate(1.6);
background:var(--pane,linear-gradient(160deg,light-dark(#ffffffeb,#3a4548d9),light-dark(#f0f5f6c4,#14191be6)));
box-shadow:0 8cqw 20cqw -7cqw light-dark(#0c0f1052,#000a),0 0 0 .5px light-dark(#0c0f1026,#0000),0 1px 2px light-dark(#0c0f1021,#0006)}
.pane::after{padding:max(1px,1cqw);background:linear-gradient(145deg,#fffffff2,#ffffff47 30%,#ffffff1a 58%,#ffffff99);-webkit-mask:linear-gradient(#000 0 0) content-box exclude,linear-gradient(#000 0 0);mask:linear-gradient(#000 0 0) content-box exclude,linear-gradient(#000 0 0)}
:host([bare]) .pane::before,:host([bare]) .pane::after{display:none}
.ring{position:absolute;inset:0;border-radius:22.5%;border:max(1.5px,1.6cqw) solid light-dark(#0089a0,#5fdcea);opacity:0;pointer-events:none}
:host([bare]) .ring{display:none}
svg{position:relative;z-index:1;display:block;width:100%;height:100%}
.eyes{transition:stroke .2s}.on .eyes{stroke:light-dark(#0089a0,#5fdcea)}</style><div class="pane"><i class="ring"></i><i class="ring"></i><svg viewBox="${BOX}" aria-hidden="true">${glyph()}</svg></div>`;
      this.pane = this.shadowRoot.querySelector(".pane");
      this.eyes = [...this.shadowRoot.querySelectorAll(".eyes path")];
      this.rings = [...this.shadowRoot.querySelectorAll(".ring")];
      this.width = 13; this.loud = [0, 0, 0]; this.last = 0;
      this.level = 0; this.on = false; this.face = "idle"; this.look = [0, 0];
      this.now = { half: [10, 10], bow: [0, 0], w: [0, 0], x: 0, y: 0, tip: 0 };
      this.watch = (e) => {
        const b = this.getBoundingClientRect(), x = e.clientX - b.x - b.width / 2, y = e.clientY - b.y - b.height / 2, far = Math.hypot(x, y) || 1, pull = Math.min(1, far / 260);
        this.look = [x / far * pull * 8, y / far * pull * 5];
        this.run();
      };
    }
    get listening() { return this.on; }
    set listening(on) { this.on = on; this.pane.classList.toggle("on", on); if (!on) { this.level = 0; this.fake = false; } this.run(); }
    set talking(on) { this.listening = on; this.fake = on; }
    get mood() { return this.face; }
    set mood(name) { this.face = name; this.run(); }
    wink() { // one eye, and a small nod towards it
      const t = performance.now();
      if (this.on || t < (this.rest || 0) || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      this.winking = t + 380; this.rest = t + 1400; this.run();
      setTimeout(() => this.run(), 400);
      this.dispatchEvent(new CustomEvent("wink", { bubbles: true, composed: true }));
    }
    connectedCallback() {
      if (!this.greets) {
        this.greets = true;
        (this.closest("button, a") || this).addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") this.wink(); });
      }
      if (this.offsetWidth && this.offsetWidth < 40) { // small: heavier, and closer to the edge
        this.shadowRoot.querySelector(".line").setAttribute("stroke-width", this.width = 15);
        this.shadowRoot.querySelector("svg").setAttribute("viewBox", this.hasAttribute("bare") ? "18 17 164 164" : "2 1 196 196");
      }
      if (this.hasAttribute("alive") && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
        addEventListener("pointermove", this.watch, { passive: true });
        const blink = () => { this.shut = performance.now() + 110; this.run(); this.timer = setTimeout(blink, 2600 + Math.random() * 3600); };
        this.timer = setTimeout(blink, 1800);
      }
    }
    disconnectedCallback() { cancelAnimationFrame(this.raf); this.raf = 0; clearTimeout(this.timer); removeEventListener("pointermove", this.watch); }
    run() { if (!this.raf && this.isConnected) this.raf = requestAnimationFrame((t) => this.tick(t)); }
    tick(t) {
      this.raf = 0;
      const dt = this.last && t - this.last < 100 ? (t - this.last) / 1000 : .016, s = this.now, L = this.loud;
      this.last = t;
      // the voice: quick to rise, slow to fall, so it moves like breath and not like a meter
      const heard = this.on ? Math.max(0, Math.min(1, ((this.fake ? window.DipVoice(t / 1000) : this.level) - .12) / .72)) : 0;
      const near = (a, b, tau) => a + (b - a) * (1 - Math.exp(-dt / tau));
      L[0] = near(L[0], heard, heard > L[0] ? .045 : .17); // one eye
      L[1] = near(L[1], L[0], .04);                        // the other, a moment later
      L[2] = near(L[2], L[0], .2);                         // and the sound travelling outward
      const v = L[0] * L[0] * (3 - 2 * L[0]), w = L[1] * L[1] * (3 - 2 * L[1]);
      const shut = t < (this.shut || 0) && v < .3, busy = this.face === "working" && !this.on, smile = this.face === "happy" && !this.on, shy = this.face === "shy" && !this.on;
      const wink = t < (this.winking || 0) && !this.on, bow = smile ? 13 : 0, wide = smile ? 11 : shy ? 8 : 0;
      const want = { half: this.on ? (shut ? [0, 0] : [8.5 + v * 8.5, 8.5 + w * 8.5]) : shut || shy ? [0, 0] : wink ? [11.5, 0] : [10, 10], bow: [bow, wink ? 12 : bow], w: [wide, wink ? 11 : wide], tip: wink ? -1 : 0,
        x: busy ? Math.sin(t / 260) * 9 : this.look[0] * (this.on ? .5 : 1), y: busy ? 0 : this.look[1] * (this.on ? .5 : 1) - (v + w) * 1.6 };
      let moving = this.on || busy || shut || wink;
      const to = (a, b, tau, close = .06) => { const c = near(a, b, tau); if (Math.abs(b - c) < close) return b; moving = true; return c; };
      s.half = s.half.map((h, i) => to(h, want.half[i], shut ? .016 : .04));
      for (const p of ["bow", "w"]) s[p] = s[p].map((h, i) => to(h, want[p][i], .045));
      s.tip = to(s.tip, want.tip, .09, .01);
      for (const p of ["x", "y"]) s[p] = to(s[p], want[p], .08);
      this.eyes.forEach((e, i) => {
        e.setAttribute("d", eye(100 + (i ? EYE : -EYE), s.half[i], s.bow[i], s.w[i]));
        e.setAttribute("transform", `translate(${n(s.x)} ${n(s.y)})`);
        e.setAttribute("stroke-width", n(this.width + (i ? w : v) * 3.5));
      });
      if (L[2] > .004) moving = true; else if (!this.on) L[2] = 0;
      this.rings.forEach((r, i) => { const f = i ? L[2] : L[0]; r.style.transform = `scale(${(1.05 + f * (i ? .24 : .09)).toFixed(4)})`; r.style.opacity = ((this.on && !i ? .45 : 0) + f * (i ? .45 : .5)).toFixed(3); });
      this.beat = [v, w];
      this.moved?.(); // the mask in three dimensions (mask.js) draws itself from the same face
      if (moving) this.run(); else this.last = 0; // still when nothing happens
    }
  }
  window.DipMarkElement = DipMarkElement;
  customElements.define("dip-mark", DipMarkElement);
})();
