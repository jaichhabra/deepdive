"use strict";
(() => {
  const $ = (q) => document.querySelector(q), all = (q) => [...document.querySelectorAll(q)];
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const sound = (name) => window.Sound && Sound.play(name);
  // text that arrives word by word; screen readers get it whole
  const stream = (el, text) => el.replaceChildren(...text.split(" ").flatMap((w, i) => {
    const s = document.createElement("span");
    s.className = "word"; s.style.setProperty("--i", i); s.textContent = w;
    return i ? [" ", s] : [s];
  }));

  const speaker = $("#sound");
  speaker.setAttribute("aria-pressed", String(Sound.on));
  speaker.onclick = () => { Sound.on = !Sound.on; speaker.setAttribute("aria-pressed", String(Sound.on)); sound("pop"); };

  // a waterline, and daylight falling through what is under it. Without WebGL the page keeps flat colours.
  const SHADER = `precision highp float; uniform vec2 size; uniform float t, line, scale, start; uniform vec4 drops[5]; uniform vec3 hand;
    float hash(float n) { return fract(sin(n) * 43758.5453); }
    float noise(float x) { float i = floor(x), f = fract(x); return mix(hash(i), hash(i + 1.), f * f * (3. - 2. * f)); }
    void main() {
      vec2 p = vec2(gl_FragCoord.x, size.y - gl_FragCoord.y) / scale; // page pixels, from the top left
      float wide = size.x / scale;
      float wave = sin(p.x * .0052 + t * .55) * 7. + sin(p.x * .0113 - t * .8) * 3.5 + sin(p.x * .027 + t * 1.3) * 1.2;
      wave -= hand.z * 26. * exp(-pow((p.x - hand.x) / 120., 2.)); // the surface follows the pointer
      float lit = 0.;
      for (int i = 0; i < 5; i++) { // drops: x, y, seconds since, strength
        vec4 q = drops[i];
        if (q.w <= 0. || q.z > 3.2) continue;
        float away = length(p - q.xy), front = q.z * 210., fade = q.w * exp(-q.z * 1.7);
        lit += sin((away - front) * .085) * exp(-pow((away - front) / 62., 2.)) * fade;
        wave += sin((abs(p.x - q.x) - q.z * 170.) * .045) * exp(-pow((abs(p.x - q.x) - q.z * 170.) / 110., 2.)) * fade * 13. * exp(-abs(q.y - line) / 260.);
        for (int j = 0; j < 6; j++) { // and the air it took down with it
          float n = float(j) + float(i) * 7., late = q.z - hash(n + q.x) * .35;
          if (late < 0.) continue;
          vec2 b = q.xy + vec2((hash(n * 1.7 + q.x) - .5) * 60. * q.w + sin(late * 5. + n) * 7., 10. - late * (60. + 70. * hash(n + 3.)));
          float r = (2. + 5.5 * hash(n + 9.)) * min(1., late * 6.) * q.w, e = length(p - b);
          if (b.y < line + 12. || e > r + 2.) continue;
          float gone = 1. - smoothstep(1.7, 3., late);
          lit += gone * (smoothstep(r + 1., r - .5, e) * .16 + smoothstep(1.6, 0., abs(e - r)) * .5 + smoothstep(r * .42, 0., length(p - b + r * .35)) * .7);
        }
      }
      float under = p.y - line - wave, inside = smoothstep(-.7, .7, under);
      float d = start + max(0., under) / 900.;
      vec3 c = mix(vec3(.30, .74, .84), vec3(.055, .46, .62), smoothstep(0., .22, d));
      c = mix(c, vec3(.018, .235, .36), smoothstep(.15, .62, d));
      c = mix(c, vec3(.008, .10, .165), smoothstep(.55, 1.15, d));
      float a = (p.x - wide * .62) / (520. + max(0., under) * .9); // rays fan out from one sun
      float ray = noise(a * 7. + t * .09) * .6 + noise(a * 17. - t * .13 + 40.) * .4;
      c += vec3(.36, .62, .62) * pow(ray, 2.6) * exp(-d * 2.3) * (1. - .55 * abs(a)) * .62;
      c += vec3(.75, .95, 1.) * exp(-max(0., under) / 5.) * .5; // the surface, seen from below
      c += vec3(.55, .85, .9) * lit * .42;
      c += vec3(.25, .5, .52) * exp(-length(p - hand.xy) / 130.) * .16 * step(0., hand.x); // a lamp in your hand
      c += (hash(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) - .5) * .012;
      gl_FragColor = vec4(c, 1.) * inside; }`;
  for (const sea of all("[data-sea]")) {
    const canvas = document.createElement("canvas"), gl = canvas.getContext("webgl", { antialias: false, powerPreference: "low-power" });
    if (!gl) continue;
    const program = gl.createProgram();
    for (const [kind, code] of [[gl.VERTEX_SHADER, "attribute vec2 p; void main() { gl_Position = vec4(p, 0, 1); }"], [gl.FRAGMENT_SHADER, SHADER]]) {
      const s = gl.createShader(kind);
      gl.shaderSource(s, code); gl.compileShader(s); gl.attachShader(program, s);
    }
    gl.bindAttribLocation(program, 0, "p");
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) continue;
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    canvas.setAttribute("aria-hidden", "true");
    sea.prepend(canvas);
    const at = (name) => gl.getUniformLocation(program, name), time = at("t"), deep = sea.dataset.sea === "deep";
    let seen = false, waiting = 0, line = 0, was = 0, pull = 0, speed = 0, reach = 0;
    const drops = Array.from({ length: 5 }, () => [0, 0, -9, 0]), hand = { x: -999, y: 0, gx: -999, gy: 0 };
    let next = 0;
    const draw = (now) => {
      waiting = 0;
      const dt = Math.min(.05, (now - was) / 1000); was = now;
      // the pointer, with some weight to it; the surface is a spring
      if (hand.x < -900) { hand.x = hand.gx; hand.y = hand.gy; }
      hand.x += (hand.gx - hand.x) * (1 - Math.exp(-dt * 12)); hand.y += (hand.gy - hand.y) * (1 - Math.exp(-dt * 12));
      reach = hand.gx > -900 ? Math.max(-1, Math.min(1, (line - hand.y) / 90)) * Math.max(0, 1 - Math.abs(hand.y - line) / 190) : 0;
      speed += ((reach - pull) * 130 - speed * 9) * dt; pull += speed * dt;
      gl.uniform3f(at("hand"), hand.gx > -900 ? hand.x : -999, hand.y, pull);
      gl.uniform4fv(at("drops[0]"), drops.flatMap(([x, y, born, w]) => [x, y, now / 1000 - born, w]));
      gl.uniform1f(time, 20 + now / 1000);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      if (seen && !calm) waiting = requestAnimationFrame(draw);
    };
    const fit = () => {
      const w = sea.clientWidth, h = sea.clientHeight, k = Math.min(devicePixelRatio, 1.5, 2000 / w), desk = sea.querySelector(".desk");
      canvas.width = Math.round(w * k); canvas.height = Math.round(h * k);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.uniform2f(at("size"), canvas.width, canvas.height);
      gl.uniform1f(at("scale"), k);
      line = desk ? desk.offsetTop + desk.offsetHeight * .3 : 58;
      gl.uniform1f(at("line"), line);
      sea.style.setProperty("--line-y", line + "px");
      gl.uniform1f(at("start"), deep ? .12 : 0);
      if (!waiting) waiting = requestAnimationFrame(draw);
    };
    if (!calm) {
      const splash = (x, y, w) => { drops[next] = [x, Math.max(y, line), performance.now() / 1000, w]; next = (next + 1) % drops.length; };
      let from = [0, 0];
      sea.addEventListener("pointermove", (e) => {
        const r = sea.getBoundingClientRect(), x = hand.gx = e.clientX - r.left, y = hand.gy = e.clientY - r.top;
        if (y > line && Math.hypot(x - from[0], y - from[1]) > 240) { from = [x, y]; splash(x, y, .42); } // a wake
      }, { passive: true });
      sea.addEventListener("pointerleave", () => { hand.x = hand.gx = -999; });
      sea.addEventListener("pointerdown", (e) => {
        const r = sea.getBoundingClientRect(), y = e.clientY - r.top;
        if (y < line - 30) return;
        splash(e.clientX - r.left, y, 1);
        if (!e.target.closest("a, button, .app")) sound("plop");
      });
    }
    new ResizeObserver(fit).observe(sea);
    new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen && !waiting) waiting = requestAnimationFrame(draw); }).observe(sea);
  }

  // the desktop: one spoken request in each of three apps
  const desk = $(".desk"), mark = $("#hero-mark"), arrow = $(".arrow"), pen = $(".pen"), asked = $(".asked"), answer = $(".answer"), moves = all("[data-move]"), studio = $(".studio"), radius = $("#radius span");
  const SAID = { do: "Move Thursday’s meetings to Friday", teach: "How do I turn this square into a moon?", ask: "Which month cost me the most?" };
  let act = 0, round = 0, mic;
  const box = (el) => { const d = desk.getBoundingClientRect(), b = el.getBoundingClientRect(); return { x: b.left - d.left, y: b.top - d.top, w: b.width, h: b.height }; };
  const point = (x, y) => { arrow.style.transform = `translate(${x}px, ${y}px)`; };
  const tell = (el, text) => { if (text) el === answer ? stream(el, text) : el.textContent = text; el.toggleAttribute("data-on", !!text); };
  function circle(el, padX, padY) {
    const b = box(el), x = b.x + b.w / 2, y = b.y + b.h / 2, rx = b.w / 2 + padX, ry = b.h / 2 + padY;
    for (const p of pen.children) p.setAttribute("d", `M${x - rx * .3} ${y - ry}C${x + rx * 1.1} ${y - ry * 1.15} ${x + rx * 1.15} ${y + ry * .9} ${x} ${y + ry}S${x - rx * 1.2} ${y - ry * .9} ${x + rx * .25} ${y - ry * 1.12}`);
    pen.setAttribute("data-on", "");
  }
  const pill = $(".pick .pill");
  function slide(now) {
    const b = $('[data-play][aria-pressed="true"]');
    if (!b) return;
    if (now) pill.removeAttribute("data-on");
    pill.style.width = b.offsetWidth + "px"; pill.style.transform = `translateX(${b.offsetLeft}px)`;
    void pill.offsetWidth;
    pill.setAttribute("data-on", "");
  }
  async function play(name, byHand) { // sounds only when a visitor asked for this one
    const ring = (s) => byHand && sound(s);
    const mine = ++act, gone = async (ms) => { await wait(ms); return mine !== act; };
    desk.dataset.act = name;
    all("[data-play]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.play === name)));
    slide();
    desk.removeAttribute("data-found"); pen.removeAttribute("data-on"); arrow.removeAttribute("data-on");
    moves.forEach((m) => { m.removeAttribute("data-moved"); m.removeAttribute("data-held"); });
    studio.style.setProperty("--round", 0); radius.textContent = "0";
    tell(asked); tell(answer); mark.mood = "idle";
    if (await gone(650)) return;
    if (!mic) mark.talking = true;
    const words = SAID[name].split(" ");
    for (let i = 1; i <= words.length; i++) {
      tell(asked, words.slice(0, i).join(" "));
      if (await gone(186)) return;
    }
    if (!mic) mark.talking = false;
    mark.mood = "working";
    if (await gone(700)) return;
    if (name === "do") {
      for (const m of moves) {
        const b = box(m), next = b.w * .6;
        point(b.x + next, b.y + b.h * .5); arrow.setAttribute("data-on", "");
        if (await gone(820)) return;
        m.setAttribute("data-held", ""); ring("tick");
        if (await gone(180)) return;
        m.setAttribute("data-moved", ""); point(b.x + next + b.w + 7, b.y + b.h * .5);
        if (await gone(850)) return;
        m.removeAttribute("data-held"); ring("pop");
      }
      tell(answer, "Done. Both are on Friday, around your team lunch.");
    }
    if (name === "teach") {
      circle($(".slide"), 16, 16);
      mark.mood = "idle";
      tell(answer, "Drag Corner radius all the way right.");
      if (await gone(1500)) return;
      const b = box($(".slide"));
      point(b.x + 2, b.y); arrow.setAttribute("data-on", "");
      if (await gone(900)) return;
      studio.style.setProperty("--round", 1); point(b.x + b.w + 2, b.y);
      for (let i = 1; i <= 14; i++) { radius.textContent = i * 5; if (i % 3 === 0) ring("tick"); if (await gone(45)) return; }
      if (await gone(500)) return;
      pen.removeAttribute("data-on");
      tell(answer, "That’s it. You made a moon.");
    }
    if (name === "ask") {
      desk.setAttribute("data-found", "");
      tell(answer, "August. 412 kWh, which is 96 more than July.");
    }
    mark.mood = "happy"; ring("done");
    if (await gone(3800)) return;
    mark.mood = "idle"; arrow.removeAttribute("data-on");
    const order = ["do", "teach", "ask"];
    if (++round < 3) play(order[(order.indexOf(name) + 1) % 3]); // once around, then it rests
  }
  all("[data-play]").forEach((b) => { b.onclick = () => { round = 3; sound("surface"); play(b.dataset.play, true); }; });
  for (const w of all(".desk .app")) w.onclick = () => { if (desk.dataset.act !== w.dataset.for) { round = 3; sound("surface"); play(w.dataset.for, true); } };
  document.fonts.ready.then(() => slide(true)); addEventListener("resize", () => slide(true));
  if (!calm && matchMedia("(hover: hover)").matches) { // the windows float: they lean a little with the pointer
    let mx = 0, my = 0, gx = 0, gy = 0, raf = 0;
    const drift = () => {
      mx += (gx - mx) * .08; my += (gy - my) * .08;
      desk.style.setProperty("--mx", mx.toFixed(3)); desk.style.setProperty("--my", my.toFixed(3));
      raf = Math.abs(gx - mx) + Math.abs(gy - my) > .004 ? requestAnimationFrame(drift) : 0;
    };
    const go = (x, y) => { gx = x; gy = y; raf ||= requestAnimationFrame(drift); };
    const hero = $(".hero");
    hero.addEventListener("pointermove", (e) => go(1 - 2 * e.clientX / innerWidth, 1 - 2 * e.clientY / innerHeight), { passive: true });
    hero.addEventListener("pointerleave", () => go(0, 0));
  }
  if (calm) all("[data-play]")[0].setAttribute("aria-pressed", "true"); else play("do");

  // your voice moves the eyes of the mask, and stays on this page
  const talk = $("#talk"), note = $("#talk-note"), first = note.innerHTML;
  async function listen() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const context = new AudioContext(), ear = context.createAnalyser();
      context.createMediaStreamSource(stream).connect(ear);
      const data = new Float32Array(ear.fftSize);
      mic = { stream, context };
      mark.talking = false;
      mark.listening = true;
      talk.setAttribute("aria-pressed", "true");
      talk.setAttribute("aria-label", "Stop listening");
      note.textContent = "Say something. The sound never leaves this page. Press again to stop.";
      (function hear() {
        if (!mic) return;
        ear.getFloatTimeDomainData(data);
        const rms = Math.sqrt(data.reduce((s, v) => s + v * v, 0) / data.length);
        mark.level = Math.max(0, Math.min(1, (20 * Math.log10(rms + 1e-6) + 52) / 40));
        requestAnimationFrame(hear);
      })();
    } catch {
      note.textContent = "Your browser didn't share the microphone. Allow it in the address bar, then try again.";
    }
  }
  function hush() {
    mic.stream.getTracks().forEach((t) => t.stop());
    mic.context.close();
    mic = null;
    mark.listening = false;
    talk.setAttribute("aria-pressed", "false");
    talk.setAttribute("aria-label", "Try your voice");
    note.innerHTML = first;
  }
  talk.onclick = () => { sound(mic ? "hush" : "listen"); mic ? hush() : listen(); };

  // one spreadsheet, three kinds of help
  const stage = $(".stage"), pivot = $("#pivot"), cursor = $(".cursor"), helper = $(".helper dip-mark"), words = $(".helper p");
  const LINES = {
    ask: "Station sold 280 drinks, Harbour 375. The gap is mostly lattes: 185 against 260.",
    teach: "Click PivotTable. It adds up each shop for you.",
    do: "Making a pivot table.",
  };
  let scene = 0;
  function spot() {
    const s = stage.getBoundingClientRect(), p = pivot.getBoundingClientRect();
    return { x: p.left - s.left + p.width / 2, y: p.top - s.top + p.height / 2, rx: p.width / 2 + 13, ry: p.height / 2 + 9 };
  }
  function say(text) {
    stream(words, text);
    words.removeAttribute("data-new");
    void words.offsetWidth;
    words.setAttribute("data-new", "");
  }
  async function demo(step) {
    const mine = ++scene, { x, y, rx, ry } = spot();
    stage.dataset.now = step;
    stage.removeAttribute("data-done");
    pivot.removeAttribute("data-hit");
    cursor.style.opacity = 0;
    const d = `M${x - rx * .3} ${y - ry}C${x + rx * 1.1} ${y - ry * 1.15} ${x + rx * 1.15} ${y + ry * .9} ${x} ${y + ry}S${x - rx * 1.2} ${y - ry * .9} ${x + rx * .25} ${y - ry * 1.12}`;
    for (const p of all(".ink path")) { p.setAttribute("d", d); p.setAttribute("pathLength", "1"); }
    helper.talking = step === "ask"; helper.mood = "idle";
    if (step === "ask") { // the question, then the answer
      say("Listening");
      await wait(1700);
      if (mine !== scene) return;
      helper.talking = false;
    }
    say(LINES[step]);
    if (step !== "do") return;
    await wait(700);
    if (mine !== scene) return;
    cursor.style.opacity = 1;
    cursor.style.transform = `translate(${x + 8}px, ${y + 10}px)`;
    await wait(1050);
    if (mine !== scene) return;
    pivot.setAttribute("data-hit", "");
    await wait(260);
    if (mine !== scene) return;
    stage.setAttribute("data-done", "");
    pivot.removeAttribute("data-hit");
    say("Done. Harbour 375, Station 280."); helper.mood = "happy";
  }
  pivot.onclick = () => { // in the lesson it is your click that does it
    ++scene;
    helper.talking = false; cursor.style.opacity = 0;
    sound("done");
    stage.dataset.now = "done"; stage.setAttribute("data-done", "");
    helper.mood = "happy";
    say("You did it. Harbour sold 95 more.");
  };
  const steps = new IntersectionObserver((found) => {
    for (const f of found) if (f.isIntersecting) {
      all(".steps article").forEach((a) => a.toggleAttribute("data-on", a === f.target));
      demo(f.target.dataset.step);
    }
  }, { rootMargin: "-50% 0px -49% 0px" });
  all(".steps article").forEach((a) => steps.observe(a));
  $(".steps article").toggleAttribute("data-on", true);
  say(LINES.ask);

  // the bar matches what is under it, and steps aside while you read
  const nav = $("nav");
  let last = scrollY;
  const top = () => nav.toggleAttribute("data-top", scrollY < 40);
  top();
  addEventListener("scroll", () => {
    top();
    if (Math.abs(scrollY - last) > 6) { nav.toggleAttribute("data-away", scrollY > last && scrollY > 300); last = scrollY; }
  }, { passive: true });
  const under = new IntersectionObserver((found) => {
    for (const f of found) if (f.isIntersecting) nav.classList.toggle("water", f.target.matches(".water"));
  }, { rootMargin: "-32px 0px -95% 0px" });
  all("section").forEach((s) => under.observe(s));

  // private windows
  for (const w of all(".win")) w.onclick = (e) => {
    const cover = w.getAttribute("aria-pressed") !== "true", r = w.getBoundingClientRect();
    if (e.detail) { w.style.setProperty("--x", e.clientX - r.left + "px"); w.style.setProperty("--y", e.clientY - r.top + "px"); } // ink spreads from your finger
    w.setAttribute("aria-pressed", String(cover));
    sound(cover ? "cover" : "uncover");
  };
  if (!calm) { // the private ones are covered as you arrive
    const hidden = all('.win[aria-pressed="true"]');
    hidden.forEach((w) => w.setAttribute("aria-pressed", "false"));
    new IntersectionObserver(([e], seen) => {
      if (!e.isIntersecting) return;
      seen.disconnect();
      hidden.forEach((w, i) => setTimeout(() => w.setAttribute("aria-pressed", "true"), 350 + i * 260));
    }, { threshold: .45 }).observe($(".windows"));
  }

  // a drop of ink in each button, from where the pointer came in
  for (const b of all(".btn")) {
    b.addEventListener("pointerenter", (e) => {
      const r = b.getBoundingClientRect();
      b.style.setProperty("--x", e.clientX - r.left + "px"); b.style.setProperty("--y", e.clientY - r.top + "px");
      b.style.setProperty("--far", Math.ceil(r.width * 1.05));
    });
    b.addEventListener("click", () => sound("dive"));
  }
  for (const a of all(".links a, .brand")) a.addEventListener("click", () => sound("pop"));
  for (const s of all("summary")) s.addEventListener("click", () => sound(s.parentElement.open ? "cover" : "uncover"));

  // the app on this page is the real window, so its buttons are heard too
  const frame = $("iframe");
  const wire = () => {
    try {
      frame.contentDocument.addEventListener("click", (e) => {
        const b = e.target.closest("button, summary, select, input[type=checkbox]");
        if (!b) return;
        sound(b.dataset.mode ? { ask: "surface", teach: "plop", do: "dive" }[b.dataset.mode] : b.id === "mic" ? (b.getAttribute("aria-pressed") === "true" ? "listen" : "hush") : b.id === "diver" ? "tick" : b.id === "go" ? "plop" : "pop");
      });
    } catch { /* opened from a folder: the page may not look inside */ }
  };
  frame.addEventListener("load", wire);
  if (frame.contentDocument?.readyState === "complete" && frame.contentDocument.URL !== "about:blank") wire();
})();
