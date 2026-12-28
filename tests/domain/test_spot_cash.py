"""Original synthetic monetary/state oracles; no native execution or source payload."""

import hashlib
import json
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

import pytest

from tickwitness.domain.replay import spot_cash
from tickwitness.domain.replay.spot_cash import (
    CONTRACT_SHA256,
    MAX_REQUEST_BYTES,
    MAX_RESULT_BYTES,
    PRODUCT_SPOT_CONTRACT_SHA256,
    SpotCashValidationError,
    inspect_cash_transcript,
)

MONEY_FIELDS = (
    "gross_quote_units",
    "fee_quote_units",
    "release_quote_units",
    "release_base_units",
    "reservation_principal_quote_units",
    "reservation_fee_quote_units",
)


def rational(numerator, denominator=1):
    value = Fraction(numerator, denominator)
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def fill(quantity="1000000", price=(100, 1), execution_id="fill-1", liquidity="taker"):
    return {
        "kind": "fill",
        "execution_id": execution_id,
        "price": rational(*price),
        "base_quantity_units": str(quantity),
        "liquidity": liquidity,
    }


def request(
    *,
    side="BUY",
    btc="0",
    usdt="101000000",
    quantity="1000000",
    price=(100, 1),
    maker=(0, 1),
    taker=(1, 100),
    asset="USDT",
    minimum="0",
    actions=None,
):
    return {
        "format_id": "tickwitness.synthetic-spot-cash.v1",
        "schema_version": 1,
        "contract_sha256": CONTRACT_SHA256,
        "product_spot_contract_sha256": PRODUCT_SPOT_CONTRACT_SHA256,
        "source_role": "original_synthetic",
        "initial_balances": {"btc_units": str(btc), "usdt_units": str(usdt)},
        "order": {
            "order_id": "synthetic-order",
            "side": side,
            "order_type": "LIMIT",
            "time_in_force": "GTC",
            "limit_price": rational(*price),
            "base_quantity_units": str(quantity),
        },
        "policy": {
            "fee_asset": asset,
            "maker_rate": None if maker is None else rational(*maker),
            "taker_rate": None if taker is None else rational(*taker),
            "min_notional_quote_units": minimum,
        },
        "actions": actions
        if actions is not None
        else [{"kind": "reserve"}, fill(), {"kind": "eof"}],
    }


def encoded(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def inspect(document):
    return inspect_cash_transcript(encoded(document))


def balance(row, asset):
    return row["last_committed_state"]["balances"][asset]


def assert_conservation(row, document):
    initial = {
        "BTC": int(document["initial_balances"]["btc_units"]),
        "USDT": int(document["initial_balances"]["usdt_units"]),
    }
    states = [row["initial_state"], row["last_committed_state"]]
    for event in row["events"]:
        states.extend((event["before"], event["after"]))
    for state in states:
        for asset in ("BTC", "USDT"):
            b, f = state["balances"][asset], state["asset_flows"][asset]
            assert all(
                type(x) is str and str(int(x)) == x and 0 <= int(x) < 1 << 256
                for x in [*b.values(), *f.values()]
            )
            assert int(b["free_units"]) + int(b["locked_units"]) == int(b["total_units"])
            assert (
                initial[asset]
                + int(f["credits_units"])
                - int(f["debits_units"])
                - int(f["fees_units"])
            ) == int(b["total_units"])
    counts = row["counts"]
    assert all(type(n) is int for n in counts.values())
    assert counts["actions_declared"] == counts["events_examined"] + counts["unexamined"]
    assert counts["events_accepted"] == (
        counts["events_applied"] + counts["events_noop"] + counts["events_boundary"]
    )
    assert len(row["events"]) == counts["events_examined"]
    assert [e["action_index"] for e in row["events"]] == list(range(len(row["events"])))
    for index, event in enumerate(row["events"]):
        assert event["before"] == (
            row["initial_state"] if index == 0 else row["events"][index - 1]["after"]
        )
    assert row["last_committed_state"] == row["events"][-1]["after"]
    if row["completion"] == "COMPLETE":
        assert counts["events_examined"] == counts["events_accepted"]
        assert counts["events_boundary"] == 1 and row["failure"] is None
        assert row["last_committed_state"]["eof_seen"] is True
    else:
        assert counts["events_examined"] == counts["events_accepted"] + 1
        assert counts["events_boundary"] == 0
        assert row["failed_action_index"] == counts["events_accepted"]
        assert row["events"][-1]["before"] == row["events"][-1]["after"]
        assert all(row["events"][-1][name] is None for name in MONEY_FIELDS)
        assert row["last_committed_state"]["eof_seen"] is False


def assert_financial(document, code, decision="REFUSED"):
    row = inspect(document)
    assert row["completion"] == "STOPPED_PREFIX"
    assert row["decision"] == decision
    assert row["failure"]["code"] == code
    assert row["events"][-1]["outcome"] == decision
    assert row["counts"]["unexamined"] >= 1
    assert_conservation(row, document)
    return row


def test_buy_full_fee_inclusive_funding_and_separate_gross_fee_flows():
    document = request()
    row = inspect(document)
    assert row["decision"] == "CONSISTENT"
    assert balance(row, "BTC") == {
        "free_units": "1000000",
        "locked_units": "0",
        "total_units": "1000000",
    }
    assert balance(row, "USDT") == {"free_units": "0", "locked_units": "0", "total_units": "0"}
    assert row["last_committed_state"]["asset_flows"] == {
        "BTC": {"credits_units": "1000000", "debits_units": "0", "fees_units": "0"},
        "USDT": {"credits_units": "0", "debits_units": "100000000", "fees_units": "1000000"},
    }
    assert row["events"][0]["reservation_principal_quote_units"] == "100000000"
    assert row["events"][0]["reservation_fee_quote_units"] == "1000000"
    assert row["events"][1]["reservation_principal_quote_units"] == "0"
    assert row["events"][1]["reservation_fee_quote_units"] == "0"
    assert row["last_committed_state"]["order_status"] == "FILLED"
    assert row["last_committed_state"]["remaining_base_quantity_units"] == "0"
    assert_conservation(row, document)


def test_sell_has_no_quote_funding_or_quote_fee_pre_reserve():
    document = request(side="SELL", btc="1000000", usdt="0")
    row = inspect(document)
    assert row["decision"] == "CONSISTENT"
    assert balance(row, "BTC")["total_units"] == "0"
    assert balance(row, "USDT")["total_units"] == "99000000"
    assert row["last_committed_state"]["asset_flows"] == {
        "BTC": {"credits_units": "0", "debits_units": "1000000", "fees_units": "0"},
        "USDT": {"credits_units": "100000000", "debits_units": "0", "fees_units": "1000000"},
    }
    assert all(row["events"][0][name] is None for name in MONEY_FIELDS)
    assert_conservation(row, document)


@pytest.mark.parametrize(
    "funding,consistent", [("100000000", False), ("101000000", True), ("100999999", False)]
)
def test_one_quote_atom_below_fee_inclusive_boundary_is_insufficient(funding, consistent):
    document = request(usdt=funding)
    if consistent:
        assert inspect(document)["completion"] == "COMPLETE"
    else:
        row = assert_financial(document, "INSUFFICIENT_USDT")
        assert row["last_committed_state"] == row["initial_state"]


def test_sell_insufficient_btc_cannot_borrow_or_use_quote_balance():
    assert_financial(request(side="SELL", btc="999999", usdt="999999999"), "INSUFFICIENT_BTC")


def test_partial_buy_improved_price_and_lower_actual_fee_release_exact_surplus():
    document = request(
        actions=[{"kind": "reserve"}, fill("400000", (99, 1), liquidity="maker"), {"kind": "eof"}]
    )
    row = inspect(document)
    assert balance(row, "BTC")["total_units"] == "400000"
    assert balance(row, "USDT") == {
        "free_units": "800000",
        "locked_units": "60600000",
        "total_units": "61400000",
    }
    event = row["events"][1]
    assert event["gross_quote_units"] == "39600000"
    assert event["fee_quote_units"] == "0"
    assert event["release_quote_units"] == "800000"
    assert event["reservation_principal_quote_units"] == "60000000"
    assert event["reservation_fee_quote_units"] == "600000"
    assert row["last_committed_state"]["order_status"] == "PARTIAL"
    assert row["last_committed_state"]["remaining_base_quantity_units"] == "600000"
    assert row["events"][-1]["outcome"] == "BOUNDARY"
    assert row["events"][-1]["before"]["balances"] == row["events"][-1]["after"]["balances"]
    assert_conservation(row, document)


def test_partial_then_full_buy_releases_all_remaining_maximum_fee_excess():
    document = request(
        actions=[
            {"kind": "reserve"},
            fill("400000", (99, 1), "first", "maker"),
            fill("600000", (99, 1), "second", "maker"),
            {"kind": "eof"},
        ]
    )
    row = inspect(document)
    assert balance(row, "BTC")["total_units"] == "1000000"
    assert balance(row, "USDT") == {
        "free_units": "2000000",
        "locked_units": "0",
        "total_units": "2000000",
    }
    assert row["events"][2]["release_quote_units"] == "1200000"
    assert_conservation(row, document)


@pytest.mark.parametrize("side", ["BUY", "SELL"])
def test_partial_cancel_releases_once_but_keeps_unfilled_quantity(side):
    document = request(
        side=side,
        btc="1000000" if side == "SELL" else "0",
        actions=[
            {"kind": "reserve"},
            fill("400000"),
            {"kind": "cancel"},
            {"kind": "cancel"},
            {"kind": "eof"},
        ],
    )
    row = inspect(document)
    assert row["last_committed_state"]["order_status"] == "CANCELLED"
    assert row["last_committed_state"]["remaining_base_quantity_units"] == "600000"
    assert balance(row, "BTC")["locked_units"] == balance(row, "USDT")["locked_units"] == "0"
    assert row["events"][3]["code"] == "NOOP_CANCEL_ALREADY_TERMINAL"
    assert row["events"][3]["before"] == row["events"][3]["after"]
    assert all(row["events"][3][name] is None for name in MONEY_FIELDS)
    field = "release_base_units" if side == "SELL" else "release_quote_units"
    assert row["events"][2][field] == ("600000" if side == "SELL" else "60600000")
    assert_conservation(row, document)


def test_complete_order_cancel_is_a_zero_effect_noop():
    document = request(actions=[{"kind": "reserve"}, fill(), {"kind": "cancel"}, {"kind": "eof"}])
    row = inspect(document)
    assert row["events"][2]["code"] == "NOOP_CANCEL_ALREADY_TERMINAL"
    assert row["last_committed_state"]["order_status"] == "FILLED"
    assert_conservation(row, document)


@pytest.mark.parametrize("side", ["BUY", "SELL"])
def test_eof_before_fills_preserves_real_declared_reservation(side):
    document = request(
        side=side,
        btc="1000000" if side == "SELL" else "0",
        actions=[{"kind": "reserve"}, {"kind": "eof"}],
    )
    row = inspect(document)
    assert row["completion"] == "COMPLETE" and row["decision"] == "CONSISTENT"
    assert row["last_committed_state"]["order_status"] == "ACTIVE"
    assert row["last_committed_state"]["remaining_base_quantity_units"] == "1000000"
    assert balance(row, "BTC" if side == "SELL" else "USDT")["locked_units"] == (
        "1000000" if side == "SELL" else "101000000"
    )
    assert_conservation(row, document)


def test_duplicate_fill_after_filled_is_noop_before_order_status_checks():
    duplicate = fill()
    duplicate["price"] = {"denominator": "1", "numerator": "100"}
    document = request(actions=[{"kind": "reserve"}, fill(), duplicate, {"kind": "eof"}])
    row = inspect(document)
    assert row["events"][2]["code"] == "NOOP_DUPLICATE_FILL"
    assert row["events"][2]["before"] == row["events"][2]["after"]
    assert all(row["events"][2][name] is None for name in MONEY_FIELDS)
    assert row["counts"] == {
        "actions_declared": 4,
        "events_examined": 4,
        "events_accepted": 4,
        "events_applied": 2,
        "events_noop": 1,
        "events_boundary": 1,
        "unexamined": 0,
    }
    assert_conservation(row, document)


def test_duplicate_successful_partial_fill_after_cancel_is_noop_not_new_settlement():
    action = fill("400000")
    document = request(
        actions=[{"kind": "reserve"}, action, {"kind": "cancel"}, deepcopy(action), {"kind": "eof"}]
    )
    row = inspect(document)
    assert row["events"][3]["code"] == "NOOP_DUPLICATE_FILL"
    assert row["last_committed_state"]["remaining_base_quantity_units"] == "600000"
    assert row["last_committed_state"]["asset_flows"]["BTC"]["credits_units"] == "400000"
    assert_conservation(row, document)


@pytest.mark.parametrize("change", ["price", "quantity", "liquidity"])
def test_conflicting_execution_id_cannot_change_balances_or_charge_twice(change):
    conflicting = fill()
    if change == "price":
        conflicting["price"] = rational(99)
    elif change == "quantity":
        conflicting["base_quantity_units"] = "1"
    else:
        conflicting["liquidity"] = None
    document = request(actions=[{"kind": "reserve"}, fill(), conflicting, {"kind": "eof"}])
    row = assert_financial(document, "DUPLICATE_FILL_CONFLICT")
    assert row["last_committed_state"] == row["events"][1]["after"]


@pytest.mark.parametrize("side", ["BUY", "SELL"])
def test_new_fill_after_cancel_refuses_without_reopening_order(side):
    document = request(
        side=side,
        btc="1000000",
        actions=[{"kind": "reserve"}, {"kind": "cancel"}, fill(), {"kind": "eof"}],
    )
    assert_financial(document, "FILL_ORDER_NOT_ACTIVE")


def test_repeated_reserve_does_not_double_lock():
    document = request(actions=[{"kind": "reserve"}, {"kind": "reserve"}, {"kind": "eof"}])
    row = assert_financial(document, "RESERVE_REPEATED")
    assert balance(row, "USDT")["locked_units"] == "101000000"


@pytest.mark.parametrize(
    "field,code",
    [
        ("asset", "FEE_ASSET_UNKNOWN"),
        ("maker", "FEE_RATE_UNKNOWN"),
        ("taker", "FEE_RATE_UNKNOWN"),
        ("minimum", "MIN_NOTIONAL_UNKNOWN"),
    ],
)
def test_unknown_reserve_policy_is_not_zero_and_leaves_initial_state(field, code):
    document = request(**{field: None})
    row = assert_financial(document, code, "NOT_EVALUABLE")
    assert row["counts"]["events_accepted"] == 0
    assert row["last_committed_state"] == row["initial_state"]


def test_unknown_fill_liquidity_preserves_the_whole_existing_lock():
    document = request(actions=[{"kind": "reserve"}, fill(liquidity=None), {"kind": "eof"}])
    row = assert_financial(document, "LIQUIDITY_UNKNOWN", "NOT_EVALUABLE")
    assert balance(row, "USDT")["locked_units"] == "101000000"


@pytest.mark.parametrize("asset", ["BTC", "BNB", "USD", "X" * 16])
def test_nonquote_fee_assets_are_unsupported_not_paid_from_another_wallet(asset):
    assert_financial(request(asset=asset), "UNSUPPORTED_FEE_ASSET", "UNSUPPORTED")


@pytest.mark.parametrize("field", ["maker", "taker"])
def test_negative_wellformed_rate_is_unsupported_rebate_not_parse_error(field):
    assert_financial(request(**{field: (-1, 100)}), "UNSUPPORTED_REBATE", "UNSUPPORTED")


def test_known_unsupported_policy_is_decided_before_unknown_policy():
    assert_financial(request(asset=None, maker=(-1, 100)), "UNSUPPORTED_REBATE", "UNSUPPORTED")


def test_synthetic_rate_one_accepts_zero_sell_net_without_waiving_product_gates():
    document = request(side="SELL", btc="1000000", usdt="0", maker=(1, 1), taker=(1, 1))
    row = inspect(document)
    assert row["decision"] == "CONSISTENT"
    assert balance(row, "USDT")["total_units"] == "0"
    assert row["last_committed_state"]["asset_flows"]["USDT"] == {
        "credits_units": "100000000",
        "debits_units": "0",
        "fees_units": "100000000",
    }
    assert row["gates"]["cash_product"] == "NOT_QUALIFIED"
    assert_conservation(row, document)


def test_synthetic_rate_above_one_refuses_negative_sell_net_atomically():
    document = request(side="SELL", btc="1000000", usdt="0", maker=(2, 1), taker=(2, 1))
    row = assert_financial(document, "NEGATIVE_NET_PROCEEDS")
    assert balance(row, "BTC")["locked_units"] == "1000000"


def test_buy_supports_a_large_declared_rate_when_exact_funding_exists():
    document = request(usdt="300000000", maker=(2, 1), taker=(2, 1))
    row = inspect(document)
    assert row["decision"] == "CONSISTENT"
    assert balance(row, "USDT")["total_units"] == "0"
    assert row["events"][0]["reservation_fee_quote_units"] == "200000000"
    assert_conservation(row, document)


@pytest.mark.parametrize(
    "quantity,code", [("9999", "ORDER_MIN_QUANTITY"), ("10001", "ORDER_QUANTITY_OFF_LOT")]
)
def test_order_lot_and_minimum_are_not_fill_quantity_quantization(quantity, code):
    assert_financial(request(quantity=quantity), code)


def test_order_tick_minimum_notional_and_fill_limit_have_distinct_known_refusals():
    assert_financial(request(price=(1, 3)), "ORDER_PRICE_OFF_TICK")
    assert_financial(request(minimum="100000001"), "MIN_NOTIONAL_NOT_MET")
    assert_financial(
        request(actions=[{"kind": "reserve"}, fill(price=(101, 1)), {"kind": "eof"}]),
        "FILL_PRICE_OUTSIDE_LIMIT",
    )
    assert_financial(
        request(
            side="SELL",
            btc="1000000",
            actions=[{"kind": "reserve"}, fill(price=(99, 1)), {"kind": "eof"}],
        ),
        "FILL_PRICE_OUTSIDE_LIMIT",
    )


@pytest.mark.parametrize(
    "action,code",
    [
        (fill(price=(100, 3)), "FILL_PRICE_OFF_TICK"),
        (fill("1000001"), "FILL_QUANTITY_EXCEEDS_REMAINING"),
    ],
)
def test_fill_predicates_refuse_without_partial_settlement(action, code):
    assert_financial(request(actions=[{"kind": "reserve"}, action, {"kind": "eof"}]), code)


@pytest.mark.parametrize("side", ["BUY", "SELL"])
def test_half_quote_atom_is_not_rounded_even_if_sell_net_would_be_zero(side):
    document = request(
        side=side,
        btc="10000" if side == "SELL" else "0",
        usdt="10000",
        quantity="10000",
        price=(1, 2),
        maker=(0, 1) if side == "BUY" else (1, 1),
        taker=(0, 1) if side == "BUY" else (1, 1),
        actions=[{"kind": "reserve"}, fill("1", (1, 2)), {"kind": "eof"}],
    )
    row = assert_financial(document, "NON_INTEGRAL_GROSS")
    assert row["last_committed_state"] == row["events"][0]["after"]


def test_remaining_principal_and_fee_cannot_hide_each_others_fractional_atoms():
    document = request(
        usdt="20000",
        quantity="10000",
        price=(3, 2),
        maker=(0, 1),
        taker=(1, 3),
        actions=[{"kind": "reserve"}, fill("1", (1, 1), liquidity="maker"), {"kind": "eof"}],
    )
    row = assert_financial(document, "NON_INTEGRAL_RESERVE_PRINCIPAL")
    # The illegal proposed remaining legs sum to integral 19998, but are each half atoms.
    assert Fraction(3, 2) * 9999 == Fraction(29997, 2)
    assert Fraction(3, 2) * 9999 * Fraction(1, 3) == Fraction(9999, 2)
    assert balance(row, "USDT")["locked_units"] == "20000"
    assert row["last_committed_state"]["asset_flows"]["BTC"]["credits_units"] == "0"


def test_fractional_actual_fee_refuses_even_when_gross_and_next_reserve_are_integral():
    document = request(
        usdt="10100",
        quantity="10000",
        price=(1, 1),
        maker=(1, 100),
        taker=(1, 100000),
        actions=[{"kind": "reserve"}, fill("100", (1, 1)), {"kind": "eof"}],
    )
    row = assert_financial(document, "NON_INTEGRAL_FEE")
    assert balance(row, "USDT")["locked_units"] == "10100"
    assert row["last_committed_state"]["asset_flows"]["USDT"]["fees_units"] == "0"


def test_nonintegral_initial_buy_reserve_fee_does_not_lock_principal_first():
    document = request(usdt="10000", quantity="10000", price=(1, 2), maker=(0, 1), taker=(1, 3))
    row = assert_financial(document, "NON_INTEGRAL_RESERVE_FEE")
    assert row["last_committed_state"] == row["initial_state"]


def test_sell_does_not_require_a_nonapplicable_maximum_quote_fee_reservation():
    document = request(
        side="SELL",
        btc="10000",
        usdt="0",
        quantity="10000",
        price=(1, 2),
        maker=(0, 1),
        taker=(1, 3),
        actions=[{"kind": "reserve"}, fill("10000", (1, 2), liquidity="maker"), {"kind": "eof"}],
    )
    row = inspect(document)
    assert row["decision"] == "CONSISTENT"
    assert balance(row, "USDT")["total_units"] == "5000"
    assert all(row["events"][0][name] is None for name in MONEY_FIELDS)
    assert_conservation(row, document)


@pytest.mark.parametrize("asset", ["BTC", "USDT"])
def test_final_balance_overflow_is_atomic_after_successful_reserve(asset):
    maximum = str((1 << 256) - 1)
    document = request(
        side="BUY" if asset == "BTC" else "SELL",
        btc=maximum if asset == "BTC" else "10000",
        usdt="10000" if asset == "BTC" else maximum,
        quantity="10000",
        price=(1, 1),
        maker=(0, 1),
        taker=(0, 1),
        actions=[{"kind": "reserve"}, fill("10000", (1, 1)), {"kind": "eof"}],
    )
    row = assert_financial(document, "ARITHMETIC_LIMIT")
    assert row["last_committed_state"] == row["events"][0]["after"]


def test_cumulative_gross_and_fees_cannot_overflow_behind_zero_net_balances():
    price = ((1 << 256) - 1) // 10000
    document = request(
        side="SELL",
        btc="20000",
        usdt="0",
        quantity="20000",
        price=(1, 1),
        maker=(1, 1),
        taker=(1, 1),
        actions=[
            {"kind": "reserve"},
            fill("10000", (price, 1), "a"),
            fill("10000", (price, 1), "b"),
            {"kind": "eof"},
        ],
    )
    row = assert_financial(document, "ARITHMETIC_LIMIT")
    assert row["failed_action_index"] == 2
    assert balance(row, "USDT")["total_units"] == "0"
    assert row["last_committed_state"]["asset_flows"]["USDT"]["credits_units"] == str(price * 10000)
    assert row["last_committed_state"]["remaining_base_quantity_units"] == "10000"


def test_initial_maximum_unit_and_exact_output_range_do_not_imply_automatic_overflow():
    maximum = str((1 << 256) - 1)
    document = request(
        btc=maximum,
        usdt=maximum,
        quantity="10000",
        price=(1, 1),
        maker=(0, 1),
        taker=(0, 1),
        actions=[{"kind": "reserve"}, {"kind": "eof"}],
    )
    row = inspect(document)
    assert row["decision"] == "CONSISTENT"
    assert balance(row, "BTC")["total_units"] == maximum
    assert_conservation(row, document)


def test_reserve_fee_and_total_reserve_each_have_their_own_range_guard():
    maximum = (1 << 256) - 1
    assert_financial(
        request(
            usdt=str(maximum),
            quantity="10000",
            price=(1, 1),
            maker=(maximum, 1),
            taker=(maximum, 1),
        ),
        "ARITHMETIC_LIMIT",
    )
    price = maximum // 10000
    assert_financial(
        request(usdt=str(maximum), quantity="10000", price=(price, 1), maker=(1, 1), taker=(1, 1)),
        "ARITHMETIC_LIMIT",
    )


def test_defensive_1024_bit_primitives_use_real_integer_boundaries_not_mock_flags():
    maximum = (1 << 1024) - 1
    assert spot_cash._multiply(maximum, 1, "/") == maximum
    assert spot_cash._add(maximum, -maximum, "/") == 0
    assert spot_cash._add(-maximum, maximum, "/") == 0
    for function, values in [
        (spot_cash._multiply, (maximum, 2)),
        (spot_cash._add, (maximum, 1)),
        (spot_cash._add, (-maximum, -1)),
    ]:
        with pytest.raises(spot_cash._Financial) as error:
            function(*values, "/")
        assert error.value.code == "ARITHMETIC_LIMIT"
    # This is a primitive guard test, not a claim that such a value was admitted as cash input.


def test_full_malformed_tail_is_rejected_before_an_earlier_financial_failure_can_win():
    document = request(usdt="0")
    document["actions"][-1]["untrusted_tail"] = "must-not-echo"
    with pytest.raises(SpotCashValidationError) as error:
        inspect(document)
    assert error.value.code == "UNKNOWN_FIELD"
    assert error.value.field_pointer == "/actions/2"
    assert "untrusted_tail" not in str(error.value) and "must-not-echo" not in str(error.value)


@pytest.mark.parametrize(
    "actions,code",
    [
        ([], "ACTION_LIMIT"),
        ([{"kind": "eof"}], "ACTION_LIMIT"),
        ([{"kind": "cancel"}, {"kind": "eof"}], "FIRST_ACTION"),
        ([{"kind": "reserve"}, {"kind": "cancel"}], "EOF_BOUNDARY"),
        ([{"kind": "reserve"}, {"kind": "eof"}, {"kind": "eof"}], "EOF_BOUNDARY"),
        ([{"kind": "reserve"}, {"kind": "eof"}, fill()], "EOF_BOUNDARY"),
        ([{"kind": "reserve"}] + [{"kind": "cancel"}] * 31 + [{"kind": "eof"}], "ACTION_LIMIT"),
    ],
)
def test_action_count_first_reserve_and_unique_last_eof_are_structural(actions, code):
    with pytest.raises(SpotCashValidationError) as error:
        inspect(request(actions=actions))
    assert error.value.code == code


def test_exact_32_actions_have_closed_noop_and_boundary_counts():
    document = request(
        actions=[{"kind": "reserve"}] + [{"kind": "cancel"}] * 30 + [{"kind": "eof"}]
    )
    row = inspect(document)
    assert row["counts"] == {
        "actions_declared": 32,
        "events_examined": 32,
        "events_accepted": 32,
        "events_applied": 2,
        "events_noop": 29,
        "events_boundary": 1,
        "unexamined": 0,
    }
    assert_conservation(row, document)


@pytest.mark.parametrize(
    "target", ["request", "balances", "order", "policy", "reserve", "fill", "rational", "eof"]
)
def test_all_nested_objects_are_closed_without_unknown_name_echo(target):
    document = request()
    selected = {
        "request": document,
        "balances": document["initial_balances"],
        "order": document["order"],
        "policy": document["policy"],
        "reserve": document["actions"][0],
        "fill": document["actions"][1],
        "rational": document["actions"][1]["price"],
        "eof": document["actions"][-1],
    }[target]
    selected["unknown_secret_field"] = "unknown-secret-value"
    with pytest.raises(SpotCashValidationError) as error:
        inspect(document)
    assert error.value.code == "UNKNOWN_FIELD"
    assert "unknown_secret_field" not in str(error.value)
    assert "unknown-secret-value" not in str(error.value)


@pytest.mark.parametrize(
    "field,change,code",
    [
        ("format_id", "tickwitness.spot-observations.v1", "INVALID_FORMAT"),
        ("schema_version", True, "INVALID_TYPE"),
        ("schema_version", 2, "INVALID_VERSION"),
        ("contract_sha256", "0" * 64, "CONTRACT_MISMATCH"),
        ("product_spot_contract_sha256", "0" * 64, "CONTRACT_MISMATCH"),
        ("source_role", "development_exposed", "INVALID_SOURCE_ROLE"),
    ],
)
def test_formats_source_roles_versions_and_both_contracts_are_independent(field, change, code):
    document = request()
    document[field] = change
    with pytest.raises(SpotCashValidationError) as error:
        inspect(document)
    assert error.value.code == code
    assert error.value.field_pointer == "/" + field


@pytest.mark.parametrize("value", [False, 1, 1.0, None, "-1", "-0", "+1", "01", " 1", "1e2", "1.0"])
def test_money_unit_fields_never_coerce_or_round(value):
    document = request()
    document["initial_balances"]["btc_units"] = value
    with pytest.raises(SpotCashValidationError):
        inspect(document)


@pytest.mark.parametrize(
    "value,code",
    [
        (rational(1 << 256), "INTEGER_LIMIT"),
        ({"numerator": "2", "denominator": "4"}, "NON_CANONICAL_RATIONAL"),
        ({"numerator": "0", "denominator": "2"}, "NON_CANONICAL_RATIONAL"),
        ({"numerator": "-0", "denominator": "1"}, "INVALID_RATIONAL"),
        ({"numerator": "1", "denominator": "0"}, "INVALID_RATIONAL"),
        ({"numerator": "1", "denominator": "-2"}, "INVALID_RATIONAL"),
        ({"numerator": True, "denominator": "1"}, "INVALID_TYPE"),
        ({"numerator": "1.0", "denominator": "1"}, "INVALID_RATIONAL"),
    ],
)
def test_rational_components_are_canonical_and_bounded_before_any_fraction_reduction(value, code):
    document = request()
    document["policy"]["maker_rate"] = value
    with pytest.raises(SpotCashValidationError) as error:
        inspect(document)
    assert error.value.code == code


@pytest.mark.parametrize("path", ["quantity", "price", "fill_quantity", "fill_price"])
def test_zero_positive_input_values_are_schema_refusals_not_zero_fills(path):
    document = request()
    if path == "quantity":
        document["order"]["base_quantity_units"] = "0"
    elif path == "price":
        document["order"]["limit_price"] = rational(0)
    elif path == "fill_quantity":
        document["actions"][1]["base_quantity_units"] = "0"
    else:
        document["actions"][1]["price"] = rational(0)
    with pytest.raises(SpotCashValidationError):
        inspect(document)


@pytest.mark.parametrize(
    "raw,code",
    [
        (b"", "INVALID_JSON"),
        (b"\xff", "INVALID_UTF8"),
        (b"\xef\xbb\xbf{}", "UTF8_BOM"),
        (b"[]", "EXPECTED_OBJECT"),
        (b'{"x":1,"x":2}', "DUPLICATE_FIELD"),
        (b'{"x":{"x":1,"x":2}}', "DUPLICATE_FIELD"),
        (b'{"x":1.0}', "INVALID_NUMBER_LITERAL"),
        (b'{"x":1e2}', "INVALID_NUMBER_LITERAL"),
        (b'{"x":NaN}', "INVALID_NUMBER_LITERAL"),
        (b'{"x":Infinity}', "INVALID_NUMBER_LITERAL"),
        (b'{"schema_version":10000}', "INVALID_NUMBER_LITERAL"),
        (b"{}{}", "INVALID_JSON"),
    ],
)
def test_strict_json_framing_and_numeric_tokens_have_typed_refusals(raw, code):
    with pytest.raises(SpotCashValidationError) as error:
        inspect_cash_transcript(raw)
    assert error.value.code == code


@pytest.mark.parametrize("value", ["{}", bytearray(b"{}"), None, {}, 1])
def test_nonbytes_are_not_reinterpreted_as_requests(value):
    with pytest.raises(SpotCashValidationError) as error:
        inspect_cash_transcript(value)
    assert error.value.code == "INVALID_REQUEST_TYPE"


def test_exact_request_cap_and_first_excess_byte_and_whitespace_identity():
    compact = encoded(request())
    exact = compact + b" " * (MAX_REQUEST_BYTES - len(compact))
    row = inspect_cash_transcript(exact)
    assert row["request_sha256"] == hashlib.sha256(exact).hexdigest()
    assert row["request_sha256"] != inspect_cash_transcript(compact)["request_sha256"]
    with pytest.raises(SpotCashValidationError) as error:
        inspect_cash_transcript(exact + b" ")
    assert error.value.code == "REQUEST_SIZE_LIMIT"


@pytest.mark.parametrize("levels,code", [(14, "UNKNOWN_FIELD"), (15, "DEPTH_LIMIT")])
def test_depth_includes_root_properties_array_elements_and_scalars(levels, code):
    document = request()
    value = None
    for _ in range(levels):
        value = [value]
    document["extra"] = value
    with pytest.raises(SpotCashValidationError) as error:
        inspect(document)
    assert error.value.code == code


def test_identifier_boundaries_and_canonical_unit_bit_boundaries():
    document = request()
    document["order"]["order_id"] = "a" * 64
    document["actions"][1]["execution_id"] = "b" * 64
    assert inspect(document)["decision"] == "CONSISTENT"
    document["order"]["order_id"] += "a"
    with pytest.raises(SpotCashValidationError) as error:
        inspect(document)
    assert error.value.code == "INVALID_IDENTIFIER"
    document = request()
    document["initial_balances"]["btc_units"] = str(1 << 256)
    with pytest.raises(SpotCashValidationError) as error:
        inspect(document)
    assert error.value.code == "INTEGER_LIMIT"


@pytest.mark.parametrize(
    "code,pointer",
    [
        ([], "/order"),
        ("UNKNOWN_RAW_CODE", "/order"),
        ("INVALID_TYPE", None),
        ("INVALID_TYPE", "/actions/999"),
        ("INVALID_TYPE", "/untrusted_secret_name"),
        ("INVALID_TYPE", "/order/../side"),
    ],
)
def test_error_constructor_cannot_reflect_raw_keys_values_or_invalid_types(code, pointer):
    error = SpotCashValidationError(code, pointer)
    assert error.code in {"INVALID_TYPE"}
    assert error.field_pointer in {"/", "/order"}
    assert str(error).isascii() and len(str(error)) < 512
    assert "untrusted_secret_name" not in str(error) and "UNKNOWN_RAW_CODE" not in str(error)


def test_safe_structural_error_pointer_locates_known_field_without_value_echo():
    document = request()
    del document["actions"][1]["price"]
    with pytest.raises(SpotCashValidationError) as error:
        inspect(document)
    assert error.value.code == "MISSING_FIELD"
    assert error.value.field_pointer == "/actions/1/price"


def test_frozen_profile_exact_gates_and_every_receipt_object_shape():
    root = Path(__file__).resolve().parents[2]
    raw = (root / "research/contracts/synthetic-spot-cash-lifecycle-v1.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == CONTRACT_SHA256
    profile = json.loads(raw)
    row = inspect(request())
    assert profile["identity"]["product_spot_contract_sha256"] == PRODUCT_SPOT_CONTRACT_SHA256
    assert set(row) == set(profile["receipt"]["closed_fields"])
    assert set(row["counts"]) == set(profile["receipt"]["counts"]["closed_fields"])
    assert row["gates"] == profile["receipt"]["gates"]
    assert all(
        type(row["gates"][key]) is type(value) for key, value in profile["receipt"]["gates"].items()
    )
    for event in row["events"]:
        assert set(event) == set(profile["receipt"]["events"]["closed_fields"])
        for state in (event["before"], event["after"]):
            assert set(state) == set(profile["receipt"]["state"]["closed_fields"])
            for asset in ("BTC", "USDT"):
                assert set(state["balances"][asset]) == set(
                    profile["receipt"]["state"]["balances"]["per_asset_closed_fields"]
                )
                assert set(state["asset_flows"][asset]) == set(
                    profile["receipt"]["state"]["asset_flows"]["per_asset_closed_fields"]
                )
    row["gates"]["DataReady"] = True
    assert inspect(request())["gates"]["DataReady"] is False


def test_result_limit_guard_rejects_actual_oversize_bytes_without_partial_receipt():
    with pytest.raises(SpotCashValidationError) as error:
        spot_cash._ensure_output({"oversize": "x" * MAX_RESULT_BYTES})
    assert error.value.code == "RESULT_SIZE_LIMIT"


def test_cash_request_and_receipt_do_not_become_old_fx_replay_specs():
    from tickwitness.domain.replay.specs import ReplayValidationError, build_replay_spec

    for document in (request(), inspect(request())):
        with pytest.raises(ReplayValidationError):
            build_replay_spec(encoded(document))


def test_internal_conservation_corruption_is_not_a_financial_finding():
    parsed = spot_cash._request(spot_cash._parse(encoded(request())))
    corrupt = spot_cash._State(
        spot_cash._Balance(1, 0, 2),
        spot_cash._Balance(0, 0, 0),
        spot_cash._Flow(),
        spot_cash._Flow(),
        "UNRESERVED",
        1000000,
    )
    with pytest.raises(SpotCashValidationError) as error:
        spot_cash._invariants(parsed, corrupt)
    assert error.value.code == "INTERNAL_INVARIANT"


def test_inspection_cannot_open_a_source_launch_a_process_or_connect_a_socket(monkeypatch):
    import builtins
    import socket
    import subprocess

    def forbidden(*_args, **_kwargs):
        raise AssertionError("pure inspection attempted an external side effect")

    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    assert inspect(request())["completion"] == "COMPLETE"
