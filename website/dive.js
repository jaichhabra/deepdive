/* The dive: the mask as a real object, going down as you scroll, until you look through its glass.
   One shader, no library. The mask is the logo's own outline (see app/mark.js) given depth: a rubber frame,
   a metal ring, curved glass, a silicone skirt and a strap. Without WebGL, or with reduced motion, the page
   keeps its plain hero and this file does nothing. */
"use strict";
(() => {
  const hero = document.querySelector(".hero"), pin = document.querySelector(".pin");
  if (!hero || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const canvas = document.createElement("canvas");
  const gl = canvas.getContext("webgl2", { antialias: false, alpha: false, powerPreference: "high-performance" });
  if (!gl || gl.getShaderPrecisionFormat(gl.FRAGMENT_SHADER, gl.HIGH_FLOAT).precision < 20) return;

  const SHADER = `precision highp float;
  uniform vec2 size; uniform sampler2D shape; uniform float t, line, depth, lamp, still; uniform vec3 at; uniform mat3 turn; uniform vec4 eyes; // look x, look y, half height, glow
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
    vec3 ev = vec3(abs(q.x - eyes.x) - .5, q.y - .04 - eyes.y, (q.z + .03) * 1.35);
    ev.y -= clamp(ev.y, -eyes.z, eyes.z);
    float eye = length(ev) - .115;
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
        float near2 = 9.; vec3 past = vec3(0.), p = ro + rd * min(s, far), shine = vec3(0.), through = vec3(1.);
        both(p); float m = what;
        vec2 k = vec2(1., -1.) * .004;
        if (m > 5.5) { // the glass: what it reflects, then what is behind it
          vec3 n = normalize(k.xyy * pane(p + k.xyy) + k.yyx * pane(p + k.yyx) + k.yxy * pane(p + k.yxy) + k.xxx * pane(p + k.xxx));
          float f = .045 + .955 * pow(1. - clamp(dot(n, -rd), 0., 1.), 5.);
          vec3 r = turn * reflect(rd, n);
          shine = around(r, .0, wet) * (f + .055);
          shine += pow(max(0., dot(n, normalize(vec3(.1, .9, .5)))), 24.) * vec3(.2, .5, .6) * .12; // a blue coating
          through = vec3(.90, .975, .985) * (1. - f);
          rd = normalize(mix(rd, refract(rd, n, .75), .07));
          float g = .07; d = 1.; near2 = 9.; vec3 w = turn * rd; vec2 q = (vec2(w.x, -w.y) / max(.2, -w.z) * F + .5 * size / size.y) * size.y;
          float u = q.y - line; past = mix(sky(q), water(q, u * 900. / size.y), smoothstep(-2., 2., u)); past *= past;
          for (int i = 0; i < 40; i++) { d = solid(p + rd * g); near2 = min(near2, d / (s + g)); if (d < .0012 || g > 3.6) break; g += d * .8; }
          p += rd * g;
          if (g > 3.6) m = 0.; else { solid(p); m = what; }
        }
        if (m < .5) c = past; // clear through: the water beyond, bent
        else {
          vec3 n = normalize(k.xyy * solid(p + k.xyy) + k.yyx * solid(p + k.yyx) + k.yxy * solid(p + k.yxy) + k.xxx * solid(p + k.xxx));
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
            c = mix(c * .8, past, near2 < 8. ? .42 : 0.);
          } else if (m < 4.5) { // woven strap
            float weave = .75 + .25 * sin(p.y * 190.) * sin((p.x + p.z) * 130.);
            c = vec3(.016, .021, .024) * (1. + light * 2.5) * weave * day + around(r, .5, wet) * (.02 + .12 * edge);
          } else { // the eyes: dark glass, or lamps
            c = vec3(.006, .009, .010) * day + around(r, .04, wet) * (.05 + .5 * edge);
            c = mix(c, mix(vec3(.015, .30, .42), vec3(.42, 1.5, 1.6), facing * facing * facing), eyes.w);
          }
          c *= mix(.35, 1., ao);
          if (near2 < 8. && m > 3.5 && m < 4.5) c = mix(c, past, .72); // the strap behind sinks into the water
          if (wet > .5 && m < 4.6) { // daylight rippling over it
            vec3 o = turn * p; float n1 = noise(o.x * 3.1 + o.z * 2. + t * .7) - noise(o.x * 2.3 - o.z * 3.3 - t * .6 + 9.);
            c += vec3(.25, .62, .66) * pow(1. - abs(n1), 14.) * max(0., w.y) * .30 * (1. - depth) * (m < 1.5 ? .35 : 1.);
          }
        }
        c = c * through + shine;
        c = pow(c / (c + .72) * 1.62, vec3(1. / 2.1)); // film, gently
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
  const program = gl.createProgram();
  for (const [kind, code] of [[gl.VERTEX_SHADER, "attribute vec2 p; void main() { gl_Position = vec4(p, 0, 1); }"], [gl.FRAGMENT_SHADER, SHADER]]) {
    const s = gl.createShader(kind);
    gl.shaderSource(s, code); gl.compileShader(s); gl.attachShader(program, s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) console.warn("dive:", gl.getShaderInfoLog(s));
  }
  gl.bindAttribLocation(program, 0, "p");
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return;
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  const u = Object.fromEntries(["size", "t", "line", "depth", "lamp", "still", "at", "turn", "eyes"].map((n) => [n, gl.getUniformLocation(program, n)]));

  // ---- the outline, as true distances: traced, measured, then softened so nothing creases
  const logo = (x, y) => {
    const limb = (px, py) => { const sx = .08, sy = -.30, h = Math.max(0, Math.min(1, ((px - .66) * sx + (py - .08) * sy) / (sx * sx + sy * sy))); return Math.hypot(px - .66 - sx * h, py - .08 - sy * h) - (.70 - .08 * h); };
    const a = limb(x, y), b = limb(-x, y), l = Math.max(.26, Math.min(a, b)) - Math.hypot(Math.max(0, .26 - a), Math.max(0, .26 - b)), qx = Math.abs(x) - .66, qy = Math.abs(y - .29) - .49;
    return Math.min(l, Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) + Math.min(Math.max(qx, qy), 0));
  };
  const C = 111, R = 141, STEP = .02; // x 0 to 2.2, y -1.5 to 1.3
  let grid = new Float32Array(C * R);
  {
    const edge = [];
    for (let i = 0; i < 400; i++) {
      const a = i / 400 * Math.PI * 2; let lo = 0, hi = 2.4;
      for (let j = 0; j < 24; j++) { const m = (lo + hi) / 2; logo(Math.cos(a) * m, .12 + Math.sin(a) * m) < 0 ? lo = m : hi = m; }
      edge.push([Math.cos(a) * lo, .12 + Math.sin(a) * lo]);
    }
    for (let j = 0; j < R; j++) for (let i = 0; i < C; i++) {
      const x = i * STEP, y = j * STEP - 1.5; let best = 99;
      for (let n = 0; n < 400; n++) {
        const [ax, ay] = edge[n], [bx, by] = edge[(n + 1) % 400], sx = bx - ax, sy = by - ay, h = Math.max(0, Math.min(1, ((x - ax) * sx + (y - ay) * sy) / (sx * sx + sy * sy))), ex = x - ax - sx * h, ey = y - ay - sy * h, d = ex * ex + ey * ey;
        if (d < best) best = d;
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
  const fine = new Float32Array(441 * 561);
  for (let j = 0; j < 561; j++) for (let i = 0; i < 441; i++) fine[j * 441 + i] = field(i * .005, j * .005 - 1.5);
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.R16F, 441, 561, 0, gl.RED, gl.FLOAT, fine);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);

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
    const [sa, ca, sb, cb, sc, cc] = [Math.sin(a), Math.cos(a), Math.sin(b), Math.cos(b), Math.sin(c), Math.cos(c)];
    // yaw, then pitch, then roll; columns are the mask's axes in the world
    gl.uniformMatrix3fv(u.turn, false, [cb * cc + sb * sa * sc, ca * sc, -sb * cc + cb * sa * sc, -cb * sc + sb * sa * cc, ca * cc, sb * sc + cb * sa * cc, sb * ca, -sa, cb * ca]);
    if (now > nextBlink) { shut = now + 120; nextBlink = now + 2600 + Math.random() * 3000; }
    const talking = ease(.24, .29, p) * (1 - ease(.43, .47, p)), voice = talking * (window.DipVoice ? window.DipVoice(s) : .4);
    frame.voice = (frame.voice || 0) + (voice - (frame.voice || 0)) * (1 - Math.exp(-dt * (voice > (frame.voice || 0) ? 18 : 6)));
    const deep = ease(.70, .80, p), closing = ease(.885, .905, p), glow = Math.max(talking, deep) * (1 - closing);
    frame.open = (frame.open ?? .2) + ((now < shut ? 0 : .19 + frame.voice * .16) * (1 - closing) - (frame.open ?? .2)) * (1 - Math.exp(-dt * 26));
    const side = ease(.47, .55, p) * (1 - ease(.68, .76, p)) * .13 - (ease(.22, .30, p) * (1 - ease(.46, .52, p)) + ease(.76, .80, p) * (1 - ease(.86, .9, p))) * .10;
    gl.uniform4f(u.eyes, (mx * .07 + side) * free, my * -.05 * free, Math.max(.001, frame.open), glow);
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
      look.style.setProperty("--shine", ((1 - ease(.94, .985, p)) * .8).toFixed(3));
    }
    if (live && !started) { started = true; dispatchEvent(new Event("deepdive:arrived")); }
    nav.toggleAttribute("data-over", p < 1 || hero.getBoundingClientRect().bottom > 64);
    nav.classList.toggle("water", hero.getBoundingClientRect().bottom > 40 && line * H < 40);
    if (seen) raf = requestAnimationFrame(frame);
  }
  const wake = () => { if (!raf) { was = performance.now(); raf = requestAnimationFrame(frame); } };
  new ResizeObserver(() => { fit(); wake(); }).observe(pin);
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) wake(); else nav.removeAttribute("data-over"); }).observe(hero);
  addEventListener("pointermove", (e) => { gx = e.clientX / innerWidth * 2 - 1; gy = e.clientY / innerHeight * 2 - 1; }, { passive: true });
  canvas.addEventListener("webglcontextlost", () => { seen = false; document.documentElement.removeAttribute("data-dive"); look.removeAttribute("style"); text.removeAttribute("style"); look.inert = text.inert = false; });
  fit(); p = goal(); wake();
})();
