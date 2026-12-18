/** @odoo-module **/
/** The home page of Theme Pro (Odoo 15): a greeting and every app, with a search to find one. */
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

import { AppIcon, isSpecialClick, menuHref, normalize } from "../shell/app_icon";

const { Component, hooks, tags } = owl;
const { useState, useRef } = hooks;
const { xml } = tags;

export class ProHome extends Component {
    setup() {
        this.menuService = useService("menu");
        this.user = useService("user");
        this.state = useState({ query: "" });
        this.searchRef = useRef("search");
    }
    mounted() {
        if (this.searchRef.el) {
            this.searchRef.el.focus();
        }
    }
    get greeting() {
        const hour = new Date().getHours();
        const name = (this.user.name || "").split(" ")[0];
        if (hour < 12) {
            return `Good morning, ${name}`;
        }
        if (hour < 18) {
            return `Good afternoon, ${name}`;
        }
        return `Good evening, ${name}`;
    }
    get today() {
        const lang = (this.user.lang || (this.user.context && this.user.context.lang) || "").replace("_", "-");
        try {
            return new Date().toLocaleDateString(lang || undefined, {
                weekday: "long", day: "numeric", month: "long", year: "numeric",
            });
        } catch (e) {
            return new Date().toDateString();
        }
    }
    get apps() {
        const needle = normalize(this.state.query.trim());
        const apps = this.menuService.getApps();
        return needle ? apps.filter((app) => normalize(app.name).includes(needle)) : apps;
    }
    href(app) {
        return menuHref(app);
    }
    onAppClick(ev) {
        if (isSpecialClick(ev)) {
            return;
        }
        ev.preventDefault();
        const app = this.menuService.getMenu(Number(ev.currentTarget.dataset.id));
        if (app) {
            this.menuService.selectMenu(app);
        }
    }
    onSearchKeydown(ev) {
        if (ev.key === "Escape") {
            this.state.query = "";
        } else if (ev.key === "Enter" && this.apps.length) {
            this.menuService.selectMenu(this.apps[0]);
        }
    }
}
ProHome.template = xml`
<div class="o_action o_pro_home">
    <div class="o_pro_home_inner">
        <header class="o_pro_home_head">
            <div>
                <p class="o_pro_home_date" t-esc="today"/>
                <h1 class="o_pro_home_greeting" t-esc="greeting"/>
            </div>
            <label class="o_pro_home_search">
                <i class="fa fa-search"/>
                <input type="text" t-ref="search" placeholder="Search apps" t-model="state.query"
                       t-on-keydown="onSearchKeydown"/>
            </label>
        </header>
        <section class="o_pro_home_section">
            <h2 class="o_pro_home_section_title">Apps</h2>
            <div class="o_pro_home_grid">
                <t t-foreach="apps" t-as="app" t-key="app.id">
                    <a class="o_pro_home_app" t-att-href="href(app)" t-att-data-id="app.id"
                       t-att-data-menu-xmlid="app.xmlid" draggable="false" t-on-click="onAppClick">
                        <span class="o_pro_home_app_plate"><AppIcon app="app"/></span>
                        <span class="o_pro_home_app_name" t-esc="app.name"/>
                    </a>
                </t>
            </div>
            <p t-if="!apps.length" class="o_pro_home_empty">No app matches</p>
        </section>
    </div>
</div>`;
ProHome.components = { AppIcon };

registry.category("actions").add("om_theme_pro.home", ProHome);
