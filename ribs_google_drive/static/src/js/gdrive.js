/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { download } from "@web/core/network/download";
import { Component, onWillStart, proxy } from "@odoo/owl";

const VIEWS = [
    { key: "my", label: "My Drive", icon: "home" },
    { key: "shared", label: "Shared with me", icon: "group" },
    { key: "starred", label: "Starred", icon: "star" },
    { key: "recent", label: "Recent", icon: "schedule" },
];

function iconFor(f) {
    const m = f.mimeType || "";
    if (f.is_folder) return "folder";
    if (m === "application/pdf") return "picture_as_pdf";
    if (m.startsWith("image/")) return "image";
    if (m.startsWith("video/")) return "movie";
    if (m.startsWith("audio/")) return "audio_file";
    if (m.includes("spreadsheet") || m.includes("excel") || m.includes("csv")) return "table_chart";
    if (m.includes("presentation") || m.includes("powerpoint")) return "slideshow";
    if (m.includes("zip") || m.includes("compressed") || m.includes("rar")) return "archive";
    if (m.includes("json") || m.includes("javascript") || m.includes("xml") || m.includes("script")) return "code";
    return "description";
}

function colorFor(f) {
    const m = f.mimeType || "";
    if (f.is_folder) return "#5f6368";
    if (m === "application/pdf") return "#d93025";
    if (m.startsWith("image/")) return "#d93025";
    if (m.includes("spreadsheet") || m.includes("excel") || m.includes("csv")) return "#188038";
    if (m.includes("presentation") || m.includes("powerpoint")) return "#f9ab00";
    if (m.includes("document") || m.includes("word")) return "#1a73e8";
    if (m.startsWith("video/")) return "#d93025";
    return "#5f6368";
}

export class GoogleDriveBrowser extends Component {
    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.action = useService("action");
        this.VIEWS = VIEWS;
        let layout = "list";
        try { layout = localStorage.getItem("ribs_gdrive_layout") || "list"; } catch (e) {}
        this.state = proxy({
            status: null,
            loading: true,
            error: false,
            view: "my",
            drive: false, // {id, name} when browsing a shared drive
            drives: [],
            path: [], // breadcrumb [{id, name}]
            files: [],
            nextPageToken: false,
            loadingMore: false,
            search: "",
            searchActive: "",
            layout,
            preview: false, // file being previewed
            downloading: false,
        });
        onWillStart(async () => {
            const params = new URLSearchParams(window.location.search);
            const err = params.get("gdrive_error");
            if (err) this.notification.add(err, { type: "danger", sticky: true });
            await this.loadStatus();
        });
    }

    // ---------------------------------------------------------------- status / connect
    async loadStatus() {
        this.state.loading = true;
        try {
            this.state.status = await this.orm.call("ribs.gdrive", "get_status", []);
            if (this.state.status.error) {
                if (this.state.status.connected) {
                    this.notification.add(this.state.status.error, { type: "warning" });
                } else {
                    this.state.error = this.state.status.error; // shown on the connect card
                }
            }
            if (this.state.status.connected) {
                this.loadDrives();
                await this.loadFiles();
                return;
            }
        } catch (e) {
            this.state.error = this._msg(e);
        }
        this.state.loading = false;
    }

    connect() { window.location.href = "/ribs_google_drive/authorize"; }

    openSettings() {
        this.action.doAction("ribs_google_drive.action_gdrive_config", { onClose: () => this.loadStatus() });
    }

    async disconnect() {
        if (!window.confirm("Disconnect your Google Drive from Odoo?")) return;
        await this.orm.call("ribs.gdrive", "disconnect", []);
        this.state.files = [];
        await this.loadStatus();
    }

    async loadDrives() {
        try { this.state.drives = await this.orm.call("ribs.gdrive", "list_shared_drives", []); } catch (e) { this.state.drives = []; }
    }

    // ---------------------------------------------------------------- listing
    currentFolder() {
        const p = this.state.path;
        return p.length ? p[p.length - 1].id : false;
    }

    async loadFiles(append = false) {
        if (append) this.state.loadingMore = true; else this.state.loading = true;
        this.state.error = false;
        try {
            const res = await this.orm.call("ribs.gdrive", "list_files", [], {
                view: this.state.drive ? "drive" : this.state.view,
                folder_id: this.currentFolder(),
                drive_id: this.state.drive ? this.state.drive.id : false,
                search: this.state.searchActive,
                page_token: append ? this.state.nextPageToken : false,
            });
            this.state.files = append ? this.state.files.concat(res.files) : res.files;
            this.state.nextPageToken = res.next_page_token;
        } catch (e) {
            this.state.error = this._msg(e);
            if (!append) this.state.files = [];
        }
        this.state.loading = false;
        this.state.loadingMore = false;
    }

    selectView(key) {
        this.state.view = key;
        this.state.drive = false;
        this.state.path = [];
        this.state.search = this.state.searchActive = "";
        this.loadFiles();
    }

    selectDrive(d) {
        this.state.view = "drive";
        this.state.drive = d;
        this.state.path = [];
        this.state.search = this.state.searchActive = "";
        this.loadFiles();
    }

    openFolder(f) {
        this.state.path = this.state.path.concat([{ id: f.id, name: f.name }]);
        this.state.searchActive = this.state.search = "";
        this.loadFiles();
    }

    goTo(index) {
        // -1 = root of the current view / drive
        this.state.path = index < 0 ? [] : this.state.path.slice(0, index + 1);
        this.loadFiles();
    }

    onSearchInput(ev) { this.state.search = ev.target.value; }
    onSearchKey(ev) { if (ev.key === "Enter") this.runSearch(); }
    runSearch() {
        this.state.searchActive = this.state.search.trim();
        this.loadFiles();
    }
    clearSearch() {
        this.state.search = this.state.searchActive = "";
        this.loadFiles();
    }

    setLayout(l) {
        this.state.layout = l;
        try { localStorage.setItem("ribs_gdrive_layout", l); } catch (e) {}
    }

    // ---------------------------------------------------------------- file actions
    onItemClick(f) {
        if (f.is_folder) return this.openFolder(f);
        if (f.previewable) return this.preview(f);
        return this.downloadFile(f);
    }

    preview(f) { this.state.preview = f; }
    closePreview() { this.state.preview = false; }
    previewUrl(f) { return `/ribs_google_drive/file/${encodeURIComponent(f.id)}?inline=1`; }
    previewKind(f) {
        const m = f.mimeType || "";
        if (m.startsWith("image/")) return "image";
        if (m.startsWith("video/")) return "video";
        if (m.startsWith("audio/")) return "audio";
        return "frame"; // pdf, text, Google Docs exported as PDF
    }

    async downloadFile(f) {
        if (this.state.downloading) return;
        this.state.downloading = f.id;
        try {
            await download({ url: `/ribs_google_drive/file/${encodeURIComponent(f.id)}`, data: {} });
        } catch (e) {
            this.notification.add(`Download failed: ${this._msg(e)}`, { type: "danger" });
        } finally {
            this.state.downloading = false;
        }
    }

    openInDrive(f) { if (f.webViewLink) window.open(f.webViewLink, "_blank", "noopener"); }

    // ---------------------------------------------------------------- formatting
    icon(f) { return iconFor(f); }
    color(f) { return colorFor(f); }
    size(f) {
        if (f.is_folder || f.is_google || !f.size) return "—";
        let n = Number(f.size);
        const units = ["B", "KB", "MB", "GB", "TB"];
        let i = 0;
        while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
        return `${n.toFixed(n < 10 && i ? 1 : 0)} ${units[i]}`;
    }
    bytes(n) { return this.size({ size: n }); }
    date(f) {
        if (!f.modifiedTime) return "";
        return new Date(f.modifiedTime).toLocaleString(undefined, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
    }
    quotaPct() {
        const q = this.state.status && this.state.status.quota;
        if (!q || !q.limit) return 0;
        return Math.min(100, Math.round((Number(q.usage) / Number(q.limit)) * 100));
    }
    rootLabel() {
        if (this.state.drive) return this.state.drive.name;
        return (VIEWS.find((v) => v.key === this.state.view) || VIEWS[0]).label;
    }
    _msg(e) { return (e && e.data && e.data.message) || (e && e.message) || String(e); }
}

GoogleDriveBrowser.template = "ribs_google_drive.Browser";
registry.category("actions").add("ribs_google_drive.browser", GoogleDriveBrowser);
