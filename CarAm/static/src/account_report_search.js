/** @odoo-module */
// Accounting report search, tuned for thousands of partner wallets:
// - runs once typing pauses (the stock one re-checks every line on each keystroke and freezes);
// - when partners are folded under A, B, ... (not loaded yet), the server filters them by name.
import { onMounted } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useDebounced } from "@web/core/utils/timing";
import { AccountReportSearchBar } from "@account_reports/components/account_report/search_bar/search_bar";

patch(AccountReportSearchBar.prototype, {
    setup() {
        super.setup();
        const clientSearch = this.search.bind(this);
        this.search = useDebounced(() => {
            const c = this.controller;
            const text = this.searchText.el.value.trim();
            const serverText = c.caramServerSearch || "";  // kept on the controller across reloads
            const folded = c.lines.some((line) => String(line.id).includes("groupby_prefix_group"));
            if (text !== serverText && (folded || serverText)) {
                c.caramServerSearch = text;
                delete c.lines_searched;  // no stale browser-side filter over the reloaded lines
                text ? c.updateOption("filter_search_bar", text, true) : c.deleteOption("filter_search_bar", true);
            } else {
                clientSearch();
            }
        }, 500);
        onMounted(() => {
            const serverText = this.controller.caramServerSearch;
            if (serverText && !this.searchText.el.value) {
                this.searchText.el.value = serverText;
            }
        });
    },
});
