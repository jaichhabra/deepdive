"use strict";
/* The water at the top of the window, and the mask that floats in it. Depth means something here:
   the deeper it sits, the more it may do. One loop moves both, and it stops when nothing happens. */
(() => {
  const FRAG = `precision highp float; uniform vec2 size; uniform float t, line, k, start, amp, night; uniform vec4 b[12];
    float hash(float n) { return fract(sin(n) * 43758.5453); }
    float noise(float x) { float i = floor(x), f = fract(x); return mix(hash(i), hash(i + 1.), f * f * (3. - 2. * f)); }
    void main() {
      vec2 p = vec2(gl_FragCoord.x, size.y - gl_FragCoord.y) / k;
      float wide = size.x / k;
      float wave = (sin(p.x * .016 + t * 1.1) * 3.2 + sin(p.x * .034 - t * 1.5) * 1.5) * amp;
      float under = p.y - line - wave, inside = smoothstep(-.7, .7, under), d = start + max(0., under) / 620.;
      float back = p.y - line + 7. - (sin(p.x * .013 - t * .8 + 2.) * 3.8 + sin(p.x * .027 + t) * 1.4) * amp;
      vec3 c = mix(vec3(.36, .78, .87), vec3(.06, .50, .66), smoothstep(0., .24, d));
      c = mix(c, vec3(.02, .27, .41), smoothstep(.2, .66, d));
      c = mix(c, vec3(.01, .13, .22), smoothstep(.6, 1.15, d));
      float a = (p.x - wide * .7) / (190. + max(0., under) * .8);
      float ray = noise(a * 5. + t * .16) * .6 + noise(a * 12. - t * .2 + 40.) * .4;
      c += vec3(.34, .58, .58) * pow(ray, 2.4) * exp(-d * 1.8) * (1. - .45 * min(1.6, abs(a))) * .62;
      c += vec3(.75, .95, 1.) * exp(-max(0., under) / 2.6) * .5;
      for (int i = 0; i < 12; i++) {
        float far = length(p - b[i].xy), r = b[i].z;
        c += (smoothstep(r + .8, r - .4, far) * .12 + smoothstep(1.3, 0., abs(far - r + .6)) * .5
          + smoothstep(r * .34, 0., length(p - b[i].xy + r * .36)) * .7) * b[i].w;
      }
      c = mix(c, c * vec3(.40, .60, .66), night);
      float alpha = max(inside, smoothstep(-.7, .7, back) * .38);
      gl_FragColor = vec4(mix(mix(vec3(.45, .80, .88), vec3(.12, .34, .44), night), c, inside) * alpha, alpha); }`;
  const NAMES = ["size", "t", "line", "k", "start", "amp", "night", "b"];

  // where the waterline and the mask sit: [line, start of the depth, x (share of the width), y, size]
  // no line between 15 and 45: the window's title sits there, and could be read neither in white nor in black
  const HOME = { ask: [146, 0, .5, 128, 128], teach: [98, .05, .5, 136, 128], do: [-90, .16, .5, 142, 128] };
  const TALK = { ask: [47, 0, 0, 33, 35], teach: [-30, .3, 0, 33, 35], do: [-90, .5, 0, 33, 35] };
  const PEEK = { ask: [47, 0, .5, 42, 78], teach: [-30, .3, .5, 42, 78], do: [-90, .5, .5, 42, 78] };
  const DIVE = [[178, 0], [146, .02], [106, .06], [47, .1], [-35, .17], [-75, .2], [-110, .24]]; // one step deeper per page of the introduction; the last is always the deepest

  window.Sea = (canvas, diver) => {
    const calm = matchMedia("(prefers-reduced-motion: reduce)"), dark = matchMedia("(prefers-color-scheme: dark)");
    const [easel, hang] = window.easel(canvas);
    let gl = null, sizes; // null until the water is ready to be drawn: flat colours stand in for it
    const wet = diver.querySelector(".wet"), mask = diver.mark, at = {};
    mask.addEventListener("solid", () => { diver.querySelector(".dunk")?.remove(); wake(); }); // it gets wet by itself
    const flat = () => { // graphics that have given up leave a white sheet where they drew: an empty canvas takes its place
      const sheet = canvas;
      gl = null; canvas = sheet.cloneNode(); sheet.replaceWith(canvas);
      sizes?.disconnect(); sizes?.observe(canvas);
    };
    const failing = (step) => (...on) => { try { step(...on); } catch { flat(); wake(); } }; // some have given up from the start, and hand out a context on which nothing works
    const build = failing(() => {
      const gl = easel.getContext("webgl", { antialias: false, alpha: true, premultipliedAlpha: true, powerPreference: "low-power" });
      if (!gl) return;
      const program = gl.createProgram();
      for (const [kind, code] of [[gl.VERTEX_SHADER, "attribute vec2 p; void main() { gl_Position = vec4(p, 0, 1); }"], [gl.FRAGMENT_SHADER, FRAG]]) {
        const s = gl.createShader(kind);
        gl.shaderSource(s, code); gl.compileShader(s); gl.attachShader(program, s);
      }
      gl.bindAttribLocation(program, 0, "p");
      gl.linkProgram(program);
      window.whenBuilt(gl, program, failing(() => ready(gl, program)));
    });
    function ready(drawn, program) {
      gl = drawn;
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error("not drawn");
      gl.useProgram(program);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      for (const n of NAMES) at[n] = gl.getUniformLocation(program, n);
      canvas.style.background = "";
      fit();
    }
    easel.addEventListener("webglcontextlost", () => gl && flat());
    let want = { line: 146, start: 0, x: 210, y: 126, size: 104 }, now = { ...want }, speed = { line: 0, start: 0, x: 0, y: 0, size: 0 };
    let raf = 0, last = 0, time = 20, flow = 0, awake = 0, slosh = 0, level = 0, view = ["home", "ask", 0], first = true, busy = false, puff = 0;
    const bubbles = [], data = new Float32Array(48);
    const wave = (x) => (Math.sin(x * .016 + time * 1.1) * 3.2 + Math.sin(x * .034 - time * 1.5) * 1.5) * (1 + slosh);

    function fit() {
      const k = Math.min(devicePixelRatio || 1, 2);
      canvas.width = Math.round(canvas.clientWidth * k); canvas.height = Math.round(canvas.clientHeight * k);
      easel.width = canvas.width; easel.height = canvas.height;
      if (gl) { gl.viewport(0, 0, canvas.width, canvas.height); gl.uniform2f(at.size, canvas.width, canvas.height); gl.uniform1f(at.k, k); }
      aim(); wake();
    }
    function aim() {
      const [name, mode, page] = view, wide = canvas.clientWidth || 420;
      const [line, start, x, y, size] = name === "welcome" ? [...DIVE[page], .5, 152, 150] : { home: HOME, talk: TALK, settings: PEEK }[name][mode];
      want = { line, start, x: x ? wide * x : 35, y, size };
      document.body.toggleAttribute("data-deep", line < 45);
      if (first || calm.matches) { now = { ...want }; first = false; }
    }
    function wake() { awake = performance.now(); if (!raf) { last = 0; raf = requestAnimationFrame(tick); } }
    function tick(stamp) {
      raf = 0;
      if (busy && last && stamp - last < 30 && stamp - awake > 1500) { raf = requestAnimationFrame(tick); return; } // half the work while a task runs
      const dt = last ? Math.min(.034, (stamp - last) / 1000) : .016;
      last = stamp;
      const still = calm.matches, active = busy || diver.mark.listening || stamp - awake < 7000;
      flow += ((active && !still ? 1 : 0) - flow) * Math.min(1, dt * 1.6); // the water slows before it stops
      time += dt * flow;
      let moving = flow > .02;
      for (const p in want) { // springs: water overshoots a little, size doesn't
        const stiff = p === "line" ? 38 : 85, drag = p === "line" ? 6.5 : p === "y" ? 11 : 17;
        speed[p] += ((want[p] - now[p]) * stiff - speed[p] * drag) * dt;
        now[p] += speed[p] * dt;
        if (Math.abs(want[p] - now[p]) > .004 || Math.abs(speed[p]) > .02) moving = true; else { now[p] = want[p]; speed[p] = 0; }
      }
      slosh += (Math.min(2.4, Math.abs(speed.line) / 70 + level * 1.5) - slosh) * Math.min(1, dt * 4);
      if (busy && !still && stamp > puff) { puff = stamp + 750; blow(1); }
      for (let i = bubbles.length; i--;) {
        const o = bubbles[i];
        o.age += dt; o.y -= o.v * dt; o.x += Math.sin(o.age * 5 + o.r) * 9 * dt;
        if (o.y - o.r < now.line + 3 || o.age > 3) bubbles.splice(i, 1);
      }
      data.fill(0);
      bubbles.slice(0, 12).forEach((o, i) => data.set([o.x, o.y, o.r, Math.min(1, o.age * 8, (3 - o.age) * 2)], i * 4));
      if (gl) {
        gl.uniform1f(at.t, time); gl.uniform1f(at.line, now.line); gl.uniform1f(at.start, now.start);
        gl.uniform1f(at.amp, 1 + slosh); gl.uniform1f(at.night, dark.matches ? 1 : 0); gl.uniform4fv(at.b, data);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        hang();
      } else canvas.style.background = `linear-gradient(transparent ${now.line}px, ${dark.matches ? "#1b5466" : "#2b9db9"} 0, ${dark.matches ? "#0c2c3a" : "#0b5c78"})`;
      const s = now.size / 124, w = wave(now.x), bob = (w * .7 + Math.sin(time * 1.3) * 1.6) * Math.min(1, s * 1.3);
      const tilt = (wave(now.x + 30) - wave(now.x - 30)) * .42 + speed.x * .012, y = now.y + bob;
      diver.style.transform = `translate(${(now.x - 62).toFixed(2)}px, ${(y - 62).toFixed(2)}px) rotate(${tilt.toFixed(2)}deg) scale(${s.toFixed(4)})`;
      if (mask.at) { // it leans into its own movement, and the water climbs up its glass
        mask.sink = (now.line + w - y) / s; mask.slope = (wave(now.x + 40) - wave(now.x - 40)) / 80;
        mask.depth = Math.min(.8, Math.max(0, now.start + (y - now.line) / 620) * 1.6);
        mask.turnBy = [Math.max(-.6, Math.min(.6, speed.x * .004 + Math.sin(time * .8) * .06)), Math.max(-.5, Math.min(.5, speed.y * -.003 + Math.sin(time * 1.1) * .03))];
        mask.draw();
      } else wet.style.transform = `translateY(${Math.max(0, Math.min(124, (now.line + w - y) / s + 62)).toFixed(1)}px) rotate(${(-tilt).toFixed(2)}deg)`;
      if (moving || bubbles.length) raf = requestAnimationFrame(tick);
    }
    function blow(n) {
      for (let i = 0; i < n && bubbles.length < 12; i++)
        bubbles.push({ x: now.x + (Math.random() - .5) * now.size * .9, y: now.y + now.size * (.3 + Math.random() * .3), r: (1.8 + Math.random() * 4.2) * Math.max(.6, now.size / 104), v: 34 + Math.random() * 46, age: -i * .05 });
    }
    sizes = new ResizeObserver(fit);
    sizes.observe(canvas);
    window.afterPaint(build);
    dark.addEventListener("change", wake);
    addEventListener("pointermove", wake, { passive: true });
    addEventListener("keydown", wake);
    return {
      go(...to) { view = to; aim(); wake(); },
      hop() { if (calm.matches) return; speed.y = -150 * Math.max(.45, now.size / 104); blow(7); wake(); },
      set busy(on) { busy = on; wake(); },
      set level(v) { level = v; },
    };
  };
})();
