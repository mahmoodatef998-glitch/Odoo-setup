from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestX4uAta(TransactionCase):
    """A panel sold, made from its parts, signed by the sections, received as a finished product and
    delivered: the stock never goes below zero, as it did in Focus."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.ref("base.main_company")
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        category = lambda name, parent: cls.env["product.category"].search(  # noqa: E731
            [("name", "=", name), ("parent_id", "=", cls.env.ref(parent).id)]
        )
        parts = category("Contactors & Interlocks", "x4u_setup_base.categ_components")
        cls.panel = cls.env["product.product"].create(
            {"name": "ATS 100A (test)", "categ_id": category("ATS Panels", "x4u_ata.categ_finished").id, "list_price": 4200}
        )
        cls.parts = cls.env["product.product"].create(
            [
                {"name": name, "categ_id": parts.id, "type": "consu", "is_storable": True, "standard_price": cost}
                for name, cost in (("Contactor (test)", 273.0), ("Relay (test)", 6.5))
            ]
        )
        cls.stock = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1).lot_stock_id
        for part in cls.parts:
            cls.env["stock.quant"].with_context(inventory_mode=True).create(
                {"product_id": part.id, "location_id": cls.stock.id, "inventory_quantity": 20}
            ).action_apply_inventory()
        cls.bom = cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.panel.product_tmpl_id.id,
                "bom_line_ids": [
                    Command.create({"product_id": cls.parts[0].id, "product_qty": 2}),
                    Command.create({"product_id": cls.parts[1].id, "product_qty": 3}),
                ],
            }
        )
        cls.supervisors = {
            key: new_test_user(cls.env, "x4u_ata_" + key, groups="base.group_user,x4u_ata.group_x4u_sign_" + key)
            for key in ("mechanical", "steel", "electrical", "quality")
        }

    def _sell(self, qty=1):
        order = self.env["sale.order"].create(
            {
                "partner_id": self.env["res.partner"].create({"name": "Customer (test)"}).id,
                "order_line": [Command.create({"product_id": self.panel.id, "product_uom_qty": qty})],
            }
        )
        # As the system: the stages of the order (PI, Accountant) have their tests in x4u_sale.
        order.action_confirm()
        return order

    def _sign(self, production, *sections):
        for section in sections:
            production.with_user(self.supervisors[section]).with_context(x4u_section=section).action_x4u_sign()

    def _pick(self, productions):
        for picking in productions.picking_ids.filtered(lambda p: p.state not in ("done", "cancel")):
            picking.action_assign()
            for move in picking.move_ids:
                move.quantity = move.product_uom_qty
                move.picked = True
            picking.button_validate()

    def test_finished_product_defaults(self):
        self.assertEqual(self.panel.tracking, "serial")
        self.assertTrue(self.panel.is_storable)
        self.assertFalse(self.panel.purchase_ok)
        self.assertEqual(self.panel.categ_id.property_stock_valuation_account_id.code, "134001")
        self.assertEqual(self.parts[0].categ_id.property_stock_valuation_account_id.code, "134004")
        self.assertIn(self.env.ref("mrp.route_warehouse0_manufacture"), self.panel.route_ids)
        self.assertNotIn(self.env.ref("mrp.route_warehouse0_manufacture"), self.parts[0].route_ids)

    def test_full_cycle(self):
        order = self._sell(2)
        productions = self.env["mrp.production"].search([("product_id", "=", self.panel.id)], order="id")
        self.assertEqual(productions.mapped("product_qty"), [1, 1], "one order per panel")
        first = productions[0]
        with self.assertRaises(UserError):  # the parts are still in the store
            self._sign(first, "mechanical")
        self._pick(productions)
        with self.assertRaises(UserError):  # Quality is the last one
            self._sign(first, "mechanical", "quality")
        self.assertEqual(first.x4u_waiting_for, "Mechanical, Steel, Electrical, Quality")
        self._sign(first, "mechanical", "steel", "electrical")
        self.assertEqual(first.x4u_waiting_for, "Quality")
        with self.assertRaises(UserError):  # not closed before Quality
            first.button_mark_done()
        with self.assertRaises(AccessError):
            first.with_user(self.supervisors["steel"]).with_context(x4u_section="quality").action_x4u_sign()
        self._sign(first, "quality")
        self._sign(productions[1], "mechanical", "steel", "electrical", "quality")
        for production in productions:
            production.action_generate_serial()
            production.button_mark_done()
        self.assertEqual(set(productions.mapped("state")), {"done"})
        self.assertRegex(productions[0].lot_producing_id.name, r"^ATA-\d{4}-\d{4}$")
        self.assertEqual(len(productions.lot_producing_id), 2)
        # The panel is in stock at the cost of its parts, the parts are gone.
        self.assertEqual(self.panel.qty_available, 2)
        self.assertAlmostEqual(self.panel.value_svl, 2 * (2 * 273.0 + 3 * 6.5))
        self.assertEqual(self.parts.mapped("qty_available"), [16, 14])
        delivery = order.picking_ids.filtered(lambda p: p.picking_type_code == "outgoing" and p.state != "cancel")
        delivery.action_assign()
        self.assertEqual(delivery.state, "assigned")
        delivery.move_ids.picked = True
        delivery._action_done()
        self.assertEqual(self.panel.qty_available, 0)
        self.assertAlmostEqual(self.panel.value_svl, 0)

    def test_one_more_panel(self):
        order = self._sell(1)
        order.action_unlock()
        order.order_line.product_uom_qty = 2
        productions = self.env["mrp.production"].search([("product_id", "=", self.panel.id)])
        self.assertEqual(productions.mapped("product_qty"), [1, 1])
        self.assertEqual(sum(order.picking_ids.move_ids.move_orig_ids.mapped("product_uom_qty")), 2)

    def test_no_parts_no_close(self):
        self.bom.active = False
        self._sell()
        production = self.env["mrp.production"].search([("product_id", "=", self.panel.id)])
        self.assertEqual(len(production), 1, "the order is open, its parts are added by hand")
        if production.state == "draft":
            production.action_confirm()
        self._sign(production, "mechanical", "steel", "electrical", "quality")
        with self.assertRaises(UserError):
            production.button_mark_done()

    def test_signatures_taken_back(self):
        self._sell()
        production = self.env["mrp.production"].search([("product_id", "=", self.panel.id)])
        self._pick(production)
        self._sign(production, "mechanical", "steel")
        with self.assertRaises(AccessError):
            production.with_user(self.supervisors["steel"]).action_x4u_clear_signatures()
        production.action_x4u_clear_signatures()
        self.assertEqual(production.x4u_waiting_for, "Mechanical, Steel, Electrical, Quality")

    def test_roles(self):
        """Every role opens the lists its work needs."""
        for name in ("salesperson", "purchasing_officer", "storekeeper", "mechanical", "steel", "electrical", "quality_inspector", "accountant", "general_manager"):
            role = self.env.ref("x4u_ata.role_" + name)
            user = self.env["res.users"].create(
                {"name": name, "login": "x4u_ata_role_" + name, "role_line_ids": [Command.create({"role_id": role.id})]}
            )
            if name not in ("salesperson", "accountant"):
                self.env["mrp.production"].with_user(user).search([], limit=1).read(["name", "x4u_waiting_for"])
            self.env["product.product"].with_user(user).search([], limit=1).read(["name"])
