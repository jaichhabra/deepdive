"use strict";
/* Dip: the logo come to life, one solid shape whose five lobes are the sound wave.
   <dip-buddy mood="idle" track></dip-buddy>; el.mood = "happy"; el.level = 0..1 while listening.
   The desktop buddy uses pictures exported from this same drawing (packaging/sprites.py). */
(() => {
  // one colour for the body; everything else is ink, white or a small accent
  const C = { body: "#b7a3f7", light: "#d9cdfd", line: "#8f78dd", ink: "#1d1830", gear: "#1d1830", lens: "#e9e4fb", cheek: "#f08fb4" };
  const REST = [136, 157, 174, 157, 136], TOP = 92;
  const DEFS = `
<radialGradient id="halo"><stop offset="0" stop-color="${C.body}" stop-opacity=".3"/><stop offset="1" stop-color="${C.body}" stop-opacity="0"/></radialGradient>
<filter id="b2" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2"/></filter>
<filter id="glass" x="-20%" y="-20%" width="140%" height="150%" color-interpolation-filters="sRGB">
<feComponentTransfer in="SourceAlpha" result="out"><feFuncA type="table" tableValues="1 0"/></feComponentTransfer>
<feGaussianBlur in="out" stdDeviation="8.500" result="wide"/><feGaussianBlur in="out" stdDeviation="2" result="thin"/>
<feFlood flood-color="${C.light}"/><feComposite in2="wide" operator="in"/><feComposite in2="SourceAlpha" operator="in" result="glow"/>
<feFlood flood-color="${C.light}"/><feComposite in2="thin" operator="in"/><feComposite in2="SourceAlpha" operator="in" result="rim"/>
<feMorphology in="SourceAlpha" operator="dilate" radius=".7" result="fat"/><feFlood flood-color="${C.line}"/><feComposite in2="fat" operator="in" result="line"/>
<feMerge><feMergeNode in="line"/><feMergeNode in="SourceGraphic"/><feMergeNode in="glow"/><feMergeNode in="rim"/></feMerge></filter>
<clipPath id="in"><path d="M30 106C30 54 60 20 100 20s70 34 70 86v4H30Z"/>${REST.map((e, i) => `<rect x="${30 + i * 28}" y="${TOP}" width="28" height="${e - TOP}" rx="14"/>`).join("")}</clipPath>`;
  const paint = `<rect x="-30" y="-22" width="260" height="270" fill="${C.body}"/>`;
  const body = `<g filter="url(#glass)"><g clip-path="url(#in)">${paint}</g></g>`;
  const goggles = `<path d="M35 72Q66 50 100 50T165 72" fill="none" stroke="${C.gear}" stroke-width="7"/>
${[83, 117].map((x) => `<circle cx="${x}" cy="50" r="14.5" fill="${C.gear}"/><circle cx="${x}" cy="50" r="10" fill="${C.lens}"/><path d="M${x - 6} 47a7 7 0 0 1 6-5" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/>`).join("")}`;
  const open = (dy = 0, k = 1) => [71, 129].map((x) => `<g class="lid"><ellipse cx="${x}" cy="93" rx="${12.5 * k}" ry="${15.5 * k}" fill="${C.ink}"/><circle cx="${x - 4}" cy="${86 + dy}" r="5.2" fill="#fff"/><circle cx="${x + 4.5}" cy="${98 + dy}" r="2.4" fill="#fff" opacity=".9"/></g>`).join("");
  const arc = (up) => [71, 129].map((x) => `<path d="M${x - 11} ${up ? 97 : 92}q11 ${up ? -15 : 11} 22 0" fill="none" stroke="${C.ink}" stroke-width="5.4" stroke-linecap="round"/>`).join("");
  const line = (d, w = 4) => `<path d="${d}" fill="none" stroke="${C.ink}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
  const smile = line("M93 106q7 7 14 0");
  const grin = `<path d="M89 104h22a11 11 0 0 1-22 0Z" fill="${C.ink}"/><path d="M94 112a7 5 0 0 1 12 0q-6 5-12 0Z" fill="#ff8fb8"/>`;
  const FACES = {
    idle: open() + smile, thinking: open(-4) + line("M94 109l11-3"), working: open() + line("M58 73l22 6M142 73l-22 6", 4.6) + smile,
    listening: open() + `<ellipse cx="100" cy="109" rx="5.5" ry="6.5" fill="${C.ink}"/>`,
    happy: arc(true) + grin, love: arc(true) + grin, sleeping: arc(false) + line("M96 108q4 3 8 0", 3.4),
    oops: open() + line("M89 109l5.5-4 5.5 4 5.5-4 5.5 4", 3.6),
    surprised: open(0, 1.12) + `<ellipse cx="100" cy="111" rx="7" ry="8" fill="${C.ink}"/>`,
    shy: line("M94 111q6-5 12 0", 3.6),
  };
  const cheeks = `<ellipse cx="50" cy="108" rx="11" ry="6.5" fill="${C.cheek}" opacity=".7" filter="url(#b2)"/><ellipse cx="150" cy="108" rx="11" ry="6.5" fill="${C.cheek}" opacity=".7" filter="url(#b2)"/>`;
  const star = (x, y, r, c) => `<path d="M${x} ${y - r}q${r * .16} ${r * .84} ${r} ${r}q${-r * .84} ${r * .16} ${-r} ${r}q${-r * .16} ${-r * .84} ${-r} ${-r}q${r * .84} ${-r * .16} ${r} ${-r}Z" fill="${c}"/>`;
  const heart = (x, y, s) => `<path transform="translate(${x} ${y}) scale(${s})" d="M0 10C-15 0 -11 -11 -5 -10.500C-1.500 -10 0 -7 0 -7S1.500 -10 5 -10.500C11 -11 15 0 0 10Z" fill="#ff5c93" stroke="#fff" stroke-width="2"/>`;
  const mitten = (x, tilt) => `<g transform="rotate(${tilt} ${x} 96)"><rect x="${x - 15}" y="74" width="30" height="56" rx="15" fill="${C.light}"/><rect x="${x - 15}" y="74" width="30" height="56" rx="15" fill="none" stroke="${C.line}" stroke-width="3"/><path d="M${x - 6} 84q5-4 10-1" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".8"/></g>`;
  const EXTRAS = {
    happy: star(12, 48, 13, C.light) + star(188, 34, 10, C.light),
    love: heart(10, 44, 1.2) + heart(190, 52, 1.1) + heart(170, 8, .85),
    working: star(188, 52, 12, C.light),
    thinking: `<g fill="#fff" stroke="#a58bf0" stroke-width="2"><circle cx="172" cy="34" r="4"/><circle cx="184" cy="20" r="6"/><circle cx="200" cy="2" r="9"/></g>`,
    sleeping: `<g fill="none" stroke="#7f62d8" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"><path d="M168 32h12l-12 14h12"/><path d="M188 4h16l-16 18h16"/></g><g fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"><path d="M168 32h12l-12 14h12"/><path d="M188 4h16l-16 18h16"/></g>`,
    oops: `<path d="M160 60q11 15 0 19q-11-4 0-19Z" fill="#8fe3f2" stroke="#fff" stroke-width="2"/>`,
    shy: mitten(71, 14) + mitten(129, -14),
  };
  const BOX = "-30 -22 260 270";
  const wrap = (inner) => `<svg viewBox="${BOX}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><defs>${DEFS}</defs>${inner}</svg>`;
  const halo = `<circle class="halo" cx="100" cy="92" r="112" fill="url(#halo)"/>`;
  window.DipArt = { // each layer on its own, for the exporter
    halo: () => wrap(halo), paint: () => wrap(paint), goggles: () => wrap(goggles), face: (m) => wrap(cheeks + FACES[m]), extra: (m) => wrap(EXTRAS[m] || ""),
    moods: Object.keys(FACES), extras: Object.keys(EXTRAS),
  };

  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const pointer = { x: innerWidth / 2, y: innerHeight / 2 };
  addEventListener("pointermove", (e) => { pointer.x = e.clientX; pointer.y = e.clientY; }, { passive: true });

  class DipBuddy extends HTMLElement {
    static observedAttributes = ["mood"];
    constructor() {
      super();
      this.attachShadow({ mode: "open" }).innerHTML = `<style>
:host{display:inline-block;aspect-ratio:260/270;line-height:0;-webkit-user-select:none;user-select:none}
svg{width:100%;height:100%;overflow:visible;display:block}
.face,.gear{transition:transform .18s ease-out}
.faces>g{opacity:0;transition:opacity .12s}.faces>g.on{opacity:1}
.extras>g{opacity:0;transform:translateY(8px) scale(.8);transform-origin:100px 60px;transition:opacity .2s,transform .45s cubic-bezier(.34,1.56,.64,1)}
.extras>g.on{opacity:1;transform:none}
.lid{transform-box:fill-box;transform-origin:center;animation:blink 5.2s infinite}
.halo{transform-origin:100px 92px}
@keyframes blink{0%,95%,100%{transform:scaleY(1)}97.500%{transform:scaleY(.08)}}
@media (prefers-reduced-motion:reduce){.lid{animation:none}}
</style>` + wrap(`${halo}<g class="all">${body}<g class="gear">${goggles}</g><g class="face">${cheeks}<g class="faces">${Object.entries(FACES).map(([m, f]) => `<g data-m="${m}">${f}</g>`).join("")}</g></g><g class="extras">${Object.entries(EXTRAS).map(([m, f]) => `<g data-m="${m}">${f}</g>`).join("")}</g></g>`);
      const $ = (q) => this.shadowRoot.querySelector(q);
      this.parts = { all: $(".all"), face: $(".face"), gear: $(".gear"), halo: $(".halo"), arms: [...this.shadowRoot.querySelectorAll("clipPath rect")] };
      this.level = 0; this.levels = Array(5).fill(0); this.seed = Math.random() * 9; this.hop = 0;
    }
    get mood() { return this.getAttribute("mood") || "idle"; }
    set mood(m) { this.setAttribute("mood", m); }
    attributeChangedCallback() {
      for (const g of this.shadowRoot.querySelectorAll("[data-m]")) g.classList.toggle("on", g.dataset.m === this.mood);
      if (["happy", "love", "surprised"].includes(this.mood)) this.hop = 1;
    }
    connectedCallback() {
      this.attributeChangedCallback();
      this.seen = new IntersectionObserver(([e]) => { this.visible = e.isIntersecting; if (this.visible) this.run(); });
      this.seen.observe(this);
      this.frame(0);
    }
    disconnectedCallback() { this.seen.disconnect(); cancelAnimationFrame(this.raf); this.raf = 0; }
    run() { if (!this.raf && !calm.matches) this.raf = requestAnimationFrame((t) => this.tick(t)); }
    tick(t) {
      this.raf = 0;
      if (!this.visible) return;
      this.frame(t / 1000);
      this.run();
    }
    frame(t) {
      const m = this.mood, p = this.parts, pace = { sleeping: .9, working: 6, thinking: 3.4, happy: 6, love: 5 }[m] || 1.9;
      // the newest sound is in the middle and travels outward
      this.centre = Math.max(this.level, (this.centre || 0) * .86);
      const L = this.levels;
      L[2] += (this.centre - L[2]) * .5; L[1] += (L[2] - L[1]) * .28; L[3] = L[1]; L[0] += (L[1] - L[0]) * .28; L[4] = L[0];
      this.hop *= .965;
      const bob = Math.sin(t * pace + this.seed) * (m === "sleeping" ? 2 : 4) - Math.abs(Math.sin(t * 7)) * 22 * (this.hop > .05 ? this.hop : 0);
      p.all.setAttribute("transform", `translate(0 ${bob.toFixed(2)})${m === "oops" ? ` rotate(${(Math.sin(t * 22) * 2).toFixed(2)} 100 90)` : ""}`);
      p.arms.forEach((a, i) => {
        const rest = REST[i] + Math.sin(t * pace - i * .9) * 4;
        const talk = m === "listening" ? 130 + L[i] * [38, 50, 60, 50, 38][i] + Math.sin(t * 5 + i * 1.7) * 2 : 0;
        a.setAttribute("height", ((m === "listening" ? talk : rest) - TOP).toFixed(1));
      });
      p.halo.style.transform = `scale(${(.9 + Math.sin(t * 1.3) * .03 + L[2] * .28).toFixed(3)})`;
      if (this.hasAttribute("track") && m !== "sleeping") {
        const r = this.getBoundingClientRect(), dx = pointer.x - r.left - r.width / 2, dy = pointer.y - r.top - r.height / 2;
        const far = Math.hypot(dx, dy) || 1, pull = Math.min(1, far / 260);
        p.face.style.transform = `translate(${(dx / far * pull * 9).toFixed(1)}px,${(dy / far * pull * 7).toFixed(1)}px)`;
        p.gear.style.transform = `translate(${(dx / far * pull * 4).toFixed(1)}px,${(dy / far * pull * 3).toFixed(1)}px)`;
      }
    }
  }
  customElements.define("dip-buddy", DipBuddy);
})();
