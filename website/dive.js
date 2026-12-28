/* The dive: the mask as a real object, going down as you scroll, until you look through its glass.
   One shader, no library. The mask is the logo's own outline given depth, and
   comes from app/mask.js; this file adds the water and the choreography. Without WebGL, or with reduced motion, the page
   keeps its plain hero and this file does nothing. */
"use strict";
(() => {
  const hero = document.querySelector(".hero"), pin = document.querySelector(".pin");
  if (!hero || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const canvas = document.createElement("canvas");
  const gl = canvas.getContext("webgl2", { antialias: false, alpha: false, powerPreference: "high-performance" });
  if (!(gl?.getShaderPrecisionFormat(gl.FRAGMENT_SHADER, gl.HIGH_FLOAT)?.precision >= 20)) return;

  const SHADER = `precision highp float;
  uniform vec2 size; uniform float line, lamp, still; uniform vec3 at;
  ${window.DipMask.GLSL}
  // ---- the water, seen in page pixels like the rest of the site
  float surface(float x) { return sin(x * .0052 + t * .55) * 8. + sin(x * .0113 - t * .8) * 4. + sin(x * .027 + t * 1.3) * 1.4; }
  vec3 water(vec2 p, float under) {
    float d = depth * .95 + max(0., under) / 1500.;
    vec3 c = mix(vec3(.30, .74, .84), vec3(.055, .46, .62), smoothstep(0., .2, d));
    c = mix(c, vec3(.018, .235, .36), smoothstep(.14, .5, d));
    c = mix(c, vec3(.006, .075, .13), smoothstep(.45, 1.05, d));
    float a = (p.x - size.x * .6) / (size.y * (.6 + .9 * p.y / size.y));
    float ray = noise(a * 7. + t * .09) * .6 + noise(a * 17. - t * .13 + 40.) * .4;
    c += vec3(.36, .62, .62) * pow(ray, 2.6) * exp(-d * 1.7) * max(0., 1. - .5 * abs(a)) * (1. - .75 * p.y / size.y) * .75;
    c += vec3(.75, .95, 1.) * exp(-max(0., under) / 6.) * .5 * step(-60., line);
    return c;
  }
  vec3 sky(vec2 p) { return mix(vec3(1.), vec3(.872, .935, .952), smoothstep(0., max(1., line), p.y)); }

  void main() {
    vec2 px = vec2(gl_FragCoord.x, size.y - gl_FragCoord.y);
    vec2 uv = (px - .5 * size) / size.y * vec2(1., -1.);
    float under = px.y - line * 1. - surface(px.x * 900. / size.y) * size.y / 900.;
    float wet = smoothstep(-1., 1., under);
    vec3 back = mix(sky(px), water(px, under * 900. / size.y), wet), c = back;

    vec3 dir = normalize(vec3(uv, -F)), eye = -at;
    vec3 ro = eye * turn, rd = dir * turn; // into the mask's own space
    vec3 mid = vec3(0., 0., -.95); float b = dot(ro - mid, rd), h = b * b - dot(ro - mid, ro - mid) + 4.9;
    float cover = 0.;
    if (h > 0. && still < .5) {
      h = sqrt(h);
      float s = max(.02, -b - h), far = -b + h, d = 1., last = 1., near = 9.;
      for (int i = 0; i < 72; i++) { d = both(ro + rd * s); near = min(near, d / s); if (d < .0009 * s || s > far) break; s += d * .78; }
      cover = s < far && d < .004 * s ? 1. : smoothstep(1.1, .2, near * size.y * F); // a soft edge, without multisampling
      if (cover > 0.) {
        vec3 past = vec3(0.), p = ro + rd * min(s, far), shine = vec3(0.), through = vec3(1.);
        both(p); float m = what, glazed = 0.;
        if (m > 5.5) { // the glass: what it reflects, then what is behind it
          shine = lens(p, rd, wet, through); glazed = 1.;
          vec3 w = turn * rd; vec2 q = (vec2(w.x, -w.y) / max(.2, -w.z) * F + .5 * size / size.y) * size.y;
          float u = q.y - line; past = mix(sky(q), water(q, u * 900. / size.y), smoothstep(-2., 2., u)); past *= past;
          m = beyond(p, rd);
        }
        c = m < .5 ? past : paint(m, p, rd, wet, past, glazed);
        c = c * through + shine;
        c = film(c);
        float haze = wet * clamp(.02 + depth * .05 + at.z * -.006, 0., .12);
        c = mix(c, water(px, under * 900. / size.y), haze);
        c += vec3(.75, .95, 1.) * exp(-abs(under) / (size.y * .0035)) * .6; // water clinging to the glass
        c = mix(back, c, cover);
      }
    }
    // its eyes light the dark
    vec2 o = at.xy / -at.z * F; float off = length((uv - o) * vec2(.8, 1.));
    c += vec3(.05, .42, .5) * eyes.w * lamp * exp(-off * off * 5.) * .34 * wet;
    for (int i = 0; i < 16; i++) { // air going up, quicker when you go down quicker
      float n = float(i), big = hash(n * 3.7), y = fract(hash(n) + t * (.018 + .03 * big) + depth * (1.3 + big * 2.2));
      vec2 q = vec2((hash(n * 7.1 + floor(hash(n) + t * (.018 + .03 * big) + depth * (1.3 + big * 2.2))) - .5) * size.x / size.y + sin(t * 1.2 + n) * .008, y * 1.2 - .6);
      float r = .0018 + .0085 * big * big, e = length(uv - q);
      if (e < r + .002) c += (smoothstep(.0016, 0., abs(e - r)) * .30 + smoothstep(r * .5, 0., length(uv - q - r * vec2(-.35, .35))) * .5) * wet * smoothstep(0., 30., under) * (1. - .5 * depth);
    }
    c += (hash(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) - .5) * .012;
    gl_FragColor = vec4(c, 1.);
  }`;
  const u = window.DipMask.setup(gl, SHADER, ["size", "t", "line", "depth", "lamp", "still", "at", "turn", "eyes", "lids"]), { field, turned } = window.DipMask;
  if (!u) return;

  document.documentElement.dataset.dive = "";
  hero.removeAttribute("data-sea");
  canvas.setAttribute("aria-hidden", "true");
  pin.prepend(canvas);
  const text = pin.querySelector(".hero-text"), look = pin.querySelector(".look"), desk = pin.querySelector(".desk"), under = pin.querySelector(".under"), notes = [...pin.querySelectorAll(".depths article")], nav = document.querySelector("nav"), cue = pin.querySelector(".cue");

  // ---- the choreography: where everything is, at points along the scroll. [x, y, distance, pitch, yaw, roll]
  const WIDE = [
    [0.00, .28, -.06, 5.5, .10, -.50, -.07], [.10, .29, -.04, 5.3, .34, -.30, -.14], [.20, .12, .02, 5.4, .62, .30, .16],
    [.30, .33, .00, 5.2, .04, -.52, .05], [.42, .33, .01, 5.0, -.04, -.40, -.03], [.49, -.10, -.02, 5.6, .22, .20, -.16],
    [.55, -.35, .00, 5.1, .02, .56, -.05], [.66, -.35, .02, 4.9, -.05, .42, .04], [.73, .02, -.02, 5.4, .16, -.24, .12],
    [.78, .34, .00, 5.2, .03, -.44, -.03], [.85, .34, .00, 5.0, -.02, -.34, .02], [.905, 0, .00, 4.3, 0, 0, 0], [.925, 0, .00, 4.0, 0, 0, 0], [1.0, 0, .00, .72, 0, 0, 0]];
  const TALL = WIDE.map(([p, x, y, d, a, b, c]) => p >= .9 ? [p, 0, 0, p < 1 ? d * 1.85 : .72, 0, 0, 0] : [p, x * .05, p < .03 ? -.205 : .15 + y, 8.6 + (d - 4.5) * .6, a, b * .8, c]);
  const ease = (a, b, x) => { const k = Math.max(0, Math.min(1, (x - a) / (b - a))); return k * k * (3 - 2 * k); };
  function pose(keys, p) { // a smooth curve through the points
    let i = 0; while (i < keys.length - 2 && p > keys[i + 1][0]) i++;
    const a = keys[Math.max(0, i - 1)], b = keys[i], c = keys[i + 1], d = keys[Math.min(keys.length - 1, i + 2)], w = c[0] - b[0], s = Math.max(0, Math.min(1, (p - b[0]) / w));
    return [1, 2, 3, 4, 5, 6].map((n) => {
      const flat = p > .9, m0 = flat ? 0 : (c[n] - a[n]) / Math.max(.001, c[0] - a[0]) * w * .8, m1 = flat || i > keys.length - 5 ? 0 : (d[n] - b[n]) / Math.max(.001, d[0] - b[0]) * w * .8, s2 = s * s, s3 = s2 * s;
      return (2 * s3 - 3 * s2 + 1) * b[n] + (s3 - 2 * s2 + s) * m0 + (3 * s2 - 2 * s3) * c[n] + (s3 - s2) * m1;
    });
  }
  // the edge of the glass, to cut the desktop to it
  const rim = (() => { // every ray from above the nose meets the edge once
    const points = [];
    for (let i = 0; i < 120; i++) {
      const a = i / 120 * Math.PI * 2; let lo = 0, hi = 2;
      for (let j = 0; j < 22; j++) { const m = (lo + hi) / 2; field(Math.cos(a) * m, .12 + Math.sin(a) * m) < -.20 ? lo = m : hi = m; }
      points.push([Math.cos(a) * lo, .12 + Math.sin(a) * lo]);
    }
    return points;
  })();

  let W = 0, H = 0, quality = 1, p = 0, was = 0, seen = true, raf = 0, slow = 0, frames = 0, shut = 0, nextBlink = 2400, gx = 0, gy = 0, mx = 0, my = 0, started = false;
  let smile = [0, 0], nod = 0, winking = 0, merry = 0, spot = [0, 0, 1, 1], over = false; // it winks when you reach it, and smiles when you press it
  const force = new URLSearchParams(location.search).get("sharp");
  function fit() {
    W = pin.clientWidth; H = pin.clientHeight;
    const most = Math.max(1.3, Math.min(devicePixelRatio, 1.5)) * (force ? 1 : quality), k = Math.min(most, Math.sqrt(2.1e6 / (W * H)));
    canvas.width = Math.round(W * k); canvas.height = Math.round(H * k);
    gl.viewport(0, 0, canvas.width, canvas.height);
  }
  const goal = () => Math.max(0, Math.min(1, -hero.getBoundingClientRect().top / Math.max(1, hero.offsetHeight - H)));
  function frame(now) {
    raf = 0;
    const dt = Math.min(.1, (now - was) / 1000); was = now;
    if (dt < .09 && !force && ++frames > 20) { // keep it smooth on modest machines
      slow = slow * .95 + dt * .05;
      if (slow > .026 && quality > .42 && frames % 30 === 0) { quality *= .84; slow = .016; fit(); }
    }
    const to = goal(); p += (to - p) * (1 - Math.exp(-dt * 7)); if (Math.abs(to - p) < .0002) p = to;
    mx += (gx - mx) * (1 - Math.exp(-dt * 4)); my += (gy - my) * (1 - Math.exp(-dt * 4));
    const tall = W < H * .9, s = now / 1000, k = pose(tall ? TALL : WIDE, p), free = 1 - ease(.86, .905, p);
    const float_ = Math.sin(s * 1.1) * .012 * free, room = Math.min(1.12, W / H / 1.6);
    const D = k[2], x = k[0] * (tall ? 1 : room) * D / 1.6, y = (k[1] + float_) * D / 1.6 - (1 - free) * .12;
    const a = k[3] - my * .10 * free + Math.sin(s * .9) * .025 * free, b = k[4] + mx * .16 * free, c = k[5] + Math.sin(s * .7) * .02 * free;
    gl.uniformMatrix3fv(u.turn, false, turned(a, b, c + nod * .12));
    const ease2 = 1 - Math.exp(-dt * 20), glad = now < merry;
    smile[0] += ((glad ? 1 : 0) - smile[0]) * ease2; smile[1] += ((glad || now < winking ? 1 : 0) - smile[1]) * ease2; nod += ((now < winking ? -1 : 0) - nod) * ease2 * .5;
    if (now > nextBlink) { shut = now + 120; nextBlink = now + 2600 + Math.random() * 3000; }
    const talking = ease(.24, .29, p) * (1 - ease(.43, .47, p)), voice = talking * (window.DipVoice ? window.DipVoice(s) : .4);
    frame.voice = (frame.voice || 0) + (voice - (frame.voice || 0)) * (1 - Math.exp(-dt * (voice > (frame.voice || 0) ? 18 : 6)));
    const deep = ease(.70, .80, p), closing = ease(.885, .905, p), glow = Math.max(talking, deep) * (1 - closing);
    frame.open = (frame.open ?? .2) + ((now < shut ? 0 : .19 + frame.voice * .16) * (1 - closing) - (frame.open ?? .2)) * (1 - Math.exp(-dt * 26));
    const side = ease(.47, .55, p) * (1 - ease(.68, .76, p)) * .13 - (ease(.22, .30, p) * (1 - ease(.46, .52, p)) + ease(.76, .80, p) * (1 - ease(.86, .9, p))) * .10;
    gl.uniform4f(u.eyes, (mx * .07 + side) * free, my * -.05 * free, 0, glow);
    const lid = Math.max(.001, frame.open);
    gl.uniform4f(u.lids, lid * (1 - smile[0]), lid * (1 - smile[1]), smile[0], smile[1]);
    spot = [W / 2 + x / D * H * 1.6, H / 2 - y / D * H * 1.6, H * 1.6 / D, free];
    const line = (1 - ease(.02, .22, p)) * (tall ? .80 : .735) * 1.25 - .25;
    gl.uniform2f(u.size, canvas.width, canvas.height);
    gl.uniform1f(u.t, 20 + s);
    gl.uniform1f(u.line, (p < .001 ? (tall ? .75 : .669) : line) * canvas.height);
    gl.uniform1f(u.line, line * canvas.height);
    gl.uniform1f(u.depth, ease(.08, .80, p) * .92 - ease(.9, 1, p) * .42);
    gl.uniform1f(u.lamp, deep);
    gl.uniform1f(u.still, D < .95 ? 1 : 0);
    gl.uniform3f(u.at, x, y, -D);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    // the words
    const gone = ease(.015, .085, p);
    text.style.opacity = 1 - gone; text.style.transform = `translateY(${-gone * 70}px)`; text.inert = gone > .6;
    cue.style.opacity = 1 - ease(.005, .03, p);
    [[.25, .30, .42, .46], [.51, .56, .65, .69], [.765, .80, .86, .885]].forEach(([i, j, m, n], q) => {
      const on = ease(i, j, p) * (1 - ease(m, n, p));
      notes[q].style.opacity = on; notes[q].style.transform = `translateY(${(1 - ease(i, j, p)) * 46 - ease(m, n, p) * 46}px)`; notes[q].style.visibility = on < .01 ? "hidden" : "visible";
    });
    // the desktop, seen through the glass, then all around you
    const open = ease(.905, .935, p), live = p > .965;
    look.style.visibility = open < .01 ? "hidden" : "visible";
    look.style.opacity = open; look.inert = !live; look.toggleAttribute("data-live", live);
    if (open > .01) {
      const zoom = H * 1.6, fit_ = Math.min(1, (tall ? 2.9 : 1.75) / D);
      look.style.clipPath = D < .95 ? "none" : `polygon(${rim.map(([rx, ry]) => { const z = D + .17 * rx * rx - .09; return `${(W / 2 + rx / z * zoom / fit_).toFixed(1)}px ${(H / 2 - (ry + y) / z * zoom / fit_).toFixed(1)}px`; }).join(",")})`;
      look.style.scale = fit_.toFixed(4);
    }
    if (live && !started) { started = true; dispatchEvent(new Event("deepdive:arrived")); }
    const ends = hero.getBoundingClientRect().bottom;
    nav.toggleAttribute("data-over", ends > 64);
    if (ends > 40) nav.classList.toggle("water", line * H < 40);
    if (seen) raf = requestAnimationFrame(frame);
  }
  const wake = () => { if (!raf) { was = performance.now(); raf = requestAnimationFrame(frame); } };
  new ResizeObserver(() => { fit(); wake(); }).observe(pin);
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) wake(); else nav.removeAttribute("data-over"); }).observe(hero);
  addEventListener("pointermove", (e) => { gx = e.clientX / innerWidth * 2 - 1; gy = e.clientY / innerHeight * 2 - 1; }, { passive: true });
  const touches = (e) => { const r = pin.getBoundingClientRect(), far = Math.hypot((e.clientX - r.left - spot[0]) / 1.4, (e.clientY - r.top - spot[1])) / spot[2]; return spot[3] > .9 && far < .95 && !e.target.closest("a, button, nav"); };
  pin.addEventListener("pointermove", (e) => {
    const now = touches(e);
    if (now && !over && e.pointerType === "mouse" && performance.now() > winking + 900) { winking = performance.now() + 380; window.Sound?.play("wink"); }
    over = now; pin.style.cursor = now ? "pointer" : "";
  }, { passive: true });
  pin.addEventListener("click", (e) => { if (touches(e)) { merry = performance.now() + 1500; window.Sound?.play("pet"); } });
  canvas.addEventListener("webglcontextlost", () => { seen = false; canvas.remove(); document.documentElement.removeAttribute("data-dive"); look.removeAttribute("style"); text.removeAttribute("style"); look.inert = text.inert = false; });
  fit(); p = goal(); wake();
})();
