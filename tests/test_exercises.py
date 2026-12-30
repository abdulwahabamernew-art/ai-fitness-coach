"""Unit tests for 2D/3D angles, debounced exercise rep counters, and SQLite session store."""

from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from coach.angles import AngleSmoother, calculate_angle, calculate_angle_3d
from coach.exercises import (
    LM_LEFT_ANKLE,
    LM_LEFT_ELBOW,
    LM_LEFT_HIP,
    LM_LEFT_KNEE,
    LM_LEFT_SHOULDER,
    LM_LEFT_WRIST,
    LM_RIGHT_ANKLE,
    LM_RIGHT_HIP,
    LM_RIGHT_KNEE,
    LM_RIGHT_SHOULDER,
    ExerciseTracker,
)
from coach.session_store import SessionStore


def _blank_landmarks() -> list[tuple[float, float, float]]:
    return [(0.5, 0.5, 0.1)] * 33


def _blank_world_landmarks() -> list[tuple[float, float, float, float]]:
    return [(0.0, 0.0, 0.0, 0.1)] * 33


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


def _make_world_joint_frame(
    a_idx: int,
    b_idx: int,
    c_idx: int,
    angle_deg: float,
    extra: dict[int, tuple[float, float, float, float]] | None = None,
) -> list[tuple[float, float, float, float]]:
    lm = _blank_world_landmarks()
    rad = math.radians(angle_deg)
    # Rotate in YZ plane (pure depth angle) to prove 3D calculation works
    lm[a_idx] = (0.0, -0.4, 0.0, 0.99)
    lm[b_idx] = (0.0, 0.0, 0.0, 0.99)
    lm[c_idx] = (0.0, -0.4 * math.cos(rad), 0.4 * math.sin(rad), 0.99)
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

    def test_angle_3d_depth_plane(self):
        self.assertAlmostEqual(calculate_angle_3d((0, 1, 0), (0, 0, 0), (0, 0, 1)), 90.0, places=3)
        self.assertAlmostEqual(calculate_angle_3d((0, 0, 1), (0, 0, 0), (0, 0, -1)), 180.0, places=3)
        self.assertAlmostEqual(calculate_angle_3d((0, 1), (0, 0), (1, 0)), 90.0, places=3)

    def test_smoother(self):
        s = AngleSmoother(alpha=0.5)
        self.assertEqual(s.update(100.0), 100.0)
        self.assertAlmostEqual(s.update(80.0), 90.0, places=3)
        s.reset()
        self.assertEqual(s.update(50.0), 50.0)

    def test_smoother_spike_clamp(self):
        s = AngleSmoother(alpha=1.0, max_delta=20.0)
        self.assertEqual(s.update(100.0), 100.0)
        self.assertAlmostEqual(s.update(180.0), 120.0, places=3)
        self.assertAlmostEqual(s.update(10.0), 100.0, places=3)


class TestExercises(unittest.TestCase):
    def _simulate_cycle(
        self,
        exercise: str,
        a: int,
        b: int,
        c: int,
        up: float,
        down: float,
        hold_frames: int = 2,
    ) -> ExerciseTracker:
        tracker = ExerciseTracker(exercise, smooth_alpha=1.0, hold_frames=hold_frames)
        # Hold each state long enough to pass debounce frames
        seq = [up] * hold_frames + [down] * hold_frames + [up] * hold_frames + [down] * hold_frames + [up] * hold_frames
        t = 0.0
        for deg in seq:
            lm = _make_joint_frame(
                a, b, c, deg,
                extra={
                    LM_LEFT_SHOULDER: (0.5, 0.2, 0.99) if a != LM_LEFT_SHOULDER else (0.5, 0.3, 0.99),
                    LM_LEFT_HIP: (0.5, 0.45, 0.99) if a != LM_LEFT_HIP else (0.5, 0.3, 0.99),
                    LM_LEFT_ANKLE: (0.5, 0.85, 0.99) if c != LM_LEFT_ANKLE else (0.5, 0.7, 0.99),
                },
            )
            rad = math.radians(deg)
            lm[a] = (0.5, 0.3, 0.99)
            lm[b] = (0.5, 0.5, 0.99)
            lm[c] = (0.5 + 0.2 * math.sin(rad), 0.5 - 0.2 * math.cos(rad), 0.99)
            tracker.update(lm, timestamp=t)
            t += 0.6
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

    def test_debounce_prevents_single_frame_jitter(self):
        tracker = ExerciseTracker("squat", smooth_alpha=1.0, hold_frames=2)
        seq = [175.0, 175.0, 80.0, 175.0, 175.0]  # single-frame dip should NOT count
        for i, deg in enumerate(seq):
            lm = _make_joint_frame(
                LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE, deg,
                extra={LM_LEFT_SHOULDER: (0.5, 0.15, 0.99)},
            )
            tracker.update(lm, timestamp=i * 0.5)
        self.assertEqual(tracker.reps, 0)

    def test_3d_world_landmarks_override_2d_angle(self):
        tracker = ExerciseTracker("squat", smooth_alpha=1.0, hold_frames=1, prefer_3d=True)
        # 2D looks completely straight (180 deg) while 3D world landmarks show 85 deg squat
        lm2d = _make_joint_frame(
            LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE, 180.0,
            extra={LM_LEFT_SHOULDER: (0.5, 0.15, 0.99)},
        )
        world_up = _make_world_joint_frame(
            LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE, 175.0,
            extra={LM_LEFT_SHOULDER: (0.0, -0.8, 0.0, 0.99)},
        )
        world_down = _make_world_joint_frame(
            LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE, 85.0,
            extra={LM_LEFT_SHOULDER: (0.0, -0.8, 0.0, 0.99)},
        )

        snap1 = tracker.update(lm2d, world_landmarks=world_up, timestamp=0.0)
        self.assertEqual(snap1.angle_mode, "3d")
        self.assertAlmostEqual(snap1.angle, 175.0, places=1)

        snap2 = tracker.update(lm2d, world_landmarks=world_down, timestamp=1.0)
        self.assertEqual(snap2.stage, "down")
        self.assertAlmostEqual(snap2.angle, 85.0, places=1)

        snap3 = tracker.update(lm2d, world_landmarks=world_up, timestamp=2.0)
        self.assertEqual(snap3.reps, 1)

    def test_bilateral_asymmetry_detected(self):
        tracker = ExerciseTracker("squat", smooth_alpha=1.0, hold_frames=1)
        lm2d = _make_joint_frame(
            LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE, 85.0,
            extra={
                LM_LEFT_SHOULDER: (0.5, 0.15, 0.99),
                LM_RIGHT_SHOULDER: (0.5, 0.15, 0.99),
                LM_RIGHT_HIP: (0.5, 0.3, 0.99),
                LM_RIGHT_KNEE: (0.5, 0.5, 0.99),
                LM_RIGHT_ANKLE: (0.5, 0.7, 0.99),
            },
        )
        world = _make_world_joint_frame(
            LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE, 70.0,
            extra={
                LM_LEFT_SHOULDER: (0.0, -0.8, 0.0, 0.99),
                LM_RIGHT_SHOULDER: (0.2, -0.8, 0.0, 0.99),
                LM_RIGHT_HIP: (0.2, -0.4, 0.0, 0.99),
                LM_RIGHT_KNEE: (0.2, 0.0, 0.0, 0.99),
                LM_RIGHT_ANKLE: (0.2, 0.35, 0.25, 0.99),
            },
        )
        snap = tracker.update(lm2d, world_landmarks=world, timestamp=0.0)
        self.assertGreater(snap.asymmetry_deg, 18.0)

    def test_out_of_frame_landmarks_safe(self):
        tracker = ExerciseTracker("squat", smooth_alpha=1.0, hold_frames=1)
        lm = _blank_landmarks()
        lm[LM_LEFT_HIP] = (0.5, 0.4, 0.99)
        lm[LM_LEFT_KNEE] = (0.5, 0.8, 0.99)
        lm[LM_LEFT_ANKLE] = (0.5, 1.02, 0.99)  # clipped below frame
        snap = tracker.update(lm)
        self.assertEqual(snap.reps, 0)
        self.assertIn("الإطار", snap.feedback_ar)

    def test_missing_landmarks_safe(self):
        t = ExerciseTracker("squat")
        snap = t.update(None)
        self.assertEqual(snap.reps, 0)
        self.assertIn("الكاميرا", snap.feedback_ar)


class TestSessionStore(unittest.TestCase):
    def test_add_list_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp) / "test.db")
            saved = store.add_session(
                "squat",
                "القرفصاء (Squat)",
                36,
                91.5,
                11.52,
                180,
                sets_completed=3,
                target_sets=3,
                target_reps=12,
                rest_sec=60,
            )
            self.assertEqual(saved["reps"], 36)
            self.assertEqual(saved["sets_completed"], 3)
            self.assertEqual(saved["target_sets"], 3)
            self.assertEqual(saved["target_reps"], 12)
            self.assertEqual(saved["rest_sec"], 60)
            rows = store.list_sessions()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["exercise"], "squat")
            self.assertEqual(rows[0]["sets_completed"], 3)
            deleted = store.clear_sessions()
            self.assertEqual(deleted, 1)
            self.assertEqual(store.list_sessions(), [])

    def test_legacy_db_migration(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy.db"
            conn = sqlite3.connect(str(db_path))
            conn.execute(
                """
                CREATE TABLE sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    exercise TEXT NOT NULL,
                    exercise_name_ar TEXT NOT NULL,
                    reps INTEGER NOT NULL,
                    avg_form_score REAL NOT NULL,
                    calories REAL NOT NULL,
                    duration_sec INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT INTO sessions (exercise, exercise_name_ar, reps, avg_form_score, calories, duration_sec, created_at)
                VALUES ('pushup', 'الضغط (Push-up)', 10, 88.0, 2.9, 40, '2026-01-01 10:00:00')
                """
            )
            conn.commit()
            conn.close()

            store = SessionStore(db_path)
            rows = store.list_sessions()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["sets_completed"], 1)
            self.assertEqual(rows[0]["target_sets"], 1)
            self.assertEqual(rows[0]["target_reps"], 0)
            self.assertEqual(rows[0]["rest_sec"], 0)


if __name__ == "__main__":
    unittest.main()
