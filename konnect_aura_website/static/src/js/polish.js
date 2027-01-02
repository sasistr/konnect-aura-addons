/* Polish layer: the headline numbers count up when they come into view. */
(function () {
    "use strict";
    const start = () => {
        if (document.body.classList.contains("editor_enable") || !("IntersectionObserver" in window)) return;
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
        const numbers = [...document.querySelectorAll(".ka-page .ka-phero-stats *")]
            .filter((el) => !el.children.length && /^\d+\+?$/.test(el.textContent.trim()));
        const io = new IntersectionObserver((entries) => {
            entries.filter((e) => e.isIntersecting).forEach(({ target }) => {
                io.unobserve(target);
                const text = target.textContent.trim();
                const end = parseInt(text, 10);
                const t0 = performance.now();
                const step = (t) => {
                    const p = Math.min((t - t0) / 1400, 1);
                    target.textContent = p < 1 ? Math.round(end * p * (2 - p)) : text;
                    if (p < 1) requestAnimationFrame(step);
                };
                requestAnimationFrame(step);
            });
        });
        numbers.forEach((el) => io.observe(el));
    };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
    else start();
})();
