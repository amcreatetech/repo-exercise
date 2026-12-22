/** @odoo-module */
// One2many list whose row click opens the record full-page (with breadcrumbs) instead of a dialog.
// Used for the ride's accounting documents: the invoice / entry opens in Accounting.
import { registry } from "@web/core/registry";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";

export class X2ManyOpenFormField extends X2ManyField {
    async openRecord(record) {
        return this.switchToForm(record);
    }
}

registry.category("fields").add("caram_x2many_open_form", { ...x2ManyField, component: X2ManyOpenFormField });
