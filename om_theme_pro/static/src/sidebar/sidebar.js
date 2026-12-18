/** @odoo-module **/
/**
 * The sidebar of Theme Pro (Odoo 15): a rail with every app down the left, and beside it a panel
 * with the menus of the app that is open.
 *
 * Everything it shows comes from the menu service, which already holds the apps, their icons and
 * their whole menu tree. It is added as a main component of the web client, so no Odoo template
 * is changed; the page is moved aside for it by the shell styles.
 */
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { session } from "@web/session";

import { AppIcon, HOME_ACTION, isHomeShown, isSpecialClick, menuHref, normalize } from "../shell/app_icon";

const { Component, hooks, tags } = owl;
const { useState, useExternalListener } = hooks;
const { xml } = tags;

const COLLAPSED_KEY = "om_theme_pro.panel_collapsed";
const WIDTH_KEY = "om_theme_pro.panel_width";
const PANEL_WIDTH = { default: 236, min: 190, max: 400 };
const SMALL_SCREEN = 768; // below this, phones and small tablets keep Odoo's own menu

function storageGet(key) {
    try {
        return browser.localStorage.getItem(key);
    } catch (e) {
        return null;
    }
}
function storageSet(key, value) {
    try {
        if (value === null) {
            browser.localStorage.removeItem(key);
        } else {
            browser.localStorage.setItem(key, value);
        }
    } catch (e) {
        // the storage is a convenience only
    }
}

/** One menu of the panel or the flyout: a folding group when it has children, else a link. */
class MenuNode extends Component {
    get hasChildren() {
        const children = this.props.menu.childrenTree;
        return !!(children && children.length);
    }
    get isFolded() {
        return !this.props.flyout && !this.props.filtering && !!this.props.folded[this.props.menu.id];
    }
    get isActive() {
        const menu = this.props.menu;
        return !!menu.actionID && menu.actionID === this.props.activeActionId;
    }
    get href() {
        return menuHref(this.props.menu);
    }
    onToggle() {
        this.trigger("pro-menu", { action: "fold", id: this.props.menu.id });
    }
    onLink(ev) {
        if (isSpecialClick(ev)) {
            return;
        }
        ev.preventDefault();
        this.trigger("pro-menu", { action: "open", id: this.props.menu.id });
    }
}
MenuNode.template = xml`
<li t-att-class="{'o_pro_menu_group': hasChildren, 'o_pro_folded': hasChildren and isFolded}">
    <t t-if="hasChildren">
        <button t-if="!props.flyout" type="button" class="o_pro_menu_group_title"
                t-att-data-menu-xmlid="props.menu.xmlid" t-on-click="onToggle">
            <span t-esc="props.menu.name"/>
            <i class="fa fa-angle-down o_pro_caret"/>
        </button>
        <div t-else="" class="o_pro_menu_group_title" t-esc="props.menu.name"/>
        <ul t-if="!isFolded" class="o_pro_menu_list">
            <t t-foreach="props.menu.childrenTree" t-as="child" t-key="child.id">
                <MenuNode menu="child" depth="props.depth + 1" folded="props.folded" filtering="props.filtering"
                          activeActionId="props.activeActionId" flyout="props.flyout"/>
            </t>
        </ul>
    </t>
    <a t-else="" class="o_pro_menu_link" t-att-href="href" t-att-data-menu-xmlid="props.menu.xmlid"
       t-att-class="{'o_pro_active': isActive, 'o_pro_nested': props.depth > 0}" draggable="false"
       t-on-click="onLink">
        <span t-esc="props.menu.name"/>
    </a>
</li>`;
MenuNode.components = { MenuNode };

export class ProSidebar extends Component {
    setup() {
        this.menuService = useService("menu");
        this.actionService = useService("action");
        this.orm = useService("orm");
        this.user = useService("user");
        this.notification = useService("notification");
        this.flyoutTimer = null;
        this.state = useState({
            collapsed: storageGet(COLLAPSED_KEY) === "1",
            filter: "",
            folded: {},
            pinned: Array.isArray(session.om_pro_pinned_apps) ? session.om_pro_pinned_apps.slice() : [],
            flyout: null, // { id, top } of the app whose menus float beside the folded rail
            panelWidth: Number(storageGet(WIDTH_KEY)) || PANEL_WIDTH.default,
            activeActionId: null,
            onHome: false,
            width: window.innerWidth,
        });
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => this.syncActive());
        useBus(this.env.bus, "MENUS:APP-CHANGED", () => {
            this.state.filter = "";
            this.syncActive();
            this.render();
        });
        useExternalListener(window, "resize", () => {
            this.state.width = window.innerWidth;
        });
    }

    mounted() {
        this.syncActive();
        this.syncBody();
    }
    patched() {
        this.syncBody();
    }
    willUnmount() {
        document.body.classList.remove("o_pro", "o_pro_with_panel", "o_pro_on_home");
    }

    // ------------------------------------------------------------------ state

    get visible() {
        return this.state.width >= SMALL_SCREEN;
    }
    appKey(app) {
        return app.xmlid || String(app.id);
    }
    get apps() {
        return this.menuService.getApps();
    }
    isPinned(app) {
        return this.state.pinned.includes(this.appKey(app));
    }
    /** The rail: the pinned apps in the order they were pinned, a divider, the others in Odoo's order. */
    get railItems() {
        const byKey = new Map(this.apps.map((app) => [this.appKey(app), app]));
        const pinned = this.state.pinned.map((key) => byKey.get(key)).filter(Boolean);
        const pinnedKeys = new Set(pinned.map((app) => this.appKey(app)));
        const items = pinned.map((app) => ({ key: "pin_" + app.id, app, pinned: true }));
        if (items.length) {
            items.push({ key: "divider", divider: true });
        }
        this.apps
            .filter((app) => !pinnedKeys.has(this.appKey(app)))
            .forEach((app) => items.push({ key: "app_" + app.id, app, pinned: false }));
        return items;
    }
    get currentApp() {
        if (this.state.onHome) {
            return null;
        }
        return this.menuService.getCurrentApp() || null;
    }
    get panelVisible() {
        return this.visible && !!this.currentApp && !this.state.collapsed;
    }
    /** The menus of the open app, filtered by the quick filter of the panel. */
    get sections() {
        const app = this.currentApp;
        if (!app) {
            return [];
        }
        const tree = this.menuService.getMenuAsTree(app.id).childrenTree || [];
        const needle = normalize(this.state.filter.trim());
        if (!needle) {
            return tree;
        }
        const keep = (menu) => {
            const children = (menu.childrenTree || []).map(keep).filter(Boolean);
            if (children.length) {
                return Object.assign({}, menu, { childrenTree: children });
            }
            return menu.actionID && normalize(menu.name).includes(needle)
                ? Object.assign({}, menu, { childrenTree: [] })
                : null;
        };
        return tree.map(keep).filter(Boolean);
    }
    get flyoutApp() {
        return this.state.flyout ? this.menuService.getMenu(this.state.flyout.id) : null;
    }
    get flyoutSections() {
        const app = this.flyoutApp;
        return app ? this.menuService.getMenuAsTree(app.id).childrenTree || [] : [];
    }
    get flyoutStyle() {
        const top = Math.max(8, Math.min((this.state.flyout && this.state.flyout.top) || 0, window.innerHeight - 360));
        return `top: ${top}px;`;
    }
    get homeHref() {
        return `/web#action=${HOME_ACTION}`;
    }
    href(menu) {
        return menuHref(menu);
    }

    /** The page is laid out around the sidebar: the body says how wide it is. */
    syncBody() {
        document.body.classList.toggle("o_pro", this.visible);
        document.body.classList.toggle("o_pro_with_panel", this.panelVisible);
        document.body.classList.toggle("o_pro_on_home", this.state.onHome);
        document.body.style.setProperty("--pro-panel-width", `${this.state.panelWidth}px`);
    }
    syncActive() {
        const controller = this.actionService.currentController;
        this.state.activeActionId = (controller && controller.action && controller.action.id) || null;
        this.state.onHome = isHomeShown(this.actionService);
    }

    // ------------------------------------------------------------------ actions

    appFromEvent(ev) {
        return this.menuService.getMenu(Number(ev.currentTarget.dataset.id));
    }
    onHomeClick(ev) {
        if (isSpecialClick(ev)) {
            return;
        }
        ev.preventDefault();
        this.actionService.doAction(HOME_ACTION, { clearBreadcrumbs: true });
    }
    onAppClick(ev) {
        if (isSpecialClick(ev)) {
            return;
        }
        ev.preventDefault();
        const app = this.appFromEvent(ev);
        if (!app) {
            return;
        }
        this.state.flyout = null;
        if (this.state.collapsed && this.currentApp && app.id === this.currentApp.id) {
            this.toggleCollapsed();
            return;
        }
        this.menuService.selectMenu(app);
    }
    onPanelTitleClick(ev) {
        if (isSpecialClick(ev)) {
            return;
        }
        ev.preventDefault();
        if (this.currentApp) {
            this.menuService.selectMenu(this.currentApp);
        }
    }
    onMenuEvent(ev) {
        const { action, id } = ev.detail || {};
        if (action === "fold") {
            this.state.folded[id] = !this.state.folded[id];
        } else if (action === "open") {
            this.state.flyout = null;
            const menu = this.menuService.getMenu(id);
            if (menu) {
                this.menuService.selectMenu(menu);
            }
        }
    }
    toggleCollapsed() {
        this.state.collapsed = !this.state.collapsed;
        storageSet(COLLAPSED_KEY, this.state.collapsed ? "1" : "0");
    }

    /** Right click on an app of the rail pins it at the top, or unpins it. */
    async onAppContext(ev) {
        ev.preventDefault();
        const app = this.appFromEvent(ev);
        if (!app) {
            return;
        }
        const key = this.appKey(app);
        const wasPinned = this.isPinned(app);
        const pinned = wasPinned ? this.state.pinned.filter((k) => k !== key) : this.state.pinned.concat([key]);
        this.state.pinned = pinned;
        session.om_pro_pinned_apps = pinned;
        this.notification.add(wasPinned ? `${app.name} unpinned` : `${app.name} pinned at the top`, { type: "info" });
        await this.orm.write("res.users", [this.user.userId], { om_pro_pinned_apps: JSON.stringify(pinned) });
    }

    // ------------------------------------------------------------------ flyout (panel folded)

    onRailEnter(ev) {
        if (this.panelVisible) {
            return;
        }
        const id = Number(ev.currentTarget.dataset.id);
        const top = ev.currentTarget.getBoundingClientRect().top;
        browser.clearTimeout(this.flyoutTimer);
        this.flyoutTimer = browser.setTimeout(() => {
            this.state.flyout = { id, top };
        }, this.state.flyout ? 0 : 150);
    }
    onRailLeave() {
        browser.clearTimeout(this.flyoutTimer);
        this.flyoutTimer = browser.setTimeout(() => {
            this.state.flyout = null;
        }, 250);
    }
    onFlyoutEnter() {
        browser.clearTimeout(this.flyoutTimer);
    }

    // ------------------------------------------------------------------ resizing the panel

    onResizeStart(ev) {
        ev.preventDefault();
        const startX = ev.clientX;
        const startWidth = this.state.panelWidth;
        document.body.classList.add("o_pro_resizing");
        const move = (moveEv) => {
            const width = Math.round(startWidth + moveEv.clientX - startX);
            this.state.panelWidth = Math.max(PANEL_WIDTH.min, Math.min(PANEL_WIDTH.max, width));
            document.body.style.setProperty("--pro-panel-width", `${this.state.panelWidth}px`);
        };
        const stop = () => {
            window.removeEventListener("pointermove", move);
            window.removeEventListener("pointerup", stop);
            document.body.classList.remove("o_pro_resizing");
            storageSet(WIDTH_KEY, String(this.state.panelWidth));
            // lists measure their columns again on a resize of the window
            window.dispatchEvent(new Event("resize"));
        };
        window.addEventListener("pointermove", move);
        window.addEventListener("pointerup", stop);
    }
    resetWidth() {
        this.state.panelWidth = PANEL_WIDTH.default;
        storageSet(WIDTH_KEY, null);
        document.body.style.setProperty("--pro-panel-width", `${PANEL_WIDTH.default}px`);
    }

    onFilterKeydown(ev) {
        if (ev.key === "Escape") {
            this.state.filter = "";
        } else if (ev.key === "Enter") {
            const first = this.firstLeaf(this.sections);
            if (first) {
                this.menuService.selectMenu(first);
            }
        }
    }
    firstLeaf(menus) {
        for (const menu of menus) {
            if (menu.childrenTree && menu.childrenTree.length) {
                const leaf = this.firstLeaf(menu.childrenTree);
                if (leaf) {
                    return leaf;
                }
            } else if (menu.actionID) {
                return menu;
            }
        }
        return null;
    }
}
ProSidebar.template = xml`
<aside class="o_pro_sidebar d-print-none" t-att-class="{'d-none': !visible}">
    <nav class="o_pro_rail" aria-label="Apps">
        <a class="o_pro_rail_home" t-att-href="homeHref" title="Home" data-tooltip="Home" data-tooltip-position="right"
           t-att-class="{'o_pro_active': !currentApp}" t-on-click="onHomeClick">
            <i class="fa fa-home"/>
        </a>
        <div class="o_pro_rail_apps">
            <t t-foreach="railItems" t-as="item" t-key="item.key">
                <span t-if="item.divider" class="o_pro_rail_divider"/>
                <a t-else="" class="o_pro_rail_app"
                   t-att-class="{'o_pro_active': currentApp and currentApp.id === item.app.id, 'o_pro_pinned': item.pinned}"
                   t-att-href="href(item.app)" t-att-data-id="item.app.id" t-att-data-menu-xmlid="item.app.xmlid"
                   t-att-data-tooltip="panelVisible ? item.app.name : ''" data-tooltip-position="right"
                   t-att-aria-label="item.app.name" draggable="false"
                   t-on-click="onAppClick" t-on-contextmenu="onAppContext"
                   t-on-mouseenter="onRailEnter" t-on-mouseleave="onRailLeave">
                    <AppIcon app="item.app"/>
                </a>
            </t>
        </div>
        <button t-if="currentApp" type="button" class="o_pro_rail_toggle"
                t-att-data-tooltip="state.collapsed ? 'Show menus' : 'Hide menus'" data-tooltip-position="right"
                t-on-click="toggleCollapsed">
            <i t-att-class="state.collapsed ? 'fa fa-angle-double-right' : 'fa fa-angle-double-left'"/>
        </button>
    </nav>

    <section t-if="panelVisible" class="o_pro_panel" aria-label="Menus">
        <div class="o_pro_panel_head">
            <AppIcon app="currentApp"/>
            <a class="o_pro_panel_title" t-att-href="href(currentApp)" t-esc="currentApp.name" t-on-click="onPanelTitleClick"/>
        </div>
        <label class="o_pro_panel_filter">
            <i class="fa fa-search"/>
            <input type="text" placeholder="Filter menus" t-model="state.filter" t-on-keydown="onFilterKeydown"/>
        </label>
        <ul class="o_pro_menu_list o_pro_menu_root" t-on-pro-menu="onMenuEvent">
            <t t-foreach="sections" t-as="menu" t-key="menu.id">
                <MenuNode menu="menu" depth="0" folded="state.folded" filtering="!!state.filter"
                          activeActionId="state.activeActionId" flyout="false"/>
            </t>
        </ul>
        <p t-if="!sections.length" class="o_pro_panel_empty">No menu matches</p>
        <div class="o_pro_panel_resizer" title="Drag to resize, double click to reset"
             t-on-pointerdown="onResizeStart" t-on-dblclick="resetWidth"/>
    </section>

    <section t-if="state.flyout and flyoutApp and !panelVisible" class="o_pro_flyout" t-att-style="flyoutStyle"
             t-on-mouseenter="onFlyoutEnter" t-on-mouseleave="onRailLeave">
        <div class="o_pro_flyout_head" t-esc="flyoutApp.name"/>
        <ul class="o_pro_menu_list" t-on-pro-menu="onMenuEvent">
            <t t-foreach="flyoutSections" t-as="menu" t-key="menu.id">
                <MenuNode menu="menu" depth="0" folded="state.folded" filtering="false"
                          activeActionId="state.activeActionId" flyout="true"/>
            </t>
        </ul>
    </section>
</aside>`;
ProSidebar.components = { AppIcon, MenuNode };

registry.category("main_components").add("om_theme_pro.Sidebar", { Component: ProSidebar });
