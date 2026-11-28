import pytest
from pricing import LineItem, calc_total


def test_typed_line_items():
    items = [LineItem(name="Pro", price=20.0, qty=2), LineItem(name="Addon", price=10.0, qty=1)]
    assert calc_total(items, tax_rate=0.1, discount=0.2) == 44.0


def test_legacy_dict_compatibility():
    items = [{"price": 100.0, "qty": 1}]
    assert calc_total(items, tax_rate=0.08, discount=0.0) == 108.0


def test_invalid_discount_raises():
    with pytest.raises(ValueError):
        calc_total([LineItem(name="X", price=10.0, qty=1)], discount=1.5)
