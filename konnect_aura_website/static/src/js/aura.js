/* Konnect Aura website: 3D sky scene (glossy particle waves + KA symbol with its aura ring),
 * blur-in headline, reveal on scroll, card tilt, section rail.
 * Plain script with no dependencies; it only runs on pages that contain .ka-page. */
(function () {
    "use strict";

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const finePointer = window.matchMedia("(pointer: fine)").matches;
    const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
    const ease = (x) => 1 - Math.pow(1 - clamp(x, 0, 1), 3);
    const mouse = { x: 0, y: 0, tx: 0, ty: 0 };

    // KA monogram, same geometry as the SVG logo (viewBox 120 x 100)
    const SYMBOL_PATHS = [
        { d: "M18 12 L18 88", len: 76 },
        { d: "M18 60 L60 12 L102 88", len: 151 },
        { d: "M36 40 L60 88", len: 54 },
    ].map((p) => ({ ...p, path: new Path2D(p.d) }));
    const DOT = { x: 70, y: 66, r: 8 };

    // ------------------------------------------------------------------ 3D sky scene
    function initScene(canvas) {
        const host = canvas.closest(".ka-hero, .ka-cta");
        const mode = host.classList.contains("ka-cta") ? "cta" : host.classList.contains("ka-hero-sm") ? "small" : "hero";
        const ctx = canvas.getContext("2d");
        let w = 0, h = 0, dpr = 1, mobile = false, visible = true, raf = 0;
        const start = performance.now();
        // on phones the symbol goes under the text and buttons, never over them
        const inner = host.querySelector(".ka-hero-inner");
        let innerPad = 0;

        // particle surface: a grid laid on a plane, seen in perspective
        let grid = [];
        function buildGrid() {
            const cols = mobile ? 60 : 110;
            const rows = mobile ? 24 : 34;
            grid = [];
            for (let r = 0; r < rows; r++) {
                for (let c = 0; c < cols; c++) {
                    grid.push({ u: (c / (cols - 1)) * 2 - 1, v: r / (rows - 1), tw: Math.random() * 6.28 });
                }
            }
        }

        // aura ring particles
        const ring = Array.from({ length: 220 }, (_, i) => ({ a: (i / 220) * Math.PI * 2, j: Math.random() }));

        function resize() {
            dpr = Math.min(window.devicePixelRatio || 1, 2);
            w = host.clientWidth;
            h = host.clientHeight;
            canvas.width = Math.round(w * dpr);
            canvas.height = Math.round(h * dpr);
            const wasMobile = mobile;
            mobile = w < 768;
            if (!grid.length || wasMobile !== mobile) buildGrid();
            innerPad = inner ? parseFloat(getComputedStyle(inner).paddingBottom) || 0 : 0;
        }

        // height of the glossy dune layer `k` at screen x
        function duneY(x, base, amp, k, t) {
            return base
                + amp * Math.sin(x * (0.004 + k * 0.0012) + t * (0.35 + k * 0.1) + k * 1.7)
                + amp * 0.55 * Math.sin(x * (0.009 - k * 0.001) - t * (0.25 + k * 0.05) + k * 0.6);
        }

        function drawDunes(t, horizon, sink) {
            const layers = [
                { base: horizon + h * 0.02, amp: h * 0.028, top: "rgba(255,154,82,0.22)", mid: "rgba(36,82,168,0.55)", bot: "rgba(26,64,140,0.78)" },
                { base: horizon + h * 0.1, amp: h * 0.036, top: "rgba(255,154,82,0.18)", mid: "rgba(28,66,142,0.88)", bot: "rgba(20,52,118,0.96)" },
                { base: horizon + h * 0.2, amp: h * 0.044, top: "rgba(255,154,82,0.14)", mid: "rgba(22,54,120,0.96)", bot: "rgba(16,44,100,1)" },
            ];
            layers.forEach((L, k) => {
                const base = L.base + sink;
                const step = 10;
                ctx.beginPath();
                ctx.moveTo(0, h);
                for (let x = 0; x <= w + step; x += step) ctx.lineTo(x, duneY(x, base, L.amp, k, t));
                ctx.lineTo(w, h);
                ctx.closePath();
                const g = ctx.createLinearGradient(0, base - L.amp * 1.6, 0, h);
                g.addColorStop(0, L.top);
                g.addColorStop(0.25, L.mid);
                g.addColorStop(1, L.bot);
                ctx.fillStyle = g;
                ctx.fill();
                // glossy highlight along the crest
                ctx.beginPath();
                for (let x = 0; x <= w + step; x += step) {
                    const y = duneY(x, base, L.amp, k, t) + 1.5;
                    if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
                }
                ctx.strokeStyle = `rgba(255,154,82,${0.42 - k * 0.1})`;
                ctx.lineWidth = 1.4;
                ctx.stroke();
            });
        }

        function drawSurfaceParticles(t, horizon, sink, fade) {
            const camH = 1.25;
            const spread = w * (mobile ? 0.9 : 0.55);
            ctx.globalCompositeOperation = "lighter";
            for (const p of grid) {
                const z = 1 + p.v * 7;                 // depth
                const x = p.u * 7;                     // world x
                const y = 0.28 * Math.sin(p.u * 4 + t * 0.7) + 0.2 * Math.cos(p.v * 6 - t * 0.55); // wave height
                const sx = w / 2 + (x / z) * spread + mouse.x * 30 * (1 - p.v);
                const sy = horizon + sink + ((camH - y) / z) * h * 0.42;
                if (sx < -5 || sx > w + 5 || sy > h + 5) continue;
                const near = 1 - p.v;
                const twinkle = 0.6 + 0.4 * Math.sin(t * 2.2 + p.tw);
                const a = (0.12 + near * 0.55) * twinkle * fade;
                const s = 0.8 + near * 2.2;
                ctx.fillStyle = `rgba(200,210,255,${a.toFixed(3)})`;
                ctx.fillRect(sx - s / 2, sy - s / 2, s, s);
            }
            ctx.globalCompositeOperation = "source-over";
        }

        function drawRingHalf(cx, cy, rx, ry, tilt, phase, front, alpha) {
            const ct = Math.cos(tilt), st = Math.sin(tilt);
            ctx.globalCompositeOperation = "lighter";
            for (const p of ring) {
                const a = p.a + phase;
                const depth = Math.sin(a);              // > 0: in front of the symbol
                if ((depth > 0) !== front) continue;
                const ex = Math.cos(a) * rx * (1 + p.j * 0.04);
                const ey = depth * ry * (1 + p.j * 0.06);
                const x = cx + ex * ct - ey * st;
                const y = cy + ex * st + ey * ct;
                const k = front ? 1 : 0.45;
                const s = (1.2 + p.j * 1.8) * (front ? 1.25 : 0.8);
                ctx.fillStyle = `rgba(255,255,255,${(0.55 * k * alpha).toFixed(3)})`;
                ctx.fillRect(x - s / 2, y - s / 2, s, s);
                ctx.fillStyle = `rgba(255,154,82,${(0.16 * k * alpha).toFixed(3)})`;
                ctx.fillRect(x - s * 1.6, y - s * 1.6, s * 3.2, s * 3.2);
            }
            // thin luminous band
            ctx.beginPath();
            ctx.ellipse(cx, cy, rx, ry, tilt, front ? 0 : Math.PI, front ? Math.PI : Math.PI * 2);
            ctx.strokeStyle = `rgba(255,255,255,${((front ? 0.45 : 0.2) * alpha).toFixed(3)})`;
            ctx.lineWidth = front ? 2 : 1.2;
            ctx.stroke();
            ctx.globalCompositeOperation = "source-over";
        }

        function drawSymbol(cx, cy, size, draw, alpha) {
            const k = size / 120;
            ctx.save();
            ctx.globalAlpha = alpha;
            // soft halo
            const halo = ctx.createRadialGradient(cx, cy, 0, cx, cy, size * 1.1);
            halo.addColorStop(0, "rgba(200,220,255,0.14)");
            halo.addColorStop(1, "rgba(200,220,255,0)");
            ctx.fillStyle = halo;
            ctx.fillRect(cx - size * 1.2, cy - size * 1.2, size * 2.4, size * 2.4);

            ctx.translate(cx - 60 * k, cy - 50 * k);
            ctx.scale(k, k);
            ctx.lineCap = "round";
            ctx.lineJoin = "round";
            ctx.lineWidth = 13;
            ctx.strokeStyle = "#ffffff";
            ctx.shadowColor = "rgba(200,220,255,0.6)";
            ctx.shadowBlur = 28 * k;
            SYMBOL_PATHS.forEach((p, i) => {
                const local = clamp(draw * 1.6 - i * 0.3, 0, 1);    // strokes draw one after another
                if (!local) return;
                ctx.setLineDash([p.len * ease(local), p.len + 1]);
                ctx.stroke(p.path);
            });
            ctx.setLineDash([]);
            const dotIn = ease((draw - 0.75) * 4);
            if (dotIn > 0) {
                ctx.shadowColor = "rgba(255,154,82,0.9)";
                ctx.shadowBlur = 30 * k;
                ctx.fillStyle = "#FF9A52";
                ctx.beginPath();
                ctx.arc(DOT.x, DOT.y, DOT.r * dotIn, 0, Math.PI * 2);
                ctx.fill();
            }
            ctx.restore();
        }

        function frame(now) {
            const t = now / 1000;
            const intro = reduceMotion ? 1 : clamp((now - start) / 1800, 0, 1);
            mouse.x += (mouse.tx - mouse.x) * 0.05;
            mouse.y += (mouse.ty - mouse.y) * 0.05;

            const rect = host.getBoundingClientRect();
            const p = mode === "cta" ? 0 : clamp(-rect.top / rect.height, 0, 1);   // scroll progress

            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            ctx.clearRect(0, 0, w, h);

            let horizon = mode === "cta" ? h * 0.66 : mobile ? h * 0.7 : h * (mode === "small" ? 0.66 : 0.64);
            if (mobile && mode !== "cta" && inner) {
                const textBottom = inner.getBoundingClientRect().bottom - rect.top - innerPad;
                const sz = Math.min(w * 0.34, 140);
                horizon = Math.min(h - 40, Math.max(horizon, textBottom + sz * 1.45));
            }
            const sink = p * h * 0.25;
            const fade = 1 - p * 0.8;

            if (mode !== "cta") {
                // KA symbol floating above the waves, with its aura ring
                const size = mobile ? Math.min(w * 0.34, 140) : Math.min(w, h) * (mode === "small" ? 0.2 : 0.24);
                const sx = (mobile ? 0.5 : mode === "small" ? 0.78 : 0.73) * w + mouse.x * 26;
                const sy = (mobile ? horizon - size * 0.55 : h * (mode === "small" ? 0.45 : 0.4))
                    + Math.sin(t * 1.1) * size * 0.05 + mouse.y * 16 - p * h * 0.25;
                const tilt = -0.22 + mouse.y * 0.25 + Math.sin(t * 0.4) * 0.04;
                const phase = t * 0.9;
                const rx = size * 1.35, ry = size * 0.34;
                const alpha = (1 - p) * ease(intro * 1.4);
                drawRingHalf(sx, sy + size * 0.08, rx, ry, tilt, phase, false, alpha);
                drawSymbol(sx, sy, size, intro, 1 - p);
                drawRingHalf(sx, sy + size * 0.08, rx, ry, tilt, phase, true, alpha);
            }

            drawDunes(t, horizon, sink);
            drawSurfaceParticles(t, horizon, sink, fade);

            if (visible && !reduceMotion) raf = requestAnimationFrame(frame);
        }

        resize();
        window.addEventListener("resize", () => {
            resize();
            if (reduceMotion) frame(performance.now());
        });
        new IntersectionObserver((entries) => {
            visible = entries[0].isIntersecting;
            cancelAnimationFrame(raf);
            if (visible) raf = requestAnimationFrame(frame);
        }).observe(host);
        raf = requestAnimationFrame(frame);
    }

    // ------------------------------------------------------------------ headline words
    function splitWords(el) {
        let i = 0;
        const walk = (node) => {
            [...node.childNodes].forEach((child) => {
                if (child.nodeType === Node.TEXT_NODE) {
                    const frag = document.createDocumentFragment();
                    child.textContent.split(/(\s+)/).forEach((part) => {
                        if (!part) return;
                        if (/^\s+$/.test(part)) {
                            frag.appendChild(document.createTextNode(part));
                        } else {
                            const span = document.createElement("span");
                            span.className = "ka-w";
                            span.style.setProperty("--i", i++);
                            span.textContent = part;
                            frag.appendChild(span);
                        }
                    });
                    child.replaceWith(frag);
                } else if (child.nodeType === Node.ELEMENT_NODE) {
                    walk(child);
                }
            });
        };
        walk(el);
        el.classList.remove("ka-reveal");
        el.classList.add("ka-reveal-words");
    }

    // ------------------------------------------------------------------ reveal on scroll
    function initReveal(page) {
        page.querySelectorAll(".ka-h1.ka-reveal").forEach(splitWords);
        const items = page.querySelectorAll(".ka-reveal, .ka-reveal-words");
        if (!("IntersectionObserver" in window) || reduceMotion) {
            items.forEach((el) => el.classList.add("is-in"));
            return;
        }
        const io = new IntersectionObserver((entries) => {
            for (const entry of entries) {
                if (!entry.isIntersecting) continue;
                const el = entry.target;
                el.classList.add("is-in");
                io.unobserve(el);
                // once revealed, tilt must react without the stagger delay
                setTimeout(() => el.style.setProperty("--ka-delay", "0ms"), 1400);
            }
        }, { rootMargin: "0px 0px -8% 0px", threshold: 0.12 });
        items.forEach((el) => io.observe(el));
    }

    // ------------------------------------------------------------------ 3D tilt on cards
    function initTilt(page) {
        if (!finePointer || reduceMotion) return;
        // More cards tilt in 3D (styled by .ka-tilt3d, the original .ka-tilt cards keep their own rule)
        page.querySelectorAll(".ka-tile, .ka-why-item, .ka-contact-card, .ka-tstep").forEach((el) => {
            if (!el.classList.contains("ka-tilt")) el.classList.add("ka-tilt", "ka-tilt3d");
        });
        page.querySelectorAll(".ka-tilt").forEach((el) => {
            if (getComputedStyle(el).position === "static") el.style.position = "relative";
            const glare = document.createElement("span");
            glare.className = "ka-glare";
            glare.setAttribute("aria-hidden", "true");
            el.appendChild(glare);
            el.addEventListener("pointermove", (ev) => {
                const r = el.getBoundingClientRect();
                const x = (ev.clientX - r.left) / r.width - 0.5;
                const y = (ev.clientY - r.top) / r.height - 0.5;
                el.classList.add("is-tilting");
                el.style.setProperty("--ka-rx", `${(-y * 9).toFixed(2)}deg`);
                el.style.setProperty("--ka-ry", `${(x * 11).toFixed(2)}deg`);
                el.style.setProperty("--ka-gx", `${((x + 0.5) * 100).toFixed(1)}%`);
                el.style.setProperty("--ka-gy", `${((y + 0.5) * 100).toFixed(1)}%`);
            });
            el.addEventListener("pointerleave", () => {
                el.classList.remove("is-tilting");
                el.style.setProperty("--ka-rx", "0deg");
                el.style.setProperty("--ka-ry", "0deg");
            });
        });
    }

    // ------------------------------------------------------------------ platform showcase (3D app frames)
    function initPlatform(root) {
        const tabs = [...root.querySelectorAll("[data-ka-tab]")];
        const frames = [...root.querySelectorAll("[data-ka-frame]")];
        const inner = root.querySelector(".ka-stage-inner");
        const stage = root.querySelector(".ka-stage");
        const n = frames.length;
        if (!n || !inner) return;
        let active = 0, timer = 0, visible = false, userPicked = false;

        const show = (i) => {
            active = (i + n) % n;
            frames.forEach((f, j) => { f.dataset.pos = String((j - active + n) % n); });
            tabs.forEach((t, j) => {
                t.classList.toggle("is-active", j === active);
                t.setAttribute("aria-selected", j === active ? "true" : "false");
            });
        };
        const schedule = () => {
            clearTimeout(timer);
            if (visible && !userPicked && !reduceMotion) timer = setTimeout(() => { show(active + 1); schedule(); }, 4200);
        };
        tabs.forEach((t, j) => {
            t.addEventListener("click", () => { userPicked = true; show(j); schedule(); });
            t.addEventListener("mouseenter", () => { if (finePointer) { userPicked = true; show(j); } });
        });
        new IntersectionObserver((entries) => {
            visible = entries[0].isIntersecting;
            schedule();
        }, { threshold: 0.25 }).observe(root);

        // scroll turns the stage towards the viewer; the mouse tilts it
        const section = root.closest("section") || root;
        const onScroll = () => {
            const r = section.getBoundingClientRect();
            const sp = clamp((window.innerHeight - r.top) / (window.innerHeight + r.height), 0, 1);
            inner.style.setProperty("--ka-sp", sp.toFixed(3));
        };
        if (!reduceMotion) {
            window.addEventListener("scroll", onScroll, { passive: true });
            onScroll();
            if (finePointer) {
                stage.addEventListener("pointermove", (ev) => {
                    const r = stage.getBoundingClientRect();
                    inner.style.setProperty("--ka-mx", ((ev.clientX - r.left) / r.width - 0.5).toFixed(3));
                    inner.style.setProperty("--ka-my", ((ev.clientY - r.top) / r.height - 0.5).toFixed(3));
                });
                stage.addEventListener("pointerleave", () => {
                    inner.style.setProperty("--ka-mx", "0");
                    inner.style.setProperty("--ka-my", "0");
                });
            }
        }
        show(0);
    }

    // ------------------------------------------------------------------ role switcher
    function initRoles(root) {
        const btns = [...root.querySelectorAll("[data-ka-role]")];
        const panels = [...root.querySelectorAll("[data-ka-panel]")];
        btns.forEach((b) => b.addEventListener("click", () => {
            const i = b.dataset.kaRole;
            btns.forEach((x) => {
                const on = x === b;
                x.classList.toggle("is-active", on);
                x.setAttribute("aria-selected", on ? "true" : "false");
            });
            panels.forEach((p) => p.classList.toggle("is-active", p.dataset.kaPanel === i));
        }));
    }

    // ------------------------------------------------------------------ industries: preview follows the cursor
    function initIndustries(section) {
        const preview = section.querySelector(".ka-ind-preview");
        const img = preview && preview.querySelector("img");
        if (!preview || !finePointer) return;
        let x = 0, y = 0, tx = 0, ty = 0, raf = 0;
        const loop = () => {
            x += (tx - x) * 0.18;
            y += (ty - y) * 0.18;
            preview.style.left = `${x}px`;
            preview.style.top = `${y}px`;
            raf = requestAnimationFrame(loop);
        };
        section.querySelectorAll("[data-ka-preview]").forEach((row) => {
            row.addEventListener("mouseenter", () => {
                img.src = row.dataset.kaPreview;
                preview.classList.add("is-on");
                if (!raf) raf = requestAnimationFrame(loop);
            });
            row.addEventListener("mouseleave", () => preview.classList.remove("is-on"));
        });
        section.addEventListener("pointermove", (ev) => {
            const r = section.getBoundingClientRect();
            tx = ev.clientX - r.left + 190;
            ty = ev.clientY - r.top;
        });
        section.addEventListener("pointerleave", () => { cancelAnimationFrame(raf); raf = 0; });
    }

    // ------------------------------------------------------------------ scroll-driven: collage parallax and timeline progress
    function initScrollEffects(page) {
        const layers = [...page.querySelectorAll("[data-ka-depth]")];
        const timelines = [...page.querySelectorAll(".ka-timeline")];
        if (reduceMotion || (!layers.length && !timelines.length)) {
            timelines.forEach((t) => t.style.setProperty("--ka-progress", "100%"));
            return;
        }
        let ticking = false;
        const update = () => {
            ticking = false;
            const vh = window.innerHeight;
            const parallax = window.innerWidth >= 992;
            layers.forEach((el) => {
                if (!parallax) {
                    el.style.transform = "";
                    return;
                }
                const r = el.parentElement.getBoundingClientRect();
                const center = r.top + r.height / 2 - vh / 2;
                const shift = clamp(-center * parseFloat(el.dataset.kaDepth), -60, 60);
                el.style.transform = `translate3d(0, ${shift.toFixed(1)}px, 0)`;
            });
            timelines.forEach((t) => {
                const r = t.getBoundingClientRect();
                const p = clamp((vh * 0.85 - r.top) / (r.height + vh * 0.35), 0, 1);
                t.style.setProperty("--ka-progress", `${(p * 100).toFixed(1)}%`);
            });
        };
        window.addEventListener("scroll", () => {
            if (!ticking) { ticking = true; requestAnimationFrame(update); }
        }, { passive: true });
        update();
    }

    // ------------------------------------------------------------------ section rail "01 · Intro"
    // ------------------------------------------------------------------ hero circuit traces
    // Each trace runs from the edge of its object (code, chip, servers, dashboard) to the KA symbol.
    // Positions are measured live, so the wires stay attached at any screen size and while things float.
    function initCircuit(hero) {
        const svg = hero.querySelector(".ka-circuit");
        const floats = hero.querySelector(".ka-hero-floats");
        if (!svg || !floats) return;
        const pick = (sel) => hero.querySelector(sel);
        const objs = [pick(".ka-code3d"), pick(".ka-cpu"), pick(".ka-srv"), pick(".ka-dash3d")];
        const groups = [...svg.querySelectorAll("g")].map((g) => [...g.querySelectorAll("path")]);
        let raf = 0, visible = true;
        const f = (n) => n.toFixed(1);
        const NS = "http://www.w3.org/2000/svg";
        const nodeGroup = document.createElementNS(NS, "g");
        nodeGroup.setAttribute("class", "ka-circuit-nodes");
        const nodes = Array.from({ length: 8 }, (_, i) => {
            const c = document.createElementNS(NS, "circle");
            c.setAttribute("r", i % 2 ? "3.5" : "3");
            nodeGroup.appendChild(c);
            return c;
        });
        svg.appendChild(nodeGroup);
        const update = () => {
            if (getComputedStyle(floats).display === "none") return;
            const hr = hero.getBoundingClientRect();
            const w = hr.width, h = hr.height;
            if (!w || !h) return;
            svg.setAttribute("viewBox", `0 0 ${f(w)} ${f(h)}`);
            // same placement as the canvas scene draws the symbol
            const p = clamp(-hr.top / h, 0, 1);
            const size = Math.min(w, h) * 0.24;
            const sx = 0.73 * w, sy = h * 0.4 - p * h * 0.25;
            const L = sx - size * 0.62, R = sx + size * 0.62;
            const box = (el) => {
                const r = el.getBoundingClientRect();
                return { l: r.left - hr.left, r: r.right - hr.left, t: r.top - hr.top, b: r.bottom - hr.top,
                         cx: (r.left + r.right) / 2 - hr.left, cy: (r.top + r.bottom) / 2 - hr.top };
            };
            const [code, cpu, srv, dash] = objs.map(box);
            const d = [
                // code window: down from its bottom edge, then across into the symbol's left side
                `M${f(code.cx)} ${f(code.b + 6)} V${f(sy - size * 0.22)} H${f(L)}`,
                // chip: down from its bottom edge, then left into the symbol's right side
                `M${f(cpu.cx)} ${f(cpu.b + 6)} V${f(sy - size * 0.12)} H${f(R)}`,
                // server layers: from their left edge into the symbol's right side, or, when they sit
                // close to the symbol, down from their bottom edge and in underneath it
                srv.l - R > 48
                    ? `M${f(srv.l - 6)} ${f(srv.cy)} H${f((srv.l + R) / 2)} V${f(sy + size * 0.22)} H${f(R)}`
                    : `M${f(srv.cx)} ${f(srv.b + 6)} V${f(Math.max(srv.b + 28, sy + size * 0.62))} H${f(sx + size * 0.32)} V${f(sy + size * 0.5)}`,
                // dashboard: up from its top edge, then right into the symbol's left side
                `M${f(dash.cx)} ${f(dash.t - 6)} V${f(sy + size * 0.28)} H${f(L)}`,
            ];
            groups.forEach((paths) => paths.forEach((path, i) => d[i] && path.setAttribute("d", d[i])));
            // a small node at both ends of every trace
            d.forEach((path, i) => {
                const nums = path.match(/-?\d+(\.\d+)?/g).map(Number);
                const start = [nums[0], nums[1]];
                // walk the H/V commands to find the end point
                let x = nums[0], y = nums[1];
                path.replace(/([HV])(-?\d+(?:\.\d+)?)/g, (m, c, v) => { if (c === "H") x = +v; else y = +v; return m; });
                nodes[i * 2].setAttribute("cx", f(start[0])); nodes[i * 2].setAttribute("cy", f(start[1]));
                nodes[i * 2 + 1].setAttribute("cx", f(x)); nodes[i * 2 + 1].setAttribute("cy", f(y));
            });
            svg.classList.add("is-wired");
        };
        const loop = () => {
            update();
            if (visible && !reduceMotion) raf = requestAnimationFrame(loop);
        };
        new IntersectionObserver((entries) => {
            visible = entries[0].isIntersecting;
            cancelAnimationFrame(raf);
            if (visible) raf = requestAnimationFrame(loop);
        }).observe(hero);
        window.addEventListener("resize", update);
        update();
    }

    function initRail(page) {
        const rail = page.querySelector(".ka-rail");
        const sections = [...page.querySelectorAll("[data-ka-section]")];
        if (!rail || !sections.length) return;
        const num = rail.querySelector(".ka-rail-num");
        const label = rail.querySelector(".ka-rail-label");
        const bar = rail.querySelector(".ka-rail-bar i");
        const update = () => {
            const mid = window.innerHeight * 0.45;
            let active = 0;
            sections.forEach((s, i) => {
                if (s.getBoundingClientRect().top <= mid) active = i;
            });
            num.textContent = String(active + 1).padStart(2, "0");
            label.textContent = sections[active].dataset.kaSection;
            const max = document.documentElement.scrollHeight - window.innerHeight;
            bar.style.height = `${max > 0 ? clamp(window.scrollY / max, 0, 1) * 100 : 0}%`;
        };
        window.addEventListener("scroll", update, { passive: true });
        update();
    }

    // ------------------------------------------------------------------ fluid ink (home hero)
    // A small stable-fluids simulation on the GPU: the mouse stirs blue and orange ink into the
    // sky, and slow ambient strokes keep it moving when nobody touches it. The ink is drawn with a
    // light from the top left so the swirls read as soft 3D folds. Without WebGL the hero is unchanged.
    function initFluid(hero) {
        const host = hero.querySelector(".ka-aura");
        if (!host || reduceMotion) return;
        const canvas = document.createElement("canvas");
        canvas.className = "ka-fluid";
        host.insertBefore(canvas, host.firstChild);
        const opts = { alpha: true, depth: false, stencil: false, antialias: false, premultipliedAlpha: true };
        let gl = canvas.getContext("webgl2", opts);
        const gl2 = !!gl;
        if (!gl) gl = canvas.getContext("webgl", opts) || canvas.getContext("experimental-webgl", opts);
        const bail = () => { canvas.remove(); };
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
        hero.addEventListener("pointermove", (ev) => {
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
        }, { passive: true });
        hero.addEventListener("pointerleave", () => { pointer.seen = false; });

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
        let visible = true;
        if ("IntersectionObserver" in window) {
            new IntersectionObserver((entries) => { visible = entries[0].isIntersecting; setRunning(visible); }).observe(hero);
        }
        document.addEventListener("visibilitychange", () => setRunning(visible));
        window.addEventListener("resize", () => {
            clearTimeout(resizeTimer);
            resizeTimer = setTimeout(() => {
                if (size() && buildTargets()) for (let i = 0; i < 4; i++) ambient(rand(0.5, 0.8));
            }, 200);
        });
        canvas.classList.add("is-on");
        setRunning(true);
    }

    // ------------------------------------------------------------------ motion sections
    // Each runs only while its section is on screen.
    function onVisible(el, cb) {
        if (!("IntersectionObserver" in window)) { cb(true); return; }
        new IntersectionObserver((entries) => cb(entries[0].isIntersecting), { rootMargin: "120px" }).observe(el);
    }
    function loop(el, tick) {
        let on = false, raf = 0, last = 0;
        const frame = (now) => {
            raf = 0;
            if (!on) return;
            const dt = Math.min((now - last) / 1000, 0.05);
            last = now;
            tick(dt, now / 1000);
            raf = requestAnimationFrame(frame);
        };
        const set = (v) => {
            on = v && !document.hidden;
            if (on && !raf) { last = performance.now(); raf = requestAnimationFrame(frame); }
        };
        let visible = false;
        onVisible(el, (v) => { visible = v; set(v); });
        document.addEventListener("visibilitychange", () => set(visible));
    }

    // Apps ring: turns slowly on its own, the visitor can drag it and it keeps some momentum.
    function initRing(ring) {
        const track = ring.querySelector(".ka-ring-track");
        if (!track) return;
        const AUTO = reduceMotion ? 0 : -6; // degrees per second
        let rot = 0, vel = AUTO, drag = null;
        const apply = () => track.style.setProperty("--ka-rot", rot.toFixed(2) + "deg");
        ring.addEventListener("pointerdown", (ev) => {
            drag = { x: ev.clientX, t: performance.now(), id: ev.pointerId };
            ring.setPointerCapture(ev.pointerId);
            ring.classList.add("is-dragging");
        });
        ring.addEventListener("pointermove", (ev) => {
            if (!drag || ev.pointerId !== drag.id) return;
            const now = performance.now();
            const d = (ev.clientX - drag.x) * 0.22;
            rot += d;
            vel = d / Math.max((now - drag.t) / 1000, 0.008);
            drag.x = ev.clientX;
            drag.t = now;
            apply();
        });
        const end = () => { drag = null; ring.classList.remove("is-dragging"); };
        ring.addEventListener("pointerup", end);
        ring.addEventListener("pointercancel", end);
        apply();
        loop(ring, (dt) => {
            if (drag) return;
            vel += (AUTO - vel) * Math.min(1, dt * 1.6);
            rot += vel * dt;
            apply();
        });
    }

    // Screen tunnel: rings of screens fly towards the visitor; a ring that passes is sent to the back.
    function initTunnel(sec) {
        const view = sec.querySelector(".ka-tunnel-view");
        const rings = [...sec.querySelectorAll(".ka-tunnel-ring")];
        if (!view || !rings.length) return;
        const GAP = 360, N = rings.length, SPAN = N * GAP, LO = -(N - 0.8) * GAP;
        let offset = 0;
        const place = () => {
            rings.forEach((r, k) => {
                const z = ((((offset - k * GAP - LO) % SPAN) + SPAN) % SPAN) + LO;
                const far = clamp((z - LO) / (SPAN * 0.4), 0, 1);
                const near = 1 - clamp((z - 60) / (0.8 * GAP - 60), 0, 1);
                r.style.transform = `translateZ(${z.toFixed(1)}px)`;
                r.style.opacity = (far * far * near).toFixed(3);
            });
        };
        place();
        if (finePointer && !reduceMotion) {
            sec.addEventListener("pointermove", (ev) => {
                const r = sec.getBoundingClientRect();
                view.style.setProperty("--ka-mx", ((ev.clientX - r.left) / r.width - 0.5).toFixed(3));
                view.style.setProperty("--ka-my", ((ev.clientY - r.top) / r.height - 0.5).toFixed(3));
            });
        }
        if (reduceMotion) return;
        loop(sec, (dt) => { offset += 150 * dt; place(); });
    }

    // Image trail: screenshots drop along the pointer path over the projects section.
    function initTrail(sec) {
        const box = sec.querySelector(".ka-trail");
        if (!box || reduceMotion || !finePointer) return;
        const srcs = (box.dataset.kaTrail || "").split(",").filter(Boolean)
            .map((n) => `/konnect_aura_website/static/src/img/odoo/${n.trim()}.webp`);
        if (!srcs.length) return;
        let last = null, idx = 0, live = 0, loaded = false;
        sec.addEventListener("pointerenter", () => {
            if (loaded) return;
            loaded = true;
            srcs.forEach((s) => { new Image().src = s; });
        });
        sec.addEventListener("pointermove", (ev) => {
            const r = sec.getBoundingClientRect();
            const x = ev.clientX - r.left, y = ev.clientY - r.top;
            if (!last) { last = { x, y }; return; }
            if (Math.hypot(x - last.x, y - last.y) < 95 || live > 8) return;
            last = { x, y };
            const img = document.createElement("img");
            img.className = "ka-trail-img";
            img.alt = "";
            img.src = srcs[idx++ % srcs.length];
            img.style.setProperty("--x", `${x.toFixed(0)}px`);
            img.style.setProperty("--y", `${y.toFixed(0)}px`);
            img.style.setProperty("--r", `${(Math.random() * 14 - 7).toFixed(1)}deg`);
            box.appendChild(img);
            live++;
            img.addEventListener("animationend", () => { img.remove(); live--; });
        });
        sec.addEventListener("pointerleave", () => { last = null; });
    }

    // Text pressure: each letter gets heavier and turns orange as the pointer comes close.
    // Without a pointer, a slow wave runs through the words.
    function initPressure(el) {
        const chars = [];
        el.querySelectorAll(".ka-pl").forEach((line) => {
            const text = line.textContent.trim();
            line.textContent = "";
            line.setAttribute("aria-hidden", "true");
            for (const ch of text) {
                const s = document.createElement("span");
                s.className = "ka-pc";
                s.textContent = ch === " " ? "\u00a0" : ch;
                line.appendChild(s);
                chars.push({ el: s, w: 200, x: 0, y: 0, shown: 0 });
            }
        });
        if (reduceMotion) return;
        const NAVY = [22, 57, 127], ORANGE = [242, 106, 27];
        const measure = () => {
            chars.forEach((c) => { c.el.style.setProperty("--w", "200"); });
            chars.forEach((c) => {
                const r = c.el.getBoundingClientRect();
                c.x = r.left + r.width / 2 + window.scrollX;
                c.y = r.top + r.height / 2 + window.scrollY;
            });
            chars.forEach((c) => { c.el.style.setProperty("--w", Math.round(c.w)); });
        };
        let pointer = null, measured = false;
        el.addEventListener("pointermove", (ev) => { pointer = { x: ev.clientX + window.scrollX, y: ev.clientY + window.scrollY }; });
        el.addEventListener("pointerleave", () => { pointer = null; });
        window.addEventListener("resize", () => { measured = false; });
        loop(el, (dt, t) => {
            if (!measured) { measure(); measured = true; }
            const box = el.getBoundingClientRect();
            const radius = Math.max(170, box.width * 0.2);
            const target = pointer || {
                x: box.left + window.scrollX + (0.5 + 0.48 * Math.sin(t * 0.55)) * box.width,
                y: box.top + window.scrollY + box.height * (0.5 + 0.35 * Math.sin(t * 1.3)),
            };
            const k = Math.min(1, dt * 9);
            for (const c of chars) {
                let f = Math.max(0, 1 - Math.hypot(c.x - target.x, (c.y - target.y) * 1.4) / radius);
                f = f * f * (3 - 2 * f);
                c.w += (200 + 700 * f - c.w) * k;
                if (Math.abs(c.w - c.shown) < 1.5) continue;
                c.shown = c.w;
                c.el.style.setProperty("--w", Math.round(c.w));
                const m = clamp((c.w - 330) / 330, 0, 1);
                c.el.style.setProperty("--c", m > 0
                    ? `rgb(${NAVY.map((v, i) => Math.round(v + (ORANGE[i] - v) * m)).join(",")})`
                    : "inherit");
            }
        });
    }

    // Lava: glossy blobs that melt into each other (metaballs drawn by a small shader).
    // One blob follows the pointer. Without WebGL the section keeps its plain blue background.
    function initLava(sec) {
        const canvas = sec.querySelector(".ka-lava-canvas");
        if (!canvas) return;
        const gl = canvas.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: false, depth: false });
        if (!gl) return;
        const N = 8;
        const FS = `precision highp float;
uniform vec2 res; uniform vec3 balls[${N}]; uniform vec3 cols[${N}];
void main () {
  vec2 p = gl_FragCoord.xy / res.y;
  float f = 0.; vec2 g = vec2(0.); vec3 c = vec3(0.);
  for (int i = 0; i < ${N}; i++) {
    vec2 d = p - balls[i].xy; float r2 = balls[i].z * balls[i].z; float dd = dot(d, d) + 1e-5;
    float w = r2 / dd; f += w; g -= 2. * r2 * d / (dd * dd); c += cols[i] * w;
  }
  float a = smoothstep(.96, 1.04, f);
  if (a <= 0.) { gl_FragColor = vec4(0.); return; }
  c /= f;
  float q = max(1. - 1. / f, .0004);
  vec2 dh = .14 * g / (f * f) / (2. * sqrt(q));
  vec3 n = normalize(vec3(-dh, 1.));
  vec3 L = normalize(vec3(-.5, .62, .6));
  float diff = max(dot(n, L), 0.);
  float spec = pow(max(dot(reflect(-L, n), vec3(0., 0., 1.)), 0.), 48.);
  float rim = pow(1. - n.z, 2.5);
  vec3 col = c * (.32 + .85 * diff) + spec * .95 + rim * vec3(1., .78, .55) * .22;
  col = mix(col, c * .45, rim * .35);
  gl_FragColor = vec4(col * a, a);
}`;
        const VS = "attribute vec2 aPos; void main () { gl_Position = vec4(aPos, 0., 1.); }";
        const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return gl.getShaderParameter(s, gl.COMPILE_STATUS) ? s : null; };
        const vs = sh(gl.VERTEX_SHADER, VS), fs = sh(gl.FRAGMENT_SHADER, FS);
        if (!vs || !fs) return;
        const prog = gl.createProgram();
        gl.attachShader(prog, vs);
        gl.attachShader(prog, fs);
        gl.bindAttribLocation(prog, 0, "aPos");
        gl.linkProgram(prog);
        if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return;
        gl.useProgram(prog);
        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
        gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
        gl.enableVertexAttribArray(0);
        const uRes = gl.getUniformLocation(prog, "res");
        const uBalls = gl.getUniformLocation(prog, "balls");
        const uCols = gl.getUniformLocation(prog, "cols");

        const O1 = [1, 0.44, 0.1], O2 = [1, 0.62, 0.24], B1 = [0.3, 0.55, 1];
        // x and y in fractions of the section, r in fractions of its height
        const BLOBS = [
            { x: 0.07, y: 0.32, ax: 0.05, ay: 0.12, r: 0.17, fx: 0.21, fy: 0.27, c: O1 },
            { x: 0.17, y: 0.82, ax: 0.06, ay: 0.08, r: 0.11, fx: 0.33, fy: 0.19, c: O2 },
            { x: 0.92, y: 0.24, ax: 0.04, ay: 0.12, r: 0.15, fx: 0.18, fy: 0.29, c: O1 },
            { x: 0.83, y: 0.78, ax: 0.06, ay: 0.08, r: 0.13, fx: 0.27, fy: 0.23, c: B1 },
            { x: 0.97, y: 0.6, ax: 0.03, ay: 0.12, r: 0.1, fx: 0.31, fy: 0.17, c: O2 },
            { x: 0.36, y: 1.02, ax: 0.08, ay: 0.05, r: 0.12, fx: 0.15, fy: 0.25, c: O1 },
            { x: 0.66, y: -0.02, ax: 0.08, ay: 0.05, r: 0.11, fx: 0.2, fy: 0.3, c: B1 },
        ];
        gl.uniform3fv(uCols, new Float32Array([...BLOBS.flatMap((b) => b.c), ...O2]));
        const mouse = { x: 0.5, y: 0.5, r: 0, tr: 0, tx: 0.5, ty: 0.5 };
        sec.addEventListener("pointermove", (ev) => {
            const r = canvas.getBoundingClientRect();
            mouse.tx = (ev.clientX - r.left) / r.height;
            mouse.ty = 1 - (ev.clientY - r.top) / r.height;
            mouse.tr = 0.075;
        });
        sec.addEventListener("pointerleave", () => { mouse.tr = 0; });

        const size = () => {
            const dpr = Math.min(window.devicePixelRatio || 1, 1.25);
            const w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr));
            if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
            gl.viewport(0, 0, w, h);
            gl.uniform2f(uRes, w, h);
        };
        const data = new Float32Array(N * 3);
        const draw = (dt, t) => {
            size();
            const A = canvas.width / canvas.height, s = Math.min(1, A * 0.75);
            BLOBS.forEach((b, i) => {
                data[i * 3] = (b.x + b.ax * Math.sin(t * b.fx * 2 + i)) * A;
                data[i * 3 + 1] = b.y + b.ay * Math.sin(t * b.fy * 2 + i * 1.7);
                data[i * 3 + 2] = b.r * s * (1 + 0.08 * Math.sin(t * 0.9 + i));
            });
            const k = Math.min(1, dt * 6);
            mouse.x += (mouse.tx - mouse.x) * k;
            mouse.y += (mouse.ty - mouse.y) * k;
            mouse.r += (mouse.tr - mouse.r) * Math.min(1, dt * 3);
            data[(N - 1) * 3] = mouse.x;
            data[(N - 1) * 3 + 1] = mouse.y;
            data[(N - 1) * 3 + 2] = mouse.r * s;
            gl.uniform3fv(uBalls, data);
            gl.clearColor(0, 0, 0, 0);
            gl.clear(gl.COLOR_BUFFER_BIT);
            gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        };
        window.addEventListener("resize", () => draw(0, performance.now() / 1000));
        if (reduceMotion) { draw(0, 0); return; }
        loop(sec, draw);
    }

    function init() {
        const page = document.querySelector(".ka-page");
        if (!page) return;
        document.documentElement.classList.add("ka-js", "ka-ready");
        window.addEventListener("pointermove", (ev) => {
            mouse.tx = ev.clientX / window.innerWidth - 0.5;
            mouse.ty = ev.clientY / window.innerHeight - 0.5;
        }, { passive: true });
        page.querySelectorAll(".ka-aura-canvas").forEach(initScene);
        initReveal(page);
        initTilt(page);
        page.querySelectorAll(".ka-platform").forEach(initPlatform);
        // Inner-page hero: the screen layers pull apart in depth as the page scrolls.
        if (!reduceMotion) {
            page.querySelectorAll(".ka-phero").forEach((hero) => {
                const stack = hero.querySelector(".ka-phero-stack");
                let ticking = false;
                const explode = () => {
                    ticking = false;
                    const r = hero.getBoundingClientRect();
                    const p = clamp(-r.top / (r.height * 0.55), 0, 1);
                    stack.style.setProperty("--ka-explode", p.toFixed(3));
                };
                window.addEventListener("scroll", () => {
                    if (!ticking) { ticking = true; requestAnimationFrame(explode); }
                }, { passive: true });
                explode();
            });
        }
        if (finePointer && !reduceMotion) {
            // Home hero: floating objects drift against the mouse, nearer ones move more
            page.querySelectorAll(".ka-hero").forEach((hero) => {
                const floats = hero.querySelector(".ka-hero-floats");
                if (!floats) return;
                hero.addEventListener("pointermove", (ev) => {
                    const r = hero.getBoundingClientRect();
                    floats.style.setProperty("--ka-mx", ((ev.clientX - r.left) / r.width - 0.5).toFixed(3));
                    floats.style.setProperty("--ka-my", ((ev.clientY - r.top) / r.height - 0.5).toFixed(3));
                });
                hero.addEventListener("pointerleave", () => {
                    floats.style.setProperty("--ka-mx", "0");
                    floats.style.setProperty("--ka-my", "0");
                });
            });
            page.querySelectorAll(".ka-phero").forEach((hero) => {
                const stack = hero.querySelector(".ka-phero-stack");
                hero.addEventListener("pointermove", (ev) => {
                    const r = hero.getBoundingClientRect();
                    stack.style.setProperty("--ka-mx", ((ev.clientX - r.left) / r.width - 0.5).toFixed(3));
                    stack.style.setProperty("--ka-my", ((ev.clientY - r.top) / r.height - 0.5).toFixed(3));
                });
                hero.addEventListener("pointerleave", () => {
                    stack.style.setProperty("--ka-mx", "0");
                    stack.style.setProperty("--ka-my", "0");
                });
            });
        }
        page.querySelectorAll(".ka-roles2").forEach(initRoles);
        page.querySelectorAll(".ka-industries2").forEach(initIndustries);
        initScrollEffects(page);
        // Reading progress: a thin line at the very top of the window.
        const bar = document.createElement("div");
        bar.className = "ka-progress";
        bar.setAttribute("aria-hidden", "true");
        document.body.appendChild(bar);
        let barTick = false;
        const updateBar = () => {
            barTick = false;
            const max = document.documentElement.scrollHeight - window.innerHeight;
            bar.style.transform = `scaleX(${max > 0 ? clamp(window.scrollY / max, 0, 1).toFixed(4) : 0})`;
        };
        window.addEventListener("scroll", () => {
            if (!barTick) { barTick = true; requestAnimationFrame(updateBar); }
        }, { passive: true });
        updateBar();
        page.querySelectorAll(".ka-hero").forEach(initCircuit);
        page.querySelectorAll(".ka-hero").forEach((h) => { if (h.querySelector(".ka-hero-floats")) initFluid(h); });
        initRail(page);
        page.querySelectorAll(".ka-ring").forEach(initRing);
        page.querySelectorAll(".ka-tunnel").forEach(initTunnel);
        page.querySelectorAll(".ka-trail-sec").forEach(initTrail);
        page.querySelectorAll(".ka-pressure").forEach(initPressure);
        page.querySelectorAll(".ka-lava").forEach(initLava);
    }

    // ------------------------------------------------------------------ website assistant (chat bot)
    function initBot() {
        const root = document.querySelector("[data-ka-bot]");
        if (!root || root.dataset.kaReady) return;
        root.dataset.kaReady = "1";
        const fab = root.querySelector(".ka-bot-fab");
        const panel = root.querySelector(".ka-bot-panel");
        const log = root.querySelector(".ka-bot-log");
        const form = root.querySelector(".ka-bot-form");
        const input = form.querySelector("input");
        const send = form.querySelector("button");
        let busy = false;

        const setOpen = (open) => {
            root.classList.toggle("is-open", open);
            fab.setAttribute("aria-expanded", open ? "true" : "false");
            panel.setAttribute("aria-hidden", open ? "false" : "true");
            if (open) setTimeout(() => input.focus(), 250);
        };
        fab.addEventListener("click", () => setOpen(!root.classList.contains("is-open")));
        root.querySelector(".ka-bot-x").addEventListener("click", () => setOpen(false));
        document.addEventListener("keydown", (ev) => {
            if (ev.key === "Escape" && root.classList.contains("is-open")) setOpen(false);
        });

        const bubble = (who, text) => {
            const el = document.createElement("div");
            el.className = `ka-bot-msg ka-bot-msg-${who}`;
            el.textContent = text;   // never inject HTML from the question or the answer
            log.appendChild(el);
            log.scrollTop = log.scrollHeight;
            return el;
        };
        const addLink = (el, url, label) => {
            // Only same-site paths or http(s) links.
            if (!url || !/^(\/(?!\/)|https?:\/\/)/i.test(url)) return;
            const a = document.createElement("a");
            a.className = "ka-bot-link";
            a.href = url;
            a.textContent = `${label || "Open"} →`;
            el.appendChild(document.createElement("br"));
            el.appendChild(a);
        };

        const ask = async (question) => {
            question = (question || "").trim().slice(0, 300);
            if (!question || busy) return;
            busy = true;
            send.disabled = true;
            root.classList.add("has-asked");
            bubble("me", question);
            const typing = bubble("bot", "");
            typing.innerHTML = '<span class="ka-bot-typing"><i></i><i></i><i></i></span>';
            let reply;
            try {
                const [res] = await Promise.all([
                    fetch("/ka/bot/ask", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ jsonrpc: "2.0", method: "call", params: { question } }),
                    }).then((r) => r.json()),
                    new Promise((r) => setTimeout(r, 550)),   // short "typing" beat
                ]);
                reply = res && res.result;
            } catch {
                reply = null;
            }
            typing.textContent = reply && reply.answer
                ? reply.answer
                : "Sorry, I couldn't reach the server. Please try again, or use the contact page.";
            if (reply) addLink(typing, reply.link_url, reply.link_label);
            log.scrollTop = log.scrollHeight;
            busy = false;
            send.disabled = false;
            input.focus();
        };

        form.addEventListener("submit", (ev) => {
            ev.preventDefault();
            const q = input.value;
            input.value = "";
            ask(q);
        });
        root.querySelectorAll(".ka-bot-chip").forEach((chip) => {
            chip.addEventListener("click", () => ask(chip.dataset.q));
        });
    }

    const boot = () => {
        init();
        initBot();
    };
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", boot);
    } else {
        boot();
    }
})();
