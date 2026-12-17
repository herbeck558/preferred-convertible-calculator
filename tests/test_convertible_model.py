from datetime import date
import math

import pytest

from convertible_model import (
    add_months,
    get_active_profiles,
    get_payout_for_price,
    get_remaining_distribution_schedule,
)


@pytest.mark.parametrize(
    ("value", "months", "expected"),
    [
        (date(2024, 1, 31), 1, date(2024, 2, 29)),
        (date(2023, 1, 31), 1, date(2023, 2, 28)),
        (date(2024, 11, 30), 3, date(2025, 2, 28)),
        (date(2024, 1, 31), 12, date(2025, 1, 31)),
    ],
)
def test_add_months_clamps_to_month_end(value, months, expected):
    assert add_months(value, months) == expected


def test_distribution_schedule_includes_ex_date_on_maturity():
    next_ex_dividend, quarters = get_remaining_distribution_schedule(
        date(2026, 10, 15),
        date(2026, 4, 15),
        as_of=date(2026, 1, 1),
    )

    assert next_ex_dividend == date(2026, 4, 15)
    assert quarters == 3


def test_distribution_date_on_as_of_is_already_passed():
    next_ex_dividend, quarters = get_remaining_distribution_schedule(
        date(2026, 10, 15),
        date(2026, 4, 15),
        as_of=date(2026, 4, 15),
    )

    assert next_ex_dividend == date(2026, 7, 15)
    assert quarters == 2


def test_distribution_schedule_clamps_quarterly_dates():
    next_ex_dividend, quarters = get_remaining_distribution_schedule(
        date(2024, 7, 31),
        date(2024, 1, 31),
        as_of=date(2024, 1, 1),
    )

    assert next_ex_dividend == date(2024, 1, 31)
    assert quarters == 3


@pytest.mark.parametrize(
    ("maturity", "as_of"),
    [
        (date(2026, 3, 1), date(2026, 3, 1)),
        (date(2026, 2, 28), date(2026, 3, 1)),
        (date(2026, 4, 1), date(2026, 1, 1)),
    ],
)
def test_distribution_schedule_handles_elapsed_or_future_dates(maturity, as_of):
    next_ex_dividend, quarters = get_remaining_distribution_schedule(
        maturity,
        date(2026, 1, 15),
        as_of=as_of,
    )

    assert next_ex_dividend >= as_of
    if maturity <= as_of:
        assert quarters == 0
    else:
        assert quarters == 1


@pytest.mark.parametrize(
    ("price", "expected_ratio", "expected_stock_value", "expected_zone"),
    [
        (99.99, 0.1, 9.999, "Below Floor (Max Ratio)"),
        (100.0, 0.1, 10.0, "Below Floor (Max Ratio)"),
        (125.0, 0.4, 50.0, "Inside Collar (Variable)"),
        (150.0, 1 / 15, 10.0, "Above Upper Threshold (Min Ratio)"),
        (175.0, 1 / 15, 175 / 15, "Above Upper Threshold (Min Ratio)"),
    ],
)
def test_conversion_collar_payout(price, expected_ratio, expected_stock_value, expected_zone):
    ratio, stock_value, total_value, annualized_irr, zone = get_payout_for_price(
        price=price,
        lower_collar=100.0,
        upper_collar=150.0,
        par=50.0,
        max_ratio=0.1,
        min_ratio=1 / 15,
        total_dividends=4.0,
        market_price=20.0,
        quarterly_dividend=1.0,
        quarters_left=0,
    )

    assert ratio == pytest.approx(expected_ratio)
    assert stock_value == pytest.approx(expected_stock_value)
    assert total_value == pytest.approx(expected_stock_value + 4.0)
    assert annualized_irr == 0.0
    assert zone == expected_zone


def test_payout_calculates_annualized_quarterly_irr():
    ratio, stock_value, total_value, annualized_irr, _ = get_payout_for_price(
        price=100.0,
        lower_collar=90.0,
        upper_collar=120.0,
        par=50.0,
        max_ratio=0.5,
        min_ratio=0.4,
        total_dividends=5.0,
        market_price=40.0,
        quarterly_dividend=1.25,
        quarters_left=4,
    )

    assert ratio == pytest.approx(0.5)
    assert stock_value == pytest.approx(50.0)
    assert total_value == pytest.approx(55.0)
    assert math.isfinite(annualized_irr)
    assert annualized_irr > 0


def test_active_profiles_keep_maturity_today_and_future_only():
    profiles = {
        "past": {"maturity_date": "2026-03-09"},
        "today": {"maturity_date": "2026-03-10"},
        "future": {"maturity_date": "2026-03-11"},
        "missing": {},
    }

    assert get_active_profiles(profiles, as_of=date(2026, 3, 10)) == {
        "today": profiles["today"],
        "future": profiles["future"],
    }
