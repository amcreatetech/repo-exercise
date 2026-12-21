/** @odoo-module */
// Accounting report search re-checks every line against every match on each keystroke
// (thousands of partner wallets => the browser freezes). Search once typing pauses instead.
import { patch } from "@web/core/utils/patch";
import { useDebounced } from "@web/core/utils/timing";
import { AccountReportSearchBar } from "@account_reports/components/account_report/search_bar/search_bar";

patch(AccountReportSearchBar.prototype, {
    setup() {
        super.setup();
        this.search = useDebounced(this.search.bind(this), 500);
    },
});
