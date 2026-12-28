from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestNotes(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.one = new_test_user(cls.env, login="x4u_note_one", groups="base.group_user")
        cls.admin = new_test_user(cls.env, login="x4u_note_admin", groups="base.group_user,base.group_system")
        cls.now = fields.Datetime.now()

    def _note(self, user, **values):
        return self.env["x4u.note"].with_user(user).create({"name": "Call the supplier", **values})

    def test_a_note_is_its_owners_only(self):
        note = self._note(self.one, body="<p>Secret price</p>")
        self.assertEqual(note.user_id, self.one)
        other = self.env["x4u.note"].with_user(self.admin)
        self.assertFalse(other.search([("name", "=", "Call the supplier")]), "not even the Administrator")
        for call in (lambda n: n.read(["body"]), lambda n: n.write({"name": "x"}), lambda n: n.unlink()):
            with self.assertRaises(AccessError):
                call(note.with_user(self.admin))
        with self.assertRaises(AccessError):
            self._note(self.admin, user_id=self.one.id)

    def test_reminders(self):
        Note = self.env["x4u.note"].with_user(self.one)
        due = self._note(self.one, body="<p>About the 100 kVA</p>", remind_at=self.now - timedelta(minutes=1))
        self._note(self.one, remind_at=self.now + timedelta(hours=1))
        self._note(self.one)
        self._note(self.admin, remind_at=self.now - timedelta(minutes=1))
        self.assertEqual(Note.get_due_reminders(), [{"id": due.id, "name": due.name, "preview": "About the 100 kVA"}])
        self.assertTrue(due.remind_due)
        due.action_remind_later()
        self.assertFalse(Note.get_due_reminders(), "in an hour")
        due.remind_at = self.now - timedelta(minutes=1)
        due.action_remind_seen()
        self.assertFalse(Note.get_due_reminders(), "answered")
        self.assertFalse(due.remind_due)
        due.remind_at = self.now - timedelta(minutes=2)
        self.assertEqual(Note.get_due_reminders()[0]["id"], due.id, "a new time reminds again")
        due.action_done()
        self.assertFalse(Note.get_due_reminders(), "done")
        due.action_reopen()
        self.assertTrue(due.active)

    def test_everybody_has_the_app(self):
        menu = self.env.ref("x4u_notes.menu_x4u_notes")
        self.assertIn(menu.id, self.env["ir.ui.menu"].with_user(self.one)._visible_menu_ids())
