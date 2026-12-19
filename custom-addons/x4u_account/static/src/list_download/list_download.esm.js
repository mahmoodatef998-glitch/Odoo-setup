/** Spec §29: the Download button of the lists that are reports (the General Ledger, the partner ledgers,
 * the due lists...): PDF or Excel of what is on the screen - the filters, the groups, the columns. */
import {Component, useChildSubEnv} from "@odoo/owl";
import {Dropdown} from "@web/core/dropdown/dropdown";
import {DropdownItem} from "@web/core/dropdown/dropdown_item";
import {ListController} from "@web/views/list/list_controller";
import {download} from "@web/core/network/download";
import {getTicked, getTickedCount, getTickedDomain, untickAll} from "./group_select.esm";
import {evaluateBooleanExpr} from "@web/core/py_js/py";
import {patch} from "@web/core/utils/patch";
import {session} from "@web/session";
import {useService} from "@web/core/utils/hooks";

export class X4uListDownload extends Component {
    static template = "x4u_account.ListDownload";
    static components = {Dropdown, DropdownItem};
    static props = {grouped: Boolean, count: Number, getParams: Function};

    setup() {
        this.ui = useService("ui");
    }

    async onDownload(fileType, totals) {
        const params = await this.props.getParams();
        this.ui.block();
        try {
            await download({
                url: "/x4u_account/list_download",
                data: {data: JSON.stringify({...params, file_type: fileType, totals})},
            });
        } finally {
            this.ui.unblock();
        }
    }
}

patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);
        const models = session.x4u_download_models || [];
        const {resModel, context} = this.props;
        // Contacts are not a report: only Customer Balances and Vendor Balances.
        const report = models.includes(resModel) && (resModel !== "res.partner" || context.x4u_download);
        this.x4uDownload = report && !this.env.inDialog ? X4uListDownload : null;
        useChildSubEnv({x4uGroupSelect: Boolean(this.x4uDownload)});
    },

    /** How many lines the Download button takes when some are ticked, 0 for the whole list. */
    get x4uTickedCount() {
        const {root} = this.model;
        if (root.isDomainSelected) {
            return 0;
        }
        return root.isGrouped ? getTickedCount(getTicked(root)) : this.nbSelected;
    },

    async onUnselectAll() {
        if (this.x4uDownload && this.model.root.isGrouped) {
            return untickAll(this.model.root);
        }
        return super.onUnselectAll();
    },

    discardSelection() {
        if (this.x4uDownload && this.model.root.isGrouped) {
            return untickAll(this.model.root);
        }
        return super.discardSelection();
    },

    /** What the server needs to write the list again. */
    async x4uDownloadParams() {
        const {root} = this.model;
        const filters = this.env.searchModel.facets
            .filter((facet) => facet.type !== "groupBy")
            .map((facet) => `${facet.title ? facet.title + ": " : ""}${facet.values.join(" / ")}`);
        let domain = root.domain;
        let ids = false;
        if (this.x4uTickedCount) {
            const ticked = root.isGrouped ? getTicked(root) : {groups: []};
            if (ticked.groups.length) {
                domain = getTickedDomain(ticked);
                const names = ticked.groups.map((group) => group.displayName || "None");
                const more = names.length > 5 ? ` + ${names.length - 5} more` : "";
                filters.push(`Selected: ${names.slice(0, 5).join(", ")}${more}`);
            } else {
                ids = await this.getSelectedResIds();
            }
        }
        return {
            model: root.resModel,
            context: this.props.context,
            domain,
            ids,
            groupby: root.groupBy,
            order: root.orderBy,
            title: this.env.config.getDisplayName(),
            filters,
            columns: this.props.archInfo.columns
                .filter((col) => col.type === "field" && col.widget !== "handle")
                .filter((col) => !col.optional || this.optionalActiveFields[col.name])
                .filter((col) => !evaluateBooleanExpr(col.column_invisible, this.props.context))
                .map((col) => ({name: col.name, label: col.label, widget: col.widget, sum: Boolean(col.attrs.sum)})),
        };
    },
});
