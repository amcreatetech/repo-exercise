# Self-check for airport rides whose fare an airport employee receives in cash.
# Leaves NO data behind: `odoo-bin shell` rolls the transaction back when the script ends.
#
#   cd /opt/odoo && sudo -u odoo /opt/odoo/venv/bin/python /opt/odoo/src/odoo18/odoo-bin shell \
#       -c /etc/odoo18.conf -d stage2 --no-http < /opt/odoo/custom_addons/CarAm/scripts/check_airport_cashier.py
#
# Replays both Laravel orders:
#   A. Damascus -> airport ("receive payment"): payRide first, then the employee wallet withdraw.
#   B. airport -> Damascus (paid on the spot):   employee wallet withdraw first, then payRide.
# then the dashboard corrections sent to /api/ride/update (price down/up, captain fee, repeat,
# not-yet-received ride, cancellation).
# Uses the real "airport_ride" product mapping when configured, otherwise a temporary one.
COMPANY_ID = 3
FARE, EXPENSE = 4800.0, 2900.0

company = env["res.company"].browse(COMPANY_ID)
env = env(context=dict(env.context, allowed_company_ids=[COMPANY_ID], tracking_disable=True))
Move, Ride, cur = env["account.move"], env["caram.ride"], company.currency_id

Config = env["caram.compensation.product.config"]
if not Config.search([("company_id", "parent_of", COMPANY_ID), ("type", "=", "airport_ride")]):
    product = env["product.product"].create({"name": "TMP Airport Ride", "type": "service", "taxes_id": [(5, 0, 0)]})
    Config.create({"company_id": COMPANY_ID, "type": "airport_ride", "product_id": product.id})
for comp_type in ("rider_coupon", "discount"):
    if not Config.search([("company_id", "parent_of", COMPANY_ID), ("type", "=", comp_type)]):
        product = env["product.product"].create({"name": f"TMP {comp_type}", "type": "service", "taxes_id": [(5, 0, 0)]})
        Config.create({"company_id": COMPANY_ID, "type": comp_type, "product_id": product.id})

cards = env["loyalty.card"].sudo()
rider = cards.search([("partner_id.contact_type", "=", "rider")], limit=1).partner_id
driver = cards.search([("partner_id.contact_type", "=", "driver")], limit=1).partner_id
assert rider and driver, "need a rider and a driver that have wallets"
employee = env["res.partner"].create({"name": "TMP Airport Employee"})
rider_card = cards.search([("partner_id", "=", rider.id)], limit=1)
cards.create({"program_id": rider_card.program_id.id, "partner_id": employee.id, "points": 0})  # real employees have a wallet


def pay_ride(ref, customer):
    """payRide with create_entries: airport, cash_only, commission 0, external driver."""
    before = Move.search([], order="id desc", limit=1).id
    ride = Ride.search([("ride_id", "=", ref)]) or Ride.create({
        "ride_id": ref, "company_id": COMPANY_ID, "rider_id": customer.id, "driver_id": driver.id,
        "fare_amount": FARE, "cash_paid": FARE, "expense_amount": EXPENSE,
        "driver_type": "external", "is_airport_trip": True, "payment_mode": "cash_only",
    })
    ride.action_pay_ride(
        fare_amount=FARE, wallet_paid=0, cash_paid=FARE, commission_amount=0, penalties=[],
        payment_mode="cash_only", is_airport_trip=True, driver_type="external",
        expense_amount=EXPENSE, company_id=COMPANY_ID, currency_id=cur.id,
    )
    new = Move.search([("id", ">", before)])
    assert not new.filtered(lambda m: m.move_type == "out_invoice" and m.partner_id == driver), "no driver commission invoice"
    bill = new.filtered(lambda m: m.move_type == "in_invoice" and m.partner_id == driver)
    assert len(bill) == 1 and cur.compare_amounts(bill.amount_total, EXPENSE) == 0, bill
    return ride


def check_receipt(ref, receipt, customer):
    inv = Move.search([("move_type", "=", "out_invoice"), ("ref", "=", f"Airport ride {ref}")])
    assert len(inv) == 1 and inv.partner_id == customer, (inv, inv.partner_id)
    assert cur.compare_amounts(inv.amount_total, FARE) == 0, inv.amount_total
    assert inv.payment_state in ("paid", "in_payment"), inv.payment_state
    held = receipt.line_ids.filtered(lambda l: l.account_id == employee.with_company(company).property_account_receivable_id
                                     and l.partner_id == employee and l.balance > 0)
    assert cur.compare_amounts(sum(held.mapped("balance")), FARE) == 0, held
    return inv


# A. receive-payment button: ride already in Odoo, customer = the ride's rider
ride_a = pay_ride("TMP-AIRPORT-A", rider)
open_inv = Move.search([("move_type", "=", "out_invoice"), ("ref", "=", "Airport ride TMP-AIRPORT-A")])
assert len(open_inv) == 1 and open_inv.payment_state == "not_paid", "invoiced at payRide, unpaid until receipt"
assert not Move.search_count([("ref", "=like", "Airport ride TMP-AIRPORT-A - cash received by %")]), "no wallet entry yet"
receipt_a = Ride._book_airport_cash_receipt("TMP-AIRPORT-A", employee, FARE, cur, None, company)
inv_a = check_receipt("TMP-AIRPORT-A", receipt_a, rider)
assert ride_a.sale_invoice_id == inv_a
assert Ride._book_airport_cash_receipt("TMP-AIRPORT-A", employee, FARE, cur, None, company) is None, "duplicate"

# B. paid on the spot: withdraw arrives before the ride, customer = the paying employee account
receipt_b = Ride._book_airport_cash_receipt("TMP-AIRPORT-B", employee, FARE, cur, None, company)
inv_b = check_receipt("TMP-AIRPORT-B", receipt_b, employee)
ride_b = pay_ride("TMP-AIRPORT-B", employee)
assert ride_b.sale_invoice_id == inv_b
assert Move.search_count([("move_type", "=", "out_invoice"), ("ref", "=", "Airport ride TMP-AIRPORT-B")]) == 1



def net(moves, positive):
    return sum(m.amount_untaxed if m.move_type == positive else -m.amount_untaxed for m in moves)


def fare_booked(ref):
    return net(Move.search([("ref", "in", [f"Airport ride {ref}", f"Airport ride {ref} - adjustment"]),
                            ("state", "=", "posted"), ("move_type", "in", ("out_invoice", "out_refund"))]),
               "out_invoice")


def fee_booked(ref):
    return net(Move.search([("ref", "=like", f"Ride {ref} expense amount %"), ("state", "=", "posted"),
                            ("move_type", "in", ("in_invoice", "in_refund"))]), "in_invoice")


def employee_holds():
    lines = env["account.move.line"].search([
        ("partner_id", "=", employee.id), ("parent_state", "=", "posted"),
        ("account_id", "=", employee.with_company(company).property_account_receivable_id.id),
        ("move_id.move_type", "=", "entry")])
    return sum(lines.filtered(lambda l: l.name and "cash held by" in l.name).mapped("balance"))


held_before = employee_holds()
# C. dashboard: price 4800 -> 4000 (credit note 800, back to the employee wallet), fee 2900 -> 2500
res = ride_a._apply_airport_update(fare_amount=4000, expense_amount=2500)
assert res["fare"]["difference"] == -800 and res["expense"]["difference"] == -400, res
assert cur.compare_amounts(fare_booked("TMP-AIRPORT-A"), 4000) == 0
assert cur.compare_amounts(fee_booked("TMP-AIRPORT-A"), 2500) == 0
assert cur.compare_amounts(employee_holds() - held_before, -800) == 0, employee_holds() - held_before
adj = Move.search([("ref", "=", "Airport ride TMP-AIRPORT-A - adjustment")])
assert adj.reversed_entry_id == inv_a, "credit note linked to the original invoice"
assert adj.move_type == "out_refund" and adj.partner_id == rider and adj.currency_id.is_zero(adj.amount_residual), (adj.payment_state, adj.amount_residual)

# D. same figures again -> nothing new
count = Move.search_count([])
res = ride_a._apply_airport_update(fare_amount=4000, expense_amount=2500)
assert res["fare"]["difference"] == 0 and res["expense"]["difference"] == 0 and Move.search_count([]) == count

# E. price up 4000 -> 5000 (extra invoice 1000 taken from the employee)
ride_a._apply_airport_update(fare_amount=5000)
assert cur.compare_amounts(fare_booked("TMP-AIRPORT-A"), 5000) == 0
assert cur.compare_amounts(employee_holds() - held_before, 200) == 0

# F. ride not received yet: figures are only stored
ride_f = Ride.create({
    "ride_id": "TMP-AIRPORT-F", "company_id": COMPANY_ID, "rider_id": rider.id, "driver_id": driver.id,
    "fare_amount": FARE, "expense_amount": EXPENSE, "driver_type": "external", "is_airport_trip": True,
    "payment_mode": "cash_only",
})
count = Move.search_count([])
res = ride_f._apply_airport_update(fare_amount=3000, expense_amount=2000)
assert not res["fare"]["received"] and not res["expense"]["booked"] and Move.search_count([]) == count
assert ride_f.fare_amount == 3000 and ride_f.expense_amount == 2000

# H. price edited after payRide but before the cash receipt: credit note stays open, receipt pays the net
ride_h = pay_ride("TMP-AIRPORT-H", rider)
held_h = employee_holds()
res = ride_h._apply_airport_update(fare_amount=4000)
assert res["fare"]["invoiced"] and not res["fare"]["received"] and res["fare"]["difference"] == -800, res
assert cur.compare_amounts(employee_holds(), held_h) == 0, "no wallet entry before receipt"
Ride._book_airport_cash_receipt("TMP-AIRPORT-H", employee, 4000, cur, None, company)
docs_h = Move.search([("ref", "in", ["Airport ride TMP-AIRPORT-H", "Airport ride TMP-AIRPORT-H - adjustment"])])
assert all(d.payment_state in ("paid", "in_payment", "reversed") for d in docs_h), docs_h.mapped("payment_state")
assert cur.compare_amounts(employee_holds() - held_h, 4000) == 0

# I. Damascus -> airport as Laravel sends it now: payRide(create_entries=false) at completion bills
#    the rider AND the external driver (posted payable); his wallet line waits for the receipt.
ride_i = Ride.create({
    "ride_id": "TMP-AIRPORT-I", "company_id": COMPANY_ID, "rider_id": rider.id, "driver_id": driver.id,
    "fare_amount": FARE, "cash_paid": FARE, "expense_amount": EXPENSE,
    "driver_type": "external", "is_airport_trip": True, "payment_mode": "cash_only",
})
ride_i._ensure_airport_invoice(FARE, cur, None, company)
ride_i._ensure_airport_driver_bill(EXPENSE, None)
bill_i = ride_i._airport_driver_bills()
assert len(bill_i) == 1 and bill_i.state == "posted", bill_i
History = env["loyalty.history"]
fee_line = [("order_model", "=", "account.move"), ("order_id", "=", bill_i.id)]
assert History.search(fee_line).mapped("status") == ["draft"], "wallet line waits for the receipt"
ride_i._ensure_airport_driver_bill(EXPENSE, None)
assert len(ride_i._airport_driver_bills()) == 1, "completion sent twice -> still one bill"
ride_i.action_pay_ride(
    fare_amount=FARE, wallet_paid=0, cash_paid=FARE, commission_amount=0, penalties=[],
    payment_mode="cash_only", is_airport_trip=True, driver_type="external",
    expense_amount=EXPENSE, company_id=COMPANY_ID, currency_id=cur.id,
)
assert len(ride_i._airport_driver_bills()) == 1, "receipt must not bill the driver again"
assert History.search(fee_line).mapped("status") == ["posted"], "receipt posts the one wallet line"
Ride._book_airport_cash_receipt("TMP-AIRPORT-I", employee, FARE, cur, None, company)
assert ride_i.sale_invoice_id.payment_state in ("paid", "in_payment"), ride_i.sale_invoice_id.payment_state

# J. Damascus -> airport, real case: 6200, coupon 25% = 1550, company discount 8% = 372, net 4278.
#    Invoice = 6200 fare line + two negative lines; total stays the net the employee collects.
ride_j = Ride.create({
    "ride_id": "TMP-AIRPORT-J", "company_id": COMPANY_ID, "rider_id": rider.id, "driver_id": driver.id,
    "fare_amount": 4278, "cash_paid": 4278, "expense_amount": EXPENSE, "rider_coupon_value": 1550,
    "coupon_percent": 25, "coupon_description": "Airport", "discount_amount": 372, "discount_percent": 8,
    "driver_type": "external", "is_airport_trip": True, "payment_mode": "cash_only",
})
ride_j._ensure_airport_invoice(4278, cur, None, company)
inv_j = ride_j.sale_invoice_id
prices = sorted(inv_j.invoice_line_ids.mapped("price_subtotal"))
assert cur.compare_amounts(inv_j.amount_total, 4278) == 0 and prices == [-1550, -372, 6200], prices
assert "Airport (25%)" in inv_j.invoice_line_ids.mapped("name"), inv_j.invoice_line_ids.mapped("name")
assert not Move.search_count([("move_type", "=", "in_refund"), ("ref", "ilike", "TMP-AIRPORT-J")]), "driver not compensated"
Ride._book_airport_cash_receipt("TMP-AIRPORT-J", employee, 4278, cur, None, company)
assert inv_j.payment_state in ("paid", "in_payment"), inv_j.payment_state

# G. cancellation: everything back to zero, the employee holds nothing for ride A anymore
held_g = employee_holds()
ride_a._apply_airport_update(fare_amount=0, expense_amount=0)
assert cur.compare_amounts(fare_booked("TMP-AIRPORT-A"), 0) == 0
assert cur.compare_amounts(fee_booked("TMP-AIRPORT-A"), 0) == 0
assert cur.compare_amounts(employee_holds() - held_g, -5000) == 0, employee_holds() - held_g  # A held 5000 after E

print("AIRPORT CASHIER CHECK PASSED:", inv_a.name, inv_b.name, "+ updates | rolled back, nothing saved")
