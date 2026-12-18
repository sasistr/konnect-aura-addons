/* Chatter position (Odoo 15).
 *
 * Odoo 15 Community always renders the chatter below the form: the chatter container
 * (.o_FormRenderer_chatterContainer) is the last child of the form (.o_form_view).
 * "Automatic" and "Below the form" therefore keep Odoo's layout. "Beside the form" marks the
 * html element, and every form that has a chatter, so the stylesheet can lay the form and the
 * chatter out side by side from a large screen (992 pixels) up. Forms in dialogs are left alone.
 *
 * Plain script with no module imports: it cannot stop the web client from loading. */
(function () {
    "use strict";

    const info = (window.odoo && odoo.__session_info__) || {};
    const position = info.om_chatter_position || "auto";
    if (position !== "side") {
        return;
    }
    document.documentElement.classList.add("o_om_chatter_beside_mode");

    function mark(root) {
        const scope = root && root.querySelectorAll ? root : document;
        const forms = [];
        if (scope.matches && scope.matches(".o_form_view")) forms.push(scope);
        scope.querySelectorAll(".o_form_view").forEach((f) => forms.push(f));
        forms.forEach((form) => {
            const hasChatter = !!form.querySelector(":scope > .o_FormRenderer_chatterContainer");
            const inDialog = !!form.closest(".modal");
            form.classList.toggle("o_om_chatter_beside", hasChatter && !inDialog);
        });
    }

    function start() {
        mark(document);
        new MutationObserver((records) => {
            for (const r of records) {
                r.addedNodes.forEach((n) => {
                    if (n.nodeType !== 1) return;
                    const form = n.closest ? n.closest(".o_form_view") : null;
                    mark(form || n);
                });
            }
        }).observe(document.body, { childList: true, subtree: true });
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
    else start();
})();
