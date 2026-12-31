from odoo import api, fields, models, _
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)



class CaramCompensationProductConfig(models.Model):
    _name = "caram.compensation.product.config"
    _description = "Compensation Type -> Product mapping per company"
    _rec_name = "type"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    type = fields.Selection(
        [
            ("bonus", "Bonus"),
            ("driver_coupon", "Driver Coupon"),
            ("rider_coupon", "Rider Coupon"),
            ("fees", "Fees"),
            ("discount", "Discount"),
            ("expense", "Expense"),
            ("fine", "Fine"),
            ("commission", "Commission"),
            ("airport_ride", "Airport Ride"),
        ],
        required=True,
    )
    product_id = fields.Many2one("product.product", required=True)

    _sql_constraints = [
        (
            "company_type_uniq",
            "unique(company_id, type)",
            "Only one product mapping allowed per type per company.",
        ),
    ]
class CaramRide(models.Model):
    _name = "caram.ride"
    _description = "CarAm Ride"
    _rec_name = "ride_id"

    _sql_constraints = [
        ("ride_id_company_uniq", "unique(ride_id, company_id)", "Ride ID must be unique per company."),
    ]

    ride_id = fields.Char(required=True, index=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id", store=True, readonly=True)

    rider_id = fields.Many2one("res.partner", string="Rider", required=True, readonly=True)
    driver_id = fields.Many2one("res.partner", string="Driver", required=True, readonly=True)

    has_wallet_entries = fields.Boolean(default=False, readonly=True)

    fare_amount = fields.Monetary(required=True, readonly=True)
    wallet_paid = fields.Monetary(default=0.0, readonly=True)
    cash_paid = fields.Monetary(default=0.0, readonly=True)
    commission_amount = fields.Monetary(default=0.0, readonly=True)
    payment_mode = fields.Selection(
        [
            ("cash_only", "Cash"),
            ("credit", "Credit (company account)"),
            ("cash_exceed", "Cash Exceed"),
            ("wallet_paid", "Wallet Paid"),
            ("wallet_cash", "Wallet and Cash"),
        ],
        readonly=True, string='Payment Mode'
    )
    state = fields.Selection([("draft", "Draft"), ("paid", "Paid")], default="draft", index=True)
    paid_at = fields.Datetime(readonly=True)
    expense_amount = fields.Monetary(default=0.0, readonly=True)
    driver_type = fields.Selection([("internal", "Internal"), ("external", "External")], default="internal", readonly=True, string='Driver Type')
    is_airport_trip = fields.Boolean(default=False, readonly=True)
    note_from_api = fields.Text(readonly=True)
    api_payload = fields.Text(readonly=True)
    coupon_value = fields.Monetary(string="Driver-Compensated Coupon", default=0.0, readonly=True,
                                   help="كوبون الرحلات العادية: تتحمّله الشركة ويُعوَّض السائق عنه في محفظته. دائماً صفر في رحلات المطار.")
    coupon_description = fields.Char(string="Coupon Code", readonly=True, help="كود الكوبون الذي استعمله الراكب، مثل Airport.")
    coupon_credit_note_id = fields.Many2one("account.move", readonly=True)
    # Coupon the rider got on an airport ride, shown as a discount line on his invoice. Unlike
    # coupon_value it does NOT compensate the driver (Laravel cuts both shares by the coupon).
    rider_coupon_value = fields.Monetary(string="Rider Coupon Amount", default=0.0, readonly=True,
                                         help="قيمة كوبون الراكب في رحلات المطار. تظهر سطر خصم في فاتورة الراكب، ولا يُعوَّض السائق عنها.")

    # Trip details sent by Laravel (payload keys = field names); informational, no accounting effect.
    pickup_address = fields.Char(string="Pickup", readonly=True)
    dropoff_address = fields.Char(string="Drop-off", readonly=True)
    distance_km = fields.Float(string="Distance (km)", digits=(16, 2), readonly=True)
    passenger_name = fields.Char(string="Passenger", readonly=True,
                                 help="Who actually rode; Rider is the paying account.")
    ride_type = fields.Char(readonly=True)
    ride_status = fields.Char(readonly=True)
    zone_name = fields.Char(string="Zone", readonly=True)
    vehicle_type = fields.Char(readonly=True)
    ride_note = fields.Text(string="Ride Note", readonly=True, help="ملاحظات الرحلة كما كُتبت في Laravel (ملاحظة الطلب وملاحظات الداشبورد).")
    vehicle_plate = fields.Char(string="Plate Number", readonly=True, help="لوحة السيارة التي نُفّذت بها الرحلة، كما أرسلها Laravel.")
    vehicle_id = fields.Many2one("fleet.vehicle", string="Company Vehicle", compute="_compute_vehicle_id", store=True, index=True,
                                 help="سيارة الشركة في الأسطول بنفس رقم اللوحة. فارغ = سيارة خارجية.")
    requested_at = fields.Datetime(string="Created At", readonly=True)
    started_at = fields.Datetime(readonly=True)
    completed_at = fields.Datetime(readonly=True)
    discount_amount = fields.Monetary(string="Company Discount Amount", readonly=True,
                                      help="خصم الشركة على الرحلة بعد الكوبون. يظهر سطر خصم في فاتورة الراكب.")
    trip_currency_id = fields.Many2one(
        "res.currency", string="Trip Currency", readonly=True,
        help="عملة أرقام تفاصيل الرحلة كما أرسلها Laravel (ليرة سورية أو دولار).")
    discount_percent = fields.Float(string="Company Discount %", readonly=True, help="نسبة خصم الشركة، تُحسب على السعر بعد الكوبون.")
    coupon_percent = fields.Float(string="Coupon %", readonly=True, help="نسبة الكوبون من السعر الأصلي. فارغة إذا كان الكوبون مبلغاً ثابتاً.")
    price_before_discount = fields.Monetary(string="Original Fare", readonly=True, help="سعر الرحلة الأصلي قبل الكوبون والخصم.")
    price_after_discount = fields.Monetary(string="Net Fare (Paid by Rider)", readonly=True,
                                           help="ما يدفعه الراكب فعلاً = السعر الأصلي - الكوبون - خصم الشركة.")
    driver_commission_amount = fields.Monetary(string="Driver Share", readonly=True, help="حصة الكابتن، بالليرة السورية دائماً حتى في رحلات الدولار. في رحلات المطار يحسبها أودو من فاتورة الكابتن.")
    company_commission_amount = fields.Monetary(string="Company Share", readonly=True,
                                                help="حصة الشركة، بالليرة السورية دائماً حتى في رحلات الدولار. في رحلات المطار يحسبها أودو: فاتورة الراكب بسعر صرف أودو ناقص حصة الكابتن.")

    _TRIP_INFO_FIELDS = (
        "pickup_address", "dropoff_address", "distance_km", "passenger_name", "ride_type", "ride_status",
        "zone_name", "vehicle_type", "vehicle_plate", "ride_note", "requested_at", "started_at", "completed_at", "discount_amount",
        "discount_percent", "coupon_percent", "price_before_discount", "price_after_discount", "driver_commission_amount", "company_commission_amount",
    )
    move_ids = fields.One2many("account.move", "caram_ride_id", string="Accounting Documents", readonly=True)
    sale_invoice_id = fields.Many2one("account.move", string="Rider Invoice", compute="_compute_sale_invoice_id",
                                      help="فاتورة الراكب لرحلة المطار، تُنشأ عند اكتمال الرحلة.")
    # Airport ride: "Not Paid" until the airport employee receives the cash, then "Paid".
    sale_invoice_payment_state = fields.Selection(related="sale_invoice_id.payment_state", string="Cash Received",
                                                  help="Not Paid: موظف المطار لم يستلم المبلغ بعد. Paid: استُلم المبلغ وسُجّل قيد التسوية.")

    driver_bill_id = fields.Many2one("account.move", string="Driver Bill", compute="_compute_driver_bill_id",
                                     help="فاتورة أجرة الكابتن الخارجي (ذمة دائنة له)، تُنشأ عند اكتمال الرحلة.")
    driver_bill_payment_state = fields.Selection(related="driver_bill_id.payment_state", string="Driver Bill Status")

    @api.depends("vehicle_plate")
    def _compute_vehicle_id(self):
        # ponytail: a car added to the fleet later is not linked to its past rides; re-save the plate to relink.
        for ride in self:
            ride.vehicle_id = self.env["fleet.vehicle"]._caram_find_by_plate(ride.vehicle_plate)

    def write(self, vals):
        res = super().write(vals)
        if "vehicle_plate" in vals:  # the vehicle (and its analytic account) is known now
            self.sudo().move_ids._caram_apply_vehicle_analytic()
        return res

    def _compute_driver_bill_id(self):
        for ride in self:
            ride.driver_bill_id = self.env["account.move"].sudo().search(
                [("move_type", "=", "in_invoice"), ("ref", "=like", f"Ride {ride.ride_id} expense amount %")],
                order="id", limit=1)

    def _compute_sale_invoice_id(self):
        for ride in self:
            ride.sale_invoice_id = self.env["account.move"].sudo().search(
                [("move_type", "=", "out_invoice"), ("ref", "=", f"Airport ride {ride.ride_id}")], limit=1)

    @api.model
    def _trip_info_vals(self, payload):
        """The trip-detail fields Laravel sent with a value; null means "not known", so the stored
        value is kept (Laravel always sends all keys). Datetimes: UTC "YYYY-MM-DD HH:MM:SS"."""
        vals = {key: payload[key] for key in self._TRIP_INFO_FIELDS if payload.get(key) is not None}
        # free ride (whole fare is coupon): show it as a 100% coupon, Laravel sends coupon_percent null
        if not vals.get("coupon_percent") and float(vals.get("price_before_discount") or 0) > 0 \
                and float(payload.get("price_after_discount") if payload.get("price_after_discount") is not None else -1) == 0:
            vals["coupon_percent"] = 100.0
        for key in ("requested_at", "started_at", "completed_at"):
            if key in vals:
                try:
                    vals[key] = fields.Datetime.to_datetime(vals[key] or False)
                except ValueError:
                    raise UserError(_('%s must be a UTC datetime "YYYY-MM-DD HH:MM:SS".') % key)
        if payload.get("currency_id"):  # the trip-detail amounts are in the request's currency
            vals["trip_currency_id"] = int(payload["currency_id"])
        return vals

    def _write_trip_info(self, vals):
        """Store the trip details, unless they come in another currency than the stored ones: Laravel
        sends a USD ride at completion and again in SYP at the cash receipt, and mixing the two sets
        would show SYP prices next to a USD coupon."""
        for ride in self:
            other = vals.get("trip_currency_id")
            if other and ride.trip_currency_id and other != ride.trip_currency_id.id:
                _logger.info("Ride %s: trip details in currency %s ignored (kept %s)",
                             ride.ride_id, other, ride.trip_currency_id.name)
                continue
            ride.write(vals)

    def _get_config_product(self, comp_type, company_id):
        """Product mapped to `comp_type` for the company, falling back to a parent company."""
        Config = self.env["caram.compensation.product.config"].sudo()
        config = Config.search([("company_id", "=", company_id), ("type", "=", comp_type)], limit=1) \
            or Config.search([("company_id", "parent_of", company_id), ("type", "=", comp_type)], limit=1)
        if not config or not config.product_id:
            raise UserError(_(
                "Compensation product not configured for type '%s' on company id '%s'."
            ) % (comp_type, company_id))
        return config.product_id.with_company(company_id)

    @api.model
    def _airport_ride_docs(self, label):
        """Posted customer invoice / credit notes of one airport ride (original + adjustments)."""
        return self.env["account.move"].sudo().search([
            ("ref", "in", [label, f"{label} - adjustment"]), ("state", "=", "posted"),
            ("move_type", "in", ("out_invoice", "out_refund"))])

    @api.model
    def _airport_doc(self, move_type, customer, amount, currency, date, company, ref, origin=None,
                     deductions=()):
        """Post an airport-ride customer invoice (`out_invoice`) or credit note (`out_refund`) of
        `amount` (net); with `origin`, a debit / credit note linked to that original invoice.
        `deductions`: (config type, label, amount) shown as negative lines; the fare line is then
        the price before them, so the total stays `amount`."""
        product = self._get_config_product("airport_ride", company.id)
        vals = {
            "move_type": move_type,
            "partner_id": customer.id,
            "invoice_date": fields.Date.to_date(date) or fields.Date.context_today(self),
            "currency_id": currency.id,
            "ref": ref,
            "invoice_line_ids": [(0, 0, {
                "product_id": product.id,
                "name": ref,
                "quantity": 1,
                "price_unit": amount + sum(d[2] for d in deductions),
            })],
        }
        for comp_type, label, value in deductions:
            deduction = self._get_config_product(comp_type, company.id)
            line = {"product_id": deduction.id, "name": label, "quantity": 1, "price_unit": -value}
            # coupons / discounts book to the product's Expense account, like /api/compensation credit notes
            account = deduction.property_account_expense_id or deduction.categ_id.property_account_expense_categ_id
            if account:
                line["account_id"] = account.id
            vals["invoice_line_ids"].append((0, 0, line))
        if origin:  # adjustment of an existing document: link it, the original is never edited
            if move_type in ("out_refund", "in_refund"):
                vals["reversed_entry_id"] = origin.id
            elif "debit_origin_id" in self.env["account.move"]._fields:  # account_debit_note installed
                vals["debit_origin_id"] = origin.id
        doc = self.env["account.move"].sudo().with_company(company).create(vals)
        doc.action_post()
        return doc

    @api.model
    def _airport_settle(self, docs, employee, amount, currency, date, entry_ref, sign=1):
        """The airport employee received (sign 1) or gave back (sign -1) `amount` for these ride docs:
        Dr employee wallet / Cr customer (rider) wallet, reversed for sign -1, reconciled with the
        docs' open receivable lines so they show as paid. Wallet = the partner's receivable account."""
        company = docs[:1].company_id
        customer = docs[:1].partner_id
        employee_account = employee.with_company(company).property_account_receivable_id
        if not employee_account:
            raise UserError(_("Employee %s has no receivable (wallet) account.") % employee.name)
        # nearest clearing journal: the company's own, else its parent's (airport branches have none)
        journal = company.parent_ids[::-1].caram_clearing_journal_id[:1] or self.env["account.journal"].sudo().search(
            [("type", "=", "general"), ("company_id", "parent_of", company.id)],
            order="company_id desc", limit=1)
        if not journal:
            raise UserError(_("No general journal for company %s.") % company.name)
        date = fields.Date.to_date(date) or fields.Date.context_today(self)
        receivable = docs.line_ids.filtered(lambda l: l.account_id.account_type == "asset_receivable")
        customer_account = receivable[:1].account_id
        balance = sign * currency._convert(amount, company.currency_id, company, date)
        entry = self.env["account.move"].sudo().with_company(company).create({
            "move_type": "entry",
            "journal_id": journal.id,
            "date": date,
            "ref": entry_ref,
            "line_ids": [
                (0, 0, {
                    "name": f"{docs[:1].ref} - cash held by {employee.name}",
                    "account_id": employee_account.id,
                    "partner_id": employee.id,
                    "debit": max(balance, 0.0), "credit": max(-balance, 0.0),
                    "currency_id": currency.id, "amount_currency": sign * amount,
                }),
                (0, 0, {
                    "name": f"{docs[:1].ref} - settled in cash",
                    "account_id": customer_account.id,
                    "partner_id": customer.id,
                    "debit": max(-balance, 0.0), "credit": max(balance, 0.0),
                    "currency_id": currency.id, "amount_currency": -sign * amount,
                }),
            ],
        })
        entry.action_post()
        (receivable.filtered(lambda l: not l.reconciled) + entry.line_ids.filtered(
            lambda l: l.account_id == customer_account and l.balance * balance < 0)).reconcile()
        return entry

    @api.model
    def _book_airport_cash_receipt(self, ride_ref, employee, amount, currency, date, company):
        """An airport employee received an airport ride's fare in cash (Laravel debits his wallet
        with note "طلب رحلة من المطار#<ride>"): pays the ride's invoice, Dr employee wallet /
        Cr rider wallet. The invoice normally exists already (created by payRide, see
        action_pay_ride); if the withdraw arrives first (airport -> Damascus, paid on the spot,
        ride not in Odoo yet) the invoice is created here, customer = the ride's rider if known,
        else the paying account itself, and payRide then skips it.
        Returns the settlement entry, or None if this ride's cash receipt was already booked.
        """
        label = f"Airport ride {ride_ref}"
        if self.env["account.move"].sudo().search_count(
                [("ref", "=like", f"{label} - cash received by %"), ("state", "=", "posted")]):
            return None
        ride = self.sudo().search([("ride_id", "=", ride_ref)], limit=1)
        if ride:  # link the receipt (and an invoice made here) to the ride
            self = self.with_context(caram_ride_id=ride.id)
        docs = self._airport_ride_docs(label)
        if not docs.filtered(lambda m: m.ref == label and m.move_type == "out_invoice"):
            docs |= self._airport_doc("out_invoice", ride.rider_id or employee, amount, currency, date,
                                      ride.company_id or company, label)
        return self._airport_settle(docs, employee, amount, currency, date,
                                    f"{label} - cash received by {employee.name}")

    def _ensure_airport_invoice(self, fare_amount, currency, date, company):
        """Completed airport cash ride: invoice the fare to the rider (posted, unpaid until the
        airport employee receives the cash). No-op if already invoiced, e.g. by an earlier payRide
        or by a cash receipt that reached Odoo first."""
        self.ensure_one()
        label = f"Airport ride {self.ride_id}"
        pct = lambda p: f" ({p:g}%)" if p else ""
        deductions = [d for d in (
            ("rider_coupon", (self.coupon_description or _("Coupon")) + pct(self.coupon_percent),
             self.rider_coupon_value),
            # percent = company discount (Laravel also lowers the captain's fee); fixed = admin discount
            ("discount", _("Company Discount") + pct(self.discount_percent) if self.discount_percent
             else _("Admin Discount"), self.discount_amount),
        ) if d[2]]
        # free ride: net fare 0, the coupon line cancels the fare line
        if (fare_amount or deductions) and not self._airport_ride_docs(label):
            self._airport_doc("out_invoice", self.rider_id, fare_amount, currency,
                              date, company, label, deductions=deductions)

    def _airport_driver_bills(self):
        """Posted fee bills / refunds of this ride's external driver."""
        self.ensure_one()
        return self.env["account.move"].sudo().search([
            ("ref", "=like", f"Ride {self.ride_id} expense amount %"), ("partner_id", "=", self.driver_id.id),
            ("state", "=", "posted"), ("move_type", "in", ("in_invoice", "in_refund"))])

    def _sync_airport_shares(self):
        """Airport ride shares, in company currency (SYP), from the posted documents so they always
        match accounting, whatever the trip currency: driver = captain's bills (net of refunds),
        company = rider's invoice converted at Odoo's rate (net of credit notes) - driver."""
        self.ensure_one()
        docs = self._airport_ride_docs(f"Airport ride {self.ride_id}")
        if not docs:
            return
        fare = sum(docs.mapped("amount_total_signed"))
        bills = self._airport_driver_bills()
        # internal captain (no bill): keep the share Laravel sent
        driver = -sum(bills.mapped("amount_total_signed")) if bills else (self.driver_commission_amount or 0.0)
        self.sudo().write({"driver_commission_amount": driver, "company_commission_amount": fare - driver})

    def _airport_driver_wallet_lines(self, bills, status):
        return self.env["loyalty.history"].sudo().search([
            ("order_model", "=", "account.move"), ("order_id", "in", bills.ids), ("status", "=", status)])

    def _ensure_airport_driver_bill(self, expense_amount, date):
        """External driver's fee bill, posted together with the airport invoice at completion: the
        captain is owed his fee (payable) whether or not the fare was collected yet. His app-wallet
        line stays draft until the cash is received, when Laravel credits his wallet;
        action_pay_ride (create_entries at receipt) posts it instead of billing again."""
        self.ensure_one()
        if self.driver_type != "external" or not expense_amount or self._airport_driver_bills():
            return
        bill = self._create_expense_bill(self.driver_id, expense_amount, self.company_id.id, accounting_date=date)
        card = self._get_wallet_card(self.driver_id)
        if not card:
            raise UserError(_("Wallet not found for driver."))
        self.env["loyalty.history"].sudo().create({
            "card_id": card.id,
            "description": f"Ride expense amount {self.ride_id} (external driver)",
            "issued": float(expense_amount),
            "used": 0.0,
            "status": "draft",
            "order_model": "account.move",
            "order_id": bill.id,
            "transaction_date": fields.Datetime.now(),
        })

    def _apply_airport_update(self, fare_amount=None, expense_amount=None, date=None, currency_id=None):
        """Laravel corrected a completed airport ride from the dashboard ("edit price"), or cancelled
        it (fare 0, expense 0). Only the DIFFERENCE with what Odoo already booked is posted, so
        sending the same figures twice books nothing.
        - fare, already invoiced: extra invoice / credit note "Airport ride <id> - adjustment"; if the
          cash was already received it is settled against the employee who holds it, otherwise it
          stays open and the receipt pays the net. Not invoiced yet: only stored.
        - captain fee of an external driver already booked: extra bill / vendor refund to the
          driver plus the matching driver wallet line. Not booked yet: only stored.
        """
        self.ensure_one()
        Move = self.env["account.move"].sudo()
        date = fields.Date.to_date(date) or fields.Date.context_today(self)
        label = f"Airport ride {self.ride_id}"
        adj_ref = f"{label} - adjustment"
        result = {}

        if fare_amount is not None:
            docs = self._airport_ride_docs(label)
            original = docs.filtered(lambda m: m.ref == label and m.move_type == "out_invoice")[:1]
            if original:
                if currency_id and int(currency_id) != original.currency_id.id:
                    raise UserError(_("Ride %s was invoiced in %s; send fare_amount in that currency.")
                                    % (self.ride_id, original.currency_id.name))
                booked = sum(m.amount_untaxed if m.move_type == "out_invoice" else -m.amount_untaxed for m in docs)
                diff = original.currency_id.round(fare_amount - booked)
                receipt = Move.search([("ref", "=like", f"{label} - cash received by %"),
                                       ("state", "=", "posted")], limit=1)
                if fare_amount == 0 and not docs.filtered(lambda m: m.move_type == "out_refund" and m.reversed_entry_id == original
                                                           and m.amount_untaxed == original.amount_untaxed):
                    # cancellation: credit note mirroring every line of the invoice (fare, coupon, discounts),
                    # so revenue and coupon accounts are reversed too, even for a free ride (net 0)
                    rev = original.with_context(caram_ride_id=self.id)._reverse_moves(
                        [{"ref": adj_ref, "date": date, "invoice_date": date}])
                    rev.action_post()
                    if receipt and original.amount_untaxed:
                        employee = receipt.line_ids.filtered(lambda l: l.balance > 0)[:1].partner_id
                        self._airport_settle(rev, employee, original.amount_untaxed, original.currency_id, date,
                                             f"{adj_ref} settled with {employee.name}", sign=-1)
                    diff = original.currency_id.round(diff + original.amount_untaxed)  # rest = earlier adjustments
                if diff:
                    adj = self._airport_doc("out_invoice" if diff > 0 else "out_refund", original.partner_id,
                                            abs(diff), original.currency_id, date, original.company_id, adj_ref,
                                            origin=original)
                    if receipt:  # cash already with the employee: he holds more / gives back the difference
                        employee = receipt.line_ids.filtered(lambda l: l.balance > 0)[:1].partner_id
                        self._airport_settle(adj, employee, abs(diff), original.currency_id, date,
                                             f"{adj_ref} settled with {employee.name}", sign=1 if diff > 0 else -1)
                result["fare"] = {"invoiced": True, "received": bool(receipt), "before": booked,
                                  "after": fare_amount, "difference": diff}
            else:
                result["fare"] = {"invoiced": False, "received": False, "after": fare_amount}
            self.sudo().write({"fare_amount": fare_amount})

        if expense_amount is not None:
            # booked = the external driver's fee bill exists (payRide with create_entries)
            bills = self._airport_driver_bills()
            if self.driver_type == "external" and bills:
                booked = sum(m.amount_untaxed if m.move_type == "in_invoice" else -m.amount_untaxed for m in bills)
                diff = self.company_id.currency_id.round(expense_amount - booked)
                if diff:
                    bill = self._create_expense_bill(
                        self.driver_id, abs(diff), self.company_id.id, accounting_date=date,
                        move_type="in_invoice" if diff > 0 else "in_refund",
                        origin=bills.filtered(lambda m: m.move_type == "in_invoice").sorted("id")[:1])
                    card = self._get_wallet_card(self.driver_id)
                    if not card:
                        raise UserError(_("Wallet not found for driver."))
                    self.env["loyalty.history"].sudo().create({
                        "card_id": card.id,
                        "description": f"Ride expense adjustment {self.ride_id} (external driver)",
                        "issued": max(diff, 0.0),
                        "used": max(-diff, 0.0),
                        # fare not received yet -> wallet line waits like the original fee line
                        "status": "draft" if self._airport_driver_wallet_lines(bills, "draft") else "posted",
                        "order_model": "account.move",
                        "order_id": bill.id,
                        "transaction_date": fields.Datetime.now(),
                    })
                    card.sudo().write({"points": card.caram_get_posted_balance()})
                result["expense"] = {"booked": True, "before": booked, "after": expense_amount, "difference": diff}
            else:
                result["expense"] = {"booked": False, "after": expense_amount}
            self.sudo().write({"expense_amount": expense_amount})
        return result

    def _create_expense_bill(self, driver, amount, company_id, accounting_date=None, move_type="in_invoice", origin=None):
        self.ensure_one()
        amount = float(amount or 0.0)
        product = self._get_config_product("expense", company_id)

        expense_account = (
            product.property_account_expense_id
            or product.categ_id.property_account_expense_categ_id
        )
        if not expense_account:
            raise UserError(_("No expense account configured for compensation product."))

        journal = self.env["account.journal"].sudo().with_company(company_id).search(
            [("type", "=", "purchase"),
            '|', ("company_id", "=", company_id), ("company_id", "parent_of", company_id)],
            limit=1,
        )
        if not journal:
            raise UserError(_("Purchase journal is not configured for this company."))

        ref = f"Ride {self.ride_id} expense amount {amount} for external driver {driver.name}"
        move_date = accounting_date or fields.Date.context_today(self)

        move_vals = {
            "move_type": move_type,
            "company_id": company_id,
            "journal_id": journal.id,
            "invoice_date": move_date,
            "partner_id": driver.id,
            "ref": ref,
            "invoice_line_ids": [
                (0, 0, {
                    "name": ref,
                    "product_id": product.id,
                    "quantity": 1,
                    "price_unit": amount,
                    "account_id": expense_account.id,
                }),
            ],
        }

        if origin:  # adjustment of an existing document: link it, the original is never edited
            if move_type in ("out_refund", "in_refund"):
                move_vals["reversed_entry_id"] = origin.id
            elif "debit_origin_id" in self.env["account.move"]._fields:  # account_debit_note installed
                move_vals["debit_origin_id"] = origin.id
        bill = self.env["account.move"].sudo().with_company(company_id).create(move_vals)
        bill.action_post()
        return bill

    def _create_expense_journal_entry(self, driver, amount, accounting_date=None):
        self.ensure_one()
        amount = float(amount or 0.0)
        journal = self.env["account.journal"].sudo().with_company(self.company_id.id).search(
            [("code", "=", "EXP"), '|', ('company_id', '=', self.company_id.id), ('company_id', 'parent_of', self.company_id.id)],
            limit=1,
        )
        if not journal:
            raise UserError(_("Expense journal is not configured for this company."))
        ref = f"Ride {self.ride_id} expense amount {amount} for external driver {driver.name}"
        move_date = accounting_date or fields.Date.context_today(self)
        move_vals = {
            "move_type": "entry",
            "journal_id": journal.id,   
            "date": move_date,
            "ref": ref,
            "line_ids": [
                (0, 0, {
                    "name": ref,
                    "partner_id": driver.id,
                    "account_id": journal.expense_account_id.id,
                    "debit": amount,
                    "credit": 0.0,
                }),
                   (0, 0, {
                    "name": ref,
                    "partner_id": driver.id,
                    "account_id": driver.property_account_expense_id.id,
                    "debit": amount,
                    "credit": 0.0,
                }),
            ],
        }
        journal_entry = self.env["account.move"].sudo().with_company(self.company_id.id).create(move_vals)
        journal_entry.action_post()
        return journal_entry

    def _create_journal_entry(
        self, driver, rider, amount, accounting_date=None, note_from_api=False, api_payload=False , company_id=None
    ):
        """Create & post a journal entry transferring wallet amount rider -> driver.

        Uses company configured wallet liability accounts.
        """
        self.ensure_one()
        amount = float(amount or 0.0)
        if amount <= 0:
            raise UserError(_("amount must be greater than 0"))

        rider_wallet_account = self.rider_id.with_company(
            company_id or self.company_id.id
        ).property_account_receivable_id
        driver_wallet_account = self.driver_id.with_company(
            company_id or self.company_id.id
        ).property_account_receivable_id
        if not rider_wallet_account:
            raise UserError(_("Rider has no receivable account."))
        if not driver_wallet_account:
            raise UserError(_("Driver has no receivable account."))

        if self.env.context.get("caram_is_airport_trip"):
            
            journal = self.env["account.journal"].sudo().with_company(company_id).search(
                                    [("type", "=", "sale"), ("is_airport_journal", "!=", False),
                                    '|', ('company_id', '=', company_id or self.company_id.id), 
                                    ('company_id', 'parent_of', company_id or self.company_id.id)
                                    ], limit=1
                                )
            if not journal:
                raise UserError(_("Airport journal is not configured for this company. create journal entry"+company_id))
        else:
            journal = self.env["account.journal"].sudo().with_company(self.company_id.id).search(
                [("type", "=", "general"),  
            '|', ('company_id', '=', company_id or self.company_id.id), 
            ('company_id', 'parent_of', company_id or self.company_id.id)],
                limit=1,
            )
            if not journal:
                journal = self.env["account.journal"].sudo().with_company(self.company_id.id).search(
                    [
                        ("type", "=", "general"),
                        ("company_id", "parent_of", company_id or self.company_id.id),
                    ],
                    limit=1,
                )
        if not journal:
            raise UserError(_("No journal found to post CarAm wallet transfer entries."))

        ref = f"Ride {self.ride_id} wallet transfer"
        move_date = accounting_date or fields.Date.context_today(self)
        move_vals = {
            "move_type": "entry",
            "journal_id": journal.id,   
            "date": move_date,
            "ref": ref,
            "is_from_api": True,
            "note_from_api": note_from_api or False,
            "api_payload": api_payload or False,
            "line_ids": [
                (0, 0, {
                    "name": ref,
                    "partner_id": rider.id,
                    "account_id": rider_wallet_account.id,
                    "debit": amount,
                    "credit": 0.0,
                }),
                (0, 0, {
                    "name": ref,
                    "partner_id": driver.id,
                    "account_id": driver_wallet_account.id,
                    "debit": 0.0,
                    "credit": amount,
                }),
            ],
        }

        journal_entry = self.env["account.move"].sudo().with_company(self.company_id.id).create(move_vals)
        journal_entry.action_post()
        return journal_entry
        

    def _get_wallet_card(self, partner):
        """Wallet card for this ride's company (invoices follow card.company_id)."""
        self.ensure_one()
        return self.env["loyalty.card"].sudo().search(
            [
                ("partner_id", "=", partner.id)
            ],
            limit=1,
        )

    def _get_receivable_account(self, partner):
        account = partner.with_company(self.company_id.id).property_account_receivable_id
        if account:
            return account
        account = self.env["account.account"].sudo().with_company(self.company_id.id).search(
            [("company_id", "=", self.company_id.id), ("account_type", "=", "asset_receivable")], limit=1
        )
        if not account:
            raise UserError(_("No receivable account configured for penalties."))
        return account


    # ---------------------------
    # Main payment logic
    # ---------------------------
    def action_pay_ride(self, *,fare_amount, wallet_paid, cash_paid, commission_amount, penalties, payment_mode, accounting_date=None, note_from_api=False, api_payload=False, is_airport_trip=False, driver_type=None, expense_amount=0.0, company_id=None, currency_id=None):
        self.ensure_one()
        self = self.with_company(self.company_id.id).with_context(
            allowed_company_ids=[self.company_id.id],
            caram_is_airport_trip=is_airport_trip,
        )
        
        if self.state == "paid":
            raise UserError(_("Ride already paid."))

        doc_date = accounting_date or fields.Date.context_today(self)
        api_note = note_from_api or False
        stored_api_payload = api_payload or False

        wallet_paid = float(wallet_paid or 0.0)
        cash_paid = float(cash_paid or 0.0)
        commission_amount = float(commission_amount or 0.0)
        payment_mode = payment_mode
        fare_amount = float(fare_amount or 0.0)
        penalties = penalties or []

        company = self.env["res.company"].sudo().browse(company_id) if company_id else self.company_id
        currency = self.env["res.currency"].sudo().browse(currency_id) if currency_id else company.currency_id

        # Penalties can be for driver / rider / both
        driver_penalty_amount = 0.0
        rider_penalty_amount = 0.0
        for p in penalties:
            if not isinstance(p, dict):
                continue
            party = (p.get("party") or "").strip().lower()
            amount = float(p.get("amount") or 0.0)
            if amount <= 0:
                continue
            if party == "driver":
                driver_penalty_amount += amount
            elif party == "rider":
                rider_penalty_amount += amount

        # Response fields (API contract)
        case_map = {
            "cash_only": "CASH_ONLY",
            "cash_exceed": "CASH_EXCEED",
            "wallet_paid": "WALLET_ONLY",
            "wallet_cash": "WALLET_PLUS_CASH",
        }
        case = case_map.get(payment_mode, payment_mode or "")

        # Wallet movements are reported as net deltas (what should happen economically)
        rider_wallet_delta = 0.0
        driver_wallet_delta = 0.0
        
        # Cards (wallets)
        rider_card = self._get_wallet_card(self.rider_id)
        if not rider_card:
            raise UserError(_("Wallet not found for rider."))

        driver_card = self._get_wallet_card(self.driver_id)
        if not driver_card:
            raise UserError(_("Wallet not found for driver."))

        # Add fine to rider and driver if exist  
        if (is_airport_trip and payment_mode in ("cash_only", "credit") and not commission_amount
                and not driver_penalty_amount and not rider_penalty_amount):
            # Airport cash ride: invoice the fare to the rider now; it is paid when the airport
            # employee receives the cash (/api/wallet_withdraw -> _book_airport_cash_receipt), which
            # may have happened first and created the invoice already. Nothing to withdraw from the
            # driver, so no zero-amount commission invoice; an external driver's fee is booked below.
            self._ensure_airport_invoice(fare_amount, currency, accounting_date, company)

        elif payment_mode == "cash_only":
            driver_card.caram_withdraw(
                commission_amount + driver_penalty_amount,
                commission_amount,
                fine_amount=driver_penalty_amount,
                description=f"Ride commission {self.ride_id} (cash)",
                status="posted",
                driver=self.driver_id,
                should_create_invoice=True,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                company_id=company_id,
            )
            if rider_penalty_amount > 0:
                rider_card.caram_withdraw(
                    rider_penalty_amount,
                    commission_amount= 0.0,
                    fine_amount=rider_penalty_amount,
                    description=f"Ride penalty {self.ride_id} (rider)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_invoice=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )

            rider_wallet_delta = 0.0
            driver_wallet_delta = -commission_amount

        #feda edit - in case of cash exceed, the extra amount is deposited to rider wallet and commission + fine is withdrawn from driver wallet
        elif payment_mode == "cash_exceed": 
            extra = cash_paid - self.fare_amount
            resp = rider_card.caram_wallet_clearing(
                extra,
                rider=self.rider_id,
                driver=self.driver_id,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                currency_id=currency.id,
            )
            _logger.info(f"Cash exceed case: cash_paid={cash_paid}, fare_amount={self.fare_amount}, extra={extra}. Wallet clearing done.")
            _logger.info(f"caram_wallet_clearing responce {resp}")
            driver_card.caram_withdraw(
                commission_amount + driver_penalty_amount,
                commission_amount,
                fine_amount=driver_penalty_amount,
                description=f"Ride commission {self.driver_id} (cash)",
                status="posted",
                driver=self.driver_id,
                should_create_invoice=True,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                company_id=company_id,
            )
            if rider_penalty_amount > 0:
                rider_card.caram_withdraw(
                    rider_penalty_amount,
                    commission_amount= 0.0,
                    fine_amount=rider_penalty_amount,
                    description=f"Ride penalty {self.ride_id} (rider)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_invoice=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )

            # cash_paid > fare_amount => diff is deposited to rider wallet
            rider_wallet_delta = float(cash_paid - self.fare_amount)
            driver_wallet_delta = -commission_amount

        elif payment_mode == "wallet_paid":
            history1 = rider_card.caram_withdraw(
                wallet_paid,
                rider_penalty_amount,
                fine_amount=driver_penalty_amount,
                description=f"Ride wallet amount {self.ride_id} (wallet)",
                status="posted",
                driver=self.rider_id,
                should_create_invoice=False,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                company_id=company_id,
            )

            history2 = driver_card.caram_addwallet(
                wallet_paid,
                description=f"Driver wallet amount {self.driver_id} (wallet)",
                status="posted",
                driver=self.driver_id,
                should_create_payment=False,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
            )
            # Create Journal Entery
            # to transfer from rider wallet to driver wallet
            journal_entry = self._create_journal_entry(
                self.driver_id,
                self.rider_id,
                wallet_paid,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                company_id=company_id,
            )
            history1.sudo().write({
                "order_model": "account.move",
                "order_id": journal_entry.id,
            })
            history2.sudo().write({
                "order_model": "account.move",
                "order_id": journal_entry.id,
            })
            driver_card.caram_withdraw(
                commission_amount + driver_penalty_amount,
                commission_amount,
                fine_amount=driver_penalty_amount,
                description=f"Ride commission {self.ride_id} (cash)",
                status="posted",
                driver=self.driver_id,
                should_create_invoice=True,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                company_id=company_id,
            )
            if rider_penalty_amount > 0:
                rider_card.caram_withdraw(
                    rider_penalty_amount,
                    commission_amount= 0.0,
                    fine_amount=rider_penalty_amount,
                    description=f"Ride penalty {self.ride_id} (rider)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_invoice=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )

            rider_wallet_delta = -self.fare_amount
            driver_wallet_delta = float(self.fare_amount - commission_amount)

        elif payment_mode == "wallet_cash":
            if wallet_paid > 0:
                journal_entry = self._create_journal_entry(
                    self.driver_id,
                    self.rider_id,
                    wallet_paid,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )
                history1 = rider_card.caram_withdraw(
                    wallet_paid,
                    rider_penalty_amount,
                    fine_amount=driver_penalty_amount,
                    description=f"Ride wallet amount {self.ride_id} (wallet part)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_invoice=False,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )
                history2 = driver_card.caram_addwallet(
                    wallet_paid,
                    description=f"Driver wallet amount {self.ride_id} (wallet part)",
                    status="posted",
                    driver=self.driver_id,
                    should_create_payment=False,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                )
                history1.sudo().write({
                    "order_model": "account.move",
                    "order_id": journal_entry.id,
                })
                history2.sudo().write({
                    "order_model": "account.move",
                    "order_id": journal_entry.id,
                })
            diff = fare_amount - wallet_paid
         
            if cash_paid > diff:
                due_amount = cash_paid - diff
                rider_card.caram_addwallet(
                    due_amount,
                    description=f"Ride wallet amount {self.ride_id} (cash part)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_payment=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    currency_id=currency.id,
                )
                driver_card.caram_addwallet(
                    -due_amount,
                    description=f"Ride wallet amount {self.ride_id} (cash part)",
                    status="posted",
                    driver=self.driver_id,
                    should_create_payment=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    currency_id=currency.id,
                )
              
            if commission_amount >= 0 or driver_penalty_amount>=0:
                driver_card.caram_withdraw(
                    commission_amount + driver_penalty_amount,
                    commission_amount,
                    fine_amount=driver_penalty_amount,
                    description=f"Ride commission {self.ride_id} (wallet+cash)",
                    status="posted",
                    driver=self.driver_id,
                    should_create_invoice=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )
            if rider_penalty_amount > 0:
                rider_card.caram_withdraw(
                    rider_penalty_amount,
                    commission_amount= 0.0,
                    fine_amount=rider_penalty_amount,
                    description=f"Ride penalty {self.ride_id} (rider)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_invoice=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )

            rider_wallet_delta = -wallet_paid
            driver_wallet_delta = float(wallet_paid - commission_amount)

        else:
            raise UserError(_("Invalid payment_mode"))

        airport_bills = self._airport_driver_bills() if (is_airport_trip and driver_type == 'external') else None
        if airport_bills:
            # fee billed at completion (_ensure_airport_driver_bill); cash received now -> wallet line
            self._airport_driver_wallet_lines(airport_bills, "draft").write({"status": "posted"})
        elif driver_type == 'external':
            journal_entry = self._create_expense_bill(
                self.driver_id,
                float(expense_amount or 0.0),
                company_id=self.company_id.id,
                accounting_date=doc_date,
            )
            card = (self.env["loyalty.card"].sudo().search( [("partner_id", "=", self.driver_id.id)],
                    limit=1,))
            if not card:
                raise UserError(_("Wallet not found for driver."))
            history_vals = {
                "card_id": card.id,
                "description": f"Ride expense amount {self.ride_id} (external driver)",
                "issued": float(expense_amount or 0.0),
                "used": 0.0,
                "status": "posted",
                "order_model": "account.move",
                "order_id": journal_entry.id,
                "transaction_date": accounting_date or fields.Datetime.now(),
            }
            tx = self.env["loyalty.history"].sudo().create(history_vals)

        response = {
            "status": "success",
            "ride_id": self.ride_id,
            "case": case,
            "currency": currency.name,
            "wallet_movements": {
                "rider_wallet_delta": rider_wallet_delta,
                "driver_wallet_delta": driver_wallet_delta,
            },
            "commission": {
                "amount": commission_amount,
                "invoiced": bool(commission_amount and commission_amount > 0),
            },
            "penalties_applied": bool(driver_penalty_amount or rider_penalty_amount),
        }
        return response

    def old_action_pay_ride(self, *,fare_amount, wallet_paid, cash_paid, commission_amount, penalties, payment_mode, accounting_date=None, note_from_api=False, api_payload=False, is_airport_trip=False, driver_type=None, expense_amount=0.0, company_id=None, currency_id=None):
        self.ensure_one()
        self = self.with_company(self.company_id.id).with_context(
            allowed_company_ids=[self.company_id.id],
            caram_is_airport_trip=is_airport_trip,
        )
        
        if self.state == "paid":
            raise UserError(_("Ride already paid."))

        doc_date = accounting_date or fields.Date.context_today(self)
        api_note = note_from_api or False
        stored_api_payload = api_payload or False

        wallet_paid = float(wallet_paid or 0.0)
        cash_paid = float(cash_paid or 0.0)
        commission_amount = float(commission_amount or 0.0)
        payment_mode = payment_mode
        fare_amount = float(fare_amount or 0.0)
        penalties = penalties or []

        company = self.env["res.company"].sudo().browse(company_id) if company_id else self.company_id
        currency = self.env["res.currency"].sudo().browse(currency_id) if currency_id else company.currency_id

        # Penalties can be for driver / rider / both
        driver_penalty_amount = 0.0
        rider_penalty_amount = 0.0
        for p in penalties:
            if not isinstance(p, dict):
                continue
            party = (p.get("party") or "").strip().lower()
            amount = float(p.get("amount") or 0.0)
            if amount <= 0:
                continue
            if party == "driver":
                driver_penalty_amount += amount
            elif party == "rider":
                rider_penalty_amount += amount

        # Response fields (API contract)
        case_map = {
            "cash_only": "CASH_ONLY",
            "cash_exceed": "CASH_EXCEED",
            "wallet_paid": "WALLET_ONLY",
            "wallet_cash": "WALLET_PLUS_CASH",
        }
        case = case_map.get(payment_mode, payment_mode or "")

        # Wallet movements are reported as net deltas (what should happen economically)
        rider_wallet_delta = 0.0
        driver_wallet_delta = 0.0
        
        # Cards (wallets)
        rider_card = self._get_wallet_card(self.rider_id)
        if not rider_card:
            raise UserError(_("Wallet not found for rider."))

        driver_card = self._get_wallet_card(self.driver_id)
        if not driver_card:
            raise UserError(_("Wallet not found for driver."))

        # Add fine to rider and driver if exist  
        if payment_mode == "cash_only":
            driver_card.caram_withdraw(
                commission_amount + driver_penalty_amount,
                commission_amount,
                fine_amount=driver_penalty_amount,
                description=f"Ride commission {self.ride_id} (cash)",
                status="posted",
                driver=self.driver_id,
                should_create_invoice=True,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                company_id=company_id,
            )
            if rider_penalty_amount > 0:
                rider_card.caram_withdraw(
                    rider_penalty_amount,
                    commission_amount= 0.0,
                    fine_amount=rider_penalty_amount,
                    description=f"Ride penalty {self.ride_id} (rider)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_invoice=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )

            rider_wallet_delta = 0.0
            driver_wallet_delta = -commission_amount

        #feda edit - in case of cash exceed, the extra amount is deposited to rider wallet and commission + fine is withdrawn from driver wallet
        elif payment_mode == "cash_exceed": 
            extra = cash_paid - self.fare_amount
            resp = rider_card.caram_wallet_clearing(
                extra,
                rider=self.rider_id,
                driver=self.driver_id,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                currency_id=currency.id,
            )
            _logger.info(f"Cash exceed case: cash_paid={cash_paid}, fare_amount={self.fare_amount}, extra={extra}. Wallet clearing done.")
            _logger.info(f"caram_wallet_clearing responce {resp}")
            driver_card.caram_withdraw(
                commission_amount + driver_penalty_amount,
                commission_amount,
                fine_amount=driver_penalty_amount,
                description=f"Ride commission {self.driver_id} (cash)",
                status="posted",
                driver=self.driver_id,
                should_create_invoice=True,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                company_id=company_id,
            )
            if rider_penalty_amount > 0:
                rider_card.caram_withdraw(
                    rider_penalty_amount,
                    commission_amount= 0.0,
                    fine_amount=rider_penalty_amount,
                    description=f"Ride penalty {self.ride_id} (rider)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_invoice=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )

            # cash_paid > fare_amount => diff is deposited to rider wallet
            rider_wallet_delta = float(cash_paid - self.fare_amount)
            driver_wallet_delta = -commission_amount

        elif payment_mode == "wallet_paid":
            history1 = rider_card.caram_withdraw(
                wallet_paid,
                rider_penalty_amount,
                fine_amount=driver_penalty_amount,
                description=f"Ride wallet amount {self.ride_id} (wallet)",
                status="posted",
                driver=self.rider_id,
                should_create_invoice=False,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                company_id=company_id,
            )

            history2 = driver_card.caram_addwallet(
                wallet_paid,
                description=f"Driver wallet amount {self.driver_id} (wallet)",
                status="posted",
                driver=self.driver_id,
                should_create_payment=False,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
            )
            # Create Journal Entery
            # to transfer from rider wallet to driver wallet
            journal_entry = self._create_journal_entry(
                self.driver_id,
                self.rider_id,
                wallet_paid,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                company_id=company_id,
            )
            history1.sudo().write({
                "order_model": "account.move",
                "order_id": journal_entry.id,
            })
            history2.sudo().write({
                "order_model": "account.move",
                "order_id": journal_entry.id,
            })
            driver_card.caram_withdraw(
                commission_amount + driver_penalty_amount,
                commission_amount,
                fine_amount=driver_penalty_amount,
                description=f"Ride commission {self.ride_id} (cash)",
                status="posted",
                driver=self.driver_id,
                should_create_invoice=True,
                accounting_date=doc_date,
                note_from_api=api_note,
                api_payload=stored_api_payload,
                company_id=company_id,
            )
            if rider_penalty_amount > 0:
                rider_card.caram_withdraw(
                    rider_penalty_amount,
                    commission_amount= 0.0,
                    fine_amount=rider_penalty_amount,
                    description=f"Ride penalty {self.ride_id} (rider)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_invoice=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )

            rider_wallet_delta = -self.fare_amount
            driver_wallet_delta = float(self.fare_amount - commission_amount)

        elif payment_mode == "wallet_cash":
            if wallet_paid > 0:
                journal_entry = self._create_journal_entry(
                    self.driver_id,
                    self.rider_id,
                    wallet_paid,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )
                history1 = rider_card.caram_withdraw(
                    wallet_paid,
                    rider_penalty_amount,
                    fine_amount=driver_penalty_amount,
                    description=f"Ride wallet amount {self.ride_id} (wallet part)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_invoice=False,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )
                history2 = driver_card.caram_addwallet(
                    wallet_paid,
                    description=f"Driver wallet amount {self.ride_id} (wallet part)",
                    status="posted",
                    driver=self.driver_id,
                    should_create_payment=False,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                )
                history1.sudo().write({
                    "order_model": "account.move",
                    "order_id": journal_entry.id,
                })
                history2.sudo().write({
                    "order_model": "account.move",
                    "order_id": journal_entry.id,
                })
            diff = fare_amount - wallet_paid
         
            if cash_paid > diff:
                due_amount = cash_paid - diff
                rider_card.caram_addwallet(
                    due_amount,
                    description=f"Ride wallet amount {self.ride_id} (cash part)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_payment=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    currency_id=currency.id,
                )
                driver_card.caram_addwallet(
                    -due_amount,
                    description=f"Ride wallet amount {self.ride_id} (cash part)",
                    status="posted",
                    driver=self.driver_id,
                    should_create_payment=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    currency_id=currency.id,
                )
              
            if commission_amount >= 0 or driver_penalty_amount>=0:
                driver_card.caram_withdraw(
                    commission_amount + driver_penalty_amount,
                    commission_amount,
                    fine_amount=driver_penalty_amount,
                    description=f"Ride commission {self.ride_id} (wallet+cash)",
                    status="posted",
                    driver=self.driver_id,
                    should_create_invoice=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )
            if rider_penalty_amount > 0:
                rider_card.caram_withdraw(
                    rider_penalty_amount,
                    commission_amount= 0.0,
                    fine_amount=rider_penalty_amount,
                    description=f"Ride penalty {self.ride_id} (rider)",
                    status="posted",
                    driver=self.rider_id,
                    should_create_invoice=True,
                    accounting_date=doc_date,
                    note_from_api=api_note,
                    api_payload=stored_api_payload,
                    company_id=company_id,
                )

            rider_wallet_delta = -wallet_paid
            driver_wallet_delta = float(wallet_paid - commission_amount)

        else:
            raise UserError(_("Invalid payment_mode"))

        if driver_type == 'external':
            journal_entry = self._create_expense_bill(
                self.driver_id,
                float(expense_amount or 0.0),
                company_id=self.company_id.id,
                accounting_date=doc_date,
            )
            card = (self.env["loyalty.card"].sudo().search( [("partner_id", "=", self.driver_id.id)],
                    limit=1,))
            if not card:
                raise UserError(_("Wallet not found for driver."))
            history_vals = {
                "card_id": card.id,
                "description": f"Ride expense amount {self.ride_id} (external driver)",
                "issued": float(expense_amount or 0.0),
                "used": 0.0,
                "status": "posted",
                "order_model": "account.move",
                "order_id": journal_entry.id,
                "transaction_date": accounting_date or fields.Datetime.now(),
            }
            tx = self.env["loyalty.history"].sudo().create(history_vals)

        response = {
            "status": "success",
            "ride_id": self.ride_id,
            "case": case,
            "currency": currency.name,
            "wallet_movements": {
                "rider_wallet_delta": rider_wallet_delta,
                "driver_wallet_delta": driver_wallet_delta,
            },
            "commission": {
                "amount": commission_amount,
                "invoiced": bool(commission_amount and commission_amount > 0),
            },
            "penalties_applied": bool(driver_penalty_amount or rider_penalty_amount),
        }
        return response

    @api.model
    def _caram_link_old_moves(self):
        """Link accounting documents created before caram_ride_id existed, and give them a ref.
        Ride number comes from the wallet line description ("Ride commission 29600 (cash)") or the move ref."""
        cr = self.env.cr
        cr.execute("UPDATE caram_ride SET coupon_description = NULL WHERE trim(coupon_description) = ''")
        # ponytail: fleet drivers at upgrade time only; a driver added to the fleet later is fixed on the next upgrade
        cr.execute("""UPDATE caram_ride r SET driver_type = 'internal'
                      WHERE coalesce(r.driver_type, '') = '' AND EXISTS (SELECT 1 FROM fleet_vehicle v
                            WHERE r.driver_id IN (v.driver_id, v.future_driver_id))""")
        # driver-compensated coupon is for normal rides only (display; posted documents are untouched)
        cr.execute("UPDATE caram_ride SET coupon_value = 0 WHERE is_airport_trip AND coupon_value <> 0")
        cr.execute(r"""
            UPDATE account_move m SET caram_ride_id = r.id
              FROM loyalty_history h, caram_ride r
             WHERE h.order_model = 'account.move' AND h.order_id = m.id AND m.caram_ride_id IS NULL
               AND r.ride_id = substring(h.description from '^(?:Ride|Driver) [A-Za-z ]+? (\d+) \(')
        """)
        by_history = cr.rowcount
        cr.execute(r"""
            UPDATE account_move m SET caram_ride_id = r.id
              FROM caram_ride r
             WHERE m.caram_ride_id IS NULL
               AND r.ride_id = substring(m.ref from '^(?:Airport ride|Ride) (\d+)(?:\D|$)')
        """)
        by_ref = cr.rowcount
        # the API request saved on the move ({'ride_id': 29600, ...} or JSON)
        cr.execute(r"""
            UPDATE account_move m SET caram_ride_id = r.id
              FROM caram_ride r
             WHERE m.caram_ride_id IS NULL AND m.api_payload IS NOT NULL
               AND r.ride_id = substring(m.api_payload from '[''"]ride_id[''"]\s*:\s*[''"]?(\d+)')
        """)
        by_payload = cr.rowcount
        # Laravel airport withdraw note: "طلب رحلة من المطار#29586"
        cr.execute(r"""
            UPDATE account_move m SET caram_ride_id = r.id
              FROM caram_ride r
             WHERE m.caram_ride_id IS NULL
               AND r.ride_id = substring(m.ref from 'رحلة.*#(\d+)\s*$')
        """)
        by_ref += cr.rowcount
        cr.execute("""
            UPDATE account_move m SET ref = 'Ride ' || r.ride_id
              FROM caram_ride r
             WHERE m.caram_ride_id = r.id AND COALESCE(m.ref, '') = ''
        """)
        _logger.info("CarAm: linked old moves to rides: %s via wallet lines, %s via ref, %s via api payload, %s refs set",
                     by_history, by_ref, by_payload, cr.rowcount)
        self.env["account.move"].invalidate_model(["caram_ride_id", "ref"])
