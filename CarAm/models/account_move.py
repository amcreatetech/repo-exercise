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
        return super().create(vals_list)

    def action_open_caram_ride(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "caram.ride",
            "res_id": self.caram_ride_id.id,
            "views": [(False, "form")],
            "target": "current",
        }
