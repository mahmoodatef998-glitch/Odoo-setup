from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestGensetBodyNames(TransactionCase):
    """The user, 2026-12-22: a canopy is found by "genset body", not among every "Silent Canopy" generator."""

    def test_canopies_renamed(self):
        bodies = self.env.ref("x4u_setup_base.categ_bodies")
        Template = self.env["product.template"]
        catalog = Template.create({"name": "Silent Canopy 4U-T100", "categ_id": bodies.id})
        typed = Template.create({"name": "CANOPY FOR PERKINS", "categ_id": bodies.id})
        body = Template.create({"name": "Canopy Body 100 kVA", "categ_id": bodies.id})
        generator = Template.create({"name": "Test Generator 100 kVA, Silent Canopy"})
        Template._x4u_rename_canopies()
        self.assertEqual(catalog.name, "Genset Body 4U-T100")
        self.assertEqual(typed.name, "GENSET BODY FOR PERKINS")
        self.assertEqual(body.name, "Genset Body 100 kVA")
        self.assertEqual(generator.name, "Test Generator 100 kVA, Silent Canopy", "a generator keeps its name")
        found = self.env["product.product"].name_search("genset body", limit=200)
        names = [name for _id, name in found]
        self.assertTrue(any("Genset Body 4U-T100" in n for n in names))
        self.assertFalse(any("Generator" in n for n in names))
