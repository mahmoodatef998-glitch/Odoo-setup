/** Spec §29 D8: a checkbox beside each group (an account, a customer...) of the lists with the Download
 * button: it selects all its lines, also those not loaded on the screen, and Download takes them.
 *
 * A ticked group is a flag on its list, so it stays when the group is folded, opened again or paged. */
import {Component, useEffect, useRef} from "@odoo/owl";
import {Domain} from "@web/core/domain";
import {DynamicGroupList} from "@web/model/relational_model/dynamic_group_list";
import {DynamicRecordList} from "@web/model/relational_model/dynamic_record_list";
import {ListRenderer} from "@web/views/list/list_renderer";
import {patch} from "@web/core/utils/patch";

/** Ticks (or unticks) all the lines of a list and of its sub-groups. */
function tick(list, value) {
    list.x4uTicked = value;
    list.x4uExcluded = {};
    if (list.isGrouped) {
        list.groups.forEach((group) => tick(group.list, value));
    } else {
        list.records.forEach((record) => record._toggleSelection(value));
    }
}

/** The lines unticked one by one in a ticked list: {id: values}, also those of its other pages. */
function excluded(list) {
    if (list.isGrouped) {
        return Object.assign({}, ...list.groups.map((group) => excluded(group.list)));
    }
    const lines = {...list.x4uExcluded};
    for (const record of list.records) {
        delete lines[record.resId];
        if (!record.selected) {
            lines[record.resId] = record.data;
        }
    }
    return lines;
}

/** What is ticked on the screen: the whole groups and the single lines of the other ones. */
export function getTicked(list, ticked = {groups: [], records: []}) {
    for (const group of list.groups) {
        if (group.list.x4uTicked) {
            ticked.groups.push(group);
        } else if (group.list.isGrouped) {
            getTicked(group.list, ticked);
        } else if (!group.isFolded) {
            ticked.records.push(...group.records.filter((record) => record.selected));
        }
    }
    return ticked;
}

export function getTickedCount({groups, records}) {
    return groups.reduce(
        (count, group) => count + group.count - Object.keys(excluded(group.list)).length,
        records.length
    );
}

export function getTickedDomain({groups, records}) {
    const domains = groups.map((group) => {
        const ids = Object.keys(excluded(group.list)).map(Number);
        return ids.length
            ? Domain.and([group.list.domain, [["id", "not in", ids]]])
            : new Domain(group.list.domain);
    });
    if (records.length) {
        domains.push([["id", "in", records.map((record) => record.resId)]]);
    }
    return Domain.or(domains).toList();
}

export async function untickAll(root) {
    await root.model.mutex.exec(() => {
        root._selectDomain(false);
        tick(root, false);
    });
}

function tickedState(group) {
    const {list} = group;
    if (list.x4uTicked) {
        const count = Object.keys(excluded(list)).length;
        return count === 0 ? "all" : count < group.count ? "some" : "none";
    }
    if (list.isGrouped) {
        const states = list.groups.map(tickedState);
        if (states.length && states.every((state) => state === "all")) {
            return "all";
        }
        return states.some((state) => state !== "none") ? "some" : "none";
    }
    const count = group.isFolded ? 0 : list.records.filter((record) => record.selected).length;
    return count === 0 ? "none" : count < group.count ? "some" : "all";
}

/** The pages and the sub-groups loaded later follow the tick of their list. */
patch(DynamicRecordList.prototype, {
    _setData() {
        if (this.x4uTicked) {
            this.x4uExcluded = excluded(this);
        }
        super._setData(...arguments);
        if (this.x4uTicked) {
            for (const record of this.records) {
                record.selected = !(record.resId in this.x4uExcluded);
            }
        }
    },
});
patch(DynamicGroupList.prototype, {
    _setData() {
        super._setData(...arguments);
        if (this.x4uTicked) {
            this.groups.forEach((group) => tick(group.list, true));
        }
    },
});

export class X4uGroupCheckbox extends Component {
    static template = "x4u_account.GroupCheckbox";
    static props = {state: String, disabled: Boolean, onChange: Function};

    setup() {
        this.input = useRef("input");
        useEffect(() => {
            this.input.el.checked = this.props.state === "all";
            this.input.el.indeterminate = this.props.state === "some";
        });
    }
}

patch(ListRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.x4uGroupCheckbox = this.env.x4uGroupSelect ? X4uGroupCheckbox : null;
    },

    x4uGroupState(group) {
        return this.props.list.isDomainSelected ? "all" : tickedState(group);
    },

    async x4uToggleGroup(group) {
        if (!this.canSelectRecord) {
            return;
        }
        const root = this.props.list;
        const value = this.x4uGroupState(group) !== "all";
        await root.model.mutex.exec(() => {
            if (root.isDomainSelected) {
                root._selectDomain(false);
                root.groups.forEach((item) => tick(item.list, true));
            }
            tick(group.list, value);
            if (!value) {
                // The groups above it are no longer whole.
                const open = (list) =>
                    list === group.list ||
                    (list.isGrouped && list.groups.some((item) => open(item.list) && this.x4uUntickParent(list)));
                open(root);
            }
        });
    },

    x4uUntickParent(list) {
        list.x4uTicked = false;
        return true;
    },

    /** The box of the header: every line of the search, also in the folded groups; once more, none. */
    async toggleSelection() {
        const {list} = this.props;
        if (!this.x4uGroupCheckbox || !list.isGrouped) {
            return super.toggleSelection();
        }
        if (!this.canSelectRecord) {
            return;
        }
        if (list.isDomainSelected) {
            return untickAll(list);
        }
        await list.selectDomain(true);
        await list.model.mutex.exec(() => list.groups.forEach((group) => tick(group.list, true)));
    },

    get selectAll() {
        const {list} = this.props;
        return this.x4uGroupCheckbox && list.isGrouped ? list.isDomainSelected : super.selectAll;
    },

    /** The totals under the list: those of what is ticked, also of the lines not on the screen. */
    get aggregates() {
        const {list} = this.props;
        if (this.x4uTotals || !this.x4uGroupCheckbox || !list.isGrouped) {
            return super.aggregates;
        }
        const {groups, records} = list.isDomainSelected ? {groups: list.groups, records: []} : getTicked(list);
        if (!groups.length) {
            return super.aggregates;
        }
        const names = Object.keys(groups[0].aggregates);
        const amounts = (data, sign) =>
            Object.fromEntries(names.map((name) => [name, typeof data[name] === "number" ? sign * data[name] : false]));
        const values = [
            ...groups.map((group) => group.aggregates),
            ...records.map((record) => amounts(record.data, 1)),
            ...groups.flatMap((group) => Object.values(excluded(group.list)).map((data) => amounts(data, -1))),
        ];
        const selected = Object.create(list, {selection: {value: values.map((data) => ({data}))}});
        return Object.create(this, {
            x4uTotals: {value: true},
            props: {value: {...this.props, list: selected}},
        }).aggregates;
    },
});
