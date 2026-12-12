"""Historical metrics per delivery. Keep uncertain observations separate."""
from decimal import Decimal
from operator import le, ge


def latest(records, delivery, key, name):
    matches = [r for r in records if r['delivery_id'] == delivery and r[key] == name]
    if not matches:
        return None
    date = max(r['reported_on'] for r in matches)
    rows = [r for r in matches if r['reported_on'] == date]
    return rows[0] if len(rows) == 1 else None


def measure(data, delivery, unit_margin=None):
    q = data['request']
    did = delivery['delivery_id']
    outcome = latest(data['outcome_reports'], did, 'event', q['success_event'])
    rate = latest(data['secondary_reports'], did, 'metric', q['secondary_metric'])
    goal = q['objective']
    spend = Decimal(str(delivery['spend_usd']))
    value = pct = passes = None
    if outcome and not outcome['pending'] and outcome['stage'] == 'outcome':
        n = outcome['count']
        if n is not None:
            if goal == 'cost_per_outcome' and n > 0:
                value = float(spend / n)
            elif goal == 'max_confirmed_outcomes':
                value = n
            elif goal == 'net_value':
                if unit_margin is None and not q['incentive_cost_usd']:
                    unit_margin = q['outcome_value_usd'] or None
                if unit_margin is not None:
                    value = float(n * Decimal(str(unit_margin)) - spend)
    limit = Decimal(q['secondary_limit_pct'])
    op = q['secondary_operator']
    if rate and not rate['pending'] and rate['numerator'] is not None and rate['denominator']:
        top = Decimal(str(rate['numerator'])) * 100
        bottom = Decimal(str(rate['denominator']))
        pct = float(top / bottom)
        passes = {'<=': le, '>=': ge}[op](top, limit * bottom)
    def status(record, number):
        if number is not None:
            return 'confirmed'
        return 'pending' if record and record['pending'] else 'needs_review'
    return dict(delivery_id=did, ad_variant_id=delivery['ad_id'],
                scope={'scope_id': delivery['scope_id']},
                report_ids=[r['report_id'] for r in (outcome, rate) if r],
                primary=dict(name=goal, value=value, status=status(outcome, value),
                             unit='count' if goal == 'max_confirmed_outcomes' else 'USD'),
                secondary=dict(name=q['secondary_metric'], value=pct, unit='percent',
                               numerator=rate and rate['numerator'], denominator=rate and rate['denominator'],
                               status=status(rate, pct), operator=op, limit=float(limit),
                               meets_limit=passes))
