import re

from odoo import api, fields, models

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def normalize_plate(plate):
    """Laravel plates are free text ("13/39675", "54\\60482", "57043\\17", "1339675", Arabic digits):
    compare only the digit groups, short (governorate code) first, so the separator, its absence
    and the order of the two parts don't matter."""
    parts = re.findall(r"\d+", (plate or "").translate(_ARABIC_DIGITS))
    return "".join(sorted(parts, key=lambda p: (len(p), p)))


class FleetVehicle(models.Model):
    _inherit = "fleet.vehicle"

    caram_analytic_account_id = fields.Many2one(
        "account.analytic.account", string="Analytic Account", check_company=False,
        help="إيراد رحلات هذه السيارة وكلفتها (فاتورة الكابتن) تُسجَّل على هذا الحساب التحليلي.")
    caram_ride_ids = fields.One2many("caram.ride", "vehicle_id", string="Rides")
    caram_ride_count = fields.Integer(string="Rides", compute="_compute_caram_rides")
    caram_ride_km = fields.Float(string="Rides Distance (km)", digits=(16, 2), compute="_compute_caram_rides",
                                 help="مجموع كيلومترات الرحلات (بدون الطريق الفاضي)، للمقارنة مع العداد.")
    caram_company_share = fields.Monetary(string="Company Share", currency_field="currency_id", compute="_compute_caram_rides",
                                          help="مجموع حصة الشركة من رحلات السيارة (بدون الرحلات الملغاة)، بالليرة.")
    caram_driver_share = fields.Monetary(string="Driver Share", currency_field="currency_id", compute="_compute_caram_rides",
                                         help="مجموع حصة السائق من رحلات السيارة (بدون الرحلات الملغاة)، بالليرة.")

    @api.depends("caram_ride_ids.distance_km", "caram_ride_ids.fare_amount", "caram_ride_ids.expense_amount",
                 "caram_ride_ids.company_commission_amount", "caram_ride_ids.driver_commission_amount")
    def _compute_caram_rides(self):  # ponytail: shares are SYP (Laravel sends them in SYP even on USD rides)
        # cancelled ride = /api/ride/update set fare 0 and expense 0: not counted (free rides keep the driver fee)
        # ponytail: a free ride with no driver fee looks cancelled too; add a cancelled flag if that happens
        data = {g.id: (count, km, share, dshare) for g, count, km, share, dshare in self.env["caram.ride"].sudo()._read_group(
            [("vehicle_id", "in", self.ids), "|", ("fare_amount", "!=", 0), ("expense_amount", "!=", 0)],
            ["vehicle_id"], ["__count", "distance_km:sum", "company_commission_amount:sum",
                          "driver_commission_amount:sum"])}
        for vehicle in self:
            (vehicle.caram_ride_count, vehicle.caram_ride_km, vehicle.caram_company_share,
             vehicle.caram_driver_share) = data.get(vehicle.id, (0, 0.0, 0.0, 0.0))

    @api.model
    def _caram_find_by_plate(self, plate):
        key = normalize_plate(plate)
        if not key:
            return self.browse()
        # ponytail: Python scan of all company cars; store a normalized plate column if the fleet gets big.
        return self.sudo().with_context(active_test=False).search([]).filtered(
            lambda v: normalize_plate(v.license_plate) == key)[:1]

    def action_open_caram_rides(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Rides",
            "res_model": "caram.ride",
            "views": [(False, "list"), (False, "form")],
            "domain": [("vehicle_id", "=", self.id)],
            "context": {"create": False},
        }
