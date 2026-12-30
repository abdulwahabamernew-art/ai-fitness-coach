"""MediaPipe Pose wrapper supporting both Tasks API (.task) and legacy Solutions API.

Provides both 2D normalized image landmarks (for overlay rendering & framing checks)
and 3D metric ``pose_world_landmarks`` (for camera-angle-invariant joint angles).
"""

from __future__ import annotations

import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

POSE_MODEL_FILENAME = "pose_landmarker_lite.task"
POSE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
)

Landmark2D = tuple[float, float, float]  # (x, y, visibility)
Landmark3D = tuple[float, float, float, float]  # (x, y, z, visibility)

# Skeleton edges for drawing (major body joints)
POSE_CONNECTIONS: list[tuple[int, int]] = [
    (11, 12),
    (11, 13), (13, 15),
    (12, 14), (14, 16),
    (11, 23), (12, 24),
    (23, 24),
    (23, 25), (25, 27),
    (24, 26), (26, 28),
]


@dataclass(frozen=True)
class PoseResult:
    """Combined 2D image landmarks and optional 3D world landmarks for one frame."""

    landmarks_2d: list[Landmark2D]
    world_landmarks_3d: list[Landmark3D] | None = None


class PoseEngine:
    """Thread-safe wrapper around MediaPipe Pose Landmarker."""

    def __init__(self, model_dir: Path) -> None:
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._mode: str | None = None  # "tasks" or "solutions"
        self._detector: Any = None
        self._last_error: str | None = None
        self._last_ts_ms: int = 0

    @property
    def model_path(self) -> Path:
        return self.model_dir / POSE_MODEL_FILENAME

    def status(self) -> dict[str, Any]:
        mp_installed = False
        has_solutions = False
        has_tasks = False
        mp_version = None
        try:
            import mediapipe as mp  # type: ignore

            mp_installed = True
            mp_version = getattr(mp, "__version__", None)
            has_solutions = hasattr(mp, "solutions") and hasattr(mp.solutions, "pose")
            has_tasks = hasattr(mp, "tasks") and hasattr(mp.tasks, "vision")
        except Exception as exc:
            self._last_error = str(exc)

        return {
            "mediapipe_installed": mp_installed,
            "mediapipe_version": mp_version,
            "has_solutions_api": has_solutions,
            "has_tasks_api": has_tasks,
            "model_exists": self.model_path.is_file(),
            "model_path": str(self.model_path),
            "active_mode": self._mode,
            "supports_3d": True,
            "last_error": self._last_error,
        }

    def download_model(self) -> dict[str, Any]:
        self.model_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = self.model_path.with_suffix(".task.part")
        urllib.request.urlretrieve(POSE_MODEL_URL, str(tmp_path))
        tmp_path.replace(self.model_path)
        return self.status()

    def _ensure_loaded(self) -> str:
        with self._lock:
            if self._detector is not None and self._mode is not None:
                return self._mode

            import mediapipe as mp  # type: ignore

            # Prefer Tasks API when .task model exists
            if self.model_path.is_file() and hasattr(mp, "tasks") and hasattr(mp.tasks, "vision"):
                base_options = mp.tasks.BaseOptions(model_asset_path=str(self.model_path))
                options = mp.tasks.vision.PoseLandmarkerOptions(
                    base_options=base_options,
                    running_mode=mp.tasks.vision.RunningMode.VIDEO,
                    num_poses=1,
                    min_pose_detection_confidence=0.55,
                    min_pose_presence_confidence=0.55,
                    min_tracking_confidence=0.55,
                )
                self._detector = mp.tasks.vision.PoseLandmarker.create_from_options(options)
                self._mode = "tasks"
                self._last_error = None
                return self._mode

            # Fallback to legacy Solutions API
            if hasattr(mp, "solutions") and hasattr(mp.solutions, "pose"):
                self._detector = mp.solutions.pose.Pose(
                    static_image_mode=False,
                    model_complexity=1,
                    smooth_landmarks=True,
                    min_detection_confidence=0.55,
                    min_tracking_confidence=0.55,
                )
                self._mode = "solutions"
                self._last_error = None
                return self._mode

            raise RuntimeError(
                "لم يتم العثور على نموذج pose_landmarker_lite.task ولا على واجهة MediaPipe Solutions."
            )

    def detect_pose(self, frame_bgr: np.ndarray) -> PoseResult | None:
        """Return both 2D image landmarks and 3D world landmarks (if available)."""
        mode = self._ensure_loaded()
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)

        with self._lock:
            if mode == "tasks":
                import mediapipe as mp  # type: ignore

                ts_ms = int(time.monotonic() * 1000)
                if ts_ms <= self._last_ts_ms:
                    ts_ms = self._last_ts_ms + 1
                self._last_ts_ms = ts_ms

                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                result = self._detector.detect_for_video(mp_image, ts_ms)
                if not result.pose_landmarks:
                    return None
                lm_list = result.pose_landmarks[0]
                landmarks_2d: list[Landmark2D] = [
                    (float(p.x), float(p.y), float(getattr(p, "visibility", 1.0) or 1.0))
                    for p in lm_list
                ]
                world_3d: list[Landmark3D] | None = None
                raw_world = getattr(result, "pose_world_landmarks", None)
                if raw_world and len(raw_world) > 0:
                    world_3d = [
                        (
                            float(p.x),
                            float(p.y),
                            float(p.z),
                            float(getattr(p, "visibility", 1.0) or 1.0),
                        )
                        for p in raw_world[0]
                    ]
                return PoseResult(landmarks_2d=landmarks_2d, world_landmarks_3d=world_3d)

            result = self._detector.process(rgb)
            if not result.pose_landmarks:
                return None
            landmarks_2d = [
                (float(p.x), float(p.y), float(getattr(p, "visibility", 1.0) or 1.0))
                for p in result.pose_landmarks.landmark
            ]
            world_3d = None
            raw_world = getattr(result, "pose_world_landmarks", None)
            if raw_world and getattr(raw_world, "landmark", None):
                world_3d = [
                    (
                        float(p.x),
                        float(p.y),
                        float(p.z),
                        float(getattr(p, "visibility", 1.0) or 1.0),
                    )
                    for p in raw_world.landmark
                ]
            return PoseResult(landmarks_2d=landmarks_2d, world_landmarks_3d=world_3d)

    def detect(self, frame_bgr: np.ndarray) -> list[Landmark2D] | None:
        """Backward-compatible helper returning only 2D landmarks."""
        pose = self.detect_pose(frame_bgr)
        return pose.landmarks_2d if pose is not None else None

    def close(self) -> None:
        with self._lock:
            if self._detector is not None:
                try:
                    self._detector.close()
                except Exception:
                    pass
                self._detector = None
                self._mode = None


def draw_pose_overlay(
    frame_bgr: np.ndarray,
    landmarks: list[Landmark2D] | None,
    highlight_triplet: tuple[int, int, int],
    angle: float,
    reps: int,
    stage: str,
    progress: float,
    form_score: float,
    angle_mode: str = "2d",
) -> np.ndarray:
    """Draw skeleton, active joint angle, mode badge, and compact HUD onto a BGR frame."""
    out = frame_bgr.copy()
    h, w = out.shape[:2]

    if landmarks and len(landmarks) >= 29:
        pts: list[tuple[int, int]] = [(int(p[0] * w), int(p[1] * h)) for p in landmarks]
        highlight_edges = {
            (highlight_triplet[0], highlight_triplet[1]),
            (highlight_triplet[1], highlight_triplet[0]),
            (highlight_triplet[1], highlight_triplet[2]),
            (highlight_triplet[2], highlight_triplet[1]),
        }
        for a, b in POSE_CONNECTIONS:
            if landmarks[a][2] < 0.3 or landmarks[b][2] < 0.3:
                continue
            is_hi = (a, b) in highlight_edges
            color = (34, 211, 153) if is_hi else (180, 195, 215)
            thickness = 4 if is_hi else 2
            cv2.line(out, pts[a], pts[b], color, thickness, cv2.LINE_AA)

        for idx in set(i for edge in POSE_CONNECTIONS for i in edge):
            if landmarks[idx][2] < 0.3:
                continue
            is_vertex = idx == highlight_triplet[1]
            color = (16, 185, 129) if idx in highlight_triplet else (238, 242, 247)
            cv2.circle(out, pts[idx], 7 if is_vertex else 4, color, -1, cv2.LINE_AA)

        # Draw angle badge near the vertex joint
        vx, vy = pts[highlight_triplet[1]]
        label = f"{int(round(angle))} deg"
        cv2.rectangle(out, (vx + 10, vy - 26), (vx + 100, vy + 2), (17, 24, 39), -1)
        cv2.putText(out, label, (vx + 16, vy - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (52, 211, 153), 2, cv2.LINE_AA)

    # Progress bar on the right edge
    bar_x1, bar_x2 = w - 28, w - 12
    bar_y1, bar_y2 = 60, max(120, h - 60)
    cv2.rectangle(out, (bar_x1, bar_y1), (bar_x2, bar_y2), (30, 41, 59), -1)
    fill_h = int((bar_y2 - bar_y1) * (max(0.0, min(100.0, progress)) / 100.0))
    fill_color = (52, 211, 153) if form_score >= 80 else (251, 191, 36)
    cv2.rectangle(out, (bar_x1, bar_y2 - fill_h), (bar_x2, bar_y2), fill_color, -1)

    # Top-left compact HUD
    cv2.rectangle(out, (14, 14), (270, 74), (15, 23, 42), -1)
    cv2.putText(out, f"REPS: {reps}", (24, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.78, (248, 250, 252), 2, cv2.LINE_AA)
    cv2.putText(out, f"STAGE: {stage.upper()}", (24, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (52, 211, 153), 1, cv2.LINE_AA)

    mode_text = "3D" if angle_mode.lower() == "3d" else "2D"
    mode_color = (52, 211, 153) if mode_text == "3D" else (251, 191, 36)
    cv2.rectangle(out, (208, 20), (260, 44), (30, 41, 59), -1)
    cv2.putText(out, mode_text, (220, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.55, mode_color, 2, cv2.LINE_AA)

    return out
