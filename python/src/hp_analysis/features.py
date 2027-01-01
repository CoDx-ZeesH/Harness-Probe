"""Unit probe features and the token counts behind rho (CT-5 §5.1, CT-4 C4-D-2).

``f_p(u) = Q(p, B, u) - Q(p, A, u)``: ``H0`` rows give state A, and the B rows whose
``mechanism`` is the unit's give state B. Q is the plain mean of the item values (CT-4 §4.1,
"Probe item definitions"). The P5 feature is null when the data has no P5 rows (P5 cut).
"""

from collections.abc import Iterable, Mapping
from typing import Any

FEATURE_OF = {
    "P1": "f_p1_exact_gap",
    "P2": "f_p2_repair_gap",
    "P3": "f_p3_schema_gap",
    "P4": "f_p4_suppress_gap",
    "P5": "f_p5_logprob_gap",
    "P6": "f_p6_fix_gap",
}
FEATURE_COLUMNS = tuple(FEATURE_OF.values())
FAMILIES = {"schema": ("P1", "P3", "P5"), "parser": ("P1", "P2"), "decoding": ("P1", "P4", "P6")}
B_CONFIG = {"schema": "schema_B", "parser": "parser_B", "decoding": "decoding_B"}
# These families send the same request for the same prefix and configuration (CT-4 §4.1).
SHARED_REQUEST = ("P1", "P2", "P3", "P4")
Q_AGGREGATION = "mean item value (CT-4 4.1)"
HEADLINE_M = 60

type Row = Mapping[str, Any]


def feature_set(mechanism: str, *, p5: bool) -> list[str]:
    """The features of a mechanism's applicable families. ``p5``: the data has P5 rows."""
    return [FEATURE_OF[f] for f in FAMILIES[mechanism] if p5 or f != "P5"]


def unit_features(
    rows: Iterable[Row], mechanism: str, *, p5: bool
) -> dict[str, float | None] | None:
    """Features of one unit from its probe rows, or ``None`` when one cannot be computed.

    Families that do not apply to the mechanism give ``None`` for their column, and so does P5
    when the dataset has no P5 rows at all.
    """
    values: dict[tuple[str, str], list[float]] = {}
    for row in rows:
        values.setdefault((row["family"], row["config_id"]), []).append(float(row["value"]))
    out: dict[str, float | None] = dict.fromkeys(FEATURE_COLUMNS)
    for family in FAMILIES[mechanism]:
        if family == "P5" and not p5:
            continue
        a, b = values.get((family, "H0")), values.get((family, B_CONFIG[mechanism]))
        if not a or not b:
            return None
        out[FEATURE_OF[family]] = sum(b) / len(b) - sum(a) / len(a)
    return out


def probe_tokens(rows: Iterable[Row], mechanism: str) -> int:
    """Tokens of the distinct requests the mechanism's feature set needs, at original cost.

    A row with its own request counts once. A derived row counts its source request, unless
    that request is already counted (CT-4 C4-D-2). P1 to P4 share one request per prefix and
    configuration (CT-4 §4.1). P5 is included when its rows exist, because the full feature set
    of ``schema`` contains it (CT-5 derived rule 7.5).
    """
    families = set(FAMILIES[mechanism])
    configs = {"H0", B_CONFIG[mechanism]}
    needed: set[tuple[str, str, str]] = set()
    all_own: dict[tuple[str, str, str], int] = {}
    for row in rows:
        identity = (row["family"], row["config_id"], row["prefix_id"])
        if row["source_family"] is None:
            all_own[identity] = int(row["tokens_in"]) + int(row["tokens_out"])
        if row["family"] not in families or row["config_id"] not in configs:
            continue
        if row["source_family"] is None:
            needed.add(identity)
        else:
            needed.add((row["source_family"], row["source_config_id"], row["prefix_id"]))
    requests: dict[tuple[str, str, str], int] = {}
    for family, config, prefix in sorted(needed):
        group = "shared" if family in SHARED_REQUEST else family
        tokens = all_own.get((family, config, prefix), 0)
        requests.setdefault((group, config, prefix), tokens)
    return sum(requests.values())


def rollout_tokens(episodes: Iterable[Row]) -> int:
    return sum(int(r["prompt_tokens"]) + int(r["completion_tokens"]) for r in episodes)
