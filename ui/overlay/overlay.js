"use strict";
/* Marks over the screen: {"shape": "ring|circle|arrow", "at": [...], "label": "..."}; {"hide": true} clears them.
   Coordinates are screen coordinates: points on a Mac, pixels on Windows. They add up until hidden. */
const svg = document.getElementById("marks");
const NS = "http://www.w3.org/2000/svg";
const k = /Mac/.test(navigator.userAgent) ? 1 : devicePixelRatio;
const make = (tag, attrs) => { const el = document.createElementNS(NS, tag); for (const [a, v] of Object.entries(attrs)) el.setAttribute(a, v); return el; };

function stroke(d, group) {
  const halo = make("path", { d, class: "halo draw" }), line = make("path", { d, class: "line draw" });
  group.append(halo, line);
  for (const p of [halo, line]) { const len = p.getTotalLength() + 2; p.style.setProperty("--len", len); }
}

function chip(text, x, y, group) {
  if (!text) return;
  const g = make("g", { class: "chip" });
  const label = make("text", { x: 0, y: 0 });
  label.textContent = text.slice(0, 60); // a model's words are only ever text
  g.append(label);
  group.append(g);
  const w = label.getComputedTextLength() + 26, h = 32;
  const left = Math.max(4, Math.min(innerWidth - w - 4, x - w / 2)), top = Math.max(4, Math.min(innerHeight - h - 4, y));
  g.prepend(make("rect", { x: left, y: top, width: w, height: h, rx: 9 }));
  label.setAttribute("x", left + w / 2);
  label.setAttribute("y", top + h / 2);
}

const circle = (x, y, r) => `M${x + r} ${y}a${r} ${r} 0 1 1 ${-2 * r} 0a${r} ${r} 0 1 1 ${2 * r} 0`;

function draw({ shape, at, label }) {
  const n = at.map((v) => v / k), g = make("g", {});
  svg.append(g);
  if (shape === "ring") {
    const [x, y] = n;
    stroke(circle(x, y, 26), g);
    chip(label, x, y + 36, g);
  } else if (shape === "circle") {
    const [x, y, r0] = n, r = Math.max(16, Math.min(innerHeight / 2, r0));
    stroke(circle(x, y, r), g);
    chip(label, x, y + r + 10, g);
  } else if (shape === "arrow") {
    const [x1, y1, x2, y2] = n, bend = 0.16;
    const cx = (x1 + x2) / 2 + (y2 - y1) * bend, cy = (y1 + y2) / 2 - (x2 - x1) * bend;
    const a = Math.atan2(y2 - cy, x2 - cx), s = 16;
    const head = `M${x2 - s * Math.cos(a - 0.45)} ${y2 - s * Math.sin(a - 0.45)}L${x2} ${y2}L${x2 - s * Math.cos(a + 0.45)} ${y2 - s * Math.sin(a + 0.45)}`;
    stroke(`M${x1} ${y1}Q${cx} ${cy} ${x2} ${y2}` + head, g);
    chip(label, x1, y1 + (y2 < y1 ? 14 : -46), g); // at the tail, so the head stays clear
  }
}

window.__TAURI__?.event.listen("overlay", (e) => {
  const m = e.payload;
  if (m.hide) svg.replaceChildren();
  else if (m.shape && Array.isArray(m.at)) draw(m);
});
