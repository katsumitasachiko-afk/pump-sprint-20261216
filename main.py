#!/usr/bin/env python3
import sys
import json
from collections import deque, defaultdict

SOL_QUOTE_MINT = "11111111111111111111111111111111"
SCOUT_SIZE = 12_000_000
CORE_SIZE = 375_000_000
MIN_ROUND_TRIP = 10_000_000
TARGET_QUALIFYING_MINTS = 24
MAX_OPEN_POSITIONS = 5
MAX_ORDERS_PER_BATCH = 16
MAX_ORDER_BPS = 50
SCOUT_MIN_RESERVE = 4 * 1_000_000_000
CORE_MIN_RESERVE = 25 * 1_000_000_000
MAX_AGE_SLOTS = 2000
MIN_DISTINCT_BUYERS = 3
MAX_BUYER_SHARE_BPS = 4000
FEE_SANITY_BPS = 500
TAKE_PROFIT_BPS = 2200
STOP_LOSS_BPS = -1000
TRAILING_ARM_BPS = 1300
TRAILING_TRAIL_BPS = 750
STALE_SLOTS = 60
MAX_HOLD_SLOTS = 120
DRAWDOWN_SOFT_BPS = 1000
DRAWDOWN_HARD_BPS = 1800
FAILED_RETRY_SLOTS = 3
FAILED_RETRY_SLOTS_AFTER_4 = 16
FORCE_LAST_DAILY_LIMIT = 5
ENTRY_SLIPPAGE_BPS = 700
EXIT_SLIPPAGE_BPS = 1500
HISTORY_MAX_TRADES = 400
PRUNE_AGE_SLOTS = 50000
REENTRY_COOLDOWN_SLOTS = 40

MAX_SAFE_INT = 10**18

class State:
    def __init__(self, caps, fees, capital):
        self.caps = caps
        self.fees = fees
        self.capital = capital
        self.client_id_counter = 1
        self.positions = {}
        self.pending = {}
        self.failed_counts = {}
        self.market_history = defaultdict(lambda: deque(maxlen=HISTORY_MAX_TRADES))
        self.market_last_seen = {}
        self.reentry_cooldown = {}
        self.qualified_mints = set()
        self.peak_equity = capital
        self.soft_brake = False
        self.hard_brake = False
        self.force_last_used_today = 0
        self.current_day = None
        self.max_open_positions = caps.get("max_open_positions", MAX_OPEN_POSITIONS)
        self.max_orders_per_batch = caps.get("max_orders_per_batch", MAX_ORDERS_PER_BATCH)
        self.max_order_bps_of_real_reserve = caps.get("max_order_bps_of_real_reserve", 100)

    def next_client_id(self):
        cid = f"pump-{self.client_id_counter:06d}"
        self.client_id_counter += 1
        return cid

    def get_price(self, virtual_quote, virtual_token):
        if virtual_token == 0:
            return 0
        return (virtual_quote * 1_000_000_000) // virtual_token

    def update_peak_equity(self, equity):
        if equity > self.peak_equity:
            self.peak_equity = equity
        drawdown_bps = ((self.peak_equity - equity) * 10000) // self.peak_equity if self.peak_equity > 0 else 0
        self.soft_brake = drawdown_bps >= DRAWDOWN_SOFT_BPS
        self.hard_brake = drawdown_bps >= DRAWDOWN_HARD_BPS
        return drawdown_bps

    def check_force_last_day(self, slot):
        day = slot // 100000
        if self.current_day != day:
            self.current_day = day
            self.force_last_used_today = 0

    def can_use_force_last(self):
        return self.force_last_used_today < FORCE_LAST_DAILY_LIMIT

    def use_force_last(self):
        self.force_last_used_today += 1

    def prune_old_markets(self, current_slot):
        to_remove = []
        for mint, last_slot in self.market_last_seen.items():
            if current_slot - last_slot > PRUNE_AGE_SLOTS:
                to_remove.append(mint)
        for mint in to_remove:
            self.market_history.pop(mint, None)
            self.market_last_seen.pop(mint, None)

    def record_buy(self, mint, buyer, quote_amount):
        self.market_history[mint].append((buyer, quote_amount))

    def get_recent_buyers(self, mint, current_slot):
        trades = self.market_history.get(mint, [])
        if not trades:
            return [], 0
        recent = []
        total_buy_volume = 0
        for buyer, quote_amount in reversed(trades):
            recent.append((buyer, quote_amount))
            total_buy_volume += quote_amount
            if len(recent) >= 50:
                break
        return recent, total_buy_volume

    def check_buyer_diversity(self, mint):
        recent, total_volume = self.get_recent_buyers(mint, 0)
        if len(recent) < MIN_DISTINCT_BUYERS:
            return False
        buyers = {}
        for buyer, vol in recent:
            buyers[buyer] = buyers.get(buyer, 0) + vol
        if len(buyers) < MIN_DISTINCT_BUYERS:
            return False
        max_share = max(buyers.values()) * 10000 // total_volume if total_volume > 0 else 10000
        return max_share <= MAX_BUYER_SHARE_BPS

    def evaluate_entry(self, event, marks_map):
        mint = event.get("mint")
        if not mint or mint in self.positions or mint in self.pending:
            return None
        if event.get("is_mayhem_mode") or event.get("is_cashback_enabled"):
            return None
        if event.get("quote_mint") != SOL_QUOTE_MINT:
            return None
        current_slot = safe_int(event.get("slot", 0))
        if mint in self.reentry_cooldown:
            if current_slot - safe_int(self.reentry_cooldown.get(mint, 0)) < REENTRY_COOLDOWN_SLOTS:
                return None
        real_quote = safe_int(event.get("real_quote_reserves", 0))
        if real_quote < SCOUT_MIN_RESERVE:
            return None
        age = current_slot - safe_int(event.get("created_slot", current_slot))
        if age > MAX_AGE_SLOTS:
            return None
        proto_bps = safe_int(event.get("fee_basis_points", self.fees.get("protocol_bps_fallback", 95)))
        creator_bps = safe_int(event.get("creator_fee_basis_points", self.fees.get("creator_bps_fallback", 30)))
        if 2 * (proto_bps + creator_bps) + 20 > FEE_SANITY_BPS:
            return None
        if not self.check_buyer_diversity(mint):
            return None
        is_core = real_quote >= CORE_MIN_RESERVE
        size = CORE_SIZE if is_core else SCOUT_SIZE
        max_allowed = (real_quote * min(self.max_order_bps_of_real_reserve, MAX_ORDER_BPS)) // 10000
        if size > max_allowed:
            size = max_allowed
        if size < MIN_ROUND_TRIP:
            return None
        virtual_quote = safe_int(event.get("virtual_quote_reserves", 0))
        virtual_token = safe_int(event.get("virtual_token_reserves", 0))
        price = self.get_price(virtual_quote, virtual_token)
        if price == 0:
            return None
        token_est = (size * 1_000_000_000) // price
        if token_est == 0:
            return None
        return size, is_core, price

    def evaluate_exits(self, marks_map, current_slot):
        exits = []
        for mint, pos in list(self.positions.items()):
            if mint in self.pending:
                continue
            mark = marks_map.get(mint)
            if not mark:
                continue
            virtual_quote = safe_int(mark.get("virtual_quote_reserves", 0))
            virtual_token = safe_int(mark.get("virtual_token_reserves", 0))
            price = self.get_price(virtual_quote, virtual_token)
            if price == 0:
                continue
            entry_price = pos.get("entry_price", 0)
            pnl_bps = ((price - entry_price) * 10000) // entry_price if entry_price > 0 else 0
            hold_slots = current_slot - pos.get("entry_slot", current_slot)
            should_exit = False
            exit_reason = ""
            if pnl_bps >= TAKE_PROFIT_BPS:
                should_exit = True
                exit_reason = "take_profit"
            elif pnl_bps <= STOP_LOSS_BPS:
                should_exit = True
                exit_reason = "stop_loss"
            elif pnl_bps >= TRAILING_ARM_BPS:
                trail_price = pos.get("trail_peak_price", entry_price)
                if price > trail_price:
                    pos["trail_peak_price"] = price
                drop_bps = ((trail_price - price) * 10000) // trail_price if trail_price > 0 else 0
                if drop_bps >= TRAILING_TRAIL_BPS:
                    should_exit = True
                    exit_reason = "trailing_stop"
            elif hold_slots >= MAX_HOLD_SLOTS:
                should_exit = True
                exit_reason = "max_hold"
            elif hold_slots >= STALE_SLOTS and pnl_bps <= 0:
                should_exit = True
                exit_reason = "stale"
            if should_exit:
                token_amount = pos.get("token_amount", 0)
                exits.append((mint, token_amount, exit_reason))
        return exits

    def compute_equity(self, marks_map, cash):
        equity = cash
        for mint, pos in self.positions.items():
            mark = marks_map.get(mint)
            if mark:
                virtual_quote = safe_int(mark.get("virtual_quote_reserves", 0))
                virtual_token = safe_int(mark.get("virtual_token_reserves", 0))
                price = self.get_price(virtual_quote, virtual_token)
                token_amount = pos.get("token_amount", 0)
                equity += (token_amount * price) // 1_000_000_000
        return equity


def safe_int(val, default=0):
    if val is None:
        return default
    try:
        if isinstance(val, str):
            val = val.strip()
            if not val:
                return default
        n = int(val)
        if n > MAX_SAFE_INT:
            return MAX_SAFE_INT
        if n < -MAX_SAFE_INT:
            return -MAX_SAFE_INT
        return n
    except (ValueError, TypeError, OverflowError):
        return default


def safe_div(num, den, default=0):
    if den == 0:
        return default
    try:
        return num // den
    except (ZeroDivisionError, OverflowError):
        return default


def emit_reply(seq, orders):
    reply = {"type": "reply", "seq": seq, "orders": orders}
    sys.stdout.write(json.dumps(reply) + "\n")
    sys.stdout.flush()


def build_marks_map(marks):
    if isinstance(marks, dict):
        items = marks.values()
    else:
        items = marks
    marks_map = {}
    for m in items:
        if not isinstance(m, dict):
            continue
        mint = m.get("mint")
        if mint:
            marks_map[mint] = m
    return marks_map


def main():
    state = None
    hello_processed = False
    next_auto_seq = 1000000
    used_msg_seq = set()

    try:
        for line in sys.stdin:
            try:
                line = line.strip()
                if not line:
                    emit_reply(next_auto_seq, [])
                    next_auto_seq += 1
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    emit_reply(next_auto_seq, [])
                    next_auto_seq += 1
                    continue

                msg_type = msg.get("type")
                msg_seq = safe_int(msg.get("seq"))
                if msg_seq > 0 and msg_seq not in used_msg_seq:
                    seq = msg_seq
                    used_msg_seq.add(seq)
                else:
                    seq = next_auto_seq
                    next_auto_seq += 1

                if msg_type == "hello":
                    caps = msg.get("caps", {})
                    fees = msg.get("fees", {})
                    capital = msg.get("capital", {})
                    state = State(caps, fees, safe_int(capital.get("lamports", 10_000_000_000)))
                    hello_processed = True
                    continue
                if msg_type == "done":
                    break
                if msg_type != "batch" or state is None:
                    emit_reply(seq, [])
                    continue

                slot = safe_int(msg.get("slot", 0))
                events = msg.get("events", [])
                if not isinstance(events, list):
                    events = []
                account = msg.get("account", {})
                if not isinstance(account, dict):
                    account = {}
                marks = msg.get("marks", [])
                fills = msg.get("fills", [])
                if not isinstance(fills, list):
                    fills = []

                marks_map = build_marks_map(marks)
                cash = safe_int(account.get("cash_lamports", state.capital))

                for pos_data in account.get("positions", []):
                    if not isinstance(pos_data, dict):
                        continue
                    mint = pos_data.get("mint")
                    if not mint or mint in state.positions:
                        continue
                    token_amount = safe_int(pos_data.get("token_amount", 0))
                    cost = safe_int(pos_data.get("cost_lamports", 0))
                    entry_price = safe_div(cost * 1_000_000_000, token_amount)
                    state.positions[mint] = {
                        "token_amount": token_amount,
                        "cost_lamports": cost,
                        "entry_price": entry_price,
                        "entry_slot": slot,
                        "trail_peak_price": entry_price,
                    }

                for fill in fills:
                    if not isinstance(fill, dict):
                        continue
                    client_id = fill.get("client_id")
                    mint = fill.get("mint")
                    status = fill.get("status")
                    fill_slot = safe_int(fill.get("slot", slot))
                    quote_lamports = safe_int(fill.get("quote_lamports"))
                    token_amount = safe_int(fill.get("token_amount"))
                    tx_fee = safe_int(fill.get("tx_fee_lamports"))
                    if client_id in state.pending:
                        pending = state.pending.pop(client_id)
                        if status == "filled":
                            if pending.get("side") == "buy":
                                cost = quote_lamports + tx_fee
                                entry_price = safe_div(quote_lamports * 1_000_000_000, token_amount)
                                state.positions[mint] = {
                                    "token_amount": token_amount,
                                    "cost_lamports": cost,
                                    "entry_price": entry_price,
                                    "entry_slot": fill_slot,
                                    "trail_peak_price": entry_price,
                                }
                            else:
                                if mint in state.positions:
                                    pos = state.positions.pop(mint)
                                    realized = quote_lamports - pos.get("cost_lamports", 0) - tx_fee
                                    if realized >= MIN_ROUND_TRIP:
                                        state.qualified_mints.add(mint)
                                state.reentry_cooldown[mint] = fill_slot
                                state.failed_counts.pop(mint, 0)
                        else:
                            fail_count = state.failed_counts.get(mint, 0) + 1
                            state.failed_counts[mint] = fail_count
                            retry_delay = FAILED_RETRY_SLOTS_AFTER_4 if fail_count >= 4 else FAILED_RETRY_SLOTS
                            state.pending[client_id] = {**pending, "retry_slot": fill_slot + retry_delay}

                for client_id, pending in list(state.pending.items()):
                    if safe_int(pending.get("retry_slot", 0)) <= slot:
                        state.pending.pop(client_id)
                        if mint := pending.get("mint"):
                            state.failed_counts.pop(mint, 0)

                state.prune_old_markets(slot)

                for event in events:
                    if not isinstance(event, dict):
                        continue
                    e_type = event.get("type")
                    if e_type == "TradeEvent" and event.get("is_buy"):
                        mint = event.get("mint")
                        buyer = event.get("user")
                        quote_amount = safe_int(event.get("quote_amount"))
                        if mint and buyer and quote_amount > 0:
                            state.record_buy(mint, buyer, quote_amount)
                            state.market_last_seen[mint] = safe_int(event.get("slot", slot))

                equity = state.compute_equity(marks_map, cash)
                state.update_peak_equity(equity)
                state.check_force_last_day(slot)

                orders = []
                if state.hard_brake:
                    for mint, pos in list(state.positions.items()):
                        if mint not in state.pending and len(orders) < state.max_orders_per_batch:
                            if state.can_use_force_last():
                                cid = state.next_client_id()
                                token_amount = pos.get("token_amount", 0)
                                orders.append({
                                    "side": "sell",
                                    "client_id": cid,
                                    "mint": mint,
                                    "token_amount": str(token_amount),
                                    "max_slippage_bps": EXIT_SLIPPAGE_BPS
                                })
                                state.pending[cid] = {"side": "sell", "mint": mint}
                                state.use_force_last()

                if not state.hard_brake and len(state.positions) < state.max_open_positions:
                    for event in events:
                        if len(orders) >= state.max_orders_per_batch:
                            break
                        if event.get("type") != "CreateEvent":
                            continue
                        entry = state.evaluate_entry(event, marks_map)
                        if entry:
                            size, is_core, price = entry
                            mint = event.get("mint")
                            cid = state.next_client_id()
                            orders.append({
                                "side": "buy",
                                "client_id": cid,
                                "mint": mint,
                                "quote_lamports": str(size),
                                "max_slippage_bps": ENTRY_SLIPPAGE_BPS
                            })
                            state.pending[cid] = {"side": "buy", "mint": mint}

                exits = state.evaluate_exits(marks_map, slot)
                for mint, token_amount, reason in exits:
                    if len(orders) >= state.max_orders_per_batch:
                        break
                    if mint in state.pending:
                        continue
                    cid = state.next_client_id()
                    orders.append({
                        "side": "sell",
                        "client_id": cid,
                        "mint": mint,
                        "token_amount": str(token_amount),
                        "max_slippage_bps": EXIT_SLIPPAGE_BPS
                    })
                    state.pending[cid] = {"side": "sell", "mint": mint}

                emit_reply(seq, orders)

            except Exception:
                emit_reply(last_seq if seq == 0 else seq, [])
                continue

    except BrokenPipeError:
        pass
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())