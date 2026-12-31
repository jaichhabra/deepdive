/* The mask in three dimensions: the logo's own outline (mark.js) given depth. A rubber frame, a metal ring, curved
   glass, a silicone skirt, a strap, and eyes with lids. Drawn by a shader, no library.
   <dip-mask></dip-mask> takes everything <dip-mark> takes: listening, level, mood, wink(). Extra attributes:
   lit (its eyes glow), drift (it floats by itself while on screen), deep (it is under water).
   Without WebGL 2 the flat mark is shown instead. The website's dive.js draws with the same GLSL. */
"use strict";
(() => {
  const GLSL = `uniform sampler2D shape; uniform float t, depth; uniform mat3 turn; uniform vec4 eyes, lids; // look x, look y, -, glow; open left, open right, smile left, smile right
  const float F = 1.6; const vec2 SPAN = vec2(440., 560.);
  float hash(float n) { return fract(sin(n) * 43758.5453); }
  float noise(float x) { float i = floor(x), f = fract(x); return mix(hash(i), hash(i + 1.), f * f * (3. - 2. * f)); }

  // ---- the mask. Units: the logo's, divided by 50, with the middle of the glass at 0,0
  float outline(vec2 p) { // distance to the logo's outline, worked out once below
    vec2 q = vec2(abs(p.x), p.y), k = clamp(q, vec2(0., -1.5), vec2(2.2, 1.3));
    return texture2D(shape, (vec2(k.x / 2.2, (k.y + 1.5) / 2.8) * SPAN + .5) / (SPAN + 1.)).r + length(q - k);
  }
  float slab(vec2 p, vec2 half_, float r) { vec2 q = abs(p) - half_ + r; return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - r; }
  float bar(vec2 p, vec2 a, vec2 b) { vec2 s = b - a; return length(p - a - s * clamp(dot(p - a, s) / dot(s, s), 0., 1.)); }
  float what; // 1 rubber, 2 metal, 3 silicone, 4 strap, 5 eye, 6 glass
  float solid(vec3 p) {
    vec3 q = p; q.z += .17 * p.x * p.x; // it wraps around a face
    float e = outline(q.xy);
    vec2 s = vec2(e, q.z);
    float rubber = slab(s + vec2(.05, 0.), vec2(.115, .155), .085);
    rubber = max(rubber, .018 - length(s - vec2(.068, .035))); // a moulded seam
    float ring = slab(s + vec2(.186, -.128), vec2(.026, .03), .02);
    float skirt = min(bar(s, vec2(-.07, -.12), vec2(-.17, -.5)), bar(s, vec2(-.17, -.5), vec2(-.05, -.62))) - .03;
    vec3 l = vec3(abs(p.x) - 1.47, p.y - .1, q.z + .06);
    vec3 lb = abs(l) - vec3(.1, .17, .075) + .05;
    float lug = length(max(lb, 0.)) + min(max(lb.x, max(lb.y, lb.z)), 0.) - .05;
    lug = max(lug, .035 - length(l.xy - vec2(.03, 0.)));
    vec2 sw = vec2(p.x / 1.56, (p.z + .5) / 1.75);
    vec2 sb = vec2(abs(length(sw) - 1.) * 1.5, abs(p.y - .1) - .12);
    float strap = max(length(max(sb - vec2(.012, 0.), 0.)) + min(max(sb.x - .012, sb.y), 0.) - .02, p.z + .42);
    vec3 ev = vec3(q.x - eyes.x, q.y - .04 - eyes.y, (q.z + .03) * 1.35);
    vec2 lid = ev.x < 0. ? lids.xz : lids.yw; // how far open, how much of a smile
    ev.x = abs(ev.x) - .5;
    ev.y -= lid.y * (.09 - 5. * ev.x * ev.x);
    float shut = smoothstep(.07, .0, lid.x);
    vec2 half_ = vec2(max(.17 * lid.y, .13 * shut), lid.x * (1. - lid.y));
    ev.xy -= clamp(ev.xy, -half_, half_);
    float eye = length(ev) - mix(.115, .07, max(shut, lid.y));
    float d = rubber; what = 1.;
    if (ring < d) { d = ring; what = 2.; }
    if (lug < d) { d = lug; what = 2.; }
    if (skirt < d) { d = skirt; what = 3.; }
    if (strap < d) { d = strap; what = 4.; }
    if (eye < d) { d = eye; what = 5.; }
    return d;
  }
  float pane(vec3 p) {
    p.z += .17 * p.x * p.x;
    float e = outline(p.xy);
    return max(e + .17, abs(p.z - .085 - .07 * smoothstep(0., -.62, e)) - .018);
  }
  float both(vec3 p) { float d = solid(p), g = pane(p); if (g < d) { what = 6.; return g; } return d; }

  // ---- light
  float box(vec3 d, vec3 to, vec2 wide, float soft) { // a studio lamp, as a reflection sees it
    vec3 z = normalize(to), x = normalize(cross(vec3(0., 1., 0.), z)), y = cross(z, x);
    float k = dot(d, z); if (k <= 0.) return 0.;
    vec2 q = abs(vec2(dot(d, x), dot(d, y)) / k) - wide;
    return smoothstep(soft, -soft, max(q.x, q.y));
  }
  vec3 around(vec3 d, float soft, float wet) {
    vec3 air = mix(vec3(.30, .42, .47), vec3(.80, .87, .90), smoothstep(-.25, .7, d.y));
    air = mix(air, vec3(.02, .16, .21), smoothstep(.06 + soft * .5, -.12 - soft * .5, d.y));
    air += vec3(1., .98, .94) * (box(d, vec3(-.7, .75, .55), vec2(.42, .2), .04 + soft) * 3.2 + box(d, vec3(.95, .25, .35), vec2(.07, .7), .03 + soft) * 2.2 + box(d, vec3(.1, .2, 1.), vec2(1.3, .012), .02 + soft) * .5);
    float up = d.y * .5 + .5;
    vec3 sea = mix(vec3(.004, .035, .06), vec3(.03, .30, .40), smoothstep(.15, .95, up)) * mix(1., .35, depth);
    sea += vec3(.50, .95, 1.) * smoothstep(.62 - soft, .95, d.y) * (1.3 + .5 * noise(d.x * 9. + t * .8)) * mix(1.5, .28, depth);
    sea += vec3(.45, .9, 1.) * box(d, vec3(-.8, .5, .5), vec2(.2, .42), .05 + soft) * mix(2.6, 1.7, depth);
    sea += vec3(.35, .85, 1.) * box(d, vec3(.9, .35, .3), vec2(.05, .6), .03 + soft) * mix(1.6, 1.3, depth);
    return mix(air, sea, wet);
  }

  // ---- what each part is made of. turn: the mask's axes in the world; past: what is behind; glazed: 1 when seen through the glass
  const vec2 K = vec2(1., -1.) * .004;
  vec3 film(vec3 c) { return pow(c / (c + .72) * 1.62, vec3(1. / 2.1)); } // film, gently
  vec3 lens(vec3 p, inout vec3 rd, float wet, out vec3 through) { // what the glass reflects, and how it bends
    vec3 n = normalize(K.xyy * pane(p + K.xyy) + K.yyx * pane(p + K.yyx) + K.yxy * pane(p + K.yxy) + K.xxx * pane(p + K.xxx));
    float f = .045 + .955 * pow(1. - clamp(dot(n, -rd), 0., 1.), 5.);
    vec3 shine = around(turn * reflect(rd, n), .0, wet) * (f + .055);
    shine += pow(max(0., dot(n, normalize(vec3(.1, .9, .5)))), 24.) * vec3(.2, .5, .6) * .12; // a blue coating
    through = vec3(.90, .975, .985) * (1. - f);
    rd = normalize(mix(rd, refract(rd, n, .75), .07));
    return shine;
  }
  float beyond(inout vec3 p, vec3 rd) { // the first thing behind the glass, or 0
    float g = .07;
    for (int i = 0; i < 40; i++) { float d = solid(p + rd * g); if (d < .0012 || g > 3.6) break; g += d * .8; }
    p += rd * g;
    if (g > 3.6) return 0.;
    solid(p); return what;
  }
  vec3 paint(float m, vec3 p, vec3 rd, float wet, vec3 past, float glazed) {
    vec3 c, n = normalize(K.xyy * solid(p + K.xyy) + K.yyx * solid(p + K.yyx) + K.yxy * solid(p + K.yxy) + K.xxx * solid(p + K.xxx));
    float ao = clamp(.35 + solid(p + n * .07) * 5. + solid(p + n * .2) * 1.7, 0., 1.);
    float facing = clamp(dot(n, -rd), 0., 1.), edge = pow(1. - facing, 5.);
    vec3 w = turn * n, r = turn * reflect(rd, n), sun = normalize(vec3(-.45, .8, .5));
    float light = max(0., dot(w, sun)), wrap = max(0., dot(w, sun) * .6 + .4);
    float grain = hash(dot(floor(p * 260.), vec3(1., 57., 113.)));
    vec3 day = mix(vec3(1.), vec3(.34, .74, .86) * mix(1., .4, depth), wet);
    if (m < 1.5) { // moulded rubber with a satin coat
      c = vec3(.006, .0075, .0085) * (1. + light * 2.) * day + around(r, .30, wet) * (.006 + .22 * edge) + pow(around(r, .03, wet), vec3(1.7)) * (.026 + .42 * edge);
      c *= .92 + .16 * grain;
    } else if (m < 2.5) { // anodised metal
      float brushed = noise(atan(p.y, p.x) * 260.) * .16;
      c = around(normalize(r + w * brushed), .05, wet) * mix(vec3(.24, .66, .74), vec3(1.), edge) * 1.15 + vec3(.0, .012, .016);
    } else if (m < 3.5) { // clear silicone, lit from inside
      float thin = pow(1. - facing, 1.6);
      c = mix(vec3(.42, .66, .70), vec3(.80, .93, .95), thin) * day * (.22 + .55 * wrap) + around(-w, .5, wet) * .16 + around(r, .12, wet) * (.035 + .4 * edge);
      c = mix(c * .8, past, .42 * glazed);
    } else if (m < 4.5) { // woven strap
      float weave = .75 + .25 * sin(p.y * 190.) * sin((p.x + p.z) * 130.);
      c = vec3(.016, .021, .024) * (1. + light * 2.5) * weave * day + around(r, .5, wet) * (.02 + .12 * edge);
    } else { // the eyes: dark glass, or lamps
      c = vec3(.006, .009, .010) * day + around(r, .04, wet) * (.05 + .5 * edge);
      c = mix(c, mix(vec3(.015, .30, .42), vec3(.42, 1.5, 1.6), facing * facing * facing), eyes.w);
    }
    c *= mix(.35, 1., ao);
    if (glazed > .5 && m > 3.5 && m < 4.5) c = mix(c, past, .72); // the strap behind sinks into the water
    if (wet > .5 && m < 4.6) { // daylight rippling over it
      vec3 o = turn * p; float n1 = noise(o.x * 3.1 + o.z * 2. + t * .7) - noise(o.x * 2.3 - o.z * 3.3 - t * .6 + 9.);
      c += vec3(.25, .62, .66) * pow(1. - abs(n1), 14.) * max(0., w.y) * .30 * (1. - depth) * (m < 1.5 ? .35 : 1.);
    }
    return c;
  }
`;

  let grid, fine;
  // ---- the outline, as true distances: traced, measured, then softened so nothing creases
  const logo = (x, y) => {
    const limb = (px, py) => { const sx = .08, sy = -.30, h = Math.max(0, Math.min(1, ((px - .66) * sx + (py - .08) * sy) / (sx * sx + sy * sy))); return Math.hypot(px - .66 - sx * h, py - .08 - sy * h) - (.70 - .08 * h); };
    const a = limb(x, y), b = limb(-x, y), l = Math.max(.26, Math.min(a, b)) - Math.hypot(Math.max(0, .26 - a), Math.max(0, .26 - b)), qx = Math.abs(x) - .66, qy = Math.abs(y - .29) - .49;
    return Math.min(l, Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) + Math.min(Math.max(qx, qy), 0));
  };
  const C = 111, R = 141, STEP = .02; // x 0 to 2.2, y -1.5 to 1.3
  function bake() {
    grid = new Float32Array(C * R);
    const ex = new Float64Array(400), ey = new Float64Array(400);
    for (let i = 0; i < 400; i++) {
      const a = i / 400 * Math.PI * 2; let lo = 0, hi = 2.4;
      for (let j = 0; j < 24; j++) { const m = (lo + hi) / 2; logo(Math.cos(a) * m, .12 + Math.sin(a) * m) < 0 ? lo = m : hi = m; }
      ex[i] = Math.cos(a) * lo; ey[i] = .12 + Math.sin(a) * lo;
    }
    for (let j = 0; j < R; j++) for (let i = 0; i < C; i++) {
      const x = i * STEP, y = j * STEP - 1.5; let best = 99, at = 0;
      for (let n = 0; n < 400; n++) { const dx = x - ex[n], dy = y - ey[n], d = dx * dx + dy * dy; if (d < best) { best = d; at = n; } }
      for (const n of [(at + 399) % 400, at]) { // and the two sides that meet in the nearest corner
        const m = (n + 1) % 400, sx = ex[m] - ex[n], sy = ey[m] - ey[n], h = Math.max(0, Math.min(1, ((x - ex[n]) * sx + (y - ey[n]) * sy) / (sx * sx + sy * sy)));
        best = Math.min(best, (x - ex[n] - sx * h) ** 2 + (y - ey[n] - sy * h) ** 2);
      }
      grid[j * C + i] = Math.sqrt(best) * (logo(x, y) < 0 ? -1 : 1);
    }
    for (let pass = 0; pass < 10; pass++) { // a small blur, again and again
      const next = new Float32Array(C * R), v = (i, j) => grid[Math.max(0, Math.min(R - 1, j)) * C + Math.min(C - 1, Math.abs(i))];
      for (let j = 0; j < R; j++) for (let i = 0; i < C; i++) next[j * C + i] = (4 * v(i, j) + 2 * (v(i - 1, j) + v(i + 1, j) + v(i, j - 1) + v(i, j + 1)) + v(i - 1, j - 1) + v(i + 1, j - 1) + v(i - 1, j + 1) + v(i + 1, j + 1)) / 16;
      grid = next;
    }
  }
  const spline = (f) => [(1 - f) ** 3 / 6, (3 * f ** 3 - 6 * f * f + 4) / 6, (-3 * f ** 3 + 3 * f * f + 3 * f + 1) / 6, f ** 3 / 6];
  function field(x, y) { // smooth between the points too
    const gx = Math.min(C - 1, Math.abs(x) / STEP), gy = Math.max(0, Math.min(R - 1, (y + 1.5) / STEP)), i = Math.floor(gx), j = Math.floor(gy), a = spline(gx - i), b = spline(gy - j);
    let sum = 0;
    for (let n = 0; n < 4; n++) for (let m = 0; m < 4; m++) sum += a[m] * b[n] * grid[Math.max(0, Math.min(R - 1, j + n - 1)) * C + Math.min(C - 1, Math.abs(i + m - 1))];
    return sum;
  }
  function finer() { // the same as field() at every point of the picture, a row at a time: that is what makes it quick
    fine = new Float32Array(441 * 561);
    const across = Array.from({ length: 441 }, (_, i) => { const x = Math.min(C - 1, i * .005 / STEP), n = Math.floor(x); return [n, spline(x - n)]; }), row = new Float64Array(C + 3);
    for (let j = 0; j < 561; j++) {
      const y = Math.min(R - 1, j * .005 / STEP), n = Math.floor(y), b = spline(y - n);
      for (let i = -1; i < C + 2; i++) {
        let sum = 0;
        for (let m = 0; m < 4; m++) sum += b[m] * grid[Math.max(0, Math.min(R - 1, n + m - 1)) * C + Math.min(C - 1, Math.abs(i))];
        row[i + 1] = sum;
      }
      for (let i = 0; i < 441; i++) { const [k, a] = across[i]; fine[j * 441 + i] = a[0] * row[k] + a[1] * row[k + 1] + a[2] * row[k + 2] + a[3] * row[k + 3]; }
    }
  }
  const VERTEX = "attribute vec2 p; void main() { gl_Position = vec4(p, 0, 1); }";
  function begin(gl, fragment) { // a full-screen program with the mask's shape in it. Asking anything about it waits until it is built
    if (!fine) { bake(); finer(); }
    const program = gl.createProgram();
    for (const [kind, code] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, fragment]]) {
      const s = gl.createShader(kind);
      if (!s) return null; // graphics that have given up still hand out a context, and then nothing on it works
      gl.shaderSource(s, code); gl.compileShader(s); gl.attachShader(program, s);
    }
    gl.bindAttribLocation(program, 0, "p");
    gl.linkProgram(program);
    return program;
  }
  function finish(gl, program, names) {
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      if (!gl.isContextLost()) for (const s of gl.getAttachedShaders(program) || []) if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) console.warn("mask:", gl.getShaderInfoLog(s));
      return null;
    }
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R16F, 441, 561, 0, gl.RED, gl.FLOAT, fine);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    return Object.fromEntries(names.map((n) => [n, gl.getUniformLocation(program, n)]));
  }
  const setup = (gl, fragment, names) => { const program = begin(gl, fragment); return program && finish(gl, program, names); };
  // pitch, then yaw, then roll, as the mask's axes in the world
  const turned = (a, b, c) => {
    const [sa, ca, sb, cb, sc, cc] = [Math.sin(a), Math.cos(a), Math.sin(b), Math.cos(b), Math.sin(c), Math.cos(c)];
    return [cb * cc + sb * sa * sc, ca * sc, -sb * cc + cb * sa * sc, -cb * sc + sb * sa * cc, ca * cc, sb * sc + cb * sa * cc, sb * ca, -sa, cb * ca];
  };
  window.DipMask = { GLSL, setup, turned, field: (x, y) => field(x, y) };

  // ---- the mask alone, on nothing
  const ALONE = `precision highp float; uniform vec2 size; uniform float line, slope, night, far;
  ${GLSL}
  void main() {
    vec2 px = vec2(gl_FragCoord.x, size.y - gl_FragCoord.y), uv = (px - .5 * size) / size.y * vec2(1., -1.);
    float under = px.y - line - slope * (px.x - .5 * size.x), wet = smoothstep(-1.5, 1.5, under);
    vec3 ro = vec3(0., 0., far) * turn, rd = normalize(vec3(uv, -F)) * turn, mid = vec3(0., 0., -.95);
    float b = dot(ro - mid, rd), h = b * b - dot(ro - mid, ro - mid) + 4.9;
    gl_FragColor = vec4(0.);
    if (h <= 0.) return;
    h = sqrt(h);
    float s = max(.02, -b - h), end = -b + h, d = 1., near = 9.;
    for (int i = 0; i < 72; i++) { d = both(ro + rd * s); near = min(near, d / s); if (d < .0009 * s || s > end) break; s += d * .78; }
    float cover = s < end && d < .004 * s ? 1. : smoothstep(1.1, .2, near * size.y * F), a = 1.;
    if (cover <= 0.) return;
    vec3 p = ro + rd * min(s, end), shine = vec3(0.), through = vec3(1.), c = vec3(0.), sea = mix(vec3(.10, .46, .58), vec3(.01, .10, .16), depth);
    both(p); float m = what, glazed = 0.;
    if (m > 5.5) { shine = lens(p, rd, wet, through); glazed = 1.; m = beyond(p, rd); }
    if (m < .5) a = 0.;
    else {
      c = paint(m, p, rd, wet, sea * sea, glazed);
      if (m < 1.5) c += night * (1. - wet * .6) * vec3(.016, .024, .028); // a little more light on it in the dark
      a = glazed < .5 ? 1. : m > 3.5 && m < 4.5 ? .55 : m > 2.5 && m < 3.5 ? .86 : 1.;
    }
    c = film(c * through + shine);
    c = mix(c, sea, wet * a * .07);
    c += vec3(.75, .95, 1.) * exp(-abs(under) / (size.y * .008)) * .45 * max(a, .5);
    c = min(c, vec3(1.));
    a = max(a, min(1., max(c.r, max(c.g, c.b)) * .9 + .05));
    gl_FragColor = vec4(min(c * (a < .99 && m > .5 ? a : 1.), vec3(a)), a) * cover;
  }`;
  const NAMES = ["size", "line", "slope", "night", "far", "t", "depth", "turn", "eyes", "lids"];
  const calm = matchMedia("(prefers-reduced-motion: reduce)"), dark = matchMedia("(prefers-color-scheme: dark)");

  class DipMaskElement extends window.DipMarkElement {
    constructor() {
      super();
      this.sink = 1e4; this.slope = 0; this.depth = 0; this.turnBy = [0, 0]; this.hop = 0;
    }
    connectedCallback() {
      super.connectedCallback();
      if (this.begun) return;
      this.begun = true;
      window.afterPaint(() => this.build()); // until then, and where it can't be drawn, the flat mark stands there
    }
    build() {
      const canvas = document.createElement("canvas"), [away, hang] = window.easel(canvas), gl = away.getContext("webgl2", { alpha: true, premultipliedAlpha: true, antialias: false });
      const program = gl && gl.getShaderPrecisionFormat(gl.FRAGMENT_SHADER, gl.HIGH_FLOAT)?.precision >= 20 ? begin(gl, ALONE) : null;
      if (program) window.whenBuilt(gl, program, () => {
        const at = finish(gl, program, NAMES);
        if (at) this.solid(canvas, away, gl, at, hang);
      });
    }
    solid(canvas, away, gl, at, hang) { // the flat mark gives way to the drawn one
      this.gl = gl; this.canvas = canvas; this.hang = hang; this.at = at;
      canvas.style.cssText = "position:absolute;left:50%;top:50%;width:170%;height:144%;translate:-50% -50%;pointer-events:none";
      this.shadowRoot.append(canvas);
      const s = document.createElement("style");
      s.textContent = ":host{position:relative}";
      this.shadowRoot.append(s);
      let swap;
      if (calm.matches) this.pane.style.display = "none";
      else {
        canvas.animate({ opacity: [0, 1] }, 260);
        swap = this.pane.animate({ opacity: [1, 0] }, { duration: 260, fill: "forwards" });
        swap.onfinish = () => { this.pane.style.display = "none"; };
      }
      away.addEventListener("webglcontextlost", () => { this.at = null; canvas.remove(); swap?.cancel(); this.pane.style.display = ""; });
      this.dispatchEvent(new CustomEvent("solid"));
      this.sizes = new ResizeObserver(() => {
        const k = Math.min(devicePixelRatio || 1, 2) * (this.offsetWidth < 200 ? 1.25 : 1), w = this.canvas.offsetWidth, h = this.canvas.offsetHeight;
        const fit = Math.min(k, Math.sqrt(9e5 / Math.max(1, w * h)));
        this.canvas.width = Math.round(w * fit); this.canvas.height = Math.round(h * fit); this.k = fit;
        this.gl.canvas.width = this.canvas.width; this.gl.canvas.height = this.canvas.height; // the same one, except on a Mac
        this.gl.viewport(0, 0, this.canvas.width, this.canvas.height);
        this.draw();
      });
      this.sizes.observe(this);
      dark.addEventListener("change", () => this.draw());
      if (this.hasAttribute("drift")) new IntersectionObserver(([e]) => {
        this.seen = e.isIntersecting;
        const go = () => { if (!this.seen) return; this.draw(); if (!calm.matches) requestAnimationFrame(go); };
        go();
      }).observe(this);
    }
    moved() { if (!this.hasAttribute("drift") || !this.seen) this.draw(); }
    draw() {
      if (!this.at || !this.k) return;
      const { gl, at } = this, s = this.now, v = this.beat || [0, 0], still = calm.matches, T = performance.now() / 1000, drift = !still && this.hasAttribute("drift");
      const [x, y] = [s.x / 9, s.y / 6], wave = drift ? [Math.sin(T * .9) * .04, Math.sin(T * .6) * .07, Math.sin(T * .7) * .035] : [0, 0, 0];
      const night = dark.matches && !this.hasAttribute("day"), lit = this.hasAttribute("lit") || (this.depth || 0) > .35 || (night && !this.hasAttribute("drift")) ? 1 : 0;
      this.glow = still ? lit : (this.glow ?? lit) + (lit - (this.glow ?? lit)) * .14;
      if (Math.abs(this.glow - lit) > .01 && !drift) requestAnimationFrame(() => this.draw());
      gl.uniform2f(at.size, this.canvas.width, this.canvas.height);
      gl.uniform1f(at.line, (this.hasAttribute("deep") ? -1e4 : this.canvas.offsetHeight / 2 + this.sink) * this.k);
      gl.uniform1f(at.slope, this.slope); gl.uniform1f(at.night, night ? 1 : 0); gl.uniform1f(at.far, 4.6);
      gl.uniform1f(at.t, 20 + (still ? 0 : T)); gl.uniform1f(at.depth, this.depth || +this.getAttribute("deep") || 0);
      gl.uniformMatrix3fv(at.turn, false, turned(.05 + y * .16 + wave[0] + this.turnBy[1], -.22 + x * .34 + wave[1] + this.turnBy[0], -.03 + wave[2] + s.tip * .16));
      gl.uniform4f(at.eyes, x * .10, -y * .06, 0, this.glow);
      const open = (i) => Math.max(.001, s.half[i] / 10 * .19 + v[i] * .05);
      gl.uniform4f(at.lids, open(0), open(1), Math.min(1, s.bow[0] / 11), Math.min(1, s.bow[1] / 11));
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      this.hang();
    }
  }
  customElements.define("dip-mask", DipMaskElement);
})();
