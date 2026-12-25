import { session } from "@web/session";
import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";

patch(NavBar.prototype, {
    /** "Training" on the training database, empty on the real one. */
    get x4uEnvironmentLabel() {
        return session.x4u_environment_label || "";
    },
    /** The name of a real system: "4U / 2026", "4U / 2027". */
    get x4uSystemName() {
        return session.x4u_system_name || "";
    },
});
