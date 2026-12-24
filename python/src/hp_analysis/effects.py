"""Effects, noise floor, labels and regret (CT-5 §5.1, Master Specification §13).

Rates and differences are one division of integer counts, so they are exact for a given set of
tasks. Method choices left open by the contracts are recorded in ``METHOD`` and in each analysis
manifest; they go into ``prereg.md`` (Implementation plan Z-2).
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

SEED = 20261102
TAU_FLOOR = 0.05
SENSITIVITY_TAUS = (0.05, 0.10)
BOOTSTRAP_DRAWS = 10_000

METHOD = {
    "tau_percentile": "P90 with linear interpolation (numpy default)",
    "bootstrap": "paired-task resampling with replacement; 95% percentile interval, linear",
    "bootstrap_stream": "numpy PCG64 seeded with (seed, first 8 bytes of SHA-256 of unit_id)",
    "label_reliable": "interval lies strictly above or strictly below tau",
}

type Sign = Literal["help", "neutral", "hurt"]
type Choice = Literal["A", "B"]


@dataclass(frozen=True)
class UnitEffect:
    n_tasks: int
    s_a: float
    s_b: float
    delta: float
    ci_low: float
    ci_high: float
    tau: float
    w: int
    sign: Sign
    label_reliable: bool


def noise_floor(repeat_deltas: Sequence[float]) -> float:
    """τ = max(0.05, P90 of |Δrepeat|) over the calibration cells."""
    if not repeat_deltas:
        raise ValueError("no calibration cells")
    p90 = float(np.percentile(np.abs(np.asarray(repeat_deltas, dtype=float)), 90, method="linear"))
    return max(TAU_FLOOR, p90)


def repeat_delta(first: Sequence[bool], second: Sequence[bool]) -> float:
    """Δrepeat of one calibration cell: the two ``H0`` replicates, paired by task."""
    if len(first) != len(second) or not first:
        raise ValueError("replicates must cover the same, non-empty set of tasks")
    return (sum(second) - sum(first)) / len(first)


def _stream(seed: int, unit_id: str) -> np.random.Generator:
    material = int.from_bytes(hashlib.sha256(unit_id.encode()).digest()[:8], "big")
    return np.random.default_rng(np.random.SeedSequence([seed, material]))


def unit_effect(
    a: Sequence[bool],
    b: Sequence[bool],
    tau: float,
    *,
    unit_id: str,
    seed: int = SEED,
    draws: int = BOOTSTRAP_DRAWS,
) -> UnitEffect:
    """Effect of one unit from its paired outcomes: ``a[i]`` and ``b[i]`` are the same task."""
    if len(a) != len(b) or not a:
        raise ValueError("arms must be paired over the same, non-empty set of tasks")
    n = len(a)
    k_a, k_b = sum(a), sum(b)
    delta = (k_b - k_a) / n
    diffs = np.asarray(b, dtype=np.int8) - np.asarray(a, dtype=np.int8)
    picks = _stream(seed, unit_id).integers(0, n, size=(draws, n))
    boot = diffs[picks].mean(axis=1)
    low, high = (float(v) for v in np.percentile(boot, [2.5, 97.5], method="linear"))
    sign: Sign = "help" if delta > tau else "hurt" if delta < -tau else "neutral"
    return UnitEffect(
        n_tasks=n,
        s_a=k_a / n,
        s_b=k_b / n,
        delta=delta,
        ci_low=low,
        ci_high=high,
        tau=tau,
        w=int(delta > tau),
        sign=sign,
        label_reliable=low > tau or high < tau,
    )


def regret(s_a: float, s_b: float, tau: float, choice: Choice) -> float:
    """``max(s_a, s_b - tau) - (s_c - tau * 1[c = B])``: switching to B costs tau; best is 0."""
    best = max(s_a, s_b - tau)
    return best - (s_a if choice == "A" else s_b - tau)
