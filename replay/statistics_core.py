# Numerical helpers from the accompanying study; selected function bodies are unchanged.
# See provenance.json for source-file and selected-function SHA-256 digests.
# These are project research functions, not copied third-party implementations.
# No repository-wide license was declared in the source snapshot; none is invented here.
from collections import Counter
from fractions import Fraction
import math
from types import SimpleNamespace
import numpy as np
SEED = 20261009
BOOTSTRAP_REPLICATES = 50000

def require(condition, message):
    if not condition:
        raise ValueError(message)

def exact_fraction(value):
    return {"numerator": str(value.numerator), "denominator": str(value.denominator),
            "value": float(value)}

def exact_cluster_sign_flip(deltas):
    """Two-sided exact tail of |sum(delta)|; one shared sign per question.

    Dynamic programming counts all sign assignments. Zero-difference clusters
    are retained in population reporting but cancel from the exact probability.
    """
    require(all(type(x) is int for x in deltas), "Cluster deltas must be integers")
    nonzero = [abs(x) for x in deltas if x]
    distribution = {0: 1}
    for value in nonzero:
        updated = Counter()
        for total, count in distribution.items():
            updated[total + value] += count
            updated[total - value] += count
        distribution = dict(updated)
    observed = abs(sum(deltas))
    tail = sum(count for total, count in distribution.items() if abs(total) >= observed)
    denominator = 1 << len(nonzero)
    require(sum(distribution.values()) == denominator, "Sign-assignment count mismatch")
    return Fraction(tail, denominator)

def holm(pvalues):
    """Exact step-down Holm adjustment; preserve input order."""
    require(all(isinstance(p, Fraction) and 0 <= p <= 1 for p in pvalues),
            "Holm inputs must be probability Fractions")
    result = [Fraction(0)] * len(pvalues)
    running = Fraction(0)
    for rank, index in enumerate(sorted(range(len(pvalues)), key=lambda i: (pvalues[i], i))):
        running = max(running, min(Fraction(1), (len(pvalues) - rank) * pvalues[index]))
        result[index] = running
    return result

def bootstrap_weights(strata, replicates=BOOTSTRAP_REPLICATES, seed=SEED):
    """Resample questions within each stratum, never individual condition rows."""
    require(type(replicates) is int and replicates > 0, "Positive bootstrap count required")
    require(type(seed) is int and seed >= 0, "Nonnegative integer seed required")
    require(set(strata) == {"three_condition", "clean_only"}, "Unexpected bootstrap strata")
    rng = np.random.Generator(np.random.PCG64(seed))
    order, matrices = [], []
    for name in ("three_condition", "clean_only"):
        ids = sorted(strata[name])
        require(len(ids) == len(set(ids)) == 50, "Expected 50 unique questions per stratum")
        order.extend(ids)
        matrices.append(rng.multinomial(50, np.full(50, 1.0 / 50), size=replicates))
    require(len(set(order)) == 100, "Question occurs in both strata")
    return order, np.concatenate(matrices, axis=1)

def wilson(k, n, z=1.959964):
    p, denominator = k / n, 1 + z*z/n
    middle = (p + z*z/(2*n)) / denominator
    half = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / denominator
    return [max(0.0, middle-half), min(1.0, middle+half)]

def paired_result(first, second):
    require(len(first) == len(second) and len(first) > 0, "Empty/unpaired comparison")
    require(all(type(x) is bool for x in first + second), "Expected binary outcomes")
    counts = Counter(zip(first, second))
    a, b, c, d = [counts[key] for key in ((True, True), (True, False), (False, True), (False, False))]
    n, discordant = len(first), b+c
    exact = min(Fraction(1), Fraction(2*sum(math.comb(discordant, i) for i in range(min(b,c)+1)),
                                    1 << discordant)) if discordant else Fraction(1)
    p1, p2 = (a+b)/n, (a+c)/n
    l1, u1 = wilson(a+b, n); l2, u2 = wilson(a+c, n)
    m = (a+b)*(c+d)*(a+c)*(b+d)
    phi = (a*d-b*c)/math.sqrt(m) if m else 0.0
    difference = p1-p2
    low = difference-math.sqrt(max((p1-l1)**2-2*phi*(p1-l1)*(u2-p2)+(u2-p2)**2, 0.0))
    high = difference+math.sqrt(max((u1-p1)**2-2*phi*(u1-p1)*(p2-l2)+(p2-l2)**2, 0.0))
    return {"n": n, "first_yes": a+b, "second_yes": a+c, "both_yes": a, "neither": d,
            "discordant_first_only": b, "discordant_second_only": c, "difference": difference,
            "newcombe_method10_ci95": [max(-1.0, low), min(1.0, high)],
            "exact_mcnemar_p": all_output.exact_fraction(exact)}

all_output = SimpleNamespace(exact_fraction=exact_fraction)
