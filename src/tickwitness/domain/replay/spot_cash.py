"""Bounded original-synthetic CASH accounting, without an engine or execution authority."""

import hashlib
import json
import re
from dataclasses import dataclass, replace
from fractions import Fraction
from math import gcd
from typing import Never, cast

type Row = dict[str, object]
type MoneyFields = dict[str, str | None]
type FillIdentity = tuple[Fraction, int, str | None]

CONTRACT_SHA256 = "9d535562ec0e36c295359cec87c9da179489599f98b732d315a5a6139329dcbe"
PRODUCT_SPOT_CONTRACT_SHA256 = "00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61"
MAX_REQUEST_BYTES = 262_144
MAX_RESULT_BYTES = 131_072
_MAX_UNIT = (1 << 256) - 1
_MAX_INTERMEDIATE = (1 << 1024) - 1
_MONEY_FIELDS = (
    "gross_quote_units",
    "fee_quote_units",
    "release_quote_units",
    "release_base_units",
    "reservation_principal_quote_units",
    "reservation_fee_quote_units",
)
_INPUT_CODES = frozenset(
    {
        "INVALID_REQUEST_TYPE",
        "REQUEST_SIZE_LIMIT",
        "INVALID_UTF8",
        "UTF8_BOM",
        "INVALID_JSON",
        "DUPLICATE_FIELD",
        "INVALID_NUMBER_LITERAL",
        "DEPTH_LIMIT",
        "EXPECTED_OBJECT",
        "MISSING_FIELD",
        "UNKNOWN_FIELD",
        "INVALID_TYPE",
        "INVALID_FORMAT",
        "INVALID_VERSION",
        "CONTRACT_MISMATCH",
        "INVALID_SOURCE_ROLE",
        "INVALID_INTEGER",
        "INTEGER_LIMIT",
        "INVALID_RATIONAL",
        "NON_CANONICAL_RATIONAL",
        "INVALID_IDENTIFIER",
        "ACTION_LIMIT",
        "FIRST_ACTION",
        "EOF_BOUNDARY",
        "RESULT_SIZE_LIMIT",
        "INTERNAL_INVARIANT",
    }
)
_POINTER_FIELDS = frozenset(
    {
        "format_id",
        "schema_version",
        "contract_sha256",
        "product_spot_contract_sha256",
        "source_role",
        "initial_balances",
        "btc_units",
        "usdt_units",
        "order",
        "order_id",
        "side",
        "order_type",
        "time_in_force",
        "limit_price",
        "base_quantity_units",
        "policy",
        "fee_asset",
        "maker_rate",
        "taker_rate",
        "min_notional_quote_units",
        "actions",
        "kind",
        "execution_id",
        "price",
        "liquidity",
        "numerator",
        "denominator",
    }
)


class SpotCashValidationError(ValueError):
    """A closed, value-free whole-input refusal, never a financial verdict."""

    def __init__(self, code: str, field_pointer: str = "/") -> None:
        if type(code) is not str or code not in _INPUT_CODES:
            code = "INVALID_TYPE"
        if not _safe_pointer(field_pointer):
            field_pointer = "/"
        self.code = code
        self.field_pointer = field_pointer
        super().__init__(f"{code} at {field_pointer}")


def _safe_pointer(value: object) -> bool:
    if type(value) is not str or len(value) > 256 or not value.startswith("/"):
        return False
    if value == "/":
        return True
    return all(
        component in _POINTER_FIELDS
        or (re.fullmatch(r"0|[1-9][0-9]?", component) is not None and int(component) < 32)
        for component in value[1:].split("/")
    )


def _fail(code: str, pointer: str = "/") -> Never:
    raise SpotCashValidationError(code, pointer)


def _object(value: object, fields: set[str], pointer: str) -> Row:
    if type(value) is not dict:
        _fail("EXPECTED_OBJECT", pointer)
    row = cast("Row", value)
    missing = fields - row.keys()
    if missing:
        _fail("MISSING_FIELD", pointer.rstrip("/") + "/" + min(missing))
    if row.keys() != fields:
        _fail("UNKNOWN_FIELD", pointer)
    return row


def _pairs(pairs: list[tuple[str, object]]) -> Row:
    result: Row = {}
    for key, value in pairs:
        if key in result:
            _fail("DUPLICATE_FIELD")
        result[key] = value
    return result


def _number(_value: str) -> Never:
    _fail("INVALID_NUMBER_LITERAL")


def _json_integer(value: str) -> int:
    if len(value) > 4:
        _fail("INVALID_NUMBER_LITERAL")
    return int(value)


def _depth(value: object, depth: int = 1) -> None:
    if depth > 16:
        _fail("DEPTH_LIMIT")
    if isinstance(value, dict):
        for child in value.values():
            _depth(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            _depth(child, depth + 1)


def _parse(raw: bytes) -> Row:
    if type(raw) is not bytes:
        _fail("INVALID_REQUEST_TYPE")
    if len(raw) > MAX_REQUEST_BYTES:
        _fail("REQUEST_SIZE_LIMIT")
    if raw.startswith(b"\xef\xbb\xbf"):
        _fail("UTF8_BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeError:
        _fail("INVALID_UTF8")
    try:
        value: object = json.loads(
            text,
            object_pairs_hook=_pairs,
            parse_int=_json_integer,
            parse_float=_number,
            parse_constant=_number,
        )
    except RecursionError:
        _fail("DEPTH_LIMIT")
    except json.JSONDecodeError:
        _fail("INVALID_JSON")
    _depth(value)
    return _object(
        value,
        {
            "format_id",
            "schema_version",
            "contract_sha256",
            "product_spot_contract_sha256",
            "source_role",
            "initial_balances",
            "order",
            "policy",
            "actions",
        },
        "/",
    )


def _literal(value: object, expected: str, code: str, pointer: str) -> None:
    if type(value) is not str:
        _fail("INVALID_TYPE", pointer)
    if value != expected:
        _fail(code, pointer)


def _units_input(value: object, pointer: str, *, positive: bool = False) -> int:
    if type(value) is not str:
        _fail("INVALID_TYPE", pointer)
    if re.fullmatch(r"0|[1-9][0-9]*", value) is None:
        _fail("INVALID_INTEGER", pointer)
    if len(value) > 78:
        _fail("INTEGER_LIMIT", pointer)
    number = int(value)
    if number > _MAX_UNIT:
        _fail("INTEGER_LIMIT", pointer)
    if positive and number == 0:
        _fail("INVALID_INTEGER", pointer)
    return number


def _rational(value: object, pointer: str, *, positive: bool = False) -> Fraction:
    row = _object(value, {"numerator", "denominator"}, pointer)
    values: list[int] = []
    for key, pattern in (("numerator", r"0|-?[1-9][0-9]*"), ("denominator", r"[1-9][0-9]*")):
        part = row[key]
        part_pointer = pointer + "/" + key
        if type(part) is not str:
            _fail("INVALID_TYPE", part_pointer)
        if re.fullmatch(pattern, part) is None:
            _fail("INVALID_RATIONAL", part_pointer)
        if len(part.removeprefix("-")) > 78:
            _fail("INTEGER_LIMIT", part_pointer)
        number = int(part)
        if abs(number) > _MAX_UNIT:
            _fail("INTEGER_LIMIT", part_pointer)
        values.append(number)
    numerator, denominator = values
    if gcd(abs(numerator), denominator) != 1:
        _fail("NON_CANONICAL_RATIONAL", pointer)
    if positive and numerator <= 0:
        _fail("INVALID_RATIONAL", pointer)
    return Fraction(numerator, denominator)


def _identifier(value: object, pointer: str) -> str:
    if type(value) is not str or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}", value) is None:
        _fail("INVALID_IDENTIFIER", pointer)
    return value


@dataclass(frozen=True, slots=True)
class _Order:
    order_id: str
    side: str
    price: Fraction
    quantity: int


@dataclass(frozen=True, slots=True)
class _Policy:
    asset: str | None
    maker: Fraction | None
    taker: Fraction | None
    minimum: int | None


@dataclass(frozen=True, slots=True)
class _Action:
    kind: str
    execution_id: str | None = None
    price: Fraction | None = None
    quantity: int = 0
    liquidity: str | None = None


@dataclass(frozen=True, slots=True)
class _Request:
    btc: int
    usdt: int
    order: _Order
    policy: _Policy
    actions: tuple[_Action, ...]


def _request(document: Row) -> _Request:
    _literal(
        document["format_id"], "tickwitness.synthetic-spot-cash.v1", "INVALID_FORMAT", "/format_id"
    )
    if type(document["schema_version"]) is not int:
        _fail("INVALID_TYPE", "/schema_version")
    if document["schema_version"] != 1:
        _fail("INVALID_VERSION", "/schema_version")
    _literal(document["contract_sha256"], CONTRACT_SHA256, "CONTRACT_MISMATCH", "/contract_sha256")
    _literal(
        document["product_spot_contract_sha256"],
        PRODUCT_SPOT_CONTRACT_SHA256,
        "CONTRACT_MISMATCH",
        "/product_spot_contract_sha256",
    )
    _literal(document["source_role"], "original_synthetic", "INVALID_SOURCE_ROLE", "/source_role")
    balances = _object(
        document["initial_balances"], {"btc_units", "usdt_units"}, "/initial_balances"
    )
    btc = _units_input(balances["btc_units"], "/initial_balances/btc_units")
    usdt = _units_input(balances["usdt_units"], "/initial_balances/usdt_units")
    order = _object(
        document["order"],
        {"order_id", "side", "order_type", "time_in_force", "limit_price", "base_quantity_units"},
        "/order",
    )
    order_id = _identifier(order["order_id"], "/order/order_id")
    if type(order["side"]) is not str or order["side"] not in ("BUY", "SELL"):
        _fail("INVALID_TYPE", "/order/side")
    _literal(order["order_type"], "LIMIT", "INVALID_TYPE", "/order/order_type")
    _literal(order["time_in_force"], "GTC", "INVALID_TYPE", "/order/time_in_force")
    price = _rational(order["limit_price"], "/order/limit_price", positive=True)
    quantity = _units_input(
        order["base_quantity_units"], "/order/base_quantity_units", positive=True
    )
    policy = _object(
        document["policy"],
        {"fee_asset", "maker_rate", "taker_rate", "min_notional_quote_units"},
        "/policy",
    )
    asset = policy["fee_asset"]
    if asset is not None and (
        type(asset) is not str or re.fullmatch(r"[A-Z][A-Z0-9]{0,15}", asset) is None
    ):
        _fail("INVALID_IDENTIFIER", "/policy/fee_asset")
    maker = (
        None
        if policy["maker_rate"] is None
        else _rational(policy["maker_rate"], "/policy/maker_rate")
    )
    taker = (
        None
        if policy["taker_rate"] is None
        else _rational(policy["taker_rate"], "/policy/taker_rate")
    )
    minimum = (
        None
        if policy["min_notional_quote_units"] is None
        else _units_input(policy["min_notional_quote_units"], "/policy/min_notional_quote_units")
    )
    raw_actions = document["actions"]
    if type(raw_actions) is not list:
        _fail("INVALID_TYPE", "/actions")
    if not 2 <= len(raw_actions) <= 32:
        _fail("ACTION_LIMIT", "/actions")
    actions: list[_Action] = []
    for index, value in enumerate(raw_actions):
        pointer = f"/actions/{index}"
        if type(value) is not dict:
            _fail("EXPECTED_OBJECT", pointer)
        item = cast("Row", value)
        if "kind" not in item:
            _fail("MISSING_FIELD", pointer + "/kind")
        kind = item["kind"]
        if type(kind) is not str or kind not in ("reserve", "fill", "cancel", "eof"):
            _fail("INVALID_TYPE", pointer + "/kind")
        fields = (
            {"kind", "execution_id", "price", "base_quantity_units", "liquidity"}
            if kind == "fill"
            else {"kind"}
        )
        item = _object(value, fields, pointer)
        if kind != "fill":
            actions.append(_Action(kind))
            continue
        execution_id = _identifier(item["execution_id"], pointer + "/execution_id")
        fill_price = _rational(item["price"], pointer + "/price", positive=True)
        fill_quantity = _units_input(
            item["base_quantity_units"], pointer + "/base_quantity_units", positive=True
        )
        liquidity = item["liquidity"]
        if liquidity is not None and (
            type(liquidity) is not str or liquidity not in ("maker", "taker")
        ):
            _fail("INVALID_TYPE", pointer + "/liquidity")
        actions.append(_Action(kind, execution_id, fill_price, fill_quantity, liquidity))
    if actions[0].kind != "reserve":
        _fail("FIRST_ACTION", "/actions/0/kind")
    if [index for index, action in enumerate(actions) if action.kind == "eof"] != [
        len(actions) - 1
    ]:
        _fail("EOF_BOUNDARY", "/actions")
    return _Request(
        btc,
        usdt,
        _Order(order_id, order["side"], price, quantity),
        _Policy(asset, maker, taker, minimum),
        tuple(actions),
    )


class _Financial(Exception):
    def __init__(self, code: str, pointer: str, decision: str = "REFUSED") -> None:
        self.code, self.pointer, self.decision = code, pointer, decision
        super().__init__(code)


def _reject(code: str, pointer: str, decision: str = "REFUSED") -> Never:
    raise _Financial(code, pointer, decision)


def _intermediate(value: int, pointer: str) -> int:
    if abs(value) > _MAX_INTERMEDIATE:
        _reject("ARITHMETIC_LIMIT", pointer)
    return value


def _multiply(left: int, right: int, pointer: str) -> int:
    _intermediate(left, pointer)
    _intermediate(right, pointer)
    if left and right and abs(left) > _MAX_INTERMEDIATE // abs(right):
        _reject("ARITHMETIC_LIMIT", pointer)
    return left * right


def _add(left: int, right: int, pointer: str) -> int:
    _intermediate(left, pointer)
    _intermediate(right, pointer)
    if (right > 0 and left > _MAX_INTERMEDIATE - right) or (
        right < 0 and left < -_MAX_INTERMEDIATE - right
    ):
        _reject("ARITHMETIC_LIMIT", pointer)
    return left + right


def _fraction(numerator: int, denominator: int, pointer: str) -> Fraction:
    _intermediate(numerator, pointer)
    _intermediate(denominator, pointer)
    if denominator <= 0:
        _fail("INTERNAL_INVARIANT")
    value = Fraction(numerator, denominator)
    _intermediate(value.numerator, pointer)
    _intermediate(value.denominator, pointer)
    return value


def _times(left: Fraction, right: Fraction, pointer: str) -> Fraction:
    return _fraction(
        _multiply(left.numerator, right.numerator, pointer),
        _multiply(left.denominator, right.denominator, pointer),
        pointer,
    )


def _compare(left: Fraction, right: Fraction, pointer: str) -> int:
    a = _multiply(left.numerator, right.denominator, pointer)
    b = _multiply(right.numerator, left.denominator, pointer)
    return (a > b) - (a < b)


def _unit(value: int, pointer: str) -> int:
    if not 0 <= value <= _MAX_UNIT:
        _reject("ARITHMETIC_LIMIT", pointer)
    return value


def _amount(value: Fraction, code: str, pointer: str) -> int:
    if value.denominator != 1:
        _reject(code, pointer)
    return _unit(value.numerator, pointer)


def _sum_units(left: int, right: int, pointer: str) -> int:
    return _unit(_add(left, right, pointer), pointer)


def _tick(price: Fraction, code: str, pointer: str) -> None:
    if _multiply(price.numerator, 2, pointer) % price.denominator:
        _reject(code, pointer)


@dataclass(frozen=True, slots=True)
class _Balance:
    free: int
    locked: int
    total: int


@dataclass(frozen=True, slots=True)
class _Flow:
    credits: int = 0
    debits: int = 0
    fees: int = 0


@dataclass(frozen=True, slots=True)
class _State:
    btc: _Balance
    usdt: _Balance
    btc_flow: _Flow
    usdt_flow: _Flow
    status: str
    remaining: int
    eof_seen: bool = False


def _known_policy(policy: _Policy) -> tuple[Fraction, Fraction, int]:
    if policy.asset is not None and policy.asset != "USDT":
        _reject("UNSUPPORTED_FEE_ASSET", "/policy/fee_asset", "UNSUPPORTED")
    for name, rate in (("maker_rate", policy.maker), ("taker_rate", policy.taker)):
        if rate is not None and rate < 0:
            _reject("UNSUPPORTED_REBATE", "/policy/" + name, "UNSUPPORTED")
    if policy.asset is None:
        _reject("FEE_ASSET_UNKNOWN", "/policy/fee_asset", "NOT_EVALUABLE")
    maker, taker, minimum = policy.maker, policy.taker, policy.minimum
    if maker is None:
        _reject("FEE_RATE_UNKNOWN", "/policy/maker_rate", "NOT_EVALUABLE")
    if taker is None:
        _reject("FEE_RATE_UNKNOWN", "/policy/taker_rate", "NOT_EVALUABLE")
    if minimum is None:
        _reject("MIN_NOTIONAL_UNKNOWN", "/policy/min_notional_quote_units", "NOT_EVALUABLE")
    return maker, taker, minimum


def _maximum(maker: Fraction, taker: Fraction) -> Fraction:
    return maker if _compare(maker, taker, "/policy") >= 0 else taker


def _blank_money() -> MoneyFields:
    return {name: None for name in _MONEY_FIELDS}


def _reserve(request: _Request, state: _State, pointer: str) -> tuple[_State, MoneyFields]:
    if state.status != "UNRESERVED":
        _reject("RESERVE_REPEATED", pointer)
    maker, taker, minimum = _known_policy(request.policy)
    order = request.order
    if order.quantity < 10_000:
        _reject("ORDER_MIN_QUANTITY", "/order/base_quantity_units")
    if order.quantity % 10_000:
        _reject("ORDER_QUANTITY_OFF_LOT", "/order/base_quantity_units")
    _tick(order.price, "ORDER_PRICE_OFF_TICK", "/order/limit_price")
    principal = _amount(
        _times(order.price, Fraction(order.quantity), "/order/limit_price"),
        "NON_INTEGRAL_GROSS",
        "/order/limit_price",
    )
    if principal < minimum:
        _reject("MIN_NOTIONAL_NOT_MET", "/policy/min_notional_quote_units")
    money = _blank_money()
    if order.side == "BUY":
        fee = _amount(
            _times(Fraction(principal), _maximum(maker, taker), "/policy"),
            "NON_INTEGRAL_RESERVE_FEE",
            "/policy",
        )
        locked = _sum_units(principal, fee, "/policy")
        if state.usdt.free < locked:
            _reject("INSUFFICIENT_USDT", "/initial_balances/usdt_units")
        balance = _Balance(
            state.usdt.free - locked,
            _sum_units(state.usdt.locked, locked, pointer),
            state.usdt.total,
        )
        money["reservation_principal_quote_units"] = str(principal)
        money["reservation_fee_quote_units"] = str(fee)
        return replace(state, usdt=balance, status="ACTIVE"), money
    if state.btc.free < order.quantity:
        _reject("INSUFFICIENT_BTC", "/initial_balances/btc_units")
    balance = _Balance(
        state.btc.free - order.quantity,
        _sum_units(state.btc.locked, order.quantity, pointer),
        state.btc.total,
    )
    return replace(state, btc=balance, status="ACTIVE"), money


def _fill(
    request: _Request, state: _State, action: _Action, pointer: str, seen: dict[str, FillIdentity]
) -> tuple[_State, str, str | None, MoneyFields]:
    price, execution_id = action.price, action.execution_id
    if price is None or execution_id is None:
        _fail("INTERNAL_INVARIANT")
    identity = (price, action.quantity, action.liquidity)
    if execution_id in seen:
        if seen[execution_id] != identity:
            _reject("DUPLICATE_FILL_CONFLICT", pointer + "/execution_id")
        return state, "NOOP", "NOOP_DUPLICATE_FILL", _blank_money()
    if state.status not in ("ACTIVE", "PARTIAL"):
        _reject("FILL_ORDER_NOT_ACTIVE", pointer)
    if action.liquidity is None:
        _reject("LIQUIDITY_UNKNOWN", pointer + "/liquidity", "NOT_EVALUABLE")
    _tick(price, "FILL_PRICE_OFF_TICK", pointer + "/price")
    comparison = _compare(price, request.order.price, pointer + "/price")
    if (request.order.side == "BUY" and comparison > 0) or (
        request.order.side == "SELL" and comparison < 0
    ):
        _reject("FILL_PRICE_OUTSIDE_LIMIT", pointer + "/price")
    if action.quantity > state.remaining:
        _reject("FILL_QUANTITY_EXCEEDS_REMAINING", pointer + "/base_quantity_units")
    maker, taker, _minimum = _known_policy(request.policy)
    rate = maker if action.liquidity == "maker" else taker
    gross = _amount(
        _times(price, Fraction(action.quantity), pointer + "/price"),
        "NON_INTEGRAL_GROSS",
        pointer + "/price",
    )
    fee_pointer = "/policy/" + action.liquidity + "_rate"
    fee = _amount(_times(Fraction(gross), rate, fee_pointer), "NON_INTEGRAL_FEE", fee_pointer)
    remaining = state.remaining - action.quantity
    status = "PARTIAL" if remaining else "FILLED"
    money = _blank_money()
    money["gross_quote_units"], money["fee_quote_units"] = str(gross), str(fee)
    if request.order.side == "BUY":
        principal = _amount(
            _times(request.order.price, Fraction(remaining), "/order/limit_price"),
            "NON_INTEGRAL_RESERVE_PRINCIPAL",
            "/order/limit_price",
        )
        reserve_fee = _amount(
            _times(Fraction(principal), _maximum(maker, taker), "/policy"),
            "NON_INTEGRAL_RESERVE_FEE",
            "/policy",
        )
        next_lock = _sum_units(principal, reserve_fee, pointer)
        release = _add(
            _add(_add(state.usdt.locked, -gross, pointer), -fee, pointer), -next_lock, pointer
        )
        if release < 0:
            _reject("NEGATIVE_RELEASE", pointer)
        release = _unit(release, pointer)
        spent = _sum_units(gross, fee, pointer)
        btc = _Balance(
            _sum_units(state.btc.free, action.quantity, pointer),
            state.btc.locked,
            _sum_units(state.btc.total, action.quantity, pointer),
        )
        usdt = _Balance(
            _sum_units(state.usdt.free, release, pointer),
            next_lock,
            _unit(state.usdt.total - spent, pointer),
        )
        btc_flow = replace(
            state.btc_flow, credits=_sum_units(state.btc_flow.credits, action.quantity, pointer)
        )
        usdt_flow = _Flow(
            state.usdt_flow.credits,
            _sum_units(state.usdt_flow.debits, gross, pointer),
            _sum_units(state.usdt_flow.fees, fee, pointer),
        )
        money["release_quote_units"] = str(release)
        money["reservation_principal_quote_units"] = str(principal)
        money["reservation_fee_quote_units"] = str(reserve_fee)
    else:
        net = _add(gross, -fee, pointer)
        if net < 0:
            _reject("NEGATIVE_NET_PROCEEDS", pointer)
        net = _unit(net, pointer)
        btc = _Balance(
            state.btc.free,
            _unit(state.btc.locked - action.quantity, pointer),
            _unit(state.btc.total - action.quantity, pointer),
        )
        usdt = _Balance(
            _sum_units(state.usdt.free, net, pointer),
            state.usdt.locked,
            _sum_units(state.usdt.total, net, pointer),
        )
        btc_flow = replace(
            state.btc_flow, debits=_sum_units(state.btc_flow.debits, action.quantity, pointer)
        )
        usdt_flow = _Flow(
            _sum_units(state.usdt_flow.credits, gross, pointer),
            state.usdt_flow.debits,
            _sum_units(state.usdt_flow.fees, fee, pointer),
        )
    return (
        _State(btc, usdt, btc_flow, usdt_flow, status, remaining, state.eof_seen),
        "APPLIED",
        None,
        money,
    )


def _cancel(
    request: _Request, state: _State, pointer: str
) -> tuple[_State, str, str | None, MoneyFields]:
    if state.status in ("FILLED", "CANCELLED"):
        return state, "NOOP", "NOOP_CANCEL_ALREADY_TERMINAL", _blank_money()
    if state.status == "UNRESERVED":
        _reject("CANCEL_UNRESERVED", pointer)
    money = _blank_money()
    if request.order.side == "BUY":
        released = state.usdt.locked
        usdt = _Balance(_sum_units(state.usdt.free, released, pointer), 0, state.usdt.total)
        money["release_quote_units"] = str(released)
        return replace(state, usdt=usdt, status="CANCELLED"), "APPLIED", None, money
    released = state.btc.locked
    btc = _Balance(_sum_units(state.btc.free, released, pointer), 0, state.btc.total)
    money["release_base_units"] = str(released)
    return replace(state, btc=btc, status="CANCELLED"), "APPLIED", None, money


def _invariants(request: _Request, state: _State) -> None:
    for initial, balance, flow in (
        (request.btc, state.btc, state.btc_flow),
        (request.usdt, state.usdt, state.usdt_flow),
    ):
        values = (balance.free, balance.locked, balance.total, flow.credits, flow.debits, flow.fees)
        if any(type(value) is not int or not 0 <= value <= _MAX_UNIT for value in values):
            _fail("INTERNAL_INVARIANT")
        if balance.free + balance.locked != balance.total or (
            initial + flow.credits - flow.debits - flow.fees != balance.total
        ):
            _fail("INTERNAL_INVARIANT")
    if (
        type(state.remaining) is not int
        or not 0 <= state.remaining <= request.order.quantity
        or type(state.eof_seen) is not bool
    ):
        _fail("INTERNAL_INVARIANT")
    filled = request.order.quantity - state.remaining
    if request.order.side == "BUY":
        if state.btc.locked or state.btc_flow != _Flow(credits=filled) or state.usdt_flow.credits:
            _fail("INTERNAL_INVARIANT")
    elif state.usdt.locked or state.btc_flow != _Flow(debits=filled) or state.usdt_flow.debits:
        _fail("INTERNAL_INVARIANT")
    if state.status == "UNRESERVED":
        if state.btc.locked or state.usdt.locked or filled:
            _fail("INTERNAL_INVARIANT")
    elif state.status in ("FILLED", "CANCELLED"):
        if state.btc.locked or state.usdt.locked or (state.status == "FILLED" and state.remaining):
            _fail("INTERNAL_INVARIANT")
    elif state.status in ("ACTIVE", "PARTIAL"):
        if state.remaining == 0:
            _fail("INTERNAL_INVARIANT")
        if request.order.side == "SELL":
            if state.btc.locked != state.remaining:
                _fail("INTERNAL_INVARIANT")
        else:
            maker, taker = request.policy.maker, request.policy.taker
            if maker is None or taker is None:
                _fail("INTERNAL_INVARIANT")
            maximum = max(maker, taker)
            principal = request.order.price * state.remaining
            fee = principal * maximum
            if (
                principal.denominator != 1
                or fee.denominator != 1
                or (principal.numerator + fee.numerator != state.usdt.locked)
            ):
                _fail("INTERNAL_INVARIANT")
    else:
        _fail("INTERNAL_INVARIANT")


def _state_row(state: _State) -> Row:
    def balance(value: _Balance) -> Row:
        return {
            "free_units": str(value.free),
            "locked_units": str(value.locked),
            "total_units": str(value.total),
        }

    def flow(value: _Flow) -> Row:
        return {
            "credits_units": str(value.credits),
            "debits_units": str(value.debits),
            "fees_units": str(value.fees),
        }

    return {
        "balances": {"BTC": balance(state.btc), "USDT": balance(state.usdt)},
        "asset_flows": {"BTC": flow(state.btc_flow), "USDT": flow(state.usdt_flow)},
        "order_status": state.status,
        "remaining_base_quantity_units": str(state.remaining),
        "eof_seen": state.eof_seen,
    }


def _gates() -> Row:
    return {
        "source_authenticity": "NOT_EVALUATED",
        "historical_execution": "NOT_EVALUABLE",
        "hypothetical_execution": "NOT_ADMITTED",
        "native_roundtrip": "NOT_PERFORMED",
        "cash_product": "NOT_QUALIFIED",
        "research": "NOT_ADMITTED",
        "DataReady": False,
        "product_spot_ready": False,
        "model": "PAUSED",
        "M1": "DISABLED",
        "M2": "unsupported",
        "external_human": "PENDING",
        "release": "ALPHA/HOLD",
        "CURRENT": 132,
        "original_budget_reset": False,
    }


def _ensure_output(row: Row) -> None:
    try:
        encoded = json.dumps(
            row, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError):
        _fail("INTERNAL_INVARIANT")
    if len(encoded) > MAX_RESULT_BYTES:
        _fail("RESULT_SIZE_LIMIT")


def inspect_cash_transcript(request: bytes) -> Row:
    """Inspect complete original-synthetic input; retain only atomic financial prefixes."""
    parsed = _request(_parse(request))
    state = _State(
        _Balance(parsed.btc, 0, parsed.btc),
        _Balance(parsed.usdt, 0, parsed.usdt),
        _Flow(),
        _Flow(),
        "UNRESERVED",
        parsed.order.quantity,
    )
    _invariants(parsed, state)
    initial = _state_row(state)
    seen: dict[str, FillIdentity] = {}
    events: list[Row] = []
    applied = noops = boundaries = accepted = 0
    decision, completion = "CONSISTENT", "COMPLETE"
    failed_index: int | None = None
    failure: Row | None = None
    for index, action in enumerate(parsed.actions):
        before = _state_row(state)
        pointer = f"/actions/{index}"
        candidate: _State
        outcome: str
        code: str | None
        money: MoneyFields
        try:
            if action.kind == "reserve":
                candidate, money = _reserve(parsed, state, pointer)
                outcome, code = "APPLIED", None
            elif action.kind == "fill":
                candidate, outcome, code, money = _fill(parsed, state, action, pointer, seen)
            elif action.kind == "cancel":
                candidate, outcome, code, money = _cancel(parsed, state, pointer)
            elif action.kind == "eof":
                candidate = replace(state, eof_seen=True)
                outcome, code, money = "BOUNDARY", None, _blank_money()
            else:
                _fail("INTERNAL_INVARIANT")
            _invariants(parsed, candidate)
            if action.kind == "fill" and outcome == "APPLIED":
                if action.execution_id is None or action.price is None:
                    _fail("INTERNAL_INVARIANT")
                seen[action.execution_id] = (action.price, action.quantity, action.liquidity)
            state = candidate
            accepted += 1
            applied += outcome == "APPLIED"
            noops += outcome == "NOOP"
            boundaries += outcome == "BOUNDARY"
            events.append(
                {
                    "action_index": index,
                    "kind": action.kind,
                    "outcome": outcome,
                    "code": code,
                    "before": before,
                    "after": _state_row(state),
                    **money,
                }
            )
        except _Financial as error:
            decision, completion, failed_index = error.decision, "STOPPED_PREFIX", index
            failure = {"code": error.code, "field_pointer": error.pointer}
            events.append(
                {
                    "action_index": index,
                    "kind": action.kind,
                    "outcome": decision,
                    "code": error.code,
                    "before": before,
                    "after": _state_row(state),
                    **_blank_money(),
                }
            )
            break
    if completion == "COMPLETE" and not state.eof_seen:
        _fail("INTERNAL_INVARIANT")
    row: Row = {
        "format_id": "tickwitness.synthetic-spot-cash-receipt.v1",
        "schema_version": 1,
        "contract_sha256": CONTRACT_SHA256,
        "product_spot_contract_sha256": PRODUCT_SPOT_CONTRACT_SHA256,
        "request_sha256": hashlib.sha256(request).hexdigest(),
        "source_role": "original_synthetic",
        "completion": completion,
        "decision": decision,
        "counts": {
            "actions_declared": len(parsed.actions),
            "events_examined": len(events),
            "events_accepted": accepted,
            "events_applied": applied,
            "events_noop": noops,
            "events_boundary": boundaries,
            "unexamined": len(parsed.actions) - len(events),
        },
        "failed_action_index": failed_index,
        "failure": failure,
        "initial_state": initial,
        "last_committed_state": _state_row(state),
        "events": events,
        "gates": _gates(),
    }
    _ensure_output(row)
    return row
