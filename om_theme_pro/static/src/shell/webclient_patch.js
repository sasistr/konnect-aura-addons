/** @odoo-module **/
/** Theme Pro (Odoo 15): the home page of the theme opens instead of the first app. */
import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";

import { HOME_ACTION } from "./app_icon";

patch(WebClient.prototype, "om_theme_pro.WebClient", {
    _loadDefaultApp() {
        return this.actionService.doAction(HOME_ACTION, { clearBreadcrumbs: true });
    },
});
