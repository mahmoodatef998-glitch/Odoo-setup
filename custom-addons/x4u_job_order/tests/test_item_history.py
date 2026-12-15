from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestItemHistory(TransactionCase):
    """Spec §0.17: every move of a serial with In / Out, the order, the partner and the invoice."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("base.AED").active = True
        cls.vendor = cls.env["res.partner"].create({"name": "X4U History Vendor"})
        cls.customer = cls.env["res.partner"].create({"name": "X4U History Customer"})
        cls.product = cls.env["product.product"].create(
            {"name": "X4U History Engine", "is_storable": True, "tracking": "serial",
             "categ_id": cls.env.ref("x4u_setup_base.categ_engines").id}
        )
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.env.company.id)], limit=1)

    def _lot(self, name):
        return self.env["stock.lot"].create({"name": name, "product_id": self.product.id})

    def _transfer(self, picking_type, partner, origin, lot):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "partner_id": partner.id,
                "origin": origin,
                "location_id": picking_type.default_location_src_id.id or self.env.ref("stock.stock_location_suppliers").id,
                "location_dest_id": picking_type.default_location_dest_id.id or self.env.ref("stock.stock_location_customers").id,
                "move_ids": [Command.create({
                    "name": self.product.name, "product_id": self.product.id, "product_uom_qty": 1,
                    "product_uom": self.product.uom_id.id,
                    "location_id": picking_type.default_location_src_id.id or self.env.ref("stock.stock_location_suppliers").id,
                    "location_dest_id": picking_type.default_location_dest_id.id or self.env.ref("stock.stock_location_customers").id,
                })],
            }
        )
        picking.action_confirm()
        picking.move_ids.move_line_ids.unlink()
        picking.move_ids.write({"move_line_ids": [Command.create({
            "product_id": self.product.id, "quantity": 1, "lot_id": lot.id, "picking_id": picking.id,
            "location_id": picking.location_id.id, "location_dest_id": picking.location_dest_id.id,
        })]})
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        return picking

    def test_serial_history(self):
        lot = self._lot("HIST-001")
        receipt = self._transfer(self.warehouse.in_type_id, self.vendor, "LPO TEST-2", lot)
        delivery = self._transfer(self.warehouse.out_type_id, self.customer, "INV-TEST-1", lot=lot)

        action = lot.action_x4u_history()
        self.assertEqual(action["res_model"], "stock.move.line")
        lines = self.env["stock.move.line"].search(action["domain"], order="date, id")
        self.assertEqual(lines.picking_id, receipt | delivery)
        came, left = lines
        self.assertEqual((came.x4u_direction, came.x4u_order, came.x4u_partner_id), ("in", "LPO TEST-2", self.vendor))
        self.assertEqual((left.x4u_direction, left.x4u_order, left.x4u_partner_id), ("out", "INV-TEST-1", self.customer))
        self.assertFalse(left.x4u_invoice)
        # Found by the order and by the partner in Moves History's search box.
        self.assertEqual(self.env["stock.move.line"].search([("x4u_order", "ilike", "INV-TEST-1"), ("lot_id", "=", lot.id)]), left)
        self.assertEqual(self.env["stock.move.line"].search([("picking_partner_id", "ilike", "History Vendor")]), came)

    def test_sale_order_and_invoice(self):
        """A delivery of a sales order: the order's number and its posted invoice."""
        lot = self._lot("HIST-002")
        self._transfer(self.warehouse.in_type_id, self.vendor, "LPO 1", lot)
        order = self.env["sale.order"].create({
            "partner_id": self.customer.id,
            "order_line": [Command.create({"product_id": self.product.id, "product_uom_qty": 1, "price_unit": 100})],
        })
        order.action_confirm()
        delivery = order.picking_ids
        delivery.move_ids.move_line_ids.lot_id = lot
        delivery.move_ids.picked = True
        delivery.button_validate()
        line = delivery.move_line_ids
        self.assertEqual((line.x4u_direction, line.x4u_order, line.x4u_partner_id), ("out", order.name, self.customer))
        self.assertEqual(self.env["stock.move.line"].search([("x4u_order", "=", order.name)]), line)
        self.assertFalse(line.x4u_invoice)
        invoice = order._create_invoices()
        invoice.action_post()
        line.invalidate_recordset()
        self.assertEqual(line.x4u_invoice, invoice.name)
