/*
 * Konnect Aura: the animated background of the home screen (the full-screen app menu).
 *
 * The same picture as the Konnect Aura website hero:
 *  - a navy sky with blue and orange ink that the mouse stirs (a small fluid simulation, WebGL);
 *  - glossy dunes, a 3D wave of particles and a glossy sphere with an orbiting ring (canvas 2D),
 *    which follow the mouse a little;
 *  - the app tiles tilt in 3D under the mouse.
 *
 * A plain script, on purpose: it changes no OWL template. It waits for the menu
 * (.fullscreen-menu) to open, adds its layer to it, and stops everything when the menu
 * closes. Visitors who prefer less motion get a still picture. If anything fails, the menu
 * keeps its plain gradient and works as before.
 */
(function () {
    "use strict";

    const reduceMotion = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    const finePointer = !!(window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches);

    // ------------------------------------------------------------------ dunes, particles, sphere
    function startScene(host, canvas) {
        const ctx = canvas.getContext("2d");
        if (!ctx) return () => {};
        let w = 0, h = 0, dpr = 1, mobile = false, raf = 0, running = false;
        const mouse = { x: 0, y: 0, tx: 0, ty: 0 };
        let grid = [];
        const ring = Array.from({ length: 200 }, (_, i) => ({ a: (i / 200) * Math.PI * 2, j: Math.random() }));

        function buildGrid() {
            const cols = mobile ? 60 : 110, rows = mobile ? 24 : 34;
            grid = [];
            for (let r = 0; r < rows; r++) {
                for (let c = 0; c < cols; c++) {
                    grid.push({ u: (c / (cols - 1)) * 2 - 1, v: r / (rows - 1), tw: Math.random() * 6.28 });
                }
            }
        }
        function resize() {
            dpr = Math.min(window.devicePixelRatio || 1, 2);
            w = canvas.clientWidth || window.innerWidth;
            h = canvas.clientHeight || window.innerHeight;
            canvas.width = Math.max(1, Math.round(w * dpr));
            canvas.height = Math.max(1, Math.round(h * dpr));
            const wasMobile = mobile;
            mobile = w < 768;
            if (!grid.length || wasMobile !== mobile) buildGrid();
        }
        function duneY(x, base, amp, k, t) {
            return base
                + amp * Math.sin(x * (0.004 + k * 0.0012) + t * (0.35 + k * 0.1) + k * 1.7)
                + amp * 0.55 * Math.sin(x * (0.009 - k * 0.001) - t * (0.25 + k * 0.05) + k * 0.6);
        }
        function drawDunes(t, horizon) {
            const layers = [
                { base: horizon + h * 0.02, amp: h * 0.028, top: "rgba(255,154,82,0.22)", mid: "rgba(36,82,168,0.55)", bot: "rgba(26,64,140,0.78)" },
                { base: horizon + h * 0.1, amp: h * 0.036, top: "rgba(255,154,82,0.18)", mid: "rgba(28,66,142,0.88)", bot: "rgba(20,52,118,0.96)" },
                { base: horizon + h * 0.2, amp: h * 0.044, top: "rgba(255,154,82,0.14)", mid: "rgba(22,54,120,0.96)", bot: "rgba(16,44,100,1)" },
            ];
            const step = 10;
            layers.forEach((L, k) => {
                ctx.beginPath();
                ctx.moveTo(0, h);
                for (let x = 0; x <= w + step; x += step) ctx.lineTo(x, duneY(x, L.base, L.amp, k, t));
                ctx.lineTo(w, h);
                ctx.closePath();
                const g = ctx.createLinearGradient(0, L.base - L.amp * 1.6, 0, h);
                g.addColorStop(0, L.top);
                g.addColorStop(0.25, L.mid);
                g.addColorStop(1, L.bot);
                ctx.fillStyle = g;
                ctx.fill();
                // a thin orange light on each crest
                ctx.beginPath();
                for (let x = 0; x <= w + step; x += step) {
                    const y = duneY(x, L.base, L.amp, k, t) + 1.5;
                    if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
                }
                ctx.strokeStyle = `rgba(255,154,82,${0.42 - k * 0.1})`;
                ctx.lineWidth = 1.4;
                ctx.stroke();
            });
        }
        function drawParticles(t, horizon) {
            const camH = 1.25;
            const spread = w * (mobile ? 0.9 : 0.55);
            ctx.globalCompositeOperation = "lighter";
            for (const p of grid) {
                const z = 1 + p.v * 7;
                const x = p.u * 7;
                const y = 0.28 * Math.sin(p.u * 4 + t * 0.7) + 0.2 * Math.cos(p.v * 6 - t * 0.55);
                const sx = w / 2 + (x / z) * spread + mouse.x * 30 * (1 - p.v);
                const sy = horizon + ((camH - y) / z) * h * 0.42;
                if (sx < -5 || sx > w + 5 || sy > h + 5) continue;
                const near = 1 - p.v;
                const a = (0.12 + near * 0.55) * (0.6 + 0.4 * Math.sin(t * 2.2 + p.tw));
                const s = 0.8 + near * 2.2;
                ctx.fillStyle = `rgba(200,210,255,${a.toFixed(3)})`;
                ctx.fillRect(sx - s / 2, sy - s / 2, s, s);
            }
            ctx.globalCompositeOperation = "source-over";
        }
        function drawRingHalf(cx, cy, rx, ry, tilt, phase, front) {
            const ct = Math.cos(tilt), st = Math.sin(tilt);
            ctx.globalCompositeOperation = "lighter";
            for (const p of ring) {
                const a = p.a + phase;
                const depth = Math.sin(a);
                if ((depth > 0) !== front) continue;
                const ex = Math.cos(a) * rx * (1 + p.j * 0.04);
                const ey = depth * ry * (1 + p.j * 0.06);
                const x = cx + ex * ct - ey * st;
                const y = cy + ex * st + ey * ct;
                const k = front ? 1 : 0.45;
                const s = (1.2 + p.j * 1.8) * (front ? 1.25 : 0.8);
                ctx.fillStyle = `rgba(255,255,255,${(0.55 * k).toFixed(3)})`;
                ctx.fillRect(x - s / 2, y - s / 2, s, s);
                ctx.fillStyle = `rgba(255,154,82,${(0.16 * k).toFixed(3)})`;
                ctx.fillRect(x - s * 1.6, y - s * 1.6, s * 3.2, s * 3.2);
            }
            ctx.beginPath();
            ctx.ellipse(cx, cy, rx, ry, tilt, front ? 0 : Math.PI, front ? Math.PI : Math.PI * 2);
            ctx.strokeStyle = `rgba(255,255,255,${front ? 0.45 : 0.2})`;
            ctx.lineWidth = front ? 2 : 1.2;
            ctx.stroke();
            ctx.globalCompositeOperation = "source-over";
        }
        // a glossy sphere: white highlight top left, blue body, warm orange light from below right
        function drawSphere(cx, cy, r) {
            const halo = ctx.createRadialGradient(cx, cy, r * 0.6, cx, cy, r * 2.4);
            halo.addColorStop(0, "rgba(140,180,255,0.28)");
            halo.addColorStop(1, "rgba(140,180,255,0)");
            ctx.fillStyle = halo;
            ctx.fillRect(cx - r * 2.5, cy - r * 2.5, r * 5, r * 5);
            ctx.save();
            ctx.beginPath();
            ctx.arc(cx, cy, r, 0, Math.PI * 2);
            ctx.clip();
            const body = ctx.createRadialGradient(cx - r * 0.38, cy - r * 0.42, r * 0.05, cx, cy, r * 1.05);
            body.addColorStop(0, "#ffffff");
            body.addColorStop(0.16, "#d6e4ff");
            body.addColorStop(0.5, "#4a82ea");
            body.addColorStop(1, "#0f2d6b");
            ctx.fillStyle = body;
            ctx.fillRect(cx - r, cy - r, r * 2, r * 2);
            const warm = ctx.createRadialGradient(cx + r * 0.55, cy + r * 0.62, 0, cx + r * 0.55, cy + r * 0.62, r * 0.95);
            warm.addColorStop(0, "rgba(255,154,82,0.75)");
            warm.addColorStop(1, "rgba(255,154,82,0)");
            ctx.fillStyle = warm;
            ctx.fillRect(cx - r, cy - r, r * 2, r * 2);
            ctx.restore();
            ctx.beginPath();
            ctx.ellipse(cx - r * 0.34, cy - r * 0.42, r * 0.22, r * 0.12, -0.6, 0, Math.PI * 2);
            ctx.fillStyle = "rgba(255,255,255,0.7)";
            ctx.fill();
        }
        function draw(now) {
            const t = now / 1000;
            mouse.x += (mouse.tx - mouse.x) * 0.05;
            mouse.y += (mouse.ty - mouse.y) * 0.05;
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            ctx.clearRect(0, 0, w, h);
            const horizon = h * (mobile ? 0.76 : 0.72);
            // top right corner, clear of the search box and the app tiles
            const r = mobile ? Math.min(w * 0.08, 32) : Math.min(Math.min(w, h) * 0.06, 60);
            const cx = w - r * 2.6 - (mobile ? 8 : 24) + mouse.x * 18;
            const cy = (mobile ? r * 1.6 : Math.max(r * 2, h * 0.12)) + Math.sin(t * 1.1) * r * 0.12 + mouse.y * 10;
            const tilt = -0.22 + mouse.y * 0.25 + Math.sin(t * 0.4) * 0.04;
            drawRingHalf(cx, cy, r * 2.5, r * 0.62, tilt, t * 0.9, false);
            drawSphere(cx, cy, r);
            drawRingHalf(cx, cy, r * 2.5, r * 0.62, tilt, t * 0.9, true);
            drawDunes(t, horizon);
            drawParticles(t, horizon);
        }
        function frame(now) {
            raf = 0;
            if (!running) return;
            draw(now);
            raf = requestAnimationFrame(frame);
        }
        function setRunning() {
            running = !document.hidden && !reduceMotion;
            if (running && !raf) raf = requestAnimationFrame(frame);
        }
        const onMove = (ev) => {
            mouse.tx = ev.clientX / window.innerWidth - 0.5;
            mouse.ty = ev.clientY / window.innerHeight - 0.5;
        };
        const onResize = () => { resize(); if (!running) draw(performance.now()); };
        host.addEventListener("pointermove", onMove, { passive: true });
        window.addEventListener("resize", onResize);
        document.addEventListener("visibilitychange", setRunning);
        resize();
        draw(performance.now());
        setRunning();
        return () => {
            running = false;
            if (raf) cancelAnimationFrame(raf);
            raf = 0;
            host.removeEventListener("pointermove", onMove);
            window.removeEventListener("resize", onResize);
            document.removeEventListener("visibilitychange", setRunning);
        };
    }

    // ------------------------------------------------------------------ app tiles: 3D tilt
    function startTilt(host) {
        if (!finePointer || reduceMotion) return () => {};
        let tile = null;
        const reset = (el) => { el.style.removeProperty("--hue-rx"); el.style.removeProperty("--hue-ry"); el.style.removeProperty("--hue-gx"); el.style.removeProperty("--hue-gy"); };
        const onMove = (ev) => {
            const el = ev.target.closest && ev.target.closest(".app-menu .o_app");
            if (tile && tile !== el) reset(tile);
            tile = el;
            if (!el) return;
            const r = el.getBoundingClientRect();
            const px = (ev.clientX - r.left) / r.width, py = (ev.clientY - r.top) / r.height;
            el.style.setProperty("--hue-rx", `${((0.5 - py) * 18).toFixed(2)}deg`);
            el.style.setProperty("--hue-ry", `${((px - 0.5) * 18).toFixed(2)}deg`);
            el.style.setProperty("--hue-gx", `${(px * 100).toFixed(1)}%`);
            el.style.setProperty("--hue-gy", `${(py * 100).toFixed(1)}%`);
        };
        const onLeave = () => { if (tile) reset(tile); tile = null; };
        host.addEventListener("pointermove", onMove, { passive: true });
        host.addEventListener("pointerleave", onLeave);
        return () => {
            onLeave();
            host.removeEventListener("pointermove", onMove);
            host.removeEventListener("pointerleave", onLeave);
        };
    }

    // ------------------------------------------------------------------ fluid ink (WebGL)
    function startFluid(hero, canvas) {
        const noop = () => {};
        const opts = { alpha: true, depth: false, stencil: false, antialias: false, premultipliedAlpha: true };
        let gl = canvas.getContext("webgl2", opts);
        const gl2 = !!gl;
        if (!gl) gl = canvas.getContext("webgl", opts) || canvas.getContext("experimental-webgl", opts);
        const bail = () => noop;
        if (!gl) return bail();
        let halfFloat, internal;
        if (gl2) {
            gl.getExtension("EXT_color_buffer_float");
            halfFloat = gl.HALF_FLOAT;
            internal = gl.RGBA16F;
        } else {
            const ext = gl.getExtension("OES_texture_half_float");
            if (!ext || !gl.getExtension("OES_texture_half_float_linear")) return bail();
            halfFloat = ext.HALF_FLOAT_OES;
            internal = gl.RGBA;
        }

        const small = window.innerWidth < 768;
        const CFG = {
            sim: small ? 96 : 128,
            dye: small ? 384 : 640,
            pressureIters: 20,
            curl: 6,
            velDissipation: 0.5,
            dyeDissipation: 0.6,
            radius: 0.009,
            force: 4200,
        };
        // Ink palette, as weights of the three dye channels: r = blue ink, g = orange, b = white light
        const PALETTE = [[1, 0, 0.06], [0.8, 0, 0.3], [1, 0, 0.08], [0.6, 0.4, 0.04]];

        const VS = `precision highp float;
attribute vec2 aPos; uniform vec2 texel; varying vec2 vUv, vL, vR, vT, vB;
void main () { vUv = aPos * .5 + .5; vL = vUv - vec2(texel.x, 0.); vR = vUv + vec2(texel.x, 0.);
vT = vUv + vec2(0., texel.y); vB = vUv - vec2(0., texel.y); gl_Position = vec4(aPos, 0., 1.); }`;
        const H = "precision highp float; precision highp sampler2D; varying vec2 vUv, vL, vR, vT, vB;\n";
        const FS = {
            splat: H + `uniform sampler2D uTarget; uniform float aspect, radius; uniform vec3 color; uniform vec2 point;
void main () { vec2 p = vUv - point; p.x *= aspect; vec3 s = exp(-dot(p, p) / radius) * color;
gl_FragColor = vec4(texture2D(uTarget, vUv).xyz + s, 1.); }`,
            advect: H + `uniform sampler2D uVelocity, uSource; uniform vec2 texel; uniform float dt, dissipation;
void main () { vec2 c = vUv - dt * texture2D(uVelocity, vUv).xy * texel;
gl_FragColor = texture2D(uSource, c) / (1. + dissipation * dt); }`,
            divergence: H + `uniform sampler2D uVelocity;
void main () { float L = texture2D(uVelocity, vL).x, R = texture2D(uVelocity, vR).x;
float T = texture2D(uVelocity, vT).y, B = texture2D(uVelocity, vB).y; vec2 C = texture2D(uVelocity, vUv).xy;
if (vL.x < 0.) L = -C.x; if (vR.x > 1.) R = -C.x; if (vT.y > 1.) T = -C.y; if (vB.y < 0.) B = -C.y;
gl_FragColor = vec4(.5 * (R - L + T - B), 0., 0., 1.); }`,
            curl: H + `uniform sampler2D uVelocity;
void main () { float L = texture2D(uVelocity, vL).y, R = texture2D(uVelocity, vR).y;
float T = texture2D(uVelocity, vT).x, B = texture2D(uVelocity, vB).x;
gl_FragColor = vec4(.5 * (R - L - T + B), 0., 0., 1.); }`,
            vorticity: H + `uniform sampler2D uVelocity, uCurl; uniform float curl, dt;
void main () { float L = texture2D(uCurl, vL).x, R = texture2D(uCurl, vR).x, T = texture2D(uCurl, vT).x;
float B = texture2D(uCurl, vB).x, C = texture2D(uCurl, vUv).x;
vec2 f = .5 * vec2(abs(T) - abs(B), abs(R) - abs(L)); f /= length(f) + .0001; f *= curl * C; f.y *= -1.;
vec2 v = texture2D(uVelocity, vUv).xy + f * dt; gl_FragColor = vec4(clamp(v, -1000., 1000.), 0., 1.); }`,
            pressure: H + `uniform sampler2D uPressure, uDivergence;
void main () { float L = texture2D(uPressure, vL).x, R = texture2D(uPressure, vR).x;
float T = texture2D(uPressure, vT).x, B = texture2D(uPressure, vB).x;
gl_FragColor = vec4((L + R + B + T - texture2D(uDivergence, vUv).x) * .25, 0., 0., 1.); }`,
            gradient: H + `uniform sampler2D uPressure, uVelocity;
void main () { float L = texture2D(uPressure, vL).x, R = texture2D(uPressure, vR).x;
float T = texture2D(uPressure, vT).x, B = texture2D(uPressure, vB).x;
gl_FragColor = vec4(texture2D(uVelocity, vUv).xy - vec2(R - L, T - B), 0., 1.); }`,
            clear: H + `uniform sampler2D uTexture; uniform float value;
void main () { gl_FragColor = value * texture2D(uTexture, vUv); }`,
            display: H + `uniform sampler2D uTexture;
const vec3 INK_THIN = vec3(.2, .38, .86), INK_THICK = vec3(.6, .78, 1.);
const vec3 ORANGE = vec3(1., .58, .2), LIGHT = vec3(.92, .96, 1.);
float dens (vec2 uv) { vec3 d = texture2D(uTexture, uv).rgb; return d.r + d.g + d.b; }
void main () {
  vec3 d = max(texture2D(uTexture, vUv).rgb, 0.); float s = d.r + d.g + d.b;
  vec3 ink = mix(INK_THIN, INK_THICK, smoothstep(.1, 1.3, d.r));
  vec3 col = (ink * d.r + ORANGE * d.g + LIGHT * d.b) / (s + .0001);
  vec3 n = normalize(vec3(dens(vR) - dens(vL), dens(vT) - dens(vB), .045));
  float lit = dot(n, normalize(vec3(-.45, .55, .7)));
  col *= clamp(.78 + .3 * lit, .6, 1.08);
  col += pow(max(lit, 0.), 14.) * .35;
  float a = .74 * (1. - exp(-s * 2.));
  col += ORANGE * d.g / (s + .0001) * .2 * a;
  gl_FragColor = vec4(col * a, a); }`,
        };

        function shader(type, src) {
            const s = gl.createShader(type);
            gl.shaderSource(s, src);
            gl.compileShader(s);
            return gl.getShaderParameter(s, gl.COMPILE_STATUS) ? s : null;
        }
        const vs = shader(gl.VERTEX_SHADER, VS);
        const progs = {};
        for (const name in FS) {
            const fs = shader(gl.FRAGMENT_SHADER, FS[name]);
            if (!vs || !fs) return bail();
            const p = gl.createProgram();
            gl.attachShader(p, vs);
            gl.attachShader(p, fs);
            gl.bindAttribLocation(p, 0, "aPos");
            gl.linkProgram(p);
            if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return bail();
            const u = {};
            const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
            for (let i = 0; i < n; i++) {
                const info = gl.getActiveUniform(p, i);
                u[info.name] = gl.getUniformLocation(p, info.name);
            }
            progs[name] = { p, u };
        }
        let current = null;
        const use = (name) => { current = progs[name]; gl.useProgram(current.p); return current.u; };

        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, -1, 1, 1, 1, 1, -1]), gl.STATIC_DRAW);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array([0, 1, 2, 0, 2, 3]), gl.STATIC_DRAW);
        gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
        gl.enableVertexAttribArray(0);

        function target(w, h) {
            const tex = gl.createTexture();
            gl.activeTexture(gl.TEXTURE0);
            gl.bindTexture(gl.TEXTURE_2D, tex);
            gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
            gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
            gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
            gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
            gl.texImage2D(gl.TEXTURE_2D, 0, internal, w, h, 0, gl.RGBA, halfFloat, null);
            const fbo = gl.createFramebuffer();
            gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
            gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
            gl.viewport(0, 0, w, h);
            gl.clearColor(0, 0, 0, 0);
            gl.clear(gl.COLOR_BUFFER_BIT);
            return {
                fbo, w, h, texel: [1 / w, 1 / h],
                ok: gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE,
                attach(unit) { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, tex); return unit; },
            };
        }
        function pair(w, h) {
            let a = target(w, h), b = target(w, h);
            return { get read() { return a; }, get write() { return b; }, swap() { const t = a; a = b; b = t; }, ok: a.ok && b.ok };
        }
        function blit(t) {
            if (t) { gl.bindFramebuffer(gl.FRAMEBUFFER, t.fbo); gl.viewport(0, 0, t.w, t.h); }
            else { gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight); }
            gl.drawElements(gl.TRIANGLES, 6, gl.UNSIGNED_SHORT, 0);
        }
        function grid(res) {
            const aspect = canvas.width / canvas.height || 1;
            const lo = Math.round(res), hi = Math.round(res * (aspect < 1 ? 1 / aspect : aspect));
            return aspect > 1 ? [hi, lo] : [lo, hi];
        }

        let velocity, dye, pressure, divergence, curlT;
        function buildTargets() {
            const [sw, sh] = grid(CFG.sim), [dw, dh] = grid(CFG.dye);
            velocity = pair(sw, sh);
            dye = pair(dw, dh);
            pressure = pair(sw, sh);
            divergence = target(sw, sh);
            curlT = target(sw, sh);
            return velocity.ok && dye.ok && pressure.ok && divergence.ok && curlT.ok;
        }
        function size() {
            const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
            const w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr));
            if (w === canvas.width && h === canvas.height) return false;
            canvas.width = w;
            canvas.height = h;
            return true;
        }
        size();
        if (!buildTargets()) return bail();

        function splat(x, y, dx, dy, color) {
            const aspect = canvas.width / canvas.height;
            let u = use("splat");
            gl.uniform2f(u.texel, ...velocity.read.texel);
            gl.uniform1i(u.uTarget, velocity.read.attach(0));
            gl.uniform1f(u.aspect, aspect);
            gl.uniform2f(u.point, x, y);
            gl.uniform3f(u.color, dx, dy, 0);
            gl.uniform1f(u.radius, CFG.radius * (aspect > 1 ? aspect : 1));
            blit(velocity.write);
            velocity.swap();
            gl.uniform1i(u.uTarget, dye.read.attach(0));
            gl.uniform3f(u.color, ...color);
            blit(dye.write);
            dye.swap();
        }

        function step(dt) {
            const st = velocity.read.texel;
            let u = use("curl");
            gl.uniform2f(u.texel, ...st);
            gl.uniform1i(u.uVelocity, velocity.read.attach(0));
            blit(curlT);
            u = use("vorticity");
            gl.uniform2f(u.texel, ...st);
            gl.uniform1i(u.uVelocity, velocity.read.attach(0));
            gl.uniform1i(u.uCurl, curlT.attach(1));
            gl.uniform1f(u.curl, CFG.curl);
            gl.uniform1f(u.dt, dt);
            blit(velocity.write);
            velocity.swap();
            u = use("divergence");
            gl.uniform2f(u.texel, ...st);
            gl.uniform1i(u.uVelocity, velocity.read.attach(0));
            blit(divergence);
            u = use("clear");
            gl.uniform1i(u.uTexture, pressure.read.attach(0));
            gl.uniform1f(u.value, 0.8);
            blit(pressure.write);
            pressure.swap();
            u = use("pressure");
            gl.uniform2f(u.texel, ...st);
            gl.uniform1i(u.uDivergence, divergence.attach(0));
            for (let i = 0; i < CFG.pressureIters; i++) {
                gl.uniform1i(u.uPressure, pressure.read.attach(1));
                blit(pressure.write);
                pressure.swap();
            }
            u = use("gradient");
            gl.uniform2f(u.texel, ...st);
            gl.uniform1i(u.uPressure, pressure.read.attach(0));
            gl.uniform1i(u.uVelocity, velocity.read.attach(1));
            blit(velocity.write);
            velocity.swap();
            u = use("advect");
            gl.uniform2f(u.texel, ...st);
            gl.uniform1i(u.uVelocity, velocity.read.attach(0));
            gl.uniform1i(u.uSource, velocity.read.attach(0));
            gl.uniform1f(u.dt, dt);
            gl.uniform1f(u.dissipation, CFG.velDissipation);
            blit(velocity.write);
            velocity.swap();
            gl.uniform1i(u.uVelocity, velocity.read.attach(0));
            gl.uniform1i(u.uSource, dye.read.attach(1));
            gl.uniform1f(u.dissipation, CFG.dyeDissipation);
            blit(dye.write);
            dye.swap();
        }

        function render() {
            const u = use("display");
            gl.uniform2f(u.texel, ...dye.read.texel);
            gl.uniform1i(u.uTexture, dye.read.attach(0));
            blit(null);
        }

        // ---- input: the mouse stirs the ink; colour changes slowly from stroke to stroke
        const pointer = { x: 0.5, y: 0.5, dx: 0, dy: 0, moved: false, seen: false, last: 0 };
        let swatch = 0, swatchAt = 0;
        const swatchColor = (k) => PALETTE[swatch].map((c) => c * k);
        const onMove = (ev) => {
            const r = canvas.getBoundingClientRect();
            const x = (ev.clientX - r.left) / r.width, y = 1 - (ev.clientY - r.top) / r.height;
            if (pointer.seen) {
                const aspect = r.width / r.height;
                pointer.dx += (x - pointer.x) * (aspect < 1 ? aspect : 1);
                pointer.dy += (y - pointer.y) / (aspect > 1 ? aspect : 1);
                pointer.moved = true;
            }
            pointer.x = x;
            pointer.y = y;
            pointer.seen = true;
            pointer.last = performance.now();
        };
        const onLeave = () => { pointer.seen = false; };
        hero.addEventListener("pointermove", onMove, { passive: true });
        hero.addEventListener("pointerleave", onLeave);

        const rand = (a, b) => a + Math.random() * (b - a);
        function ambient(k) {
            const ang = rand(0, Math.PI * 2), sp = rand(250, 600);
            splat(rand(0.08, 0.92), rand(0.12, 0.9), Math.cos(ang) * sp, Math.sin(ang) * sp,
                PALETTE[Math.floor(rand(0, PALETTE.length))].map((c) => c * k));
        }
        for (let i = 0; i < 4; i++) ambient(rand(0.35, 0.55));

        let running = false, raf = 0, last = performance.now(), nextAmbient = last + 1200, resizeTimer = 0;
        function frame(now) {
            raf = 0;
            if (!running) return;
            const dt = Math.min((now - last) / 1000, 1 / 40);
            last = now;
            if (pointer.moved) {
                if (now - swatchAt > 1800) { swatch = (swatch + 1) % PALETTE.length; swatchAt = now; }
                splat(pointer.x, pointer.y, pointer.dx * CFG.force, pointer.dy * CFG.force, swatchColor(0.13));
                pointer.dx = pointer.dy = 0;
                pointer.moved = false;
            }
            if (now > nextAmbient && now - pointer.last > 2500) {
                ambient(rand(0.3, 0.5));
                nextAmbient = now + rand(1600, 2800);
            }
            step(dt);
            render();
            raf = requestAnimationFrame(frame);
        }
        function setRunning(on) {
            running = on && !document.hidden;
            if (running && !raf) { last = performance.now(); raf = requestAnimationFrame(frame); }
        }
        let visible = true, io = null;
        if ("IntersectionObserver" in window) {
            io = new IntersectionObserver((entries) => { visible = entries[0].isIntersecting; setRunning(visible); });
            io.observe(hero);
        }
        const onVisibility = () => setRunning(visible);
        const onResize = () => {
            clearTimeout(resizeTimer);
            resizeTimer = setTimeout(() => {
                if (size() && buildTargets()) for (let i = 0; i < 4; i++) ambient(rand(0.5, 0.8));
            }, 200);
        };
        document.addEventListener("visibilitychange", onVisibility);
        window.addEventListener("resize", onResize);
        canvas.classList.add("is-on");
        setRunning(true);
        return () => {
            running = false;
            if (raf) cancelAnimationFrame(raf);
            raf = 0;
            clearTimeout(resizeTimer);
            if (io) io.disconnect();
            hero.removeEventListener("pointermove", onMove);
            hero.removeEventListener("pointerleave", onLeave);
            document.removeEventListener("visibilitychange", onVisibility);
            window.removeEventListener("resize", onResize);
            canvas.classList.remove("is-on");
            const lose = gl.getExtension("WEBGL_lose_context");
            if (lose) lose.loseContext();
        };
    }


    // ------------------------------------------------------------------ modern app icons
    // The app icons of Odoo 20 (LGPL-3, from Odoo Community), bundled in img/apps/<module>.svg.
    // Each app's icon module comes from its menu's web_icon ("crm,static/description/icon.png");
    // apps without a bundled icon (custom modules) keep their own picture.
    const ICON_DIR = "/hue_backend_theme/static/src/img/apps/";
    const ICONS = new Set(["account","account_check_printing","board","calendar","contacts","crm","data_recycle","event","fleet","gamification","google_calendar","google_gmail","hr","hr_attendance","hr_expense","hr_holidays","hr_recruitment","hr_skills","hr_timesheet","hr_work_entry","iap","im_livechat","lunch","mail","mail_bot","maintenance","marketing_card","mass_mailing","mass_mailing_sms","microsoft_calendar","microsoft_outlook","modules","mrp","partner_autocomplete","payment","point_of_sale","pos_restaurant","product","product_expiry","project","project_todo","purchase","repair","sale","sale_management","sale_timesheet","settings","sms","snailmail","spreadsheet","spreadsheet_dashboard","stock","survey","utm","web_unsplash","website","website_blog","website_crm","website_crm_partner_assign","website_customer","website_event","website_event_sale","website_event_track","website_forum","website_google_map","website_hr_recruitment","website_links","website_livechat","website_mass_mailing","website_partner","website_payment","website_project","website_sale","website_sale_collect","website_sale_loyalty","website_sale_stock","website_slides"]);
    const ICON_ALIAS = { note: "project_todo", utm: "website_links", link_tracker: "website_links" };
    let iconByMenu = null;
    let menusLoading = null;
    function loadMenus() {
        if (!menusLoading) {
            menusLoading = fetch(`/web/webclient/load_menus/hue${Date.now()}`, { credentials: "same-origin" })
                .then((r) => (r.ok ? r.json() : {}))
                .then((menus) => {
                    iconByMenu = {};
                    Object.entries(menus || {}).forEach(([menuId, m]) => {
                        const icon = m && (m.webIcon || m.web_icon);
                        if (!icon || typeof icon !== "string" || icon.indexOf(",") < 0) return;
                        const [mod, path] = icon.split(",");
                        let key = mod === "base" ? (path.match(/([a-z_]+)\.(png|svg)$/) || [])[1] : mod;
                        key = ICON_ALIAS[key] || key;
                        if (key && ICONS.has(key)) iconByMenu[m.id || menuId] = `${ICON_DIR}${key}.svg`;
                    });
                })
                .catch(() => { iconByMenu = {}; });
        }
        return menusLoading;
    }
    const menuIdOf = (a) => {
        const id = a.getAttribute("data-menu-id");
        if (id && id !== "undefined") return id;
        const m = (a.getAttribute("href") || "").match(/menu_id=(\d+)/);
        return m ? m[1] : null;
    };
    function modernizeIcons(root) {
        if (!iconByMenu) { loadMenus().then(() => modernizeIcons(root)); return; }
        root.querySelectorAll(".app-menu .o_app").forEach((a) => {
            const src = iconByMenu[menuIdOf(a)];
            const img = a.querySelector("img");
            if (src && img && img.getAttribute("src") !== src) {
                img.setAttribute("src", src);
                a.classList.add("hue_modern_icon");
            }
        });
        root.querySelectorAll(".o-menu-search-result").forEach((a) => {
            const src = iconByMenu[menuIdOf(a)];
            if (src && !a.dataset.hueIcon) {
                a.dataset.hueIcon = "1";
                a.style.backgroundImage = `url("${src}")`;
            }
        });
    }

    // ------------------------------------------------------------------ the home screen
    // A new layer is built each time the menu opens (a WebGL canvas cannot be reused once its
    // context is released) and removed when it closes.
    let current = null; // { menu, layer, stops }

    function open(menu) {
        const layer = document.createElement("div");
        layer.className = "hue_home_bg";
        layer.setAttribute("aria-hidden", "true");
        layer.innerHTML = '<canvas class="hue_home_fluid"></canvas><canvas class="hue_home_scene"></canvas><span class="hue_home_glow"></span>';
        menu.appendChild(layer);
        menu.querySelectorAll(".app-menu .o_app").forEach((el, i) => el.style.setProperty("--hue-i", Math.min(i, 24)));
        const stops = [];
        const safe = (fn) => {
            try {
                const stop = fn();
                if (typeof stop === "function") stops.push(stop);
            } catch (e) {
                // decoration only: the menu works without it
                console.warn("Konnect Aura: home background unavailable", e);
            }
        };
        safe(() => startScene(menu, layer.querySelector(".hue_home_scene")));
        if (!reduceMotion) safe(() => startFluid(menu, layer.querySelector(".hue_home_fluid")));
        safe(() => startTilt(menu));
        current = { menu, layer, stops };
    }

    function close() {
        if (!current) return;
        current.stops.forEach((stop) => { try { stop(); } catch (e) { /* already stopped */ } });
        current.layer.remove();
        current = null;
    }

    function sync() {
        const menu = document.querySelector(".fullscreen-menu.show");
        if (current && (current.menu !== menu || !current.layer.isConnected)) close();
        if (menu && !current) open(menu);
        if (menu) modernizeIcons(menu);
    }

    let queued = false;
    function schedule() {
        if (queued) return;
        queued = true;
        requestAnimationFrame(() => { queued = false; sync(); });
    }

    function boot() {
        if (document.body.classList.contains("o_web_client")) loadMenus();
        new MutationObserver(schedule).observe(document.body, {
            subtree: true, childList: true, attributes: true, attributeFilter: ["class"],
        });
        sync();
    }
    if (document.body) boot(); else document.addEventListener("DOMContentLoaded", boot);
})();
