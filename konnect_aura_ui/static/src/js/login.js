/* Konnect Aura login / sign-up / reset pages (Odoo 15): show-password toggle,
 * sphere parallax and the panel sweep when switching between the pages.
 * Plain script (no module system needed). */
(function () {
    "use strict";
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    function init() {
        const root = document.querySelector(".ka-auth");
        if (!root) return;

        // Arrival: the panel pulls back from covering the card to its own side.
        requestAnimationFrame(() => requestAnimationFrame(() => root.classList.add("is-ready")));

        // Show / hide password
        root.querySelectorAll("[data-ka-show]").forEach((btn) => {
            const input = btn.parentElement.querySelector("input[type='password'], input[data-ka-pw]");
            if (!input) return;
            input.setAttribute("data-ka-pw", "");
            btn.addEventListener("click", () => {
                const show = input.type === "password";
                input.type = show ? "text" : "password";
                btn.textContent = show ? "Hide" : "Show";
                input.focus();
            });
        });

        // Leaving for another auth page: the panel sweeps over the card first.
        root.querySelectorAll("a[data-ka-swap]").forEach((link) => {
            link.addEventListener("click", (ev) => {
                if (reduceMotion || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.button !== 0) return;
                ev.preventDefault();
                root.classList.add("is-leaving");
                setTimeout(() => { window.location.href = link.href; }, 620);
            });
        });
        // Coming back with the browser's back button: show the page again.
        window.addEventListener("pageshow", (ev) => { if (ev.persisted) root.classList.remove("is-leaving"); });

        // Spheres drift with the mouse at different depths.
        if (!reduceMotion && window.matchMedia("(pointer: fine)").matches) {
            const card = root.querySelector(".ka-auth-card");
            root.addEventListener("pointermove", (ev) => {
                const r = card.getBoundingClientRect();
                card.style.setProperty("--ka-mx", ((ev.clientX - r.left) / r.width - 0.5).toFixed(3));
                card.style.setProperty("--ka-my", ((ev.clientY - r.top) / r.height - 0.5).toFixed(3));
            });
        }
    }

    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
    else init();
})();
