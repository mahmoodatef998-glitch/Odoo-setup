import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";

const EVERY = 60 * 1000;

/**
 * The reminders of the user's notes: asked every minute, so they work on a system without
 * scheduled actions too. A reminder stays on the screen until it is answered.
 */
export const x4uNoteReminderService = {
    dependencies: ["action", "notification", "orm"],

    start(env, { action, notification, orm }) {
        const shown = new Map(); // note id -> close the message

        function show(note) {
            let answered = false;
            const answer = async (method) => {
                answered = true;
                close();
                await orm.call("x4u.note", method, [[note.id]]);
            };
            const close = notification.add(note.preview || _t("You asked to be reminded of this note."), {
                title: _t("Reminder: %s", note.name),
                type: "warning",
                sticky: true,
                onClose: () => {
                    // Closed with its x: seen. Closed by us (answered elsewhere): nothing to save.
                    if (!answered && shown.has(note.id)) {
                        orm.call("x4u.note", "action_remind_seen", [[note.id]]);
                    }
                    shown.delete(note.id);
                },
                buttons: [
                    { name: _t("OK"), primary: true, onClick: () => answer("action_remind_seen") },
                    {
                        name: _t("Open"),
                        onClick: async () => {
                            await answer("action_remind_seen");
                            await action.doAction({
                                type: "ir.actions.act_window",
                                res_model: "x4u.note",
                                res_id: note.id,
                                views: [[false, "form"]],
                            });
                        },
                    },
                    { name: _t("In 1 hour"), onClick: () => answer("action_remind_later") },
                ],
            });
            shown.set(note.id, close);
            // Another window in front: the computer's own notification, when the user allowed it.
            if (document.hidden && browser.Notification?.permission === "granted") {
                try {
                    new browser.Notification(_t("Reminder: %s", note.name), { body: note.preview, tag: `x4u-note-${note.id}` });
                } catch {
                    // Phones refuse it outside a service worker: the message on the screen is enough.
                }
            }
        }

        async function check() {
            try {
                const due = await orm.silent.call("x4u.note", "get_due_reminders", []);
                const ids = new Set(due.map((note) => note.id));
                for (const [id, close] of [...shown]) {
                    if (!ids.has(id)) {
                        shown.delete(id); // answered in another tab, moved or deleted
                        close();
                    }
                }
                due.filter((note) => !shown.has(note.id)).forEach(show);
            } catch {
                // No connection or signed out: asked again in a minute.
            }
        }

        browser.setTimeout(check, 3000);
        browser.setInterval(check, EVERY);
    },
};

registry.category("services").add("x4u_note_reminder", x4uNoteReminderService);
