import base64

from odoo.tests import HttpCase, tagged

from odoo.addons.x4u_theme.controllers.main import EMPTY_PNG

PNG_RED = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=="
)


@tagged("post_install", "-at_install")
class TestX4uTheme(HttpCase):
    def test_navbar_logo(self):
        """Without an uploaded logo the navbar gets an empty image; with one, that logo."""
        self.authenticate("admin", "admin")
        company = self.env.ref("base.main_company")
        company.x4u_navbar_logo = False
        response = self.url_open("/x4u_theme/navbar_logo")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, EMPTY_PNG)
        company.x4u_navbar_logo = base64.b64encode(PNG_RED)
        response = self.url_open("/x4u_theme/navbar_logo")
        self.assertEqual(response.content, PNG_RED)
        self.assertEqual(response.headers["Content-Type"], "image/png")

    def test_navbar_logo_needs_login(self):
        response = self.url_open("/x4u_theme/navbar_logo", allow_redirects=False)
        self.assertNotEqual(response.status_code, 200)

    def test_login_page(self):
        """The branded login page asks for a username."""
        page = self.url_open("/web/login").text
        self.assertIn("o_x4u_login", page)
        self.assertIn('placeholder="Username or email"', page)


@tagged("post_install", "-at_install")
class TestX4uHome(HttpCase):
    def test_home_is_the_start_page(self):
        """Every internal user starts on the Home page, new users too; a chosen start page stays."""
        from odoo.addons.x4u_theme.hooks import set_home_action

        home = self.env.ref("x4u_theme.action_x4u_home")
        self.assertEqual(home.tag, "x4u_home")
        menu = self.env.ref("x4u_theme.menu_x4u_home")
        self.assertFalse(menu.parent_id)
        self.assertEqual(menu.action.id, home.id)
        internal = self.env["res.users"].search([("share", "=", False)])
        self.assertEqual(internal.action_id.ids, home.ids)
        new = self.env["res.users"].create({"name": "X4U Home New", "login": "x4u_home_new"})
        self.assertEqual(new.action_id.id, home.id)
        other = self.env.ref("base.action_res_users")
        new.action_id = other.id
        set_home_action(self.env)
        self.assertEqual(new.action_id.id, other.id, "a start page someone chose is kept")


@tagged("post_install", "-at_install")
class TestX4uEnvironment(HttpCase):
    def test_training_label(self):
        """The training database says "Training" to the web client; the real one says nothing."""
        ICP = self.env["ir.config_parameter"].sudo()
        self.authenticate("admin", "admin")
        ICP.set_param("x4u_theme.environment_label", False)
        self.assertIn('"x4u_environment_label": ""', self.url_open("/odoo").text)
        ICP.set_param("x4u_theme.environment_label", "Training")
        self.assertIn('"x4u_environment_label": "Training"', self.url_open("/odoo").text)

    def test_system_name(self):
        """A real system says its name on the login page and in the navbar, without the practice note."""
        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param("x4u_theme.environment_label", False)
        ICP.set_param("x4u_theme.system_name", False)
        self.assertNotIn("o_x4u_login_system", self.url_open("/web/login").text)
        ICP.set_param("x4u_theme.system_name", "4U / 2027")
        self.assertRegex(self.url_open("/web/login").text, r'o_x4u_login_system">\s*4U / 2027')
        self.authenticate("admin", "admin")
        page = self.url_open("/odoo").text
        self.assertIn('"x4u_system_name": "4U / 2027"', page)
        self.assertIn('"x4u_environment_label": ""', page, "a name is not the training label")

    def test_login_page_has_no_database_manager_link(self):
        page = self.url_open("/web/login").text
        self.assertNotIn("/web/database/manager", page)
