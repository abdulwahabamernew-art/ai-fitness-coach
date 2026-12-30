"""Unit tests for angles, exercise rep counters, and SQLite session store."""

from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from coach.angles import AngleSmoother, calculate_angle
from coach.exercises import (
    LM_LEFT_ANKLE,
    LM_LEFT_ELBOW,
    LM_LEFT_HIP,
    LM_LEFT_KNEE,
    LM_LEFT_SHOULDER,
    LM_LEFT_WRIST,
    ExerciseTracker,
)
from coach.session_store import SessionStore


def _blank_landmarks() -> list[tuple[float, float, float]]:
    return [(0.5, 0.5, 0.1)] * 33


def _make_joint_frame(
    a_idx: int,
    b_idx: int,
    c_idx: int,
    angle_deg: float,
    extra: dict[int, tuple[float, float, float]] | None = None,
) -> list[tuple[float, float, float]]:
    lm = _blank_landmarks()
    rad = math.radians(angle_deg)
    # Vertex B at (0.5, 0.5), A directly above, C rotated by angle_deg
    lm[a_idx] = (0.5, 0.3, 0.99)
    lm[b_idx] = (0.5, 0.5, 0.99)
    lm[c_idx] = (0.5 + 0.2 * math.sin(rad), 0.5 - 0.2 * math.cos(rad), 0.99)
    if extra:
        for idx, pt in extra.items():
            lm[idx] = pt
    return lm


class TestAngles(unittest.TestCase):
    def test_right_angle(self):
        self.assertAlmostEqual(calculate_angle((0, 1), (0, 0), (1, 0)), 90.0, places=3)

    def test_straight_angle(self):
        self.assertAlmostEqual(calculate_angle((0, 1), (0, 0), (0, -1)), 180.0, places=3)

    def test_zero_vector_safe(self):
        self.assertEqual(calculate_angle((1, 1), (1, 1), (2, 2)), 0.0)

    def test_smoother(self):
        s = AngleSmoother(alpha=0.5)
        self.assertEqual(s.update(100.0), 100.0)
        self.assertAlmostEqual(s.update(80.0), 90.0, places=3)
        s.reset()
        self.assertEqual(s.update(50.0), 50.0)


class TestExercises(unittest.TestCase):
    def _simulate_cycle(self, exercise: str, a: int, b: int, c: int, up: float, down: float) -> ExerciseTracker:
        tracker = ExerciseTracker(exercise, smooth_alpha=1.0)
        seq = [up, down, up, down, up]
        for deg in seq:
            lm = _make_joint_frame(
                a, b, c, deg,
                extra={
                    LM_LEFT_SHOULDER: (0.5, 0.2, 0.99) if a != LM_LEFT_SHOULDER else (0.5, 0.3, 0.99),
                    LM_LEFT_HIP: (0.5, 0.45, 0.99) if a != LM_LEFT_HIP else (0.5, 0.3, 0.99),
                    LM_LEFT_ANKLE: (0.5, 0.85, 0.99) if c != LM_LEFT_ANKLE else (0.5, 0.7, 0.99),
                },
            )
            # Re-apply exact triplet so extra never overwrites it
            rad = math.radians(deg)
            lm[a] = (0.5, 0.3, 0.99)
            lm[b] = (0.5, 0.5, 0.99)
            lm[c] = (0.5 + 0.2 * math.sin(rad), 0.5 - 0.2 * math.cos(rad), 0.99)
            tracker.update(lm)
        return tracker

    def test_squat_counts_two_reps(self):
        t = self._simulate_cycle("squat", LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE, 175.0, 80.0)
        self.assertEqual(t.reps, 2)
        self.assertEqual(t.stage, "up")
        self.assertGreater(t.snapshot().calories, 0)

    def test_pushup_counts_two_reps(self):
        t = self._simulate_cycle("pushup", LM_LEFT_SHOULDER, LM_LEFT_ELBOW, LM_LEFT_WRIST, 175.0, 75.0)
        self.assertEqual(t.reps, 2)

    def test_bicep_curl_counts_two_reps(self):
        t = self._simulate_cycle("bicep_curl", LM_LEFT_SHOULDER, LM_LEFT_ELBOW, LM_LEFT_WRIST, 168.0, 35.0)
        self.assertEqual(t.reps, 2)

    def test_lunge_counts_two_reps(self):
        t = self._simulate_cycle("lunge", LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE, 175.0, 85.0)
        self.assertEqual(t.reps, 2)

    def test_missing_landmarks_safe(self):
        t = ExerciseTracker("squat")
        snap = t.update(None)
        self.assertEqual(snap.reps, 0)
        self.assertIn("الكاميرا", snap.feedback_ar)


class TestSessionStore(unittest.TestCase):
    def test_add_list_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp) / "test.db")
            saved = store.add_session("squat", "القرفصاء (Squat)", 12, 91.5, 3.84, 45)
            self.assertEqual(saved["reps"], 12)
            rows = store.list_sessions()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["exercise"], "squat")
            deleted = store.clear_sessions()
            self.assertEqual(deleted, 1)
            self.assertEqual(store.list_sessions(), [])


if __name__ == "__main__":
    unittest.main()
