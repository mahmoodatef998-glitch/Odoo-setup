from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import html2plaintext


class X4uNote(models.Model):
    """The user, 2026-12-28: notes apart for each account, with a reminder. A note is seen by its
    owner only (record rule for everybody, the Administrator too)."""

    _name = "x4u.note"
    _description = "Note"
    _order = "pinned desc, write_date desc, id desc"

    name = fields.Char(string="Title", required=True)
    body = fields.Html(string="Note")
    preview = fields.Text(compute="_compute_preview")
    user_id = fields.Many2one(
        "res.users", string="Owner", required=True, readonly=True, index=True, copy=False,
        default=lambda self: self.env.uid, ondelete="cascade",
    )
    active = fields.Boolean(default=True, help="Unticked when the note is done.")
    pinned = fields.Boolean(string="Pinned")
    color = fields.Integer()
    remind_at = fields.Datetime(
        string="Remind Me", copy=False, help="A message on the screen at this time, or when the system is next opened."
    )
    remind_seen = fields.Boolean(copy=False, readonly=True)
    remind_due = fields.Boolean(compute="_compute_remind_due")

    @api.depends("body")
    def _compute_preview(self):
        for note in self:
            text = html2plaintext(note.body or "", include_references=False).strip()
            note.preview = text[:200] + "…" if len(text) > 200 else text

    @api.depends("remind_at", "remind_seen", "active")
    def _compute_remind_due(self):
        now = fields.Datetime.now()
        for note in self:
            note.remind_due = bool(note.active and note.remind_at and not note.remind_seen and note.remind_at <= now)

    def write(self, vals):
        if "remind_at" in vals and "remind_seen" not in vals:
            vals = {**vals, "remind_seen": False}
        return super().write(vals)

    def action_done(self):
        self.write({"active": False})

    def action_reopen(self):
        self.write({"active": True})

    @api.model
    def get_due_reminders(self):
        """The user's reminders whose time has come and that were not closed yet (asked by the web
        client every minute, so no scheduled action is needed)."""
        notes = self.search(
            [("user_id", "=", self.env.uid), ("remind_seen", "=", False), ("remind_at", "<=", fields.Datetime.now())],
            order="remind_at",
        )
        return [{"id": note.id, "name": note.name, "preview": note.preview} for note in notes]

    def action_remind_seen(self):
        self.write({"remind_seen": True})

    def action_remind_later(self, minutes=60):
        self.write({"remind_at": fields.Datetime.now() + timedelta(minutes=minutes)})
