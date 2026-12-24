"""Least squares with two sets of fixed effects and errors clustered by household, in numpy.

Writing out one dummy column per household and per date does not fit in memory, so both sets of effects
are removed first: subtract the weighted household means, then the weighted date means, and repeat
until nothing moves. Least squares on what is left gives the same coefficients as the dummy regression.

The clustered variance has one small-sample factor, G / (G - 1) for G households, and intervals use the
normal value 1.96. With thousands of households other corrections change nothing visible.
"""

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

Z_95 = 1.959963984540054
TOLERANCE = 1e-10
MAX_ROUNDS = 1000


@dataclass
class Fit:
    names: list[str]
    coef: np.ndarray
    cov: np.ndarray
    households: int
    rows: int

    def table(self) -> pd.DataFrame:
        se = np.sqrt(np.diag(self.cov))
        return pd.DataFrame(
            {
                "term": self.names,
                "estimate": self.coef,
                "se": se,
                "low": self.coef - Z_95 * se,
                "high": self.coef + Z_95 * se,
            }
        )


def remove_effects(values: np.ndarray, effects: list[np.ndarray], weight: np.ndarray) -> np.ndarray:
    """Each column of values with the weighted group means of every effect taken out."""
    out = values.astype(float, copy=True)
    groups = [(codes, np.bincount(codes, weight)) for codes in effects]
    for column in out.T:
        limit = TOLERANCE * max(np.abs(column).max(), 1e-12)
        for _ in range(MAX_ROUNDS):
            moved = 0.0
            for codes, total in groups:
                mean = np.bincount(codes, weight * column) / total
                column -= mean[codes]
                moved = max(moved, np.abs(mean).max())
            if moved <= limit:
                break
        else:
            raise RuntimeError("removing the fixed effects did not settle")
    return out


def fit(y, x: pd.DataFrame, unit, time, weight, cluster=None) -> Fit:
    """Weighted least squares of y on the columns of x with unit and time effects.

    Errors are clustered by `cluster`, which defaults to the unit. Raises if a column of x is
    explained entirely by the effects.
    """
    weight = np.asarray(weight, dtype=float)
    effects = [pd.factorize(np.asarray(unit))[0], pd.factorize(np.asarray(time))[0]]
    clusters = effects[0] if cluster is None else pd.factorize(np.asarray(cluster))[0]

    data = np.column_stack([np.asarray(y, dtype=float), x.to_numpy(dtype=float)])
    size = np.sqrt(weight @ data[:, 1:] ** 2)  # of each term before the effects are removed
    size[size == 0] = 1.0
    data = remove_effects(data, effects, weight)
    y_left, x_left = data[:, 0], data[:, 1:]

    weighted = x_left * weight[:, None]
    gram = x_left.T @ weighted
    if np.linalg.eigvalsh(gram / np.outer(size, size)).min() < 1e-10:
        raise ValueError("a term cannot be told apart from the fixed effects")
    bread = np.linalg.inv(gram)
    coef = bread @ (weighted.T @ y_left)

    residual = y_left - x_left @ coef
    count = int(clusters.max()) + 1
    scores = np.column_stack(
        [np.bincount(clusters, weighted[:, j] * residual, minlength=count) for j in range(x.shape[1])]
    )
    cov = bread @ (scores.T @ scores) @ bread * count / (count - 1)
    return Fit(list(x.columns), coef, cov, count, len(data))


def chi2_sf(x: float, df: int) -> float:
    """Probability that a chi-square with a whole number of degrees of freedom exceeds x."""
    half = x / 2
    if df % 2 == 0:
        return math.exp(-half) * sum(half**j / math.factorial(j) for j in range(df // 2))
    tail = sum(half ** (j - 0.5) / math.gamma(j + 0.5) for j in range(1, (df + 1) // 2))
    return math.erfc(math.sqrt(half)) + math.exp(-half) * tail


def joint_test(result: Fit, names: list[str]) -> dict:
    """Wald test that all the named coefficients are zero."""
    picked = [result.names.index(name) for name in names]
    b = result.coef[picked]
    statistic = float(b @ np.linalg.solve(result.cov[np.ix_(picked, picked)], b))
    return {"statistic": statistic, "df": len(picked), "p_value": chi2_sf(statistic, len(picked))}
