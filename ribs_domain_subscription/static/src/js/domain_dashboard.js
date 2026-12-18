/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { loadBundle, loadCSS } from "@web/core/assets";
import { download } from "@web/core/network/download";
import { Component, onMounted, onPatched, onWillStart, onWillUnmount, proxy, signal } from "@odoo/owl";

/* Theme palettes — same as the Al-Shafar Property Dashboard
 * (Purple / Ocean / Light / Dark / Comet). */
const THEMES = {
    // Odoo 20 default backend colours: brand #71639e + Odoo chart palette
    odoo: {
        cssClass: "ddb-theme-odoo", isDark: false,
        palette: ["#4EA7F2", "#43C5B1", "#EA6175", "#F4A261", "#8481DD", "#FFBC2C", "#3188E6", "#00A78D", "#CE4257", "#F48935", "#5752D1", "#FFD86D", "#A4A8B6"],
        textTick: "#6b7280", gridColor: "rgba(17,24,39,0.06)", legendColor: "#374151",
        tooltipBg: "rgba(55,65,81,0.96)", tooltipTitle: "#fff", tooltipBody: "rgba(255,255,255,0.85)",
        tooltipBorder: "rgba(113,99,158,0.3)", doughnutBorder: "#ffffff",
        line: "#71639e", fill: ["rgba(113,99,158,0.20)", "rgba(113,99,158,0.0)"], pointBg: "#fff",
    },
    purple: {
        cssClass: "ddb-theme-purple", isDark: false,
        palette: ["#7C3AED", "#06B6D4", "#F59E0B", "#EF4444", "#10B981", "#EC4899", "#8B5CF6", "#14B8A6", "#F97316", "#6366F1", "#84CC16", "#0EA5E9", "#D946EF"],
        textTick: "#8886a0", gridColor: "rgba(124,58,237,0.06)", legendColor: "#2d2b3d",
        tooltipBg: "rgba(45,43,61,0.95)", tooltipTitle: "#fff", tooltipBody: "rgba(255,255,255,0.8)",
        tooltipBorder: "rgba(124,58,237,0.3)", doughnutBorder: "rgba(255,255,255,0.85)",
        line: "#7C3AED", fill: ["rgba(124,58,237,0.22)", "rgba(124,58,237,0.0)"], pointBg: "#fff",
    },
    ocean: {
        cssClass: "ddb-theme-ocean", isDark: false,
        palette: ["#0097A7", "#E91E63", "#5C6BC0", "#43A047", "#EF6C00", "#00ACC1", "#AB47BC", "#00897B", "#F4511E", "#0288D1", "#7CB342", "#8E24AA", "#FDD835"],
        textTick: "#6b8fa0", gridColor: "rgba(0,151,167,0.06)", legendColor: "#1a3c4d",
        tooltipBg: "rgba(26,60,77,0.95)", tooltipTitle: "#fff", tooltipBody: "rgba(255,255,255,0.8)",
        tooltipBorder: "rgba(0,151,167,0.3)", doughnutBorder: "rgba(255,255,255,0.85)",
        line: "#0097A7", fill: ["rgba(0,151,167,0.22)", "rgba(0,151,167,0.0)"], pointBg: "#fff",
    },
    light: {
        cssClass: "", isDark: false,
        palette: ["#66BB6A", "#42A5F5", "#AB47BC", "#EF5350", "#FFA726", "#26A69A", "#5C6BC0", "#EC407A", "#8D6E63", "#78909C", "#D4E157", "#29B6F6", "#FF7043"],
        textTick: "#8e8ea0", gridColor: "rgba(102,187,106,0.08)", legendColor: "#37374a",
        tooltipBg: "rgba(55,55,74,0.95)", tooltipTitle: "#fff", tooltipBody: "rgba(255,255,255,0.8)",
        tooltipBorder: "rgba(102,187,106,0.3)", doughnutBorder: "rgba(255,255,255,0.8)",
        line: "#66BB6A", fill: ["rgba(102,187,106,0.25)", "rgba(102,187,106,0.0)"], pointBg: "#fff",
    },
    dark: {
        cssClass: "ddb-theme-dark", isDark: true,
        palette: ["#38bdf8", "#fb7185", "#a78bfa", "#34d399", "#fbbf24", "#f472b6", "#22d3ee", "#a3e635", "#fb923c", "#818cf8", "#facc15", "#2dd4bf", "#e879f9"],
        textTick: "#525880", gridColor: "rgba(255,255,255,0.04)", legendColor: "#b0b5d0",
        tooltipBg: "rgba(5,7,12,0.96)", tooltipTitle: "#edf0f7", tooltipBody: "rgba(237,240,247,0.65)",
        tooltipBorder: "rgba(56,189,248,0.12)", doughnutBorder: "rgba(10,12,18,0.95)",
        line: "#38bdf8", fill: ["rgba(56,189,248,0.28)", "rgba(56,189,248,0.0)"], pointBg: "#11141e",
    },
    comet: {
        cssClass: "ddb-theme-comet", isDark: true,
        palette: ["#D4AF37", "#FFD700", "#FFE066", "#ff6464", "#34d399", "#A0CFFF", "#c08fff", "#ffb450", "#a78bfa", "#fbbf24", "#5eead4", "#f9a8d4", "#93c5fd"],
        textTick: "rgba(255,255,255,0.5)", gridColor: "rgba(255,255,255,0.04)", legendColor: "rgba(255,255,255,0.6)",
        tooltipBg: "rgba(10,14,46,0.95)", tooltipTitle: "#D4AF37", tooltipBody: "rgba(255,255,255,0.8)",
        tooltipBorder: "rgba(212,175,55,0.3)", doughnutBorder: "rgba(10,14,46,0.95)",
        line: "#D4AF37", fill: ["rgba(212,175,55,0.25)", "rgba(212,175,55,0.0)"], pointBg: "#0a0e2e",
    },
};

const EMPTY_SEL = {
    partner_id: false, registrar_id: false, hosting_provider_id: false, service_type: false,
    record_status: false, payment_status: false, domain_type: false, year: false, month: false,
};
const INT_FILTERS = ["partner_id", "registrar_id", "hosting_provider_id"];

export class DomainDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.root = signal.ref();
        this.charts = {};

        let saved = "odoo";
        try { saved = localStorage.getItem("domain_dashboard_theme_v2") || "odoo"; } catch (e) {}
        if (!THEMES[saved]) saved = "odoo";

        this.state = proxy({
            loading: true,
            error: false,
            theme: saved,
            data: { sections: [], chart_rows: [], upcoming: [], attention: [], risks: [], invoices: [] },
            anim: {},
            filters: {
                customers: [], registrars: [], hosting: [], services: [], record_status: [],
                payment_status: [], domain_types: [], years: [], months: [],
            },
            sel: Object.assign({}, EMPTY_SEL),
            currency: "",
            renderToken: 0,
            exporting: false, // key of the box currently being exported
        });
        this._paintedToken = -1;

        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");
            try { await loadCSS("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap"); } catch (e) {}
            try {
                const f = await this.orm.call("subscription.domain.dashboard", "get_filter_data", []);
                this.state.filters = f;
                this.state.currency = f.currency_symbol || "";
            } catch (e) {
                this.state.error = (e && e.data && e.data.message) || (e && e.message) || String(e);
            }
            await this.load();
        });

        onMounted(() => { this.applyTheme(); this.paintCharts(); this._bindTilt(); });
        // charts are rebuilt after OWL has patched the DOM
        onPatched(() => { this.applyTheme(); this.paintCharts(); });
        onWillUnmount(() => {
            this.destroyCharts();
            this._unbindTilt();
            if (this._kpiRaf) cancelAnimationFrame(this._kpiRaf);
        });
    }

    // ------------------------------------------------------------------ 3D tilt
    _bindTilt() {
        if (!this.root()) return;
        if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
        this._tiltCard = null;
        this._tiltMove = (ev) => {
            const card = ev.target.closest && ev.target.closest(".ddb-kpi-card, .ddb-chart-card");
            if (this._tiltCard && this._tiltCard !== card) this._resetTilt(this._tiltCard);
            this._tiltCard = card || null;
            if (!card) return;
            const r = card.getBoundingClientRect();
            const px = (ev.clientX - r.left) / r.width;
            const py = (ev.clientY - r.top) / r.height;
            const strength = card.classList.contains("ddb-chart-card") ? 4 : 10;
            const rx = (0.5 - py) * strength;
            const ry = (px - 0.5) * strength;
            card.style.setProperty("--glare-x", `${(px * 100).toFixed(1)}%`);
            card.style.setProperty("--glare-y", `${(py * 100).toFixed(1)}%`);
            card.style.transform = `perspective(1000px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) translateY(-6px) translateZ(6px)`;
            card.classList.add("ddb-tilt-active");
        };
        this._tiltLeave = () => { if (this._tiltCard) { this._resetTilt(this._tiltCard); this._tiltCard = null; } };
        this.root().addEventListener("pointermove", this._tiltMove);
        this.root().addEventListener("pointerleave", this._tiltLeave);
    }

    _resetTilt(card) {
        card.classList.remove("ddb-tilt-active");
        card.style.transform = "";
        card.style.removeProperty("--glare-x");
        card.style.removeProperty("--glare-y");
    }

    _unbindTilt() {
        if (!this.root()) return;
        if (this._tiltMove) this.root().removeEventListener("pointermove", this._tiltMove);
        if (this._tiltLeave) this.root().removeEventListener("pointerleave", this._tiltLeave);
    }

    // ------------------------------------------------------------------ KPI count-up
    _animateKpis() {
        if (this._kpiRaf) cancelAnimationFrame(this._kpiRaf);
        const to = {};
        for (const sec of this.state.data.sections || []) {
            for (const t of sec.tiles) to[t.key] = Number(t.value) || 0;
        }
        const from = {};
        Object.keys(to).forEach((k) => { from[k] = Number(this.state.anim[k]) || 0; });
        const duration = 700;
        const ease = (t) => 1 - Math.pow(1 - t, 3);
        let startTs = null;
        const step = (ts) => {
            if (startTs === null) startTs = ts;
            const t = Math.min(1, (ts - startTs) / duration);
            const e = ease(t);
            Object.keys(to).forEach((k) => { this.state.anim[k] = from[k] + (to[k] - from[k]) * e; });
            if (t < 1) this._kpiRaf = requestAnimationFrame(step);
        };
        this._kpiRaf = requestAnimationFrame(step);
    }

    // ------------------------------------------------------------------ data
    async load() {
        this.state.loading = true;
        this.state.error = false;
        try {
            const d = await this.orm.call("subscription.domain.dashboard", "get_dashboard_data", [], {
                filters: Object.assign({}, this.state.sel),
            });
            this.state.data = d;
            this.state.currency = d.currency_symbol || this.state.currency;
            this._animateKpis();
        } catch (e) {
            this.state.error = (e && e.data && e.data.message) || (e && e.message) || String(e);
            this.state.data = { sections: [], chart_rows: [], upcoming: [], attention: [], risks: [], invoices: [] };
        }
        this.state.renderToken++;
        this.state.loading = false;
    }

    refresh() { return this.load(); }

    onFilter(key, ev) {
        let v = ev.target.value;
        if (INT_FILTERS.includes(key)) v = v ? parseInt(v, 10) : false;
        this.state.sel[key] = v === "" ? false : v;
        if (key === "year" && !v) this.state.sel.month = false;
        this.refresh();
    }

    resetFilters() {
        this.state.sel = Object.assign({}, EMPTY_SEL);
        this.refresh();
    }

    isSel(key, v) { return String(this.state.sel[key]) === String(v); }

    // ------------------------------------------------------------------ theme
    switchTheme(theme) {
        if (theme === this.state.theme) return;
        this.state.theme = theme;
        try { localStorage.setItem("domain_dashboard_theme_v2", theme); } catch (e) {}
        this.state.renderToken++;
    }

    applyTheme() {
        const el = this.root();
        if (!el) return;
        el.classList.remove("ddb-theme-odoo", "ddb-theme-dark", "ddb-theme-purple", "ddb-theme-ocean", "ddb-theme-comet");
        const cls = THEMES[this.state.theme].cssClass;
        if (cls) el.classList.add(cls);
    }

    C() { return THEMES[this.state.theme]; }

    // ------------------------------------------------------------------ format
    fmt(v) {
        if (v === undefined || v === null || isNaN(v)) return "0";
        const n = Math.abs(parseFloat(v));
        return (v < 0 ? "-" : "") + n.toLocaleString(undefined, { maximumFractionDigits: 0 });
    }
    money(v) { return `${this.state.currency} ${this.fmt(v)}`; }
    tileValue(t) {
        const v = this.state.anim[t.key];
        return t.money ? this.money(v) : this.fmt(v);
    }
    gridClass(sec) { return `ddb-kpi-grid ddb-kpi-grid-${sec.cols || 4}`; }

    // ------------------------------------------------------------------ click-through
    openModel(model, domain, name) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: name || "Records",
            res_model: model,
            domain: domain || [],
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }
    openRecord(model, id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }
    onTile(t) { this.openModel(t.model, t.domain, t.label); }

    // ------------------------------------------------------------------ export (Excel)
    async _export(key, model, domains, title) {
        if (this.state.exporting) return;
        this.state.exporting = key;
        try {
            await download({
                url: "/ribs_domain_subscription/dashboard/export",
                data: { model, domains: JSON.stringify(domains || [[]]), title: title || "Export" },
            });
        } catch (e) {
            const msg = (e && e.data && e.data.message) || (e && e.message) || String(e);
            this.notification.add(`Export failed: ${msg}`, { type: "danger" });
        } finally {
            this.state.exporting = false;
        }
    }
    isExporting(key) { return this.state.exporting === key; }
    exportTile(t) { return this._export(`tile:${t.key}`, t.model, [t.domain], t.label); }
    // a chart exports the records of all its segments
    exportChart(ch) { return this._export(`chart:${ch.id}`, ch.model, ch.domains, ch.title); }
    exportTable(key, model, title) {
        const doms = (this.state.data.table_domains || {})[key] || [];
        return this._export(`table:${key}`, model, [doms], title);
    }
    exportAll() {
        return this._export("all", "subscription.domain", [this.state.data.base_domain || []], "Domain Register");
    }
    openDomains(domain, name) { this.openModel("subscription.domain", domain, name); }

    // ------------------------------------------------------------------ charts
    destroyCharts() {
        Object.values(this.charts).forEach((c) => { try { c.destroy(); } catch (e) {} });
        this.charts = {};
    }

    paintCharts() {
        if (this.state.loading) return;
        if (this._paintedToken === this.state.renderToken) return;
        this._paintedToken = this.state.renderToken;
        this.destroyCharts();
        this.renderCharts();
    }

    hasData(ch) { return !!(ch && ch.data && ch.data.some((v) => v)); }

    renderCharts() {
        if (typeof Chart === "undefined" || !this.root()) return;
        for (const row of this.state.data.chart_rows || []) {
            for (const ch of row) {
                const el = this.root().querySelector(`canvas[data-chart="${ch.id}"]`);
                if (!el || !this.hasData(ch)) continue;
                if (ch.type === "doughnut") this._doughnut(el, ch);
                else if (ch.type === "combo") this._combo(el, ch);
                else this._bar(el, ch, ch.type === "hbar");
            }
        }
    }

    _tooltip(ch) {
        const C = this.C();
        const tip = {
            backgroundColor: C.tooltipBg, titleColor: C.tooltipTitle, bodyColor: C.tooltipBody,
            borderColor: C.tooltipBorder, borderWidth: 1, padding: 12, cornerRadius: 10, displayColors: true,
        };
        if (ch && ch.money) tip.callbacks = { label: (c) => this.money(c.raw) };
        return tip;
    }

    _onClick(ch, els) {
        if (!els || !els.length) return;
        const i = els[0].index;
        const dom = ch.domains && ch.domains[i];
        if (!dom) return;
        this.openModel(ch.model, dom, `${ch.title}: ${ch.labels[i]}`);
    }

    _hover(e, els) {
        const t = e && e.native && e.native.target;
        if (t) t.style.cursor = els && els.length ? "pointer" : "default";
    }

    _doughnut(el, ch) {
        const C = this.C();
        this.charts[ch.id] = new Chart(el.getContext("2d"), {
            type: "doughnut",
            data: {
                labels: ch.labels,
                datasets: [{
                    data: ch.data,
                    backgroundColor: C.palette.slice(0, ch.data.length),
                    borderColor: C.doughnutBorder, borderWidth: C.isDark ? 2 : 3,
                }],
            },
            options: {
                responsive: true, maintainAspectRatio: false, cutout: "62%",
                onClick: (e, els) => this._onClick(ch, els),
                onHover: (e, els) => this._hover(e, els),
                plugins: {
                    legend: {
                        position: "right",
                        labels: { color: C.legendColor, font: { size: 11, weight: 500 }, padding: 12, usePointStyle: true, pointStyleWidth: 10 },
                    },
                    tooltip: this._tooltip(ch),
                },
            },
        });
    }

    _bar(el, ch, horizontal) {
        const C = this.C();
        const valueAxis = { grid: { color: C.gridColor }, ticks: { color: C.textTick, font: { size: 11 }, callback: (v) => this.fmt(v) }, beginAtZero: true };
        const labelAxis = { grid: { color: C.gridColor }, ticks: { color: C.textTick, font: { size: 11 } } };
        this.charts[ch.id] = new Chart(el.getContext("2d"), {
            type: "bar",
            data: {
                labels: ch.labels,
                datasets: [{
                    data: ch.data,
                    backgroundColor: C.palette.slice(0, ch.data.length),
                    borderRadius: 8, borderSkipped: false, maxBarThickness: 42,
                }],
            },
            options: {
                indexAxis: horizontal ? "y" : "x",
                responsive: true, maintainAspectRatio: false,
                onClick: (e, els) => this._onClick(ch, els),
                onHover: (e, els) => this._hover(e, els),
                plugins: { legend: { display: false }, tooltip: this._tooltip(ch) },
                scales: horizontal ? { x: valueAxis, y: labelAxis } : { x: labelAxis, y: valueAxis },
            },
        });
    }

    // bars = number of renewals, line = renewal value
    _combo(el, ch) {
        const C = this.C();
        const ctx = el.getContext("2d");
        const grad = ctx.createLinearGradient(0, 0, 0, 300);
        grad.addColorStop(0, C.fill[0]); grad.addColorStop(1, C.fill[1]);
        const barColors = ch.labels.map((l, i) => (i === 0 ? "#EF4444" : C.palette[1]));
        this.charts[ch.id] = new Chart(ctx, {
            data: {
                labels: ch.labels,
                datasets: [
                    {
                        type: "bar", label: "Renewals", data: ch.data, yAxisID: "y",
                        backgroundColor: barColors, borderRadius: 8, borderSkipped: false, maxBarThickness: 36, order: 2,
                    },
                    {
                        type: "line", label: `Value (${this.state.currency})`, data: ch.amounts, yAxisID: "y1",
                        borderColor: C.line, backgroundColor: grad, fill: true, tension: 0.4, borderWidth: 3,
                        pointBackgroundColor: C.pointBg, pointBorderColor: C.line, pointBorderWidth: 2,
                        pointRadius: 4, pointHoverRadius: 6, order: 1,
                    },
                ],
            },
            options: {
                responsive: true, maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                onClick: (e, els) => this._onClick(ch, els),
                onHover: (e, els) => this._hover(e, els),
                plugins: {
                    legend: { labels: { color: C.legendColor, font: { size: 11, weight: 500 }, usePointStyle: true } },
                    tooltip: Object.assign(this._tooltip(), {
                        callbacks: {
                            label: (c) => (c.dataset.yAxisID === "y1" ? `Value: ${this.money(c.raw)}` : `Renewals: ${this.fmt(c.raw)}`),
                        },
                    }),
                },
                scales: {
                    x: { grid: { color: C.gridColor }, ticks: { color: C.textTick, font: { size: 11 } } },
                    y: { position: "left", beginAtZero: true, grid: { color: C.gridColor }, ticks: { color: C.textTick, precision: 0 } },
                    y1: { position: "right", beginAtZero: true, grid: { drawOnChartArea: false }, ticks: { color: C.textTick, callback: (v) => this.fmt(v) } },
                },
            },
        });
    }
}

DomainDashboard.template = "ribs_domain_subscription.DomainDashboard";

registry.category("actions").add("ribs_domain_subscription.dashboard", DomainDashboard);
