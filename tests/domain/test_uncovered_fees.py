"""The least starting cash of an order is the highest sum of fees that its data allow."""

import pytest
from test_replay_contracts import delta, replay_input, snapshot, spec_document

from tickwitness.domain.replay.preflight import preflight_replay, refuse_uncovered_fees
from tickwitness.domain.replay.specs import ReplayValidationError


def prepared(cash, trades, *, quantity=2, price="1.00", size="1", rate="0.01"):
    """Return an order at 100 ticks with these trades after its submission."""
    spec = spec_document()
    spec["account"] = {"starting_cash": cash}
    spec["fees"] = {"maker_rate": rate, "taker_rate": "0.03"}
    spec["instrument"] |= {"price_increment": price, "size_increment": size}
    spec["strategy"]["quantity_lots"] = quantity
    rows = [snapshot()]
    for number, (ticks, lots, side) in enumerate(trades, start=2):
        row = {key: rows[0][key] for key in ("schema_version", "source", "instrument", "session")}
        row |= {"type": "trade", "trade_id": f"trade-{number}", "aggressor_side": side}
        row |= {"price_ticks": ticks, "quantity_lots": lots}
        rows.append(row | {"capture_seq": number, "event_time_ns": 99, "receive_time_ns": 100})
    return preflight_replay(replay_input(rows, spec))


@pytest.mark.parametrize(
    "trades,options,highest",
    [
        pytest.param([(100, 2, "sell")], {}, "2.00", id="one trade fills the order"),
        pytest.param([(100, 9, "sell")], {}, "2.00", id="no more lots than the order has"),
        pytest.param([(100, 1, "sell")], {"quantity": 1000}, "1.00", id="nor than were traded"),
        pytest.param(
            [(101, 1, "sell"), (100, 1, "buy"), (99, 1, "sell")], {}, "1.00", id="only such trades"
        ),
        pytest.param(
            [(100, 1, "sell")],
            {"price": "0.01", "size": "1000000", "rate": "0.0001"},
            "100.00",
            id="one basis point of a million",
        ),
        # 0.006 USD for a lot. The engine charges 0.01 for each of these fills, 0.03 in all.
        pytest.param(
            [(100, 1, "sell")] * 3,
            {"quantity": 3, "price": "0.01", "rate": "0.006"},
            "0.05",
            id="every fill is rounded",
        ),
        pytest.param(
            [(100, 3, "sell")],
            {"quantity": 3, "price": "0.01", "rate": "0.006"},
            "0.03",
            id="one trade is one fill",
        ),
        pytest.param(
            [(100, 1, "sell")] * 3,
            {"quantity": 1, "price": "0.01", "rate": "0.006"},
            "0.02",
            id="a fill has at least one lot",
        ),
        # 1.00 USD for a lot is never rounded, so that many fills cost no extra cent.
        pytest.param(
            [(100, 1, "sell")] * 9, {"quantity": 9}, "9.00", id="whole cents are not rounded"
        ),
        pytest.param([(100, 2, "sell")], {"rate": "1"}, "200.00", id="the whole notional"),
    ],
)
def test_the_least_cash_that_covers_every_possible_fee(trades, options, highest):
    refuse_uncovered_fees(prepared(highest, trades, **options))
    less = f"{float(highest) - 0.01:.2f}"
    message = f"^Fees can reach {highest} USD, more than the starting cash of {less} USD$"
    with pytest.raises(ReplayValidationError, match=message):
        refuse_uncovered_fees(prepared(less, trades, **options))


@pytest.mark.parametrize(
    "trades,options",
    [
        pytest.param([(100, 2, "sell")], {"rate": "0"}, id="no fee"),
        pytest.param([(101, 2, "sell"), (100, 2, "buy")], {}, id="no trade can fill the order"),
        pytest.param([], {}, id="no trade"),
    ],
)
def test_one_cent_is_enough_when_nothing_can_be_charged(trades, options):
    refuse_uncovered_fees(prepared("0.01", trades, **options))


def test_a_quote_that_reaches_the_order_is_not_counted():
    """An audit refuses every fill that a quote causes, whatever the cash."""
    spec = spec_document()
    spec["account"] = {"starting_cash": "0.01"}
    rows = [snapshot(), delta() | {"bids": [[100, 0], [99, 5]], "asks": [[100, 4]]}]
    refuse_uncovered_fees(preflight_replay(replay_input(rows, spec)))
