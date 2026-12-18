{
    "name": "Google Drive Browser",
    "version": "20.0.1.0.1",
    "category": "Productivity/Documents",
    "summary": "Browse, search, preview and download your Google Drive files inside Odoo.",
    "description": """
Google Drive Browser
====================
Each Odoo user connects their own Google account (OAuth 2.0, read-only) and can:

* browse My Drive, Shared with me, Starred, Recent and Shared drives,
* navigate folders with breadcrumbs, search by name / content,
* switch between list and grid view,
* preview PDFs, images, text and Google Docs / Sheets / Slides inside Odoo,
* download files (Google Docs are exported to Word / Excel / PowerPoint),
* open any file in Google Drive.

Tokens are stored server-side and are never readable by normal users.
Configuration: Google Drive > Configuration (Client ID / Client Secret from
Google Cloud Console).
""",
    "author": "RIBS Technologies",
    "license": "LGPL-3",
    "depends": ["base", "web"],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "security/ir.access.csv",
        "wizard/gdrive_config_views.xml",
        "views/gdrive_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ribs_google_drive/static/src/css/gdrive.css",
            "ribs_google_drive/static/src/js/gdrive.js",
            "ribs_google_drive/static/src/xml/gdrive.xml",
        ],
    },
    "installable": True,
    "application": True,
}
