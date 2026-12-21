"""Hard-gate elimination: a verified breach excludes, anything unverified stays pending.

Rules (fixed for the whole plugin):
  * Limits are inclusive: min <= value <= max passes.
  * Only an observation backed by a `supported` claim can pass or fail a gate.
    Missing values, inferences, conflicts and unverified claims are unknown, so the
    candidate is `pending`, never excluded. An unclear basis (tax, currency, plan)
    belongs in an unverified or inference claim, which keeps it pending.
  * Any verified failure excludes, even if other criteria are unknown.
"""
import math

ELIGIBLE, EXCLUDED, PENDING = "eligible", "excluded", "pending"


class GateError(ValueError):
    pass


def number(value, unit, where):
    if unit == "boolean" and isinstance(value, bool):
        return int(value)
    if type(value) not in (int, float) or not math.isfinite(value):
        raise GateError(f"{where}: observation must be a finite number")
    if unit == "boolean" and value not in (0, 1):
        raise GateError(f"{where}: expected a boolean or 0/1")
    return value


def check_criterion(rule):
    key = rule.get("id")
    if "min" not in rule and "max" not in rule:
        raise GateError(f"{key}: a criterion needs min, max or both")
    for bound in ("min", "max"):
        if bound in rule:
            number(rule[bound], None, f"{key}.{bound}")
    if rule.get("unit") == "boolean":
        low, high = rule.get("min", 0), rule.get("max", 1)
        if low != high or low not in (0, 1):
            raise GateError(f"{key}: boolean requires min 1 or max 0")
    if "min" in rule and "max" in rule and rule["min"] > rule["max"]:
        raise GateError(f"{key}: min is above max")


def passes(value, rule):
    return ("min" not in rule or value >= rule["min"]) and ("max" not in rule or value <= rule["max"])


def evaluate(candidate, criteria, claims):
    """Return (standing, failed_ids, unknown_ids, values) for one candidate.

    `criteria` maps id -> rule; `claims` maps claim id -> ledger claim.
    """
    failed, unknown, values = [], [], {}
    observations = candidate.get("observations", {})
    stray = set(observations) - set(criteria)
    if stray:
        raise GateError(f"{candidate['id']}: observations for unknown criteria {sorted(stray)}")
    for key, rule in criteria.items():
        check_criterion(rule)
        obs = observations.get(key) or {}
        where = f"{candidate['id']}/{key}"
        claim_id, value = obs.get("claim"), obs.get("value")
        if claim_id is not None and claim_id not in claims:
            raise GateError(f"{where}: unknown claim {claim_id}")
        if value is None or claim_id is None or claims[claim_id]["status"] != "supported":
            unknown.append(key)
            values[key] = None if value is None else number(value, rule.get("unit"), where)
            continue
        values[key] = number(value, rule.get("unit"), where)
        if not passes(values[key], rule):
            failed.append(key)
    standing = EXCLUDED if failed else PENDING if unknown else ELIGIBLE
    return standing, failed, unknown, values
