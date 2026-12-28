# Copyright 2026 4U Power Generation FZC
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "4U Notes",
    "summary": "Private notes for each user, on the Home page, with a reminder on the date and time chosen",
    "version": "18.0.1.0.0",
    "category": "Productivity",
    "license": "LGPL-3",
    "author": "4U Power Generation FZC",
    "depends": ["web", "html_editor"],
    "data": [
        "security/ir.model.access.csv",
        "security/x4u_notes_security.xml",
        "views/x4u_note_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "x4u_notes/static/src/reminder_service.js",
            "x4u_notes/static/src/notes.scss",
        ],
    },
    "application": True,
    "installable": True,
}
