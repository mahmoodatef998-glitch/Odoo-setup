import base64
import io
from datetime import datetime

import openpyxl
from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
@freeze_time("2026-12-26 10:00:00")
class TestAttendanceImport(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.company"].create(
            {"name": "Fingerprint Co", "attendance_overtime_validation": "by_manager"}
        )
        cls.manager = new_test_user(
            cls.env,
            "x4u_att_manager",
            "hr_attendance.group_hr_attendance_manager",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.company.ids))
        # 9:00-17:30 with a break of an hour, Monday to Saturday.
        cls.calendar = cls.env["resource.calendar"].create(
            {
                "name": "Office",
                "tz": "Asia/Dubai",
                "company_id": cls.company.id,
                "attendance_ids": [Command.clear()]
                + [
                    Command.create(
                        {"name": name, "dayofweek": str(day), "hour_from": start, "hour_to": end, "day_period": period}
                    )
                    for day in range(6)
                    for name, start, end, period in (
                        ("Morning", 9, 13, "morning"),
                        ("Break", 13, 14, "lunch"),
                        ("Afternoon", 14, 17.5, "afternoon"),
                    )
                ],
            }
        )
        cls.paid = cls._employee("Paid Extra", x4u_device_name="PAID  EXTRA KHAN", x4u_overtime=True)
        cls.other = cls._employee("Other Person")

    @classmethod
    def _employee(cls, name, **vals):
        return cls.env["hr.employee"].create(
            {"name": name, "company_id": cls.company.id, "resource_calendar_id": cls.calendar.id, **vals}
        )

    @staticmethod
    def _file(rows, header=("Name", "Time")):
        book = openpyxl.Workbook()
        for row in [header, *rows]:
            book.active.append(row)
        content = io.BytesIO()
        book.save(content)
        return base64.b64encode(content.getvalue())

    def _read(self, rows, **kwargs):
        wizard = (
            self.env["x4u.attendance.import"].with_user(self.manager).create({"file": self._file(rows, **kwargs)})
        )
        wizard.action_read()
        return wizard

    def _load(self, rows):
        wizard = self._read(rows)
        wizard.action_load()
        return wizard

    def _days(self, employee):
        return self.env["hr.attendance"].search([("employee_id", "=", employee.id)], order="check_in")

    def test_load(self):
        wizard = self._read(
            [
                ("PAID EXTRA KHAN", "01/12/2026 7:59 AM"),
                ("PAID EXTRA KHAN", "01/12/2026 7:59 AM"),
                ("PAID EXTRA KHAN", "01/12/2026 1:05 PM"),
                ("PAID EXTRA KHAN", "01/12/2026 6:30 PM"),
                ("other person", "01/12/2026 8:00 AM"),
                ("other person", "01/12/2026 6:30 PM"),
            ]
        )
        self.assertEqual(wizard.line_ids.employee_id, self.paid | self.other)
        self.assertFalse(self._days(self.paid), "nothing before the check")
        self.assertEqual(sum(wizard.line_ids.mapped("new_days")), 2)
        wizard.action_load()
        self.assertEqual(wizard.state, "done")
        paid, other = self._days(self.paid), self._days(self.other)
        self.assertEqual(paid.check_in, datetime(2026, 12, 1, 3, 59))
        self.assertEqual(paid.check_out, datetime(2026, 12, 1, 14, 30))
        self.assertEqual(paid.overtime_status, "approved")
        self.assertGreater(paid.validated_overtime_hours, 1.9)
        self.assertEqual(other.overtime_status, "refused")
        self.assertEqual(other.validated_overtime_hours, 0)
        self.assertGreater(wizard.line_ids.filtered(lambda x: x.employee_id == self.paid).loaded_extra, 1.9)
        # A corrected time changes the hours counted: 17:30 instead of 18:30.
        paid.with_user(self.manager).check_out = datetime(2026, 12, 1, 13, 30)
        self.assertEqual(paid.overtime_status, "approved")
        self.assertAlmostEqual(paid.validated_overtime_hours, 1 + 1 / 60, places=2)

    def test_twice_and_corrected(self):
        rows = [("OTHER PERSON", "01/12/2026 9:00 AM"), ("OTHER PERSON", "02/12/2026 9:00 AM")]
        self._load(rows)
        first, second = self._days(self.other)
        self.assertEqual((first.worked_hours, first.out_mode), (0, "technical"))
        # One is corrected by hand, with extra hours: not counted for this employee.
        first.with_user(self.manager).check_out = datetime(2026, 12, 1, 16, 30)
        self.assertEqual(first.overtime_status, "refused")
        # The file again, with the check-outs.
        wizard = self._read(
            [*rows, ("OTHER PERSON", "01/12/2026 5:30 PM"), ("OTHER PERSON", "02/12/2026 5:30 PM")]
        )
        line = wizard.line_ids
        self.assertEqual((line.new_days, line.completed_days, line.known_days), (0, 1, 1))
        wizard.action_load()
        self.assertEqual(self._days(self.other), first | second)
        self.assertEqual(first.check_out, datetime(2026, 12, 1, 16, 30), "the correction stays")
        self.assertEqual(second.check_out, datetime(2026, 12, 2, 13, 30))
        self.assertEqual(second.out_mode, "manual")
        self.assertAlmostEqual(second.worked_hours, 7.5)

    def test_today_left_out(self):
        wizard = self._load([("OTHER PERSON", "25/12/2026 9:00 AM"), ("OTHER PERSON", "26/12/2026 9:00 AM")])
        self.assertEqual(str(wizard.last_day), "2026-12-25")
        self.assertEqual(len(self._days(self.other)), 1)

    def test_file_taken_during_the_day(self):
        rows = [("OTHER PERSON", f"{day:02}/12/2026 {hour}") for day in (1, 2) for hour in ("9:00 AM", "5:30 PM")]
        morning = [("OTHER PERSON", "03/12/2026 9:00 AM"), ("PAID EXTRA KHAN", "03/12/2026 8:00 AM")]
        self.assertEqual(str(self._read(rows + morning).last_day), "2026-12-02")
        evening = [("PAID EXTRA KHAN", "03/12/2026 5:30 PM")]
        self.assertEqual(str(self._read(rows + morning + evening).last_day), "2026-12-03")

    def test_after_midnight_and_afternoon(self):
        self._load(
            [
                ("OTHER PERSON", "03/12/2026 9:00 AM"),
                ("OTHER PERSON", "04/12/2026 12:40 AM"),
                ("OTHER PERSON", "04/12/2026 5:31 PM"),
            ]
        )
        late, single = self._days(self.other)
        self.assertEqual(late.check_out, datetime(2026, 12, 3, 20, 40))
        self.assertEqual(single.in_mode, "technical", "the check-in is the missing one")

    def test_unknown_name_remembered(self):
        rows = [("STRANGE NAME", "01/12/2026 9:00 AM"), ("STRANGE NAME", "01/12/2026 5:30 PM")]
        wizard = self._read(rows)
        self.assertEqual(wizard.unknown_count, 1)
        with self.assertRaises(UserError):
            wizard.action_load()
        with Form(wizard) as form, form.line_ids.edit(0) as line:
            line.employee_id = self.other.with_user(self.manager)
            self.assertEqual(line.new_days, 1)
        wizard.action_load()
        self.assertEqual(self.other.x4u_device_name, "STRANGE NAME")
        self.assertEqual(self._read(rows).line_ids.employee_id, self.other)

    def test_same_employee_twice(self):
        wizard = self._read([("A", "01/12/2026 9:00 AM"), ("B", "01/12/2026 9:00 AM")])
        wizard.line_ids.employee_id = self.other
        with self.assertRaises(UserError):
            wizard.action_load()

    def test_bad_files(self):
        for rows, header in (
            ([("OTHER PERSON", "12/26/2026 9:00 AM")], ("Name", "Time")),
            ([("OTHER PERSON", "26/12/2027 9:00 AM")], ("Name", "Time")),
            ([("OTHER PERSON", "01/12/2026 9:00 AM")], ("Who", "When")),
            ([], ("Name", "Time")),
        ):
            with self.subTest(rows=rows, header=header), self.assertRaises(UserError):
                self._read(rows, header=header)
        wizard = self.env["x4u.attendance.import"].create({"file": base64.b64encode(b"not an excel file")})
        with self.assertRaises(UserError):
            wizard.action_read()

    def test_managers_only(self):
        user = new_test_user(self.env, "x4u_att_plain", "base.group_user")
        with self.assertRaises(AccessError):
            self.env["x4u.attendance.import"].with_user(user).create({})
