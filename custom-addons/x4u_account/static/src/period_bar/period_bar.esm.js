/** Spec §36: From - To above Profit and Loss. The dates go in the context of every call of the OCA widget: the
 * figures, Print, Export and the entries behind a figure. */
import {KeepLast} from "@web/core/utils/concurrency";
import {MisReportWidget} from "@mis_builder/components/mis_report_widget.esm";
import {patch} from "@web/core/utils/patch";
import {serializeDate} from "@web/core/l10n/dates";

/** The dates of each report opened, by its breadcrumb: Odoo builds the screen again when the user comes back from
 * the entries of a figure, and only the breadcrumb is still the same. */
const chosen = new Map();

patch(MisReportWidget.prototype, {
    setup() {
        super.setup(...arguments);
        // Always day first, as in the ledgers (spec §30).
        this.x4uDateFormat = "dd/MM/yyyy";
        this.x4uLast = new KeepLast();
        Object.assign(this.state, {
            x4u_choose_period: false,
            x4u_from: false,
            x4u_to: false,
            ...chosen.get(this.x4uScreen),
        });
    },

    get x4uScreen() {
        return this.env.config?.breadcrumbs?.at(-1)?.jsId;
    },

    async willStart() {
        const [report] = await this.orm.read("mis.report.instance", [this._instanceId()], ["x4u_choose_period"]);
        this.state.x4u_choose_period = report.x4u_choose_period;
        return super.willStart(...arguments);
    },

    get context() {
        const {x4u_choose_period, x4u_from, x4u_to} = this.state;
        if (!x4u_choose_period || !x4u_from || !x4u_to) {
            return super.context;
        }
        return {...super.context, x4u_date_from: serializeDate(x4u_from), x4u_date_to: serializeDate(x4u_to)};
    },

    /** The last dates chosen win, also when the figures of the ones before arrive after them. */
    async refresh() {
        this.state.mis_report_data = await this.x4uLast.add(
            this.orm.call("mis.report.instance", "compute", [this._instanceId()], {context: this.context})
        );
    },

    /** One date is enough for a month: 01/04 alone is April. */
    x4uSetDates(values) {
        let {x4u_from: from, x4u_to: to} = {...this.state, ...values};
        if (from && to && from > to) {
            // The other date belongs to the period chosen before.
            from = "x4u_from" in values && from;
            to = "x4u_to" in values && to;
        }
        if (from && !to && !("x4u_to" in values)) {
            to = from.endOf("month").startOf("day");
        } else if (to && !from && !("x4u_from" in values)) {
            from = to.startOf("month");
        }
        const dates = {x4u_from: from || false, x4u_to: to || false};
        Object.assign(this.state, dates);
        if (this.x4uScreen) {
            chosen.set(this.x4uScreen, dates);
        }
        this.refresh();
    },
});
