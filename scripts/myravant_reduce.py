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
