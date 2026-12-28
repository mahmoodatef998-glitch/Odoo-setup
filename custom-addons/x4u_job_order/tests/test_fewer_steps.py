from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, new_test_user, tagged

from .common import X4uJobOrderCommon


@tagged("post_install", "-at_install")
class TestFewerSteps(X4uJobOrderCommon):
    """The user, 2026-11-26: fewer steps - the RFQs of a Job Order in one click, Deliver Materials
    filled with serials, Finish of one generator straight to its screen."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Like the Purchasing roles of x4u_roles: they manage the material requests.
        cls.buyer = new_test_user(
            cls.env,
            login="x4u_fewer_buyer",
            groups="base.group_user,purchase.group_purchase_user,purchase_request.group_purchase_request_manager",
        )

    def _components(self, production):
        moves = production.move_raw_ids
        return {role: moves.filtered(lambda m, r=role: m.x4u_role == r).product_id for role in ("engine", "alternator", "body")}

    # The user, 2026-11-26: a model Built from CKD - its CKD card is made, its Job Orders take it
    def test_model_built_from_ckd(self):
        template = self.variant.product_tmpl_id
        template.x4u_built_from_ckd = True
        ckd = self.variant.x4u_ckd_product_id
        self.assertTrue(ckd, "the CKD card of the variant")
        self.assertEqual(ckd.categ_id, self.env.ref("x4u_setup_base.categ_ckd"))
        self.assertEqual(ckd.tracking, "serial", "one serial, the engine's")
        self.assertIn(self.engine.name, ckd.name)
        self.assertIn(ckd, template.x4u_ckd_product_ids)
        template.write({"x4u_built_from_ckd": False})
        template.write({"x4u_built_from_ckd": True})
        self.assertEqual(self.variant.x4u_ckd_product_id, ckd, "the same card, not a second one")
        _order, production = self._sell()
        self.assertTrue(production.x4u_uses_ckd)
        roles = set(production.move_raw_ids.filtered(lambda m: m.state != "cancel").mapped("x4u_role"))
        self.assertIn("ckd", roles)
        self.assertFalse(roles & {"engine", "alternator"}, "the CKD instead of the engine and the alternator")
        requested = production._x4u_purchase_requests().line_ids.filtered(lambda line: not line.cancelled).product_id
        self.assertIn(ckd, requested, "the material request asks for the CKD")
        self.assertNotIn(self.engine, requested)

    # The user, 2026-11-26: on the PO - the engine, CKD ticked, its alternator: the line becomes the
    # full CKD at the same price, received with the engine's serial
    def test_ckd_on_the_purchase_order(self):
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor_engine.id,
                "order_line": [Command.create({"product_id": self.engine.id, "product_qty": 1, "price_unit": 31000.0})],
            }
        )
        line = order.order_line
        self.assertTrue(line.x4u_is_engine)
        line.write({"x4u_ckd": True, "x4u_ckd_alternator_id": self.alt_stamford.id})
        ckd = line.product_id
        self.assertEqual(ckd.categ_id, self.env.ref("x4u_setup_base.categ_ckd"))
        self.assertIn(self.engine.name, ckd.name)
        self.assertIn(self.alt_stamford.name, ckd.name)
        self.assertEqual(line.price_unit, 31000.0, "the price stays")
        again = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor_engine.id,
                "order_line": [Command.create({
                    "product_id": self.engine.id, "product_qty": 1, "price_unit": 30000.0,
                    "x4u_ckd": True, "x4u_ckd_alternator_id": self.alt_stamford.id,
                })],
            }
        )
        self.assertEqual(again.order_line.product_id, ckd, "the same CKD card")
        again.order_line.write({"x4u_ckd_alternator_id": self.alt_aqt.id})
        self.assertIn(self.alt_aqt.name, again.order_line.product_id.name, "another alternator: that pair's CKD")
        self.assertEqual(again.order_line.price_unit, 30000.0)
        again.order_line.write({"x4u_ckd": False})
        self.assertEqual(again.order_line.product_id, self.engine, "unticked: the engine again")
        order.button_confirm()
        receipt = order.picking_ids
        receipt.move_ids.x4u_serials = "X4U-CKD-E1"
        receipt.button_validate()
        self.assertEqual(receipt.state, "done")
        self.assertEqual(self._lots(ckd).mapped("name"), ["X4U-CKD-E1"], "one serial, the engine's")
        with self.assertRaisesRegex(UserError, "confirmed"):
            order.order_line.write({"x4u_ckd_alternator_id": self.alt_aqt.id})

    # Spec v0.20 (the user, 2026-12-28): CKD ticked under Deliver To, and a new alternator made there
    def test_ckd_order_with_a_new_alternator(self):
        buyer = self.buyer
        buyer.write({"groups_id": [Command.link(self.env.ref("product.group_product_manager").id), Command.link(self.env.ref("stock.group_stock_user").id)]})
        Alternator = self.env["product.product"].with_user(buyer).with_context(x4u_new_alternator=True)
        alternator = Alternator.browse(Alternator.name_create("Mecc Alte ECO38-2SN")[0])
        self.assertEqual(Alternator.name_create("mecc alte eco38-2sn")[0], alternator.id, "not made twice")
        # Create and edit, with a name pasted from Excel (spec v0.21).
        pasted = Alternator.create({"name": "Leroy-Somer  TAL-042 F\t "})
        self.env.invalidate_all()  # the next request, as on the screen
        self.assertEqual(pasted.name, "Leroy-Somer TAL-042 F")
        self.assertEqual(Alternator.name_create("leroy-somer TAL-042 F\t")[0], pasted.id)
        ckd = self.engine._x4u_ckd_for(self.engine, pasted)
        self.assertTrue(ckd.default_code.endswith("-Leroy-Somer TAL-042 F"))
        pasted.name = "Leroy-Somer TAL-044\t"
        self.env.invalidate_all()
        self.assertEqual(pasted.name, "Leroy-Somer TAL-044")
        self.assertEqual(alternator.categ_id, self.env.ref("x4u_setup_base.categ_alternators"))
        self.assertTrue(alternator.is_storable and alternator.purchase_ok and alternator.purchase_request)
        self.assertEqual(alternator.route_ids, self.env.ref("purchase_stock.route_warehouse0_buy") | self.env.ref("stock.route_warehouse0_mto"))
        form = Form(self.env["purchase.order"].with_user(buyer))
        form.partner_id = self.vendor_engine
        with form.order_line.new() as line:
            line.product_id = self.engine
            self.assertFalse(line.x4u_ckd, "an engine alone")
            line.price_unit = 40000.0
        form.x4u_ckd = True
        with form.order_line.edit(0) as line:
            self.assertTrue(line.x4u_ckd, "ticked with the order")
            line.x4u_ckd_alternator_id = alternator
        with form.order_line.new() as line:
            line.product_id = self.engine
            self.assertTrue(line.x4u_ckd, "an engine added after it too")
            line.x4u_ckd_alternator_id = alternator
            line.price_unit = 40000.0
        with form.order_line.new() as line:
            line.product_id = self.alt_stamford
            self.assertFalse(line.x4u_ckd, "a CKD starts from the engine")
        order = form.save()
        ckd = order.order_line[0].product_id
        self.assertEqual(ckd.categ_id, self.env.ref("x4u_setup_base.categ_ckd"))
        self.assertIn("ECO38-2SN", ckd.name)
        self.assertEqual(order.order_line[1].product_id, ckd)
        self.assertEqual(order.order_line[0].price_unit, 40000.0)
        with Form(order) as form:
            form.x4u_ckd = False
        self.assertEqual(order.order_line[:2].product_id, self.engine, "unticked: the engines again")
        with Form(order) as form:
            form.order_line.remove(2)
            form.order_line.remove(1)
            form.x4u_ckd = True
            with form.order_line.edit(0) as line:
                line.x4u_ckd_alternator_id = alternator
        order = order.with_env(self.env)  # the buyer's order may wait for an approval
        order.button_confirm()
        receipt = order.picking_ids
        receipt.move_ids.x4u_serials = "X4U-CKD-NEW"
        receipt.button_validate()
        self.assertEqual(receipt.state, "done")
        self.assertEqual(ckd.qty_available, 1.0, "in stock")
        lot = self._lots(ckd)
        self.assertEqual(lot.name, "X4U-CKD-NEW")
        self.assertEqual(sum(ckd.sudo().stock_valuation_layer_ids.mapped("value")), 40000.0, "at its price")

    def test_ckd_line_changed_or_without_alternator(self):
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor_engine.id,
                "order_line": [Command.create({"product_id": self.engine.id, "product_qty": 1, "x4u_ckd": True})],
            }
        )
        self.assertTrue(order.x4u_ckd, "a CKD line opens the CKD columns")
        with self.assertRaisesRegex(UserError, "choose its alternator"):
            order.button_confirm()
        order.order_line.x4u_ckd_alternator_id = self.alt_stamford
        with Form(order) as form, form.order_line.edit(0) as line:
            line.product_id = self.alt_aqt
        self.assertEqual(order.order_line.product_id, self.alt_aqt, "another product chosen stays")
        self.assertFalse(order.order_line.x4u_ckd)

    # The user, 2026-11-26: a product found by its serial; its tab says how many serials are in stock
    def test_serials_on_the_product(self):
        self._stock(self.engine, 2)
        self._stock(self.alt_stamford, 1)
        engine = self.engine.product_tmpl_id
        lots = self._lots(self.engine)
        self.assertTrue(engine.x4u_has_serials)
        self.assertEqual(engine.x4u_serial_count, 2)
        self.assertEqual(engine.x4u_serial_lot_ids, lots)
        Template = self.env["product.template"]
        self.assertEqual(Template.search([("x4u_serial_search", "ilike", lots[:1].name)]), engine)
        alternator = self.alt_stamford.product_tmpl_id
        serial = self.env["x4u.alternator.serial"].search([("product_id", "=", self.alt_stamford.id)])
        self.assertTrue(alternator.x4u_has_serials)
        self.assertEqual(alternator.x4u_serial_count, 1)
        self.assertEqual(alternator.x4u_serial_alternator_ids, serial)
        self.assertEqual(Template.search([("x4u_serial_search", "ilike", serial.name)]), alternator)
        self.assertFalse(Template.search([("x4u_serial_search", "ilike", "NO-SUCH-SERIAL-77")]))

    def test_buy_missing_parts(self):
        _order, production = self._sell()
        job = production.x4u_job_id
        lines = production._x4u_purchase_requests().line_ids
        self.assertTrue(lines, "nothing in stock: the parts are requested")
        for product in lines.product_id:
            vendor = self.vendor_engine if product == self.engine else self.vendor_aqt
            self.env["product.supplierinfo"].create({"partner_id": vendor.id, "product_tmpl_id": product.product_tmpl_id.id, "price": 100.0})
        action = job.with_user(self.buyer).action_buy_missing_parts()
        orders = self.env["purchase.order"].browse(action["domain"][0][2])
        self.assertEqual(set(orders.partner_id.ids), {self.vendor_engine.id, self.vendor_aqt.id}, "one RFQ per vendor")
        self.assertEqual(orders.order_line.product_id, lines.product_id)
        lines.invalidate_recordset()
        self.assertTrue(all(line.purchase_lines for line in lines))
        with self.assertRaisesRegex(UserError, "no part left to buy"):
            job.with_user(self.buyer).action_buy_missing_parts()

    def test_buy_missing_parts_needs_a_vendor(self):
        _order, production = self._sell()
        with self.assertRaisesRegex(UserError, "No vendor"):
            production.x4u_job_id.with_user(self.buyer).action_buy_missing_parts()

    def test_deliver_materials_suggests_the_oldest_serials(self):
        _order, probe = self._sell()
        parts = self._components(probe)
        for product in parts.values():
            self._stock(product, 2)
        _order, production = self._sell()
        action = production.x4u_job_id.action_deliver_materials()
        wizard = self.env[action["res_model"]].browse(action["res_id"])
        line = wizard.line_ids.filtered(lambda l: l.production_id == production)
        engines = self._lots(parts["engine"]).sorted("id")
        self.assertEqual(line.engine_lot_id, engines[:1], "the oldest engine serial")
        self.assertEqual(line.body_lot_id, self._lots(parts["body"]).sorted("id")[:1])
        self.assertTrue(line.alternator_serial_id, "an alternator serial from the receipt")
        wizard.action_confirm()
        self.assertEqual(production.x4u_job_state, "material_delivered")
        # One generator: Finish opens its own screen with the serials fitted.
        res = production.x4u_job_id.with_user(self.operation).action_finish()
        self.assertEqual(res["res_model"], "x4u.job.order.finish")

    def test_available_products_filter(self):
        """The accounting team, 2026-11-27: Inventory, Purchase and Sales open the products in stock."""
        stock_search = self.env.ref("stock.product_template_search_form_view_stock")
        for xmlid in (
            "stock.product_template_action_product",
            "purchase.product_normal_action_puchased",
            "sale.product_template_action",
        ):
            action = self.env.ref(xmlid)
            self.assertIn("search_default_real_stock_available", action.context, xmlid)
            self.assertEqual(action.search_view_id, stock_search, xmlid)
        # The filter is in the search view the three actions use.
        arch = self.env["product.template"].get_view(stock_search.id, "search")["arch"]
        self.assertIn('name="real_stock_available"', arch)

    def test_price_columns(self):
        """The user, 2026-11-27: each alternator's price in the 4U price lists, on the product screens."""
        values = self.env.ref("x4u_setup_base.attr_alternator_aqt") | self.env.ref(
            "x4u_setup_base.attr_alternator_leroy"
        ) | self.env.ref("x4u_setup_base.attr_alternator_stamford")
        template = self.env["product.template"].create(
            {
                "name": "X4U Test Priced Generator",
                # As in the catalog: a generator's price is only in the price lists.
                "list_price": 0.0,
                "attribute_line_ids": [
                    Command.create({"attribute_id": values.attribute_id.id, "value_ids": [Command.set(values.ids)]})
                ],
            }
        )
        # The alternator makes its variants on demand: each one offered gets its variant (as the catalog does).
        by_value = {
            ptav.product_attribute_value_id: template._create_product_variant(ptav)
            for ptav in template.attribute_line_ids.product_template_value_ids
        }
        standard = self.env.ref("x4u_setup_4u.pricelist_standard")
        for value, price in ((values[0], 10000.0), (values[1], 12000.5)):
            standard.item_ids = [
                Command.create(
                    {"applied_on": "0_product_variant", "product_id": by_value[value].id, "compute_price": "fixed", "fixed_price": price}
                )
            ]
        template.invalidate_recordset()
        parts = set(template.x4u_price_standard.split(" · "))
        self.assertEqual(parts, {"4U 10,000", "LS 12,000.50", "ST on request"})
        self.assertEqual(by_value[values[1]].x4u_price_standard, "12,000.50")
        self.assertEqual(by_value[values[2]].x4u_price_standard, "on request")
        self.assertTrue(template.x4u_price_export_usd)
        arch = self.env["product.template"].get_view(self.env.ref("product.product_template_tree_view").id, "list")["arch"]
        self.assertIn('name="x4u_price_standard"', arch)
