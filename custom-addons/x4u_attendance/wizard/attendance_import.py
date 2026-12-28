import base64
import io
from collections import defaultdict
from datetime import datetime, time, timedelta

import openpyxl
import pytz
import xlrd

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError

# The device stands in the UAE and writes local time.
DEVICE_TZ = pytz.timezone("Asia/Dubai")
TIME_FORMATS = ("%d/%m/%Y %I:%M %p", "%d/%m/%Y %I:%M:%S %p", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S")
# A fingerprint before 4 in the morning is the end of the day before.
DAY_STARTS = timedelta(hours=4)
# Two fingerprints closer than this are the same one, repeated.
SAME_PUNCH = timedelta(minutes=30)
# One fingerprint from this hour on is the check-out: the check-in is the missing one.
AFTERNOON = 14


def device_key(name):
    return " ".join((name or "").upper().split())


def to_utc(local):
    return DEVICE_TZ.localize(local).astimezone(pytz.utc).replace(tzinfo=None)


def work_day(local):
    return (local - DAY_STARTS).date()


class AttendanceImport(models.TransientModel):
    _name = "x4u.attendance.import"
    _description = "Upload Fingerprint File"

    state = fields.Selection([("upload", "File"), ("review", "Check"), ("done", "Loaded")], default="upload")
    file = fields.Binary("Fingerprint File")
    filename = fields.Char()
    date_from = fields.Date("First Day", readonly=True)
    date_to = fields.Date("Last Day in the File", readonly=True)
    last_day = fields.Date(
        "Load Up To",
        help="Days after this one are left out. Today, or the day the file was taken, is left out by itself: "
        "people had not checked out yet.",
    )
    line_ids = fields.One2many("x4u.attendance.import.line", "import_id")
    attendance_ids = fields.Many2many("hr.attendance", readonly=True)
    unknown_count = fields.Integer(compute="_compute_counts")
    single_count = fields.Integer(compute="_compute_counts")

    @api.depends("state", "line_ids.employee_id", "line_ids.single_days", "line_ids.loaded_single")
    def _compute_counts(self):
        for wizard in self:
            wizard.unknown_count = len(wizard.line_ids.filtered(lambda line: not line.employee_id))
            wizard.single_count = sum(
                wizard.line_ids.mapped("loaded_single" if wizard.state == "done" else "single_days")
            )

    # -- step 1: the file -------------------------------------------------

    def _file_rows(self):
        """The rows of the first sheet: text as text, dates as datetime."""
        content = base64.b64decode(self.file or b"")
        try:
            if content[:2] == b"PK":
                book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
                return [list(row) for row in book.worksheets[0].iter_rows(values_only=True)]
            book = xlrd.open_workbook(file_contents=content, logfile=io.StringIO())
            return [
                [
                    xlrd.xldate_as_datetime(cell.value, book.datemode) if cell.ctype == xlrd.XL_CELL_DATE else cell.value
                    for cell in row
                ]
                for row in book.sheet_by_index(0).get_rows()
            ]
        except Exception as error:
            raise UserError(
                _("This file cannot be read. Upload the Excel file (.xls or .xlsx) as the fingerprint device gives it.")
            ) from error

    def _parse_time(self, value, row_number):
        if isinstance(value, datetime):
            return value.replace(second=0, microsecond=0)
        text = " ".join(str(value or "").split())
        for time_format in TIME_FORMATS:
            try:
                return datetime.strptime(text, time_format).replace(second=0)
            except ValueError:
                continue
        raise UserError(
            _(
                "Row %(row)s: the time '%(time)s' is not understood. It must be day/month/year and the hour, "
                "like 26/12/2026 8:52 AM. Nothing was loaded.",
                row=row_number,
                time=text,
            )
        )

    def _read_punches(self):
        """{name on the device: sorted local times}"""
        rows = self._file_rows()
        header = [device_key(str(cell or "")) for cell in rows[0]] if rows else []
        if "NAME" not in header or "TIME" not in header:
            raise UserError(_("The first row of the file must have the columns Name and Time, as the device writes them."))
        name_column, time_column = header.index("NAME"), header.index("TIME")
        now = datetime.now(DEVICE_TZ).replace(tzinfo=None)
        punches = defaultdict(set)
        for number, row in enumerate(rows[1:], start=2):
            name, when = str(row[name_column] or "").strip(), row[time_column]
            if not name and not when:
                continue
            if not name:
                raise UserError(_("Row %s: a time without a name. Nothing was loaded.", number))
            when = self._parse_time(when, number)
            if when > now + timedelta(days=1):
                raise UserError(
                    _("Row %(row)s: %(time)s is in the future. Check the date on the device.", row=number, time=when)
                )
            punches[" ".join(name.split())].add(when)
        if not punches:
            raise UserError(_("The file has no fingerprints."))
        return {name: sorted(times) for name, times in punches.items()}

    def _match_employees(self, names):
        """{name on the device: employee}, by the name kept from last time, else by the same name."""
        employees = self.env["hr.employee"].sudo().search([("company_id", "=", self.env.company.id)])
        by_device, by_name = defaultdict(list), defaultdict(list)
        for employee in employees:
            by_name[device_key(employee.name)].append(employee.id)
            if employee.x4u_device_name:
                by_device[device_key(employee.x4u_device_name)].append(employee.id)
        matched, taken = {}, set()
        for source in (by_device, by_name):
            for name in names:
                found = source.get(device_key(name), [])
                if name not in matched and len(found) == 1 and found[0] not in taken:
                    matched[name] = found[0]
                    taken.add(found[0])
        return matched

    def _last_finished_day(self, punches):
        """The last day of the file, or the day before it when it was not over: it is today, or
        nobody of the people who came has two fingerprints yet."""
        by_day = defaultdict(lambda: defaultdict(list))
        for name, times in punches.items():
            for when in times:
                by_day[work_day(when)][name].append(when)
        last = max(by_day)
        people = by_day[last].values()
        running = len(people) > 1 and all(max(times) - min(times) < SAME_PUNCH for times in people)
        if running:
            last -= timedelta(days=1)
        return min(last, datetime.now(DEVICE_TZ).date() - timedelta(days=1))

    def action_read(self):
        self.ensure_one()
        if not self.file:
            raise UserError(_("Choose the fingerprint device's file first."))
        punches = self._read_punches()
        matched = self._match_employees(punches)
        days = [work_day(when) for times in punches.values() for when in times]
        self.write(
            {
                "state": "review",
                "date_from": min(days),
                "date_to": max(days),
                "last_day": self._last_finished_day(punches),
                "line_ids": [Command.clear()]
                + [
                    Command.create(
                        {
                            "device_name": name,
                            "employee_id": matched.get(name),
                            "punches": [when.isoformat() for when in times],
                        }
                    )
                    for name, times in sorted(punches.items())
                ],
            }
        )
        return self._reopen()

    # -- step 2: load -----------------------------------------------------

    def action_back(self):
        self.write({"state": "upload", "line_ids": [Command.clear()]})
        return self._reopen()

    def action_load(self):
        self.ensure_one()
        if self.state != "review":
            raise UserError(_("Read the file first."))
        lines = self.line_ids.filtered("employee_id")
        if not lines:
            raise UserError(_("Choose the employee of at least one name."))
        for employee in lines.employee_id:
            same = lines.filtered(lambda line: line.employee_id == employee)
            if len(same) > 1:
                raise UserError(
                    _(
                        "%(employee)s is chosen for more than one name: %(names)s.",
                        employee=employee.name,
                        names=", ".join(same.mapped("device_name")),
                    )
                )
        Attendance = self.env["hr.attendance"].with_context(tracking_disable=True)
        loaded = Attendance
        for line in lines:
            line.employee_id.sudo().x4u_device_name = line.device_name
            new, completed, _known = line._plan()
            attendances = Attendance.create(new)
            for attendance, vals in completed:
                attendance.with_context(tracking_disable=True).write(vals)
                attendances |= attendance
            attendances._x4u_decide_extra_hours()
            line.loaded_days = len(attendances)
            line.loaded_hours = sum(attendances.mapped("worked_hours"))
            line.loaded_extra = sum(
                a.validated_overtime_hours for a in attendances if a.validated_overtime_hours > 0
            )
            line.loaded_single = len(attendances.filtered(lambda a: a.check_in == a.check_out))
            loaded |= attendances
        self.write({"state": "done", "attendance_ids": [Command.set(loaded.ids)]})
        return self._reopen()

    # -- after ------------------------------------------------------------

    def action_show(self):
        return self._show(_("Days Loaded"), self.attendance_ids, {"search_default_groupby_name": 1})

    def action_show_single(self):
        single = self.attendance_ids.filtered(lambda a: a.check_in == a.check_out)
        return self._show(_("Days with One Fingerprint"), single, {})

    def _show(self, title, attendances, context):
        action = self.env["ir.actions.act_window"]._for_xml_id("hr_attendance.hr_attendance_action")
        return dict(action, name=title, display_name=title, domain=[("id", "in", attendances.ids)], context=context)

    def _reopen(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Upload Fingerprint File"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": {"dialog_size": "extra-large"},
        }


class AttendanceImportLine(models.TransientModel):
    _name = "x4u.attendance.import.line"
    _description = "Upload Fingerprint File: a name on the device"

    import_id = fields.Many2one("x4u.attendance.import", required=True, ondelete="cascade")
    device_name = fields.Char("Name on the Device", readonly=True)
    employee_id = fields.Many2one(
        "hr.employee", domain="[('company_id', 'in', allowed_company_ids)]"
    )
    punches = fields.Json(readonly=True)
    file_days = fields.Integer("Days in the File", compute="_compute_days")
    new_days = fields.Integer("New", compute="_compute_days", help="Days that will be added.")
    completed_days = fields.Integer(
        "Completed",
        compute="_compute_days",
        help="Days already loaded with one fingerprint only: this file has the other one.",
    )
    known_days = fields.Integer(
        "Already There", compute="_compute_days", help="Days already in Attendances: left as they are."
    )
    single_days = fields.Integer(
        "One Fingerprint",
        compute="_compute_days",
        help="New days with one fingerprint only: loaded with 0 hours until the other time is typed.",
    )
    loaded_days = fields.Integer("Days Loaded", readonly=True)
    loaded_hours = fields.Float("Hours", readonly=True)
    loaded_extra = fields.Float("Extra Hours Counted", readonly=True)
    loaded_single = fields.Integer("Days with One Fingerprint", readonly=True)

    def _days(self):
        """{day: (first time, last time)} up to the last day to load, local."""
        self.ensure_one()
        days = defaultdict(list)
        for punch in self.punches or []:
            when = datetime.fromisoformat(punch)
            if not self.import_id.last_day or work_day(when) <= self.import_id.last_day:
                days[work_day(when)].append(when)
        return {day: (min(times), max(times)) for day, times in sorted(days.items())}

    @staticmethod
    def _is_single(first, last):
        return last - first < SAME_PUNCH

    def _plan(self):
        """What the line does: values of the new days, (attendance, values) of the completed ones,
        number of the days left as they are."""
        self.ensure_one()
        days = self._days()
        new, completed, known = [], [], 0
        if not days:
            return new, completed, known
        employee = self.employee_id._origin or self.employee_id
        present = defaultdict(lambda: self.env["hr.attendance"])
        if employee:
            for attendance in self.env["hr.attendance"].search(
                [
                    ("employee_id", "=", employee.id),
                    ("check_in", ">=", to_utc(datetime.combine(min(days), time.min) + DAY_STARTS)),
                    ("check_in", "<", to_utc(datetime.combine(max(days), time.min) + DAY_STARTS + timedelta(days=1))),
                ]
            ):
                local = pytz.utc.localize(attendance.check_in).astimezone(DEVICE_TZ).replace(tzinfo=None)
                present[work_day(local)] |= attendance
        for day, (first, last) in days.items():
            single = self._is_single(first, last)
            vals = {"check_in": to_utc(first), "check_out": to_utc(last), "in_mode": "manual", "out_mode": "manual"}
            if day in present:
                attendance = present[day]
                if len(attendance) == 1 and attendance.check_in == attendance.check_out and not single:
                    completed.append((attendance, vals))
                else:
                    known += 1
                continue
            if single:
                # No hours until somebody types the other time.
                vals["check_out"] = vals["check_in"]
                vals["in_mode" if first.hour >= AFTERNOON else "out_mode"] = "technical"
            new.append(dict(vals, employee_id=employee.id))
        return new, completed, known

    @api.depends("employee_id", "punches", "import_id.last_day")
    def _compute_days(self):
        for line in self:
            new, completed, known = line._plan()
            line.file_days = len(new) + len(completed) + known
            line.new_days = len(new) if line.employee_id else 0
            line.completed_days = len(completed)
            line.known_days = known
            line.single_days = len([v for v in new if v["employee_id"] and v["check_in"] == v["check_out"]])
