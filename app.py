"""FastAPI server for the AI Fitness Coach web app (Arabic RTL)."""

from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Generator

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from coach import EXERCISE_SPECS, ExerciseTracker, SessionStore, list_exercise_specs
from coach.pose_engine import PoseEngine, draw_pose_overlay

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
MODELS_DIR = BASE_DIR / "models"
RUNS_DIR = BASE_DIR / "runs"
UPLOADS_DIR = RUNS_DIR / "uploads"
DB_PATH = RUNS_DIR / "fitness_sessions.db"

RUNS_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="AI Fitness Coach API", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class StartRequest(BaseModel):
    source: str = "0"  # camera index like "0" or path to uploaded video
    exercise: str = "squat"


class ExerciseRequest(BaseModel):
    exercise: str


class SaveSessionRequest(BaseModel):
    exercise: str | None = None
    reps: int | None = None
    avg_form_score: float | None = None
    calories: float | None = None
    duration_sec: int | None = None
    sets_completed: int = 1
    target_sets: int = 1
    target_reps: int = 0
    rest_sec: int = 0


class CoachService:
    """Manages capture thread, MediaPipe Pose inference, rep tracking, and JPEG stream."""

    def __init__(self) -> None:
        self.pose_engine = PoseEngine(MODELS_DIR)
        self.tracker = ExerciseTracker("squat")
        self.store = SessionStore(DB_PATH)
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._running: bool = False
        self._source: str = "0"
        self._started_at: float | None = None
        self._fps: float = 0.0
        self._last_error: str | None = None
        self._latest_jpeg: bytes | None = None

    def _build_placeholder_jpeg(self, text: str) -> bytes:
        canvas = np.zeros((480, 800, 3), dtype=np.uint8)
        canvas[:] = (18, 24, 38)
        cv2.putText(
            canvas,
            text,
            (180, 245),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (148, 163, 184),
            2,
            cv2.LINE_AA,
        )
        ok, buf = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        return buf.tobytes() if ok else b""

    def start(self, source: str, exercise: str) -> dict[str, Any]:
        if exercise not in EXERCISE_SPECS:
            raise ValueError(f"تمرين غير مدعوم: {exercise}")
        self.stop(save_session=False)
        with self._lock:
            self.tracker.set_exercise(exercise)
            self._source = source.strip() or "0"
            self._started_at = time.monotonic()
            self._fps = 0.0
            self._last_error = None
            self._stop_event = threading.Event()
            self._running = True
            self._thread = threading.Thread(
                target=self._loop,
                args=(self._source, self._stop_event),
                daemon=True,
            )
            self._thread.start()
        return self.status()

    def stop(self, save_session: bool = False) -> dict[str, Any]:
        saved = None
        with self._lock:
            ev = self._stop_event
            th = self._thread
            was_running = self._running
            duration = int(max(0.0, time.monotonic() - self._started_at)) if self._started_at else 0
            snap = self.tracker.snapshot()
            spec_name = self.tracker.spec.name_ar
            self._running = False
            self._thread = None
            self._started_at = None
        ev.set()
        if th is not None and th.is_alive():
            th.join(timeout=2.5)
        if save_session and was_running and snap.reps > 0:
            saved = self.store.add_session(
                exercise=snap.exercise,
                exercise_name_ar=spec_name,
                reps=snap.reps,
                avg_form_score=snap.avg_form_score,
                calories=snap.calories,
                duration_sec=duration,
            )
        return {"status": self.status(), "saved_session": saved}

    def set_exercise(self, exercise: str) -> dict[str, Any]:
        if exercise not in EXERCISE_SPECS:
            raise ValueError(f"تمرين غير مدعوم: {exercise}")
        with self._lock:
            self.tracker.set_exercise(exercise)
            self._started_at = time.monotonic() if self._running else None
        return self.status()

    def reset_counter(self) -> dict[str, Any]:
        with self._lock:
            self.tracker.reset()
            if self._running:
                self._started_at = time.monotonic()
        return self.status()

    def save_custom_session(self, req: SaveSessionRequest) -> dict[str, Any] | None:
        with self._lock:
            snap = self.tracker.snapshot()
            ex_key = req.exercise if (req.exercise and req.exercise in EXERCISE_SPECS) else snap.exercise
            spec_name = EXERCISE_SPECS[ex_key].name_ar
            elapsed = int(max(0.0, time.monotonic() - self._started_at)) if self._started_at else 0
            reps = int(req.reps) if req.reps is not None else snap.reps
            avg_score = float(req.avg_form_score) if req.avg_form_score is not None else snap.avg_form_score
            calories = (
                float(req.calories)
                if req.calories is not None
                else (reps * EXERCISE_SPECS[ex_key].calories_per_rep)
            )
            duration = int(req.duration_sec) if req.duration_sec is not None else elapsed
        if reps <= 0:
            return None
        return self.store.add_session(
            exercise=ex_key,
            exercise_name_ar=spec_name,
            reps=reps,
            avg_form_score=avg_score,
            calories=calories,
            duration_sec=duration,
            sets_completed=req.sets_completed,
            target_sets=req.target_sets,
            target_reps=req.target_reps,
            rest_sec=req.rest_sec,
        )

    def save_current_session(self) -> dict[str, Any] | None:
        return self.save_custom_session(SaveSessionRequest())

    def _open_capture(self, source: str) -> cv2.VideoCapture:
        if source.isdigit():
            idx = int(source)
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap = cv2.VideoCapture(idx)
            return cap
        return cv2.VideoCapture(source)

    def _loop(self, source: str, stop_ev: threading.Event) -> None:
        cap = self._open_capture(source)
        if not cap.isOpened():
            with self._lock:
                self._last_error = f"تعذر فتح مصدر الفيديو: {source}"
                self._running = False
            return

        is_file = not source.isdigit()
        last_t = time.monotonic()
        try:
            while not stop_ev.is_set():
                ok, frame = cap.read()
                if not ok:
                    if is_file:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        time.sleep(0.03)
                        continue
                    with self._lock:
                        self._last_error = "انقطع بث الكاميرا."
                    break

                if not is_file:
                    frame = cv2.flip(frame, 1)

                landmarks_2d = None
                world_3d = None
                try:
                    pose_result = self.pose_engine.detect_pose(frame)
                    if pose_result is not None:
                        landmarks_2d = pose_result.landmarks_2d
                        world_3d = pose_result.world_landmarks_3d
                except Exception as exc:
                    with self._lock:
                        self._last_error = str(exc)

                with self._lock:
                    snap = self.tracker.update(landmarks_2d, world_landmarks=world_3d)

                annotated = draw_pose_overlay(
                    frame,
                    landmarks_2d,
                    snap.highlight_triplet,
                    snap.angle,
                    snap.reps,
                    snap.stage,
                    snap.progress,
                    snap.form_score,
                    angle_mode=snap.angle_mode,
                )
                enc_ok, buf = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
                now = time.monotonic()
                dt = max(1e-4, now - last_t)
                last_t = now
                with self._lock:
                    if enc_ok:
                        self._latest_jpeg = buf.tobytes()
                    self._fps = 0.85 * self._fps + 0.15 * (1.0 / dt)
                if is_file:
                    time.sleep(0.025)
        finally:
            cap.release()
            with self._lock:
                self._running = False

    def get_frame(self) -> bytes:
        with self._lock:
            if self._latest_jpeg is not None:
                return self._latest_jpeg
        return self._build_placeholder_jpeg("AI Fitness Coach - Ready")

    def status(self) -> dict[str, Any]:
        with self._lock:
            snap = self.tracker.snapshot().to_dict()
            elapsed = int(max(0.0, time.monotonic() - self._started_at)) if (self._running and self._started_at) else 0
            return {
                "running": self._running,
                "source": self._source,
                "fps": round(self._fps, 1),
                "duration_sec": elapsed,
                "last_error": self._last_error,
                "tracker": snap,
                "pose": self.pose_engine.status(),
            }


coach = CoachService()


@app.get("/")
def serve_index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/exercises")
def api_exercises():
    return {"exercises": list_exercise_specs()}


@app.get("/api/status")
def api_status():
    return coach.status()


@app.post("/api/start")
def api_start(req: StartRequest):
    try:
        return coach.start(req.source, req.exercise)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/stop")
def api_stop(save: bool = True):
    return coach.stop(save_session=save)


@app.post("/api/exercise")
def api_set_exercise(req: ExerciseRequest):
    try:
        return coach.set_exercise(req.exercise)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/reset")
def api_reset():
    return coach.reset_counter()


@app.post("/api/sessions/save")
def api_save_session(req: SaveSessionRequest | None = None):
    saved = coach.save_custom_session(req or SaveSessionRequest())
    if saved is None:
        raise HTTPException(status_code=400, detail="لا توجد تكرارات لحفظها بعد.")
    return {"session": saved}


@app.get("/api/sessions")
def api_list_sessions(limit: int = 20):
    return {"sessions": coach.store.list_sessions(limit=limit)}


@app.delete("/api/sessions")
def api_clear_sessions():
    deleted = coach.store.clear_sessions()
    return {"deleted": deleted}


@app.post("/api/model/download")
def api_download_model():
    try:
        return {"pose": coach.pose_engine.download_model()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"فشل تحميل النموذج: {exc}")


@app.post("/api/upload-video")
def api_upload_video(file: UploadFile = File(...)):
    suffix = Path(file.filename or "video.mp4").suffix.lower()
    if suffix not in (".mp4", ".avi", ".mov", ".mkv", ".webm"):
        raise HTTPException(status_code=400, detail="صيغة الفيديو غير مدعومة.")
    dest = UPLOADS_DIR / f"workout_{int(time.time())}{suffix}"
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    return {"path": str(dest), "filename": dest.name}


def _mjpeg_stream() -> Generator[bytes, None, None]:
    while True:
        frame = coach.get_frame()
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
        )
        time.sleep(0.05)


@app.get("/api/stream")
def api_stream():
    return StreamingResponse(
        _mjpeg_stream(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/api/health")
def api_health():
    return {"status": "ok"}


@app.post("/api/server/shutdown")
def api_shutdown():
    coach.stop(save_session=False)
    coach.pose_engine.close()

    def _delayed_exit() -> None:
        time.sleep(0.35)
        os._exit(0)

    threading.Thread(target=_delayed_exit, daemon=True).start()
    return {"status": "shutting_down"}


@app.on_event("shutdown")
def _on_shutdown() -> None:
    coach.stop(save_session=False)
    coach.pose_engine.close()
