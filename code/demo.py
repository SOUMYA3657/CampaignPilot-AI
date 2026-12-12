"""First milestone only. Single-delivery CPA with a percentage ceiling."""
import csv
import json
from evidence import Archive, DATA, requests


def allocate(data):
    q = data["request"]
    if (q["objective"], q["secondary_operator"]) != ("cost_per_outcome", "<="):
        raise ValueError("Unsupported metric configuration")
    left = float(q["budget_usd"])
    caps = {s["scope_id"]: s["max_spend_usd"] for s in data["scopes"] if s["eligible"]}
    client = {a["ad_id"] for a in data["ads"] if a["ad_source"] == "campaign"}
    options = []
    seen = set()
    for d in data["deliveries"]:
        s, a = d["scope_id"], d["ad_id"]
        if s not in caps or a not in client:
            continue
        if (s, a) in seen:
            raise ValueError("Multiple deliveries require aggregation")
        seen.add((s, a))
        outcomes = [r for r in data["outcome_reports"] if r["delivery_id"] == d["delivery_id"]
                    and r["event"] == q["success_event"] and r["stage"] == "outcome"]
        rates = [r for r in data["secondary_reports"] if r["delivery_id"] == d["delivery_id"]
                 and r["metric"] == q["secondary_metric"]]
        if len(outcomes) != 1 or len(rates) != 1:
            continue
        o, r = outcomes[0], rates[0]
        if o["pending"] or r["pending"] or not o["count"] or not r["denominator"] or r["numerator"] is None:
            continue
        if r["numerator"] * 100 > float(q["secondary_limit_pct"]) * r["denominator"]:
            continue
        options.append((d["spend_usd"] / o["count"], s, a))
    plan = {}
    for cost, s, a in sorted(options):
        amount = min(left, caps[s] if caps[s] is not None else left)
        for limit in data["limits"]:
            if (limit["scope_id"], limit["ad_id"]) == (s, a):
                if limit["max_spend_usd"] is not None:
                    amount = min(amount, limit["max_spend_usd"])
                if limit["remaining_capacity"] is not None:
                    amount = min(amount, cost * limit["remaining_capacity"])
        if amount > 0:
            plan[s, a] = amount
            left -= amount
            if caps[s] is not None:
                caps[s] -= amount
    return plan, left


if __name__ == "__main__":
    request = requests(True)[0]
    actual = allocate(Archive().retrieve(request))
    with (DATA / "sample_output.csv").open(encoding="utf8", newline="") as file:
        ref = next(row for row in csv.DictReader(file) if row["case_id"] == request["case_id"])
    expected = {(r["scope"]["scope_id"], r["ad_variant_id"]): r["allocation_usd"]
                for r in json.loads(ref["allocations_json"])}
    assert actual == (expected, float(ref["unallocated_budget_usd"])), actual
    print("Allocation and remainder match", actual)
