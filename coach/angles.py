"""Geometry helpers for joint angle calculation and smoothing."""

from __future__ import annotations

import math
from typing import Sequence

Point2D = Sequence[float]


def calculate_angle(a: Point2D, b: Point2D, c: Point2D) -> float:
    """Return the interior angle (degrees in [0, 180]) at vertex ``b``.

    Uses the 2D dot-product formula between vectors BA and BC.
    """
    bax = float(a[0]) - float(b[0])
    bay = float(a[1]) - float(b[1])
    bcx = float(c[0]) - float(b[0])
    bcy = float(c[1]) - float(b[1])

    norm_ba = math.hypot(bax, bay)
    norm_bc = math.hypot(bcx, bcy)
    if norm_ba < 1e-6 or norm_bc < 1e-6:
        return 0.0

    cosine = (bax * bcx + bay * bcy) / (norm_ba * norm_bc)
    cosine = max(-1.0, min(1.0, cosine))
    return math.degrees(math.acos(cosine))


class AngleSmoother:
    """Exponential moving average (EMA) smoother to reduce landmark jitter."""

    def __init__(self, alpha: float = 0.35) -> None:
        if not 0.0 < alpha <= 1.0:
            raise ValueError("alpha must be in (0, 1]")
        self.alpha = float(alpha)
        self._value: float | None = None

    def update(self, value: float) -> float:
        val = float(value)
        if self._value is None:
            self._value = val
        else:
            self._value = self.alpha * val + (1.0 - self.alpha) * self._value
        return self._value

    def reset(self) -> None:
        self._value = None
