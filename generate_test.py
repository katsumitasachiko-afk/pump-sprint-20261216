import json

print(json.dumps({
    "type": "hello",
    "caps": {"max_orders_per_batch": 16, "max_open_positions": 5, "max_order_bps_of_real_reserve": 100},
    "fees": {"base_fee_lamports": 5000, "priority_fee_lamports": 100000, "protocol_bps_fallback": 95, "creator_bps_fallback": 30},
    "capital": {"lamports": 10000000000}
}))

for seq in range(1, 50001):
    slot = seq * 2
    mint = f"MINT{seq:08d}111111111111111111111111111111"
    events = []
    if seq % 10 == 1:
        events.append({
            "type": "CreateEvent",
            "mint": mint,
            "slot": slot,
            "virtual_quote_reserves": 85000000000,
            "virtual_token_reserves": 1000000000,
            "real_quote_reserves": 5000000000,
            "real_token_reserves": 1000000000,
            "creator": f"CREATOR{seq}",
            "quote_mint": "11111111111111111111111111111111",
            "is_mayhem_mode": False,
            "is_cashback_enabled": False,
            "fee_basis_points": 95,
            "creator_fee_basis_points": 30
        })
        for b in range(3):
            events.append({
                "type": "TradeEvent",
                "mint": mint,
                "slot": slot + b + 1,
                "is_buy": True,
                "user": f"BUYER{b}",
                "quote_amount": 100000000,
                "base_amount": 10000000,
                "fee_basis_points": 95,
                "creator_fee_basis_points": 30
            })
    print(json.dumps({
        "type": "batch",
        "seq": seq,
        "slot": slot,
        "events": events,
        "account": {"cash_lamports": 10000000000, "positions": []},
        "marks": [{"mint": mint, "virtual_quote_reserves": 85000000000, "virtual_token_reserves": 1000000000, "real_quote_reserves": 5000000000, "real_token_reserves": 1000000000}] if events else [],
        "fills": []
    }))

print(json.dumps({"type": "done"}))
