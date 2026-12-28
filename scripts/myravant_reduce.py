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


def reduce_record(record, classify, *, revision, command, limit=100):
    """Greedy JSON reduction with repeated, exact failure identity checks."""
    import copy
    import json
    import re
    if (not re.fullmatch('[0-9a-f]{40}', revision) or not command
            or type(limit) is not int or limit < 4):
        raise ValueError('Expected source, reproduction and evaluation budget')
    def encode(value):
        return json.dumps(value, sort_keys=True, allow_nan=False)
    if json.loads(encode(record)) != record:
        raise ValueError('JSON input expected')
    calls = 0
    def evaluate(value):
        nonlocal calls
        if calls + 2 > limit:
            raise TimeoutError('Reduction incomplete')
        calls += 2
        result = classify(copy.deepcopy(value))
        if encode(result) != encode(classify(copy.deepcopy(value))):
            raise ValueError('Unstable failure')
        return result
    def neighbors(value):
        if type(value) is int and value:
            for n in dict.fromkeys((0, (abs(value)//2)*(1 if value>0 else -1))):
                yield n
        if isinstance(value, (dict,list)):
            for key in sorted(value) if isinstance(value, dict) else range(len(value)):
                smaller = value.copy()
                del smaller[key]
                yield smaller
                for v in neighbors(value[key]):
                    smaller = value.copy()
                    smaller[key] = v
                    yield smaller
    failure = evaluate(record)
    if not isinstance(failure, str) or not failure:
        raise ValueError('Expected specific failure signature')
    current = copy.deepcopy(record)
    rejected = set()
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
    if evaluate(current) != failure:
        raise ValueError('Failure changed')
    return dict(original=record, reduced=current, signature=failure, evaluations=calls,
                rejected=sorted(rejected), revision=revision, command=command,
                criterion='single deletion, zero or integer halving')
