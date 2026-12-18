/** @odoo-module ignore **/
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

            const horizon = mode === "cta" ? h * 0.66 : mobile ? h * 0.7 : h * (mode === "small" ? 0.66 : 0.64);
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
        initRail(page);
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
