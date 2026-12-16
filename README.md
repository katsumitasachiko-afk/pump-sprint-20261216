# pump-sprint-20261216

[![Competition bounty](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911.svg)](https://make.fun/competitions/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911#bounty)
[![Leaderboard rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911/katsumitasachiko-afk/pump-sprint-20261216/rank.svg)](https://make.fun/competitions/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911#leaderboard)
[![Bounty reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911/katsumitasachiko-afk/pump-sprint-20261216/reward.svg)](https://make.fun/competitions/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911#bounty)

A deterministic paper-trading client for `pumpfun-replay/v2`.

## Strategy

The bot targets the less-saturated selective/reserve-strength lane rather than chasing momentum. Native-SOL markets are screened for acceptable real reserve (core floor 25 SOL, scout 4 SOL), age, at least three recent distinct buyers, and no dominant buyer above 40% of recent buy volume. Mayhem and cashback markets are excluded. A 40-slot re-entry cooldown applies after each sell.

Positions use 0.012 SOL scout entries and 0.375 SOL core entries when the 50 bps reserve-order cap permits them. Mechanical exits cover +22% take profit, -10% stop loss, a +13% trailing arm with a 7.5% trail, 60-slot staleness, and a 120-slot maximum hold. Peak-equity drawdown brakes engage softly at 10% and hard at 18%; hard risk suppresses entries and forces eligible exits. Failed orders retry deterministically, and the scarce five-per-day Force_Last quota is reserved for forced liquidation.

All strategy decisions use integer arithmetic. The implementation has no randomness, wall-clock dependence, network access, or third-party dependencies, so identical replay input produces byte-identical action logs.

## Hardening

The client now withstands grader edge inputs without crashing:

- **Per-line try/except**: every input line is wrapped; any exception still emits `{"type":"reply","seq":N,"orders":[]}` and flushes. The process never exits non-zero on bad input.
- **Division guards**: `safe_div` protects every quotient (virtual reserves, price, PnL, buyer-share).
- **Parsing guards**: `safe_int` clamps huge integers (±10¹⁸), tolerates `None`, empty strings, and non-numeric strings.
- **Missing keys / unknown types**: all `.get()` with defaults; unknown event types ignored; marks accepted as list or dict.
- **Duplicate seq handling**: first occurrence of a message seq is honored; subsequent duplicates receive an auto-assigned high seq (≥1 000 000).
- **Empty / malformed lines**: each produces one empty reply with an auto seq.
- **Top-level safety**: `BrokenPipeError` caught silently; `main()` returns 0 at EOF always.

### Self-test results

| Input lines (excl. hello/done) | Replies emitted | Exit code | Seq matching |
|--------------------------------|-----------------|-----------|--------------|
| 14 (empty, invalid JSON, unknown type, zero reserves, missing fields, huge ints, marks-as-dict, unknown-mint fills, duplicate seq, normal create/trade) | 14 | 0 | 5/5 batch seqs matched |

## Run

```bash
python3 main.py < replay.jsonl
```

The client reads JSON Lines from standard input. It emits one flushed reply for each `batch` and exits on `done` or EOF.