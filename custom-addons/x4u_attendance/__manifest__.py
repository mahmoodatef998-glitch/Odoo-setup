# Copyright 2026 4U Power Generation FZC
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "4U Attendance (fingerprint file)",
    "summary": "Upload the fingerprint device's monthly file: check it, then load the days; "
    "extra hours counted only for the employees chosen",
    "version": "18.0.1.0.0",
    "category": "Human Resources/Attendances",
    "license": "LGPL-3",
    "author": "4U Power Generation FZC",
    "depends": ["hr_attendance"],
    "external_dependencies": {"python": ["openpyxl", "xlrd"]},
    "data": [
        "security/ir.model.access.csv",
        "wizard/attendance_import_views.xml",
        "views/hr_attendance_views.xml",
        "views/hr_employee_views.xml",
    ],
    "installable": True,
}
