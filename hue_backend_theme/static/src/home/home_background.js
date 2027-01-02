/*
 * Konnect Aura: the home screen (the full-screen app menu) of the Hue theme.
 *
 *  - Optional animated background (Settings > Hue Backend Theme > Animated home background):
 *    a light, calm sky with soft blue and orange smoke that the mouse stirs (no moving smoke). Unticked, the app menu keeps the normal Hue background.
 *  - App icons in the Odoo 20 style, with or without the background.
 *
 * A plain script, on purpose: it changes no OWL template. It waits for the menu
 * (.fullscreen-menu) to open and stops everything when the menu closes. Visitors who prefer
 * less motion get no animation. If anything fails, the menu works as before.
 */
(function () {
    "use strict";

    const reduceMotion = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    const sessionInfo = (window.odoo && window.odoo.__session_info__) || {};
    const animated = sessionInfo.hue_animated_home !== false;
    const finePointer = !!(window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches);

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
            el.style.setProperty("--hue-rx", `${((0.5 - py) * 8).toFixed(2)}deg`);
            el.style.setProperty("--hue-ry", `${((px - 0.5) * 8).toFixed(2)}deg`);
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

    // ------------------------------------------------------------------ modern app icons
    // The app icons of Odoo 20 (LGPL-3, from Odoo Community), recoloured to the
    // Konnect Aura logo colours in img/apps_brand/<module>.svg (originals in img/apps).
    // Each app's icon module comes from its menu's web_icon ("crm,static/description/icon.png");
    // apps without a bundled icon (custom modules) keep their own picture.
    const ICON_DIR = "/hue_backend_theme/static/src/img/apps_brand/";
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
        if (menu && !current && animated) open(menu);
        if (menu) modernizeIcons(menu);
    }

    let queued = false;
    function schedule() {
        if (queued) return;
        queued = true;
        requestAnimationFrame(() => { queued = false; sync(); });
    }

    function boot() {
        if (animated) document.documentElement.classList.add("hue_animated_home");
        if (document.body.classList.contains("o_web_client")) loadMenus();
        new MutationObserver(schedule).observe(document.body, {
            subtree: true, childList: true, attributes: true, attributeFilter: ["class"],
        });
        sync();
    }
    if (document.body) boot(); else document.addEventListener("DOMContentLoaded", boot);
})();
