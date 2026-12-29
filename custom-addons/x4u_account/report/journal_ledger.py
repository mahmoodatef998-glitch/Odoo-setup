from odoo import models


class JournalLedgerReport(models.AbstractModel):
    """Spec §35: the Day Book and Journals Audit print the debit lines of an entry above its credit lines."""

    _inherit = "report.account_financial_report.journal_ledger"

    def _get_move_lines_order(self, move_ids, wizard, journal_ids):
        return super()._get_move_lines_order(move_ids, wizard, journal_ids) + ", credit, sequence, id"
