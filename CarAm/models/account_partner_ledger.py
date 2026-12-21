from odoo import models


class PartnerLedgerCustomHandler(models.AbstractModel):
    _inherit = 'account.partner.ledger.report.handler'

    def _custom_options_initializer(self, report, options, previous_options):
        """On screen, the search filters partners on the server too: with thousands of partners
        folded under A, B, ... (see prefix_groups_threshold) most are not loaded in the browser."""
        super()._custom_options_initializer(report, options, previous_options)
        search = options.get('filter_search_bar')
        if search and options['export_mode'] != 'print':
            options['forced_domain'] = options.get('forced_domain', []) + [('partner_id.name', 'ilike', search)]
            options['caram_server_search'] = search  # tells the browser the lines are already filtered
