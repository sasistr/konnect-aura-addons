/** @odoo-module **/
/* Shared pieces of Theme Pro (Odoo 15): the app icon component and small helpers. */

const { Component, tags } = owl;
const { xml } = tags;

export const HOME_TAG = "om_theme_pro.home";
export const HOME_ACTION = "om_theme_pro.action_home";

/** Lower case, without accents: for the filters of the sidebar and the home page. */
export function normalize(text) {
    return String(text || "")
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase();
}

/** A real link to a menu, so Ctrl, Cmd, Shift and middle click open it in a new tab. */
export function menuHref(menu) {
    return menu && menu.actionID ? `/web#menu_id=${menu.id}&action=${menu.actionID}` : "/web";
}

/** True when the click should be left to the browser (new tab, new window). */
export function isSpecialClick(ev) {
    return ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.button !== 0;
}

/** Whether the home page of the theme is the page shown. */
export function isHomeShown(actionService) {
    const controller = actionService.currentController;
    return !!(controller && controller.action && controller.action.tag === HOME_TAG);
}

/**
 * The icon of an app. Odoo 15 sends the picture as raw base64 (webIconData); apps without a
 * picture have a font icon in webIcon ("fa fa-xxx,color,background"), else the first letter.
 */
export function iconOf(app) {
    const data = app && app.webIconData;
    if (data && typeof data === "string") {
        if (data.startsWith("data:")) {
            return { type: "img", src: data };
        }
        const svg = data.startsWith("PHN") || data.startsWith("PD94");
        return { type: "img", src: (svg ? "data:image/svg+xml;base64," : "data:image/png;base64,") + data };
    }
    const webIcon = app && typeof app.webIcon === "string" ? app.webIcon : "";
    const [cls, color] = webIcon.split(",");
    if (cls && /^fa[\s-]/.test(cls.trim())) {
        const iconClass = cls.trim().startsWith("fa ") ? cls.trim() : `fa ${cls.trim()}`;
        return { type: "font", cls: iconClass, style: color ? `color: ${color}` : "" };
    }
    return { type: "letter", letter: ((app && app.name) || "?").slice(0, 1) };
}

export class AppIcon extends Component {
    get icon() {
        return iconOf(this.props.app);
    }
}
AppIcon.template = xml`
<span class="o_pro_icon_slot">
    <img t-if="icon.type === 'img'" class="o_pro_app_icon" t-att-src="icon.src" alt="" draggable="false"/>
    <span t-elif="icon.type === 'font'" class="o_pro_app_icon o_pro_app_icon_font" t-att-style="icon.style">
        <i t-att-class="icon.cls"/>
    </span>
    <span t-else="" class="o_pro_app_icon o_pro_app_icon_letter" t-esc="icon.letter"/>
</span>`;
