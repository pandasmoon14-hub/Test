"""Offline history reduction. Each classifier call must use fresh isolated state."""


def minimize(history, classify, limit=100):
    """Return a one-deletion-minimal subsequence reproducing the original failure.

    Return None for unmet prerequisites and successful histories. Use a stable,
    nonempty signature including the failing operation and violated property.
    Limit counts classifier invocations including initial and final validation.
    """
    if type(limit) is not int or limit < 1:
        raise ValueError('Positive evaluation budget required')
    remaining = limit

    def evaluate(steps):
        nonlocal remaining
        if not remaining:
            raise TimeoutError('Reduction incomplete')
        remaining -= 1
        return classify(steps[:])

    original = evaluate(history)
    if not original:
        raise ValueError('No defect to preserve')
    result = history[:]
    while result:
        for index in range(len(result)):
            shorter = result[:index] + result[index + 1:]
            if evaluate(shorter) == original:
                result = shorter
                break
        else:
            break
    if evaluate(result) != original:
        raise ValueError('Failure did not reproduce')
    return result


def reduce_record(record, classify, *, revision, command, limit=100, valid=None,
                  seed=None, partial=False, coupled=()):
    """Bounded structural reduction. The caller owns validity and fresh execution.

    Keep two evaluations for final reproduction when partial output is requested.
    Missing object references or unsatisfied prerequisites can be rejected by
    valid without interpreting a malformed example as another target failure.
    """
    import copy
    import json
    import re
    if (not re.fullmatch('[0-9a-f]{40}', revision) or not isinstance(command, str) or not command.strip()
            or type(limit) is not int or not 4 <= limit <= 100000 or type(partial) is not bool
            or (seed is not None and type(seed) is not int)):
        raise ValueError('Expected source, reproduction and evaluation budget')
    def encode(value):
        return json.dumps(value, sort_keys=True, allow_nan=False)
    if json.loads(encode(record)) != record:
        raise ValueError('JSON input expected')
    if coupled and (type(record) is not dict or type(coupled) is not tuple or len(coupled) < 2
                    or len(set(coupled)) != len(coupled)
                    or not all(isinstance(record.get(k), list) for k in coupled)
                    or len({len(record[k]) for k in coupled}) != 1):
        raise ValueError('Coupled lists must be aligned at the root')
    record = copy.deepcopy(record)
    calls = invalid = 0
    class Exhausted(TimeoutError):
        pass
    def evaluate(value, final=False):
        nonlocal calls, invalid
        if calls + (2 if final else 4) > limit:
            raise Exhausted('Reduction incomplete')
        calls += 2
        if valid is not None:
            verdict = valid(copy.deepcopy(value))
            if type(verdict) is not bool or verdict is not valid(copy.deepcopy(value)):
                raise ValueError('Unstable prerequisites')
            if not verdict:
                invalid += 1
                return None
        result = classify(copy.deepcopy(value))
        if encode(result) != encode(classify(copy.deepcopy(value))):
            raise ValueError('Unstable failure')
        if result is not None and (not isinstance(result, str) or not result.strip()):
            raise ValueError('Expected specific failure signature')
        return result
    def neighbors(value):
        if coupled and value is current and all(k in value for k in coupled):
            for index in range(min(len(value[k]) for k in coupled)):
                candidate = value.copy()
                for k in coupled:
                    candidate[k] = value[k][:index] + value[k][index+1:]
                yield candidate
        if type(value) is int and value:
            sign = 1 if value > 0 else -1
            for n in dict.fromkeys((0, 1, abs(value)//2, abs(value)-1)):
                if n < abs(value):
                    yield n * sign
        if isinstance(value, list):
            size = len(value)
            while size > 1:
                for start in range(0, len(value)-size+1, size):
                    yield value[:start] + value[start+size:]
                size //= 2
        if isinstance(value, (dict,list)):
            keys = sorted(value) if isinstance(value, dict) else range(len(value))
            for key in keys:
                smaller = value.copy()
                del smaller[key]
                yield smaller
            for key in keys:
                for v in neighbors(value[key]):
                    smaller = value.copy()
                    smaller[key] = v
                    yield smaller
    failure = evaluate(record)
    if not isinstance(failure, str) or not failure:
        raise ValueError('Expected specific failure signature')
    current = copy.deepcopy(record)
    rejected = set()
    exhausted = False
    try:
        while True:
            for value in neighbors(current):
                signature = evaluate(value)
                if signature == failure:
                    current = value
                    break
                if signature:
                    rejected.add(signature)
            else:
                break
    except Exhausted:
        if not partial:
            raise
        exhausted = True
    if evaluate(current, final=True) != failure:
        raise ValueError('Failure changed')
    return dict(original=record, reduced=current, signature=failure, evaluations=calls,
                rejected=sorted(rejected), revision=revision, command=command,
                seed=seed, rejected_prerequisites=invalid, exhausted=exhausted, budget=limit,
                coupled=list(coupled),
                criterion='chunk and single deletion, integer zero, unit, half and neighbor',
                globally_minimal=False)
