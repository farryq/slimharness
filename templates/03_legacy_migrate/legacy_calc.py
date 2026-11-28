# Legacy untyped pricing calculator
def calc_total(items, tax_rate=0.08, discount=0.0):
    s = 0.0
    for it in items:
        s = s + it["price"] * it["qty"]
    s = s * (1.0 - discount)
    return round(s * (1.0 + tax_rate), 2)
