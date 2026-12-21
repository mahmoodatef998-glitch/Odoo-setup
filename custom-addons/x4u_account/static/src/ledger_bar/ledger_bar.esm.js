/** Spec §30: the bar above the ledgers: what to look in (Customers, Suppliers, Bank, Stock) before searching, and
 * the dates From - To. Both are filters of the search box, so the totals and Download follow them. */
import {Component} from "@odoo/owl";
import {DateTimeInput} from "@web/core/datetime/datetime_input";
import {Layout} from "@web/search/layout";
import {ListController} from "@web/views/list/list_controller";
import {deserializeDate, formatDate, serializeDate} from "@web/core/l10n/dates";
import {patch} from "@web/core/utils/patch";
import {useBus, useService} from "@web/core/utils/hooks";

/** Always day first, as on the Excel, the PDF and in the UAE: 10/11 is 10 November, also for a US English login. */
const DATE_FORMAT = "dd/MM/yyyy";

const PARTS = [
    {name: "x4u_customers", label: "Customers", byPartner: true},
    {name: "x4u_suppliers", label: "Suppliers", byPartner: true},
    {name: "x4u_bank", label: "Bank & Cash"},
    {name: "x4u_stock", label: "Stock"},
];
const PART_NAMES = PARTS.map((part) => part.name);

export class X4uLedgerBar extends Component {
    static template = "x4u_account.LedgerBar";
    static components = {DateTimeInput};
    static props = {getParams: Function, statement: Boolean};

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.searchModel = this.env.searchModel;
        this.dateFormat = DATE_FORMAT;
        useBus(this.searchModel, "update", () => this.render());
    }

    // ---- what to look in

    get parts() {
        const items = this.searchModel.getSearchItems((item) => PART_NAMES.includes(item.name));
        return PARTS.flatMap((part) => {
            const item = items.find((found) => found.name === part.name);
            return item ? [{...part, id: item.id, groupId: item.groupId, isActive: item.isActive}] : [];
        });
    }

    get allParts() {
        return !this.parts.some((part) => part.isActive);
    }

    setPart(part) {
        const model = this.searchModel;
        this.change(() => {
            const wasByPartner = this.parts.some((other) => other.isActive && other.byPartner);
            model.deactivateGroup(this.parts[0].groupId);
            if (part) {
                model.toggleSearchItem(part.id);
            }
            // A customer on each line, unless the user chose a Group By.
            const groups = model.getSearchItems(
                (item) => ["groupBy", "dateGroupBy"].includes(item.type) && item.isActive
            );
            const [byPartner] = model.getSearchItems((item) => item.name === "group_by_partner");
            const onlyByPartner = groups.length === 1 && groups[0].id === byPartner?.id;
            if (byPartner && part?.byPartner && !groups.length) {
                model.toggleSearchItem(byPartner.id);
            } else if (!part?.byPartner && wasByPartner && onlyByPartner) {
                model.toggleSearchItem(byPartner.id);
            }
        });
    }

    // ---- the dates

    /** Our own filters: kept out of the Filters menu, so getSearchItems does not give them. */
    get dateItems() {
        return Object.values(this.searchModel.searchItems).filter((item) => item.x4uDates);
    }

    get dates() {
        const active = this.searchModel.query.map((elem) => elem.searchItemId);
        const item = this.dateItems.find((found) => active.includes(found.id));
        const {from, to, thisYear} = item?.x4uDates || {};
        return {from: from ? deserializeDate(from) : false, to: to ? deserializeDate(to) : false, thisYear};
    }

    setDates(values) {
        const model = this.searchModel;
        let {from, to, thisYear} = {...this.dates, ...values};
        if (from && to && from > to) {
            // The other date belongs to the period chosen before.
            from = "from" in values ? from : false;
            to = "to" in values ? to : false;
        }
        this.change(() => {
            for (const item of this.dateItems) {
                model.deactivateGroup(item.groupId);
                delete model.searchItems[item.id];
            }
            const [year] = model.getSearchItems((item) => item.name === "x4u_this_year");
            if (!from && !to) {
                if (thisYear && year && !year.isActive) {
                    model.toggleSearchItem(year.id);
                }
                return;
            }
            if (year?.isActive) {
                thisYear = true;
            }
            // This Year and the Date filter would hide the days outside them.
            for (const item of model.getSearchItems((found) => found.isActive)) {
                if (item.name === "x4u_this_year" || (item.type === "dateFilter" && item.fieldName === "date")) {
                    model.query = model.query.filter((elem) => elem.searchItemId !== item.id);
                }
            }
            const domain = [];
            const words = [];
            if (from) {
                domain.push(`("date", ">=", "${serializeDate(from)}")`);
                words.push(`From ${formatDate(from, {format: DATE_FORMAT})}`);
            }
            if (to) {
                domain.push(`("date", "<=", "${serializeDate(to)}")`);
                words.push(`${from ? "to" : "To"} ${formatDate(to, {format: DATE_FORMAT})}`);
            }
            model.createNewFilters([
                {
                    description: words.join(" "),
                    domain: `[${domain.join(", ")}]`,
                    invisible: "True",
                    // As text: Odoo keeps the search as JSON while an entry is open.
                    x4uDates: {from: from && serializeDate(from), to: to && serializeDate(to), thisYear},
                },
            ]);
        });
    }

    // ---- the statement of account (spec §31)

    /** In the General Ledger, only where the lines are the customers' or the suppliers'. */
    get statementSide() {
        const part = this.parts.find((found) => found.isActive);
        return {x4u_customers: "customer", x4u_suppliers: "supplier"}[part?.name] || "";
    }

    get hasStatement() {
        return this.props.statement && (!this.parts.length || Boolean(this.statementSide));
    }

    /** For the customers ticked, or all those on the screen. */
    async openStatement() {
        const {domain, ids} = await this.props.getParams();
        const {from, to} = this.dates;
        const params = {
            domain,
            ids,
            side: this.statementSide,
            date_from: from && serializeDate(from),
            date_to: to && serializeDate(to),
        };
        this.action.doAction(await this.orm.call("x4u.statement", "x4u_open", [params]));
    }

    /** Several changes of the search, and one reload. */
    change(action) {
        const model = this.searchModel;
        model.blockNotification = true;
        try {
            action();
        } finally {
            model.blockNotification = false;
        }
        model._notify();
    }
}

patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);
        const {resModel, context} = this.props;
        const ledger = resModel === "account.move.line" && context.x4u_ledger_bar && !this.env.inDialog;
        this.x4uLedgerBar = ledger ? X4uLedgerBar : null;
        this.x4uStatement = Boolean(context.x4u_statement);
    },

    /** Spec §31: a click anywhere on a line of a ledger opens its invoice, payment or entry. */
    async openRecord(record) {
        if (!this.x4uLedgerBar) {
            return super.openRecord(...arguments);
        }
        return this.actionService.doActionButton({
            type: "object",
            name: "action_open_business_doc",
            resModel: record.resModel,
            resId: record.resId,
        });
    },
});

patch(Layout.prototype, {
    get controlPanelSlots() {
        const slots = super.controlPanelSlots;
        delete slots["x4u-ledger-bar"];
        return slots;
    },
});
