from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import X4uJobOrderCommon


@tagged("post_install", "-at_install")
class TestChangeParts(X4uJobOrderCommon):
    """Spec v0.16 (the user, 2026-12-09): a part of the bill of materials (the canopy) changed on the
    Components tab of a Job Order for another one from stock, before Deliver Materials (K1), and the
    products held in stock first where a part is searched (K2)."""

    def _parts(self, production):
        return production.move_raw_ids.filtered(lambda m: m.state != "cancel")

    def _said(self, production, text):
        return any(text in (message.body or "") for message in production.message_ids)

    def _change(self, production, remove=None, add=None, user=None):
        """The Components tab, as the Operation Manager: delete the line of `remove`, add `add`. The
        test Form takes the context of the last move_raw_ids of the form (the Parts tab), so the
        defaults the Components tab gives a new line in the browser are passed here."""
        record = production.with_user(user or self.operation).with_context(
            default_location_id=production.location_src_id.id,
            default_location_dest_id=production.production_location_id.id,
            default_warehouse_id=production.warehouse_id.id,
            default_raw_material_production_id=production.id,
            default_picking_type_id=production.picking_type_id.id,
            default_company_id=production.company_id.id,
            default_date=production.date_start,
            default_state="draft",
        )
        with Form(record) as form:
            if remove:
                for index, vals in enumerate(form.move_raw_ids._records):
                    product = vals.get("product_id")
                    if (product[0] if isinstance(product, (list, tuple)) else product) == remove.id:
                        form.move_raw_ids.remove(index)
                        break
                else:
                    raise AssertionError("%s is not a part of %s" % (remove.name, production.name))
            if add:
                with form.move_raw_ids.new() as line:
                    line.product_id = add
                    line.product_uom_qty = 1

    # T60 (K1): the canopy of the bill of materials leaves with its Pick Components move and its line
    # in the material request; the canopy from stock takes its place, and nothing is bought for it
    def test_swap_canopy_for_one_in_stock(self):
        self._stock(self.body_open, 1)
        _order, production = self._sell()
        canopy = self._parts(production).filtered(lambda m: m.product_id == self.body_canopy)
        canopy_line = canopy.move_orig_ids._x4u_request_lines()
        self.assertTrue(canopy_line, "the canopy is not in stock, so it is requested")
        self._change(production, remove=self.body_canopy, add=self.body_open)
        self.assertEqual(production.state, "confirmed")
        self.assertEqual(
            self._parts(production).product_id, self.engine | self.alt_stamford | self.body_open
        )
        self.assertFalse(canopy.exists(), "the canopy line is deleted")
        self.assertTrue(canopy_line.cancelled, "it leaves the material request")
        body = self._parts(production).filtered(lambda m: m.product_id == self.body_open)
        self.assertTrue(body.move_orig_ids, "it goes to the factory by Pick Components")
        self.assertFalse(body.move_orig_ids._x4u_request_lines(), "the stock covers it (F3)")
        self.assertEqual(body.x4u_part_status, "from_stock")
        pick = production.picking_ids.filtered(lambda p: p.picking_type_id == self.warehouse.pbm_type_id)
        self.assertNotIn(self.body_canopy, pick.move_ids.product_id)
        self.assertTrue(self._said(production, "Part removed: X4U Test Body Canopy"))
        self.assertTrue(self._said(production, "Part added: X4U Test Body Open"))
        self.assertEqual(production.x4u_job_state, "waiting_parts")
        # The engine and the alternator come in: the open body goes to the factory with them.
        self._stock(self.engine, 1)
        self._stock(self.alt_stamford, 1)
        self.assertEqual(production.x4u_job_state, "parts_ready")
        self._deliver_materials(production)
        self.assertEqual(production.x4u_job_state, "material_delivered")
        stock = self.warehouse.lot_stock_id
        self.assertEqual(self.body_open.with_context(location=stock.id).qty_available, 0)

    # K1: a part on its way to the factory stays; only the Operation Manager or the GM changes them
    def test_no_change_after_deliver_materials(self):
        for part in (self.engine, self.alt_stamford, self.body_canopy, self.body_open):
            self._stock(part, 1)
        _order, production = self._sell()
        canopy = self._parts(production).filtered(lambda m: m.product_id == self.body_canopy)
        with self.assertRaises(UserError, msg="the Storekeeper delivers, he does not choose the parts"):
            canopy.with_user(self.storekeeper).unlink()
        self._deliver_materials(production)
        with self.assertRaises(UserError):
            self._change(production, remove=self.body_canopy, add=self.body_open)
        self.assertEqual(self._parts(production).product_id, self.engine | self.alt_stamford | self.body_canopy)

    # K1 / C4: a canopy already on an RFQ stays bought; it comes in free in stock for another Job Order
    def test_ordered_part_stays_bought(self):
        self._stock(self.body_open, 1)
        _order, production = self._sell()
        self._order_parts(production)
        canopy_line = production._x4u_component_moves()._x4u_request_lines().filtered(
            lambda line: line.product_id == self.body_canopy
        )
        self._change(production, remove=self.body_canopy, add=self.body_open)
        self.assertFalse(canopy_line.cancelled, "Purchasing already ordered it")
        self.assertTrue(self._said(production, "Already ordered"))

    # K1: the canopy serial chosen on the Serial tab is let go with its canopy
    def test_chosen_serial_let_go(self):
        self._stock(self.body_canopy, 1)
        self._stock(self.body_open, 1)
        _order, production = self._sell()
        lot = self._lots(self.body_canopy)
        production.with_user(self.operation).x4u_body_lot_id = lot
        self._change(production, remove=self.body_canopy, add=self.body_open)
        self.assertFalse(production.x4u_body_lot_id)
        production.with_user(self.operation).x4u_body_lot_id = self._lots(self.body_open)
        self.assertEqual(production.x4u_body_lot_id.product_id, self.body_open)

    # T62 (K3): no generator among the parts of the Components tab, in its search and its Catalog
    def test_no_generator_as_a_part(self):
        _order, production = self._sell()
        other_generator = self.env["product.product"].create(
            {
                "name": "X4U Test Other Generator Silent Canopy",
                "categ_id": self.env.ref("x4u_setup_base.categ_generators").id,
                "is_storable": True,
                "x4u_is_generator": True,
                "x4u_kva_prime": 100.0,
                "x4u_kva_standby": 110.0,
            }
        )
        arch = etree.fromstring(self.env["mrp.production"].get_view(view_type="form")["arch"])
        [field] = arch.xpath("//page[@name='components']/field[@name='move_raw_ids']/list/field[@name='product_id']")
        self.assertIn("('x4u_is_generator', '=', False)", field.get("domain"))
        self.assertIn("'x4u_stock_first': True", field.get("context"))
        catalog = self.env["product.product"].search(production._get_product_catalog_domain())
        self.assertIn(self.body_canopy, catalog)
        self.assertNotIn(other_generator, catalog)

    # T61 (K2): where a part is chosen, the products held in stock come first
    def test_stock_first_in_search(self):
        self._stock(self.body_open, 1)
        Product = self.env["product.product"].with_user(self.operation)
        domain = [("id", "in", (self.body_canopy | self.body_open).ids)]
        plain = Product.name_search("X4U Test Body", domain, limit=1)
        self.assertEqual(plain[0][0], self.body_canopy.id, "alphabetical without the stock")
        first = Product.with_context(x4u_stock_first=True).name_search("X4U Test Body", domain, limit=1)
        self.assertEqual(first[0][0], self.body_open.id)
        both = Product.with_context(x4u_stock_first=True).name_search("X4U Test Body", domain, limit=8)
        self.assertEqual([product_id for product_id, _name in both], [self.body_open.id, self.body_canopy.id])
