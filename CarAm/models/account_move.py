from odoo import api, models, fields


class AccountMove(models.Model):
    _inherit = "account.move"

    is_from_api = fields.Boolean(
        string="Created from API",
        default=False,
        copy=False,
        help="Indicates if this invoice, credit note, or journal entry was created from API",
        readonly=True,
    )
    note_from_api = fields.Text(
        string="Note from API",
        copy=False,
        readonly=True,
        help="Optional note sent by the external API when this move was created.",
    )
    api_payload = fields.Text(
        string="API Payload",
        copy=False,
        readonly=True,
        help="Full JSON request body received from the API when this move was created.",
    )
    caram_ride_id = fields.Many2one("caram.ride", string="Ride", index=True, copy=False, readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        """Moves created while handling a ride (context caram_ride_id, set by the ride API) are
        linked to it, and get "Ride <id>" as reference when they have none."""
        ride_id = self.env.context.get("caram_ride_id")
        if ride_id:
            ref = f"Ride {self.env['caram.ride'].sudo().browse(ride_id).ride_id}"
            for vals in vals_list:
                vals.setdefault("caram_ride_id", ride_id)
                vals["ref"] = vals.get("ref") or ref
        moves = super().create(vals_list)
        moves._caram_apply_vehicle_analytic()
        return moves

    def write(self, vals):
        res = super().write(vals)
        if vals.get("caram_ride_id"):  # linked to its ride afterwards (e.g. receipt booked before the ride)
            self._caram_apply_vehicle_analytic()
        return res

    _CARAM_PL_TYPES = ("income", "income_other", "expense", "expense_direct_cost")

    def _caram_apply_vehicle_analytic(self):
        """Ride revenue and cost lines of a company-car ride go to the car's analytic account.
        Lines that already have an analytic distribution are left as they are."""
        for move in self.filtered("caram_ride_id"):
            account = move.caram_ride_id.sudo().vehicle_id.caram_analytic_account_id
            if not account:
                continue
            move.line_ids.filtered(
                lambda l: l.account_id.account_type in self._CARAM_PL_TYPES and not l.analytic_distribution
            ).write({"analytic_distribution": {str(account.id): 100}})

    def action_open_caram_ride(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "caram.ride",
            "res_id": self.caram_ride_id.id,
            "views": [(False, "form")],
            "target": "current",
        }
