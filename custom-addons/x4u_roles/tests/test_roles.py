from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

# x4u_job_order spec v0.9 E1: changes a serial after the receipt.
EDIT_SERIALS = "x4u_job_order.group_x4u_edit_serials"
# Manufacturing app, read only, for the buyers (2026-11-23).
MRP_VIEWER = "x4u_roles.group_x4u_mrp_viewer"
MANAGERS = {
    "sales_team.group_sale_manager",
    "purchase.group_purchase_manager",
    "purchase_request.group_purchase_request_manager",
    "stock.group_stock_manager",
    "mrp.group_mrp_manager",
    "quality_control_oca.group_quality_control_manager",
    "account.group_account_manager",
    "account.group_account_user",
    "hr.group_hr_manager",
    "hr_holidays.group_hr_holidays_manager",
    "payroll.group_payroll_manager",
}
# Role -> (groups it must give, groups it must not give)
ROLES = {
    "role_salesperson": (
        {"sales_team.group_sale_salesman"},
        {
            "sales_team.group_sale_manager",
            "purchase.group_purchase_user",
            "stock.group_stock_user",
            "base.group_system",
            "account.group_account_user",
            "hr.group_hr_user",
            "payroll.group_payroll_user",
        },
    ),
    "role_sales_manager": ({"sales_team.group_sale_manager"}, {"purchase.group_purchase_user"}),
    "role_purchasing_officer": (
        {
            "purchase.group_purchase_user",
            "purchase_request.group_purchase_request_manager",
            "base.group_partner_manager",
            "x4u_job_order.group_x4u_job_order_viewer",
            # Receives purchases and writes their serials (x4u_job_order spec v0.8 N2).
            "stock.group_stock_user",
            "x4u_roles.group_x4u_receipts_only",
            MRP_VIEWER,
        },
        {
            "purchase.group_purchase_manager",
            "sales_team.group_sale_salesman",
            "mrp.group_mrp_user",
            "stock.group_stock_manager",
            EDIT_SERIALS,
        },
    ),
    "role_general_manager": (MANAGERS | {EDIT_SERIALS}, {"base.group_system"}),
    "role_storekeeper": (
        {"stock.group_stock_user", "x4u_job_order.group_x4u_job_order_viewer"},
        {"stock.group_stock_manager", "sales_team.group_sale_salesman", "mrp.group_mrp_user", EDIT_SERIALS},
    ),
    # One person buys and runs the store (2026-11-21): no Receipts Only, no PO approval.
    "role_purchasing_storekeeper": (
        {
            # The user, 2026-11-26: every right on Purchase and Inventory, approving his own POs.
            "purchase.group_purchase_manager",
            "purchase_request.group_purchase_request_manager",
            "base.group_partner_manager",
            "stock.group_stock_manager",
            "x4u_job_order.group_x4u_job_order_viewer",
            MRP_VIEWER,
        },
        {
            "x4u_roles.group_x4u_receipts_only",
            "sales_team.group_sale_salesman",
            "mrp.group_mrp_user",
            EDIT_SERIALS,
        },
    ),
    # Operation Manager (spec v0.4): finishes the Job Orders; v0.9: Use CKD, changes serials.
    # The Operation Manager approves purchase orders too (the user, 2026-11-20).
    # 2026-11-21: like the General Manager, everything but Settings.
    "role_production": (MANAGERS | {EDIT_SERIALS}, {"base.group_system", "base.group_erp_manager"}),
    "role_quality_inspector": (
        {"quality_control_oca.group_quality_control_user", "x4u_job_order.group_x4u_job_order_viewer"},
        {"quality_control_oca.group_quality_control_manager", "sales_team.group_sale_salesman", "mrp.group_mrp_user"},
    ),
    "role_accountant": (
        {
            "account.group_account_manager",
            "account.group_account_user",
            "payroll.group_payroll_manager",
            "hr.group_hr_user",
            "hr_attendance.group_hr_attendance_manager",
            "base.group_partner_manager",
        },
        {"purchase.group_purchase_user", "sales_team.group_sale_salesman", "hr.group_hr_manager"},
    ),
    "role_administrator": (MANAGERS | {"base.group_system", EDIT_SERIALS}, set()),
}


@tagged("post_install", "-at_install")
class TestRoles(TransactionCase):
    def _user(self, *roles):
        user = new_test_user(self.env, login="x4u_role_%s" % "_".join(roles), groups="base.group_user")
        user.write({"role_line_ids": [Command.create({"role_id": self.env.ref("x4u_roles." + r).id}) for r in roles]})
        return user

    def test_each_role_gives_exactly_its_rights(self):
        for role, (given, not_given) in ROLES.items():
            user = self._user(role)
            for group in given:
                self.assertTrue(user.has_group(group), "%s should give %s" % (role, group))
            for group in not_given:
                self.assertFalse(user.has_group(group), "%s should not give %s" % (role, group))

    def test_only_the_general_manager_approves_purchases(self):
        """The GM, the Operation Manager (2026-11-20), the Administrator and Purchasing & Storekeeper
        (2026-11-26) approve; the Purchasing Officer who makes the RFQ does not."""
        self.assertFalse(self._user("role_purchasing_officer").has_group("purchase.group_purchase_manager"))
        for role in ("role_general_manager", "role_production", "role_administrator", "role_purchasing_storekeeper"):
            self.assertTrue(self._user(role).has_group("purchase.group_purchase_manager"), role)

    def test_apps_menu_for_the_administrator_only(self):
        """Settings and Apps stay with the Administrator (2026-11-21)."""
        apps = self.env.ref("base.menu_management")
        self.assertIn(self.env.ref("base.group_system"), apps.groups_id)
        for role in ("role_production", "role_general_manager"):
            menus = self.env["ir.ui.menu"].with_user(self._user(role))._visible_menu_ids()
            self.assertNotIn(apps.id, menus, role)
        self.assertIn(apps.id, self.env["ir.ui.menu"].with_user(self._user("role_administrator"))._visible_menu_ids())

    def test_buyers_see_manufacturing_read_only(self):
        """The buyers open the Manufacturing app and read its orders and bills of materials; they
        change nothing (the user, 2026-11-23). Storekeeper and Salesperson do not see the app."""
        root = self.env.ref("mrp.menu_mrp_root")
        # x4u_account spec §20 P1 (when installed): a product kept in stock is in a stock category.
        categ = self.env.ref("x4u_setup_base.categ_components", raise_if_not_found=False)
        values = {"is_storable": True, **({"categ_id": categ.id} if categ else {})}
        product = self.env["product.product"].create({"name": "X4U Test MRP Viewer", **values})
        component = self.env["product.product"].create({"name": "X4U Test MRP Viewer Part", **values})
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": product.product_tmpl_id.id,
                "bom_line_ids": [Command.create({"product_id": component.id, "product_qty": 2})],
            }
        )
        production = self.env["mrp.production"].create({"product_id": product.id, "bom_id": bom.id})
        for role in ("role_purchasing_officer", "role_purchasing_storekeeper"):
            buyer = self._user(role)
            self.assertIn(root.id, self.env["ir.ui.menu"].with_user(buyer)._visible_menu_ids(), role)
            self.assertEqual(production.with_user(buyer).read(["name", "state"])[0]["state"], "draft")
            self.assertTrue(bom.with_user(buyer).bom_line_ids.read(["product_qty"]))
            with self.assertRaises(AccessError, msg=role):
                production.with_user(buyer).write({"product_qty": 5})
            with self.assertRaises(AccessError, msg=role):
                bom.with_user(buyer).write({"code": "X"})
        for role in ("role_storekeeper", "role_salesperson"):
            self.assertNotIn(root.id, self.env["ir.ui.menu"].with_user(self._user(role))._visible_menu_ids(), role)

    def test_no_free_sign_up(self):
        """Pilot server (2026-11-21): nobody makes an account from the login page."""
        self.assertEqual(self.env["ir.config_parameter"].sudo().get_param("auth_signup.invitation_scope"), "b2b")

    def test_changing_the_role_removes_the_old_rights(self):
        user = self._user("role_storekeeper")
        self.assertTrue(user.has_group("stock.group_stock_user"))
        user.write(
            {
                "role_line_ids": [Command.clear()]
                + [Command.create({"role_id": self.env.ref("x4u_roles.role_salesperson").id})]
            }
        )
        self.assertFalse(user.has_group("stock.group_stock_user"))
        self.assertTrue(user.has_group("sales_team.group_sale_salesman"))

    # x4u_job_order spec v0.8 N2 (T21): Purchasing receives an engine with its serial, and changes
    # no other transfer and no stock count
    def test_purchasing_receives_only(self):
        buyer = self._user("role_purchasing_officer")
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.env.company.id)], limit=1)
        engine = self.env["product.product"].create(
            {
                "name": "X4U Test Role Engine",
                "is_storable": True,
                "categ_id": self.env.ref("x4u_setup_base.categ_engines").id,
            }
        )
        self.assertEqual(engine.tracking, "serial")
        suppliers = self.env.ref("stock.stock_location_suppliers")
        customers = self.env.ref("stock.stock_location_customers")

        def transfer(picking_type, source, destination):
            picking = self.env["stock.picking"].create(
                {
                    "picking_type_id": picking_type.id,
                    "location_id": source.id,
                    "location_dest_id": destination.id,
                    "move_ids": [
                        Command.create(
                            {
                                "name": engine.name,
                                "product_id": engine.id,
                                "product_uom_qty": 1,
                                "product_uom": engine.uom_id.id,
                                "location_id": source.id,
                                "location_dest_id": destination.id,
                            }
                        )
                    ],
                }
            )
            picking.action_confirm()
            return picking

        receipt = transfer(warehouse.in_type_id, suppliers, warehouse.lot_stock_id).with_user(buyer)
        receipt.move_ids.quantity = 1
        receipt.move_ids.picked = True
        if "x4u_delivery_note_ids" in receipt._fields:  # x4u_purchase: the vendor's Delivery Note
            receipt.sudo().x4u_delivery_note_ids = [Command.create({"name": "DN.jpg", "raw": b"dn"})]
        # The user, 2026-11-25: Purchasing (also the storekeeper) receives, with the serial of each unit.
        with self.assertRaisesRegex(UserError, "serial"):
            receipt.button_validate()
        receipt.move_ids.move_line_ids.lot_name = "X4U-ROLE-E-1"
        receipt.button_validate()
        self.assertEqual(receipt.state, "done")

        delivery = transfer(warehouse.out_type_id, warehouse.lot_stock_id, customers)
        delivery.action_assign()
        with self.assertRaises(AccessError):
            delivery.with_user(buyer).move_ids.picked = True
            delivery.with_user(buyer).button_validate()
        quant = self.env["stock.quant"].search([("product_id", "=", engine.id), ("location_id", "=", warehouse.lot_stock_id.id)])
        with self.assertRaises(AccessError):
            quant.with_user(buyer).with_context(inventory_mode=True).action_apply_inventory()

    # x4u_job_order spec v0.9 E1-E2 (T32): after the receipt, only the Administrator, the GM and the
    # Operation Manager change a serial, and the chatter keeps the old one
    def test_who_changes_a_serial(self):
        engine = self.env["product.product"].create(
            {"name": "X4U Test Role Engine 2", "is_storable": True, "categ_id": self.env.ref("x4u_setup_base.categ_engines").id}
        )
        lot = self.env["stock.lot"].create({"name": "X4U-ROLE-E-2", "product_id": engine.id, "company_id": self.env.company.id})
        for role in ("role_storekeeper", "role_purchasing_officer"):
            with self.assertRaises(UserError, msg="%s changes no serial" % role):
                lot.with_user(self._user(role)).name = "X4U-ROLE-E-2B"
        self.assertEqual(lot.name, "X4U-ROLE-E-2")
        names = ["X4U-ROLE-E-2"]
        for role in ("role_production", "role_general_manager", "role_administrator"):
            names.append("X4U-ROLE-E-2-%s" % role)
            lot.with_user(self._user(role)).name = names[-1]
            self.assertEqual(lot.name, names[-1])
            # The chatter tracking is written when the transaction commits.
            self.env.cr.precommit.run()
        tracked = lot.message_ids.tracking_value_ids.filtered(lambda value: value.field_id.name == "name")
        self.assertEqual(sorted(tracked.mapped("old_value_char")), sorted(names[:-1]))
