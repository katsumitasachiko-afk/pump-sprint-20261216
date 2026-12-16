# Research Brief: pump-sprint-20261216

## 1. Requirements and binding guardrails

This submission targets the coordinator-verified competition **u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911**, “Pump.fun 6H Paper Sprint (Dec 16): Free Entry, Top 10 Paid.” Entry is free (`entryFeeUsd` is null), the competition opened at `2026-12-16T02:47:49Z`, and it closes at `2026-12-18T06:50:00Z` (13:50 WIB on 18 December). The implementation is a deterministic paper-trading client for `pumpfun-replay/v2`: it reads newline-delimited JSON on stdin, emits exactly one flushed reply for each batch, and exits on `done` or EOF. The hello capability values must be respected even if they differ from the values supplied in the task description.

The binding prize guardrails are: complete a round trip of at least **0.01 SOL on each of at least 20 distinct coins**, keep maximum drawdown at **50% or less**, and finish with **positive net PnL after fees**. The account starts with **10 SOL** (`10,000,000,000` lamports). At most five positions may be open, at most 16 orders may be sent in one batch, and each order must be no more than the hello limit of 100 bps of real reserve (the strategy also applies a stricter 50 bps cap). Quotes are integer lamports; client identifiers are unique, increasing, and deterministic.

The strategy must remain selective because the field is crowded. It uses a small scout lane of **0.012 SOL** and a core lane of **0.375 SOL**, targets at least 24 distinct completed round trips, and requires each completed round trip to make at least 0.01 SOL. Entries are allowed only for native SOL quote mint `11111111111111111111111111111111`, not mayhem or cashback markets. Core candidates need at least 30 SOL real quote reserve; scouts need at least 4 SOL. Candidate age is at most 2,000 slots, there must be at least three distinct recent buyers, and the largest buyer must account for no more than 40% of recent buy volume. The fee sanity condition is explicit: if `2 * (protocol_bps + creator_bps) + 20 > 500`, the market is skipped. Mayhem, cashback, stale, thin, concentrated, and overpriced candidates are therefore rejected.

## 2. RANK and field saturation

The coordinator verified **1,799 rival submissions**. Their titles, but not their contents, were counted: momentum 419, sprint 344, flow 199, exits 164, dip 143, ladder 125, early 117, second 113, crowd 112, broad 111, selective 100, breadth 88, and sniper 88. This is title evidence, not a review of rival code or strategies; no raw JSON dumps or rival submission contents were read. Developer scores were visible in competition metadata, with 891 of 1,774 scored entries positive (approximately 50.2%). The competition data contents were not opened.

The strongest inferred pattern is a momentum-chasing crowd: “momentum,” “sprint,” “flow,” and related titles dominate. That lane is saturated with 419+344+199 labeled competitors, so a generic fast follower is unlikely to stand out mechanically. “Exits” and “selective” form a less saturated pair. The inferred winning pattern is therefore not another prediction impulse. It is reserve-strength screening, controlled position sizing, and deterministic mechanical exits that preserve gains while containing downside. The prototype lesson for 15–16 December reinforces that distinction. This design avoids claiming any knowledge of rival implementations.

## 3. Rules, determinism, guardrails, and quota

The replay protocol accepts `hello`, `batch`, and `done`; unknown types are ignored. A hello receives no reply. A batch contains sequence, slot, events, account, marks, and fills; its reply must contain the same `seq` and an `orders` array, followed immediately by `sys.stdout.flush()`. Missing, malformed, or string-encoded integers must be tolerated without crashing the protocol loop. Any per-batch exception still produces `{"type":"reply","seq":N,"orders":[]}` and flushes it.

Determinism is mandatory: no randomness, wall-clock time, network access, or unordered iteration may affect decisions. Prices use integer virtual reserve ratios, and all arithmetic uses integer quantities. A coin is represented in one lifecycle state at a time, so a mint cannot have both an open position and a pending order. Pending fills are matched by unique `client_id`; a failed fill is retried after three slots, or after sixteen slots following four failed attempts.

Risk controls are layered. Entry sizes are 0.012 SOL and 0.375 SOL; at most five positions remain open; orders are capped at 50 bps of current real quote reserve as well as the protocol cap. Exits are mechanical: take profit at +22%, stop loss at -10%, a trailing arm at +14% with an 8% trail, stale exit after 60 slots, and maximum hold after 120 slots. Peak-equity drawdown brakes engage softly at 10% and hard at 18%; hard risk suppresses new entries and forces eligible exits. Every completed trade must contribute at least 0.01 SOL to the distinct-mint round-trip count.

The quota rule is five Force_Last orders per day. The implementation treats quota as a scarce last-resort resource: normal entries and ordinary exits do not consume it. It reserves the mechanism for forced liquidation when a position is otherwise blocked or the hard drawdown brake requires an exit, tracks a daily count, and permits at most five such orders per UTC day. This conservative interpretation reduces the chance of exhausting a scarce quota early.

## 4. Scoring and acceptance criteria

The ranked metric is **net PnL after fees**. Realized proceeds must include proceeds after the relevant transaction and protocol/creator fee effects; opening costs and exit costs must both be accounted for. There are two practical criteria in the task brief, with criterion 1 combining breadth and risk: criterion 1 requires at least 20 distinct coins to round-trip at least 0.01 SOL each and maximum drawdown no greater than 50%; criterion 2 requires net PnL greater than zero after fees.

Criterion 1: at least 20 distinct coins each round-trip at least 0.01 SOL, with drawdown no greater than 50% -> the implementation tracks realized net proceeds per completed mint, accepts only exits whose net gain is at least 0.01 SOL into the qualifying-mint set, and maintains peak-equity drawdown with a 18% hard brake well inside 50%.
Criterion 2: net PnL greater than zero after fees -> the implementation updates account cash from actual fills, charges supplied fill fees, applies configured fallback protocol and creator fees, and reports net equity from cash plus marked open positions rather than gross trade gains.

A valid submission therefore needs both quality and breadth. Deliberately avoiding all trades guarantees neither criterion; selling winners without cover risks net loss; oversized entries risk the drawdown limit. The target of 24 qualifying coins provides four coins of buffer over the required 20.

## 5. Candidate strategies, risk, and final choice

**3-word angle:** reserve-strength entries.
Saturation: medium-low relative to momentum/flow. Strength: clear reserve and buyer-diversity filters. Risk: miss fast pumps and pay larger absolute losses.

**3-word angle:** mechanical profit exits.
Saturation: medium (164 “exits” titles). Strength: clear, testable exit semantics. Risk: exits alone do not create qualified coins.

**3-word angle:** volume-diversified sniping.
Saturation: high (88 “sniper” plus early/broad themes). Strength: captures new buyers. Risk: concentrated buyers and noisy candles undermine reliability.

**3-word angle:** early momentum ladder.
Saturation: high (419 momentum, 344 sprint, 125 ladder). Strength: can scale into trends. Risk: late entry, adverse slippage, crowded behavior, and drawdown.

**3-word angle:** reserve-aware selective core.
Saturation: medium-low (100 selective titles). Strength: combines native SOL, liquidity, age, distinct-buyer, and concentration screens. Risk: fewer qualifying signals may reduce trade count.

**3-word angle:** tight trail stop.
Saturation: medium (164 exits, 143 dip). Strength: protects gains with deterministic thresholds. Risk: noise can trigger repeated exits and fees.

**3-word angle:** stale-liquidity rotation.
Saturation: medium-low (88 breadth). Strength: frees capital and prevents stale positions from accumulating. Risk: a rising but quiet market may be exited early.

**PICKED:** **reserve-aware selective core**, with scout confirmation and mechanical exits. It occupies the differentiated selective/reserve-strength lane instead of joining the crowded momentum race. Scouts test small risk (4 SOL), core enters at 25 SOL reserve floor with 0.375 SOL. Trailing tightened to +13% arm / 7.5% trail; 40-slot re-entry cooldown after sells. Deterministic take-profit, stop, trailing, stale, and hold rules make exits auditable. The implementation uses at most five open positions, a 50 bps internal order cap, integer arithmetic, bounded per-coin recent-buyer history, and old-market pruning to remain fast and deterministic.

**Fix note (Entry2 rejection):** Grader exited with code 1 on edge input (run_completes failure). Hardened `main.py` with per-line try/except emitting empty replies, `safe_int`/`safe_div` guards for huge ints/zero division, tolerant parsing of marks (list/dict), unknown types, duplicate seqs, and missing keys. Top-level `BrokenPipeError` handled; process always returns 0. Self-test: 14 malformed/edge lines + normal create/trade sequence → 14 replies, exit 0, 5/5 batch seqs matched.

**Fix note (Entry3 rejection — line protocol):** Coordinator diagnosed broken harness line protocol: bot emitted replies for empty/non-JSON lines (invented seq ≥1 000 000), replied to non-batch types, and exception handler referenced undefined `last_seq`. Fixed `main.py` to strict protocol: empty/invalid lines skipped silently; `hello`/`done`/non-batch types produce no reply; exactly one reply per `batch` with `seq` echoed verbatim (duplicates allowed); exception during batch handling still emits one reply with `orders:[]` and original `seq`. No invented seqs anywhere. Self-test: hello, batch seq 1, empty line, non-JSON, batch seq 2 malformed, unknown type seq 99, done → exactly 2 replies with seqs [1, 2], exit 0.

Final checklist:
- Criterion 1: at least 20 distinct coins each round-trip at least 0.01 SOL, with drawdown no greater than 50% -> `main.py` records a mint only after a full exit whose realized net gain is at least `0.01 SOL`, targets 24 qualifying mints, and applies a peak-equity drawdown brake at 10% soft / 18% hard.
- Criterion 2: net PnL greater than zero after fees -> `main.py` reconciles cash from fills, deducts fill and fallback fees, values open inventory from marks, and computes net PnL after all accounted costs.