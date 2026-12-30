"""Geometry helpers for 2D/3D joint angle calculation and smoothing."""

from __future__ import annotations

import math
from typing import Sequence

PointND = Sequence[float]


def calculate_angle(a: PointND, b: PointND, c: PointND) -> float:
    """Return the interior 2D angle (degrees in [0, 180]) at vertex ``b``.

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


def calculate_angle_3d(a: PointND, b: PointND, c: PointND) -> float:
    """Return the interior 3D angle (degrees in [0, 180]) at vertex ``b``.

    Uses the 3D dot-product formula on ``(x, y, z)`` world landmarks so angles
    remain accurate regardless of camera yaw or perspective tilt. Falls back to
    2D if any point has fewer than 3 coordinates.
    """
    if len(a) < 3 or len(b) < 3 or len(c) < 3:
        return calculate_angle(a, b, c)

    bax = float(a[0]) - float(b[0])
    bay = float(a[1]) - float(b[1])
    baz = float(a[2]) - float(b[2])
    bcx = float(c[0]) - float(b[0])
    bcy = float(c[1]) - float(b[1])
    bcz = float(c[2]) - float(b[2])

    norm_ba = math.sqrt(bax * bax + bay * bay + baz * baz)
    norm_bc = math.sqrt(bcx * bcx + bcy * bcy + bcz * bcz)
    if norm_ba < 1e-6 or norm_bc < 1e-6:
        return 0.0

    dot = bax * bcx + bay * bcy + baz * bcz
    cosine = max(-1.0, min(1.0, dot / (norm_ba * norm_bc)))
    return math.degrees(math.acos(cosine))


class AngleSmoother:
    """Exponential moving average (EMA) smoother with optional spike clamping."""

    def __init__(self, alpha: float = 0.35, max_delta: float | None = None) -> None:
        if not 0.0 < alpha <= 1.0:
            raise ValueError("alpha must be in (0, 1]")
        if max_delta is not None and max_delta <= 0.0:
            raise ValueError("max_delta must be positive when provided")
        self.alpha = float(alpha)
        self.max_delta = float(max_delta) if max_delta is not None else None
        self._value: float | None = None

    def update(self, value: float) -> float:
        val = float(value)
        if self._value is None:
            self._value = val
            return self._value

        if self.max_delta is not None:
            diff = val - self._value
            if abs(diff) > self.max_delta:
                val = self._value + math.copysign(self.max_delta, diff)

        self._value = self.alpha * val + (1.0 - self.alpha) * self._value
        return self._value

    @property
    def value(self) -> float | None:
        return self._value

    def reset(self) -> None:
        self._value = None
