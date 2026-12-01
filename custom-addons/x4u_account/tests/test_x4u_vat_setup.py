from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestX4uVatSetup(TransactionCase):
    """The accounting review of the pilot, 2026-12-01 (spec §25)."""

    def test_vat_setup(self):
        company = self.env.company
        Fpos = self.env["account.fiscal.position"]
        Tax = self.env["account.tax"].with_context(active_test=False)
        in_company = Fpos._check_company_domain(company)
        non_uae = Fpos.search([*in_company, ("name", "=", "Non-UAE")], limit=1)
        if not non_uae:
            self.skipTest("No UAE chart of accounts (l10n_ae) on this database")
        uae = self.env.ref("base.ae")
        self.assertFalse(non_uae.country_id)
        self.assertTrue(non_uae.country_group_id)
        self.assertNotIn(uae, non_uae.country_group_id.country_ids, "Non-UAE never applies to a UAE contact")
        # A UAE contact with no emirate gets no fiscal position (its 5% stays).
        partner = self.env["res.partner"].create({"name": "X4U Test UAE No Emirate", "country_id": uae.id})
        self.assertNotEqual(Fpos._get_fiscal_position(partner), non_uae)
        foreign = self.env["res.partner"].create({"name": "X4U Test Abroad", "country_id": self.env.ref("base.de").id})
        self.assertEqual(Fpos._get_fiscal_position(foreign), non_uae)

        zone = Fpos.search([*in_company, ("name", "=", "Designated Zone")], limit=1)
        self.assertTrue(zone)
        self.assertFalse(zone.auto_apply, "chosen on the supplier")
        self.assertEqual(zone.tax_ids.tax_src_id.name, "5%")
        self.assertEqual(zone.tax_ids.tax_dest_id.amount, 0.0)

        domain = Tax._check_company_domain(company)
        zero = Tax.search([*domain, ("type_tax_use", "=", "sale"), ("name", "=", "0%")], limit=1)
        export = Tax.search([*domain, ("type_tax_use", "=", "sale"), ("name", "=", "0% EX")], limit=1)
        for kind in ("invoice_repartition_line_ids", "refund_repartition_line_ids"):
            box4 = zero[kind].filtered(lambda line: line.repartition_type == "base").tag_ids
            self.assertTrue(box4)
            self.assertLessEqual(box4, export[kind].filtered(lambda line: line.repartition_type == "base").tag_ids, "exports in Box 4")

        Journal = self.env["account.journal"]
        bills = Journal.search([*Journal._check_company_domain(company), ("code", "=", "BILL")], limit=1)
        self.assertFalse(bills.default_account_id, "the Accountant picks the account of a bill line with no product")
