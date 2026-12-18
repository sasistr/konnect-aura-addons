/* Konnect Aura backend (Odoo 15).
 *  - App launcher: puts each app's icon above its name.
 *  - Browser tab title: "Konnect Aura" instead of "Odoo".
 * Plain script, no template changes and no module imports: if Odoo's markup is different,
 * it simply does nothing, so it can never stop the web client from loading. */
(function () {
    "use strict";

    const BRAND = "Konnect Aura";

    // ---------------------------------------------------------------- tab title
    function fixTitle() {
        const t = document.title;
        if (t && /\bOdoo\b/.test(t)) {
            const next = t.replace(/\bOdoo\b/g, BRAND);
            if (next !== t) document.title = next;
        }
    }

    // ---------------------------------------------------------------- app icons
    // /web/webclient/load_menus returns every menu with its icon (webIconData, base64) and the
    // icon path (webIcon, "module,path"). The last part of the URL only defeats caching.
    let menus = null, loading = null;
    function loadMenus() {
        if (!loading) {
            loading = fetch("/web/webclient/load_menus/ka" + Date.now(), { credentials: "same-origin" })
                .then((r) => (r.ok ? r.json() : {}))
                .catch(() => ({}))
                .then((data) => {
                    menus = { byId: {}, byXmlid: {}, byName: {} };
                    Object.values(data || {}).forEach((m) => {
                        if (!m || typeof m !== "object" || !m.id || m.id === "root") return;
                        menus.byId[String(m.id)] = m;
                        if (m.xmlid) menus.byXmlid[m.xmlid] = m;
                        // only top-level apps by name, as a last resort
                        if (m.appID === m.id && m.name) menus.byName[m.name.trim().toLowerCase()] = m;
                    });
                    return menus;
                });
        }
        return loading;
    }
    function iconSrc(m) {
        const data = m.webIconData;
        if (data && typeof data === "string") {
            if (data.startsWith("data:")) return data;
            const svg = data.startsWith("PHN") || data.startsWith("PD94");
            return (svg ? "data:image/svg+xml;base64," : "data:image/png;base64,") + data;
        }
        if (m.webIcon && typeof m.webIcon === "string") {
            const parts = m.webIcon.split(",");
            if (parts.length === 2 && /\.(png|svg|jpe?g)$/i.test(parts[1])) return `/${parts[0]}/${parts[1]}`;
        }
        return null;
    }
    function findMenu(a) {
        const href = a.getAttribute("href") || "";
        const id = (href.match(/menu_id=(\d+)/) || [])[1] || a.dataset.menuId || a.dataset.section;
        if (id && menus.byId[id]) return menus.byId[id];
        const xmlid = a.dataset.menuXmlid || a.dataset.menu;
        if (xmlid && menus.byXmlid[xmlid]) return menus.byXmlid[xmlid];
        return menus.byName[(a.textContent || "").trim().toLowerCase()] || null;
    }
    function decorate(menuEl) {
        const items = menuEl.querySelectorAll("a, .dropdown-item");
        if (!items.length) return;
        if (menuEl.getClientRects().length) menuEl.classList.add("ka_launcher");
        loadMenus().then(() => {
            items.forEach((a) => {
                if (a.classList.contains("ka_app") || a.querySelector(".ka_app_icon")) return;
                const label = (a.textContent || "").trim();
                if (!label) return;
                const m = findMenu(a);
                const icon = document.createElement("span");
                icon.className = "ka_app_icon";
                const src = m && iconSrc(m);
                if (src) {
                    const img = document.createElement("img");
                    img.alt = "";
                    img.src = src;
                    img.onerror = () => { img.remove(); icon.innerHTML = '<i class="fa fa-cube"/>'; };
                    icon.appendChild(img);
                } else {
                    icon.innerHTML = '<i class="fa fa-cube"></i>';
                }
                // Only add the icon in front: the name stays the text node Odoo rendered, so Odoo can
                // keep updating (or removing) its own nodes without tripping over ours.
                a.insertBefore(icon, a.firstChild);
                a.classList.add("o_app", "ka_app");
            });
        });
    }
    function scan(root) {
        const scope = root && root.querySelectorAll ? root : document;
        scope.querySelectorAll(".o_navbar_apps_menu .dropdown-menu, .o_navbar_apps_menu .o-dropdown--menu").forEach(decorate);
        if (scope !== document && scope.matches && scope.matches(".o_navbar_apps_menu .dropdown-menu, .o_navbar_apps_menu .o-dropdown--menu")) decorate(scope);
    }

    function start() {
        fixTitle();
        const titleEl = document.querySelector("title");
        if (titleEl) new MutationObserver(fixTitle).observe(titleEl, { childList: true, characterData: true, subtree: true });
        new MutationObserver((records) => {
            for (const r of records) {
                r.addedNodes.forEach((n) => { if (n.nodeType === 1 && n.closest && (n.closest(".o_navbar_apps_menu") || n.querySelector(".o_navbar_apps_menu"))) scan(n.closest(".o_navbar_apps_menu") || n); });
            }
        }).observe(document.body, { childList: true, subtree: true });
        scan(document);
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
    else start();
})();
