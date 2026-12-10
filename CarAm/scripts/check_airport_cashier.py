# Self-check for airport rides whose fare an airport employee receives in cash.
# Leaves NO data behind: `odoo-bin shell` rolls the transaction back when the script ends.
#
#   cd /opt/odoo && sudo -u odoo /opt/odoo/venv/bin/python /opt/odoo/src/odoo18/odoo-bin shell \
#       -c /etc/odoo18.conf -d stage2 --no-http < /opt/odoo/custom_addons/CarAm/scripts/check_airport_cashier.py
#
# Replays both Laravel orders:
#   A. Damascus -> airport ("receive payment"): payRide first, then the employee wallet withdraw.
#   B. airport -> Damascus (paid on the spot):   employee wallet withdraw first, then payRide.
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

cards = env["loyalty.card"].sudo()
rider = cards.search([("partner_id.contact_type", "=", "rider")], limit=1).partner_id
driver = cards.search([("partner_id.contact_type", "=", "driver")], limit=1).partner_id
assert rider and driver, "need a rider and a driver that have wallets"
employee = env["res.partner"].create({"name": "TMP Airport Employee"})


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
    assert not new.filtered(lambda m: m.move_type == "out_invoice"), "no zero commission invoice to the driver"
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
receipt_a = Ride._book_airport_cash_receipt("TMP-AIRPORT-A", employee, FARE, cur, None, company)
inv_a = check_receipt("TMP-AIRPORT-A", receipt_a, rider)
assert ride_a.sale_invoice_id == inv_a
assert Ride._book_airport_cash_receipt("TMP-AIRPORT-A", employee, FARE, cur, None, company) is None, "duplicate"

# B. paid on the spot: withdraw arrives before the ride, customer = the paying employee account
receipt_b = Ride._book_airport_cash_receipt("TMP-AIRPORT-B", employee, FARE, cur, None, company)
inv_b = check_receipt("TMP-AIRPORT-B", receipt_b, employee)
ride_b = pay_ride("TMP-AIRPORT-B", employee)
assert ride_b.sale_invoice_id == inv_b

print("AIRPORT CASHIER CHECK PASSED:", inv_a.name, inv_b.name, "| rolled back, nothing saved")
