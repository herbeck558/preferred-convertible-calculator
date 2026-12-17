"""Pure calculations used by the convertible preferred stock model."""

from calendar import monthrange
from datetime import date

import numpy_financial as npf


def add_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, monthrange(year, month)[1])
    return date(year, month, day)


def get_remaining_distribution_schedule(
    maturity: date,
    next_ex_dividend: date,
    as_of: date | None = None,
) -> tuple[date, int]:
    as_of = as_of or date.today()
    quarter_index = 0
    while add_months(next_ex_dividend, quarter_index * 3) <= as_of:
        quarter_index += 1

    upcoming_ex_dividend = add_months(next_ex_dividend, quarter_index * 3)
    if maturity <= as_of:
        return upcoming_ex_dividend, 0

    quarters = 0
    while add_months(next_ex_dividend, quarter_index * 3) <= maturity:
        quarters += 1
        quarter_index += 1
    return upcoming_ex_dividend, quarters


def get_active_profiles(
    profiles: dict,
    as_of: date | None = None,
) -> dict:
    as_of = as_of or date.today()
    active_profiles = {}
    for profile_name, profile in profiles.items():
        maturity_date = profile.get("maturity_date")
        if not maturity_date or date.fromisoformat(maturity_date) < as_of:
            continue
        active_profiles[profile_name] = profile
    return active_profiles


def get_payout_for_price(
    price: float,
    lower_collar: float,
    upper_collar: float,
    par: float,
    max_ratio: float,
    min_ratio: float,
    total_dividends: float,
    market_price: float,
    quarterly_dividend: float,
    quarters_left: int,
) -> tuple[float, float, float, float, str]:
    if price <= lower_collar:
        ratio = max_ratio
        zone = "Below Floor (Max Ratio)"
    elif price >= upper_collar:
        ratio = min_ratio
        zone = "Above Upper Threshold (Min Ratio)"
    else:
        ratio = par / price
        zone = "Inside Collar (Variable)"

    stock_value = ratio * price
    total_value = stock_value + total_dividends

    if quarters_left:
        cash_flows = (
            [-market_price]
            + [quarterly_dividend] * (quarters_left - 1)
            + [quarterly_dividend + stock_value]
        )
        quarterly_irr = npf.irr(cash_flows)
        annualized_irr = (
            (1 + quarterly_irr) ** 4 - 1
            if quarterly_irr is not None
            else 0.0
        )
    else:
        annualized_irr = 0.0

    return ratio, stock_value, total_value, annualized_irr, zone
