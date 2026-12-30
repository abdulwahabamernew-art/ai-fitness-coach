"""Scientific evaluation & benchmark suite comparing 2D vs 3D pose tracking.

Supports two modes:
1. Controlled multi-view 3D simulation (default):
   Generates anatomically proportioned 3D joint trajectories for all 4 exercises
   across multiple camera yaw angles (0, 25, 45, 60, 75 deg) with deterministic
   Gaussian landmark jitter, projects them to 2D image coordinates, and measures:
   - Mean Absolute Error (MAE) of measured joint angle vs ground-truth 3D angle
   - Rep counting accuracy & MAE vs ground-truth rep count
   - Processing latency per frame

2. Real video evaluation mode:
   python evaluation/benchmark_2d_vs_3d.py --video path/to/clip.mp4 \
       --exercise squat --expected-reps 10

Outputs thesis-ready artifacts in ``evaluation/results/``:
- ``report.md`` (Arabic summary report with comparison tables)
- ``metrics.csv`` (raw tabular results for Excel/SPSS)
- ``metrics.json`` (structured metrics)
- ``chart_angle_mae_by_yaw.png`` (publication-quality chart)
- ``chart_rep_accuracy_by_yaw.png`` (publication-quality chart)
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

# Ensure project root is importable when run as a script
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from coach.angles import calculate_angle, calculate_angle_3d  # noqa: E402
from coach.exercises import (  # noqa: E402
    EXERCISE_SPECS,
    LM_LEFT_ANKLE,
    LM_LEFT_ELBOW,
    LM_LEFT_HIP,
    LM_LEFT_KNEE,
    LM_LEFT_SHOULDER,
    LM_LEFT_WRIST,
    LM_RIGHT_ANKLE,
    LM_RIGHT_ELBOW,
    LM_RIGHT_HIP,
    LM_RIGHT_KNEE,
    LM_RIGHT_SHOULDER,
    LM_RIGHT_WRIST,
    ExerciseTracker,
)

RESULTS_DIR = Path(__file__).resolve().parent / "results"
YAW_ANGLES_DEG = (0.0, 25.0, 45.0, 60.0, 75.0)


@dataclass
class BenchmarkRow:
    exercise: str
    exercise_name_ar: str
    camera_yaw_deg: float
    mode: str  # "2d" or "3d"
    expected_reps: int
    counted_reps: int
    rep_error: int
    rep_accuracy_pct: float
    angle_mae_deg: float
    angle_max_err_deg: float
    avg_form_score: float
    avg_frame_ms: float


def _rotate_y(pt: tuple[float, float, float], yaw_rad: float) -> tuple[float, float, float]:
    """Rotate a 3D point around the vertical Y axis by ``yaw_rad``."""
    x, y, z = pt
    cos_y = math.cos(yaw_rad)
    sin_y = math.sin(yaw_rad)
    return (x * cos_y + z * sin_y, y, -x * sin_y + z * cos_y)


def _project_to_2d(
    pt3d: tuple[float, float, float],
    focal: float = 2.2,
    offset_z: float = 2.4,
) -> tuple[float, float]:
    """Simple pinhole perspective projection mapped into normalized [0.1, 0.9] coords."""
    x, y, z = pt3d
    denom = max(0.5, offset_z + z)
    px = 0.5 + (x * focal / denom) * 0.42
    py = 0.52 + (y * focal / denom) * 0.42
    return (px, py)


def _add_noise_3d(
    pt: tuple[float, float, float],
    rng: random.Random,
    sigma: float,
) -> tuple[float, float, float]:
    return (
        pt[0] + rng.gauss(0.0, sigma),
        pt[1] + rng.gauss(0.0, sigma),
        pt[2] + rng.gauss(0.0, sigma),
    )


def _build_ground_truth_frame(
    exercise: str,
    target_angle_deg: float,
    yaw_deg: float,
    rng: random.Random,
    noise_sigma_m: float = 0.008,
) -> tuple[list[tuple[float, float, float]], list[tuple[float, float, float, float]], float]:
    """Return (landmarks_2d, world_landmarks_3d, true_angle_deg) for one simulated frame."""
    yaw_rad = math.radians(yaw_deg)
    rad = math.radians(target_angle_deg)

    # Neutral upright body skeleton in meters (origin near hip center)
    pts_3d: dict[int, tuple[float, float, float]] = {
        LM_LEFT_SHOULDER: (-0.18, -0.45, 0.0),
        LM_RIGHT_SHOULDER: (0.18, -0.45, 0.0),
        LM_LEFT_HIP: (-0.12, 0.0, 0.0),
        LM_RIGHT_HIP: (0.12, 0.0, 0.0),
        LM_LEFT_ELBOW: (-0.22, -0.15, 0.0),
        LM_RIGHT_ELBOW: (0.22, -0.15, 0.0),
        LM_LEFT_WRIST: (-0.22, 0.12, 0.0),
        LM_RIGHT_WRIST: (0.22, 0.12, 0.0),
        LM_LEFT_KNEE: (-0.12, 0.42, 0.0),
        LM_RIGHT_KNEE: (0.12, 0.42, 0.0),
        LM_LEFT_ANKLE: (-0.12, 0.84, 0.0),
        LM_RIGHT_ANKLE: (0.12, 0.84, 0.0),
    }

    seg = 0.42
    if exercise in ("squat", "lunge"):
        # Flex knee primarily in the sagittal (YZ) plane so yaw=0 is front view
        # and yaw=90 is pure side profile.
        # Vector hip->knee points down (+Y), knee->ankle bends backward (+Z) by (180 - angle)
        bend = math.pi - rad
        for hip_i, knee_i, ankle_i, x_off in (
            (LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE, -0.12),
            (LM_RIGHT_HIP, LM_RIGHT_KNEE, LM_RIGHT_ANKLE, 0.12),
        ):
            hip = (x_off, 0.0, 0.0)
            knee = (x_off, seg, 0.0)
            ankle = (x_off, seg + seg * math.cos(bend), seg * math.sin(bend))
            pts_3d[hip_i] = hip
            pts_3d[knee_i] = knee
            pts_3d[ankle_i] = ankle
        true_angle = calculate_angle_3d(pts_3d[LM_LEFT_HIP], pts_3d[LM_LEFT_KNEE], pts_3d[LM_LEFT_ANKLE])

    elif exercise in ("pushup", "bicep_curl"):
        seg_arm = 0.29
        bend = math.pi - rad
        for sh_i, el_i, wr_i, x_off in (
            (LM_LEFT_SHOULDER, LM_LEFT_ELBOW, LM_LEFT_WRIST, -0.20),
            (LM_RIGHT_SHOULDER, LM_RIGHT_ELBOW, LM_RIGHT_WRIST, 0.20),
        ):
            sh = (x_off, -0.45, 0.0)
            el = (x_off, -0.45 + seg_arm, 0.0)
            wr = (x_off, -0.45 + seg_arm + seg_arm * math.cos(bend), -seg_arm * math.sin(bend))
            pts_3d[sh_i] = sh
            pts_3d[el_i] = el
            pts_3d[wr_i] = wr
        true_angle = calculate_angle_3d(
            pts_3d[LM_LEFT_SHOULDER], pts_3d[LM_LEFT_ELBOW], pts_3d[LM_LEFT_WRIST]
        )
    else:
        raise ValueError(f"Unsupported exercise: {exercise}")

    world_lm: list[tuple[float, float, float, float]] = [(0.0, 0.0, 0.0, 0.1)] * 33
    lm_2d: list[tuple[float, float, float]] = [(0.5, 0.5, 0.1)] * 33

    for idx, pt in pts_3d.items():
        rotated = _rotate_y(pt, yaw_rad)
        noisy_3d = _add_noise_3d(rotated, rng, noise_sigma_m)
        px, py = _project_to_2d(noisy_3d)
        world_lm[idx] = (noisy_3d[0], noisy_3d[1], noisy_3d[2], 0.98)
        lm_2d[idx] = (px, py, 0.98)

    return lm_2d, world_lm, true_angle


def _angle_trajectory(up_deg: float, down_deg: float, reps: int, frames_per_half: int = 18) -> list[float]:
    """Generate smooth sinusoidal rep trajectory from up -> down -> up."""
    seq: list[float] = []
    # Initial standing hold
    seq.extend([up_deg] * 6)
    for _ in range(reps):
        for i in range(frames_per_half):
            t = i / float(frames_per_half - 1)
            alpha = 0.5 * (1.0 - math.cos(math.pi * t))
            seq.append(up_deg + (down_deg - up_deg) * alpha)
        seq.extend([down_deg] * 4)
        for i in range(frames_per_half):
            t = i / float(frames_per_half - 1)
            alpha = 0.5 * (1.0 - math.cos(math.pi * t))
            seq.append(down_deg + (up_deg - down_deg) * alpha)
        seq.extend([up_deg] * 4)
    return seq


def run_synthetic_benchmark(
    reps: int = 10,
    noise_sigma_m: float = 0.008,
    seed: int = 42,
) -> list[BenchmarkRow]:
    rows: list[BenchmarkRow] = []

    for ex_key, spec in EXERCISE_SPECS.items():
        up_target = min(176.0, spec.up_angle + 12.0)
        down_target = max(32.0, spec.down_angle - 12.0)
        traj = _angle_trajectory(up_target, down_target, reps=reps)

        for yaw_deg in YAW_ANGLES_DEG:
            # Build identical noisy frames for both 2D and 3D trackers for a fair comparison
            rng = random.Random(f"{seed}-{ex_key}-{yaw_deg}")
            frames = [
                _build_ground_truth_frame(ex_key, deg, yaw_deg, rng, noise_sigma_m=noise_sigma_m)
                for deg in traj
            ]

            for mode in ("2d", "3d"):
                tracker = ExerciseTracker(ex_key, smooth_alpha=0.38, hold_frames=2, prefer_3d=(mode == "3d"))
                abs_errors: list[float] = []
                t0 = time.perf_counter()

                for i, (lm2d, world3d, true_angle) in enumerate(frames):
                    snap = tracker.update(
                        lm2d,
                        world_landmarks=world3d if mode == "3d" else None,
                        timestamp=i * (1.0 / 30.0),
                    )
                    # Measure raw geometric angle error on the primary left triplet
                    a, b, c = spec.left_triplet
                    measured = (
                        calculate_angle_3d(world3d[a], world3d[b], world3d[c])
                        if mode == "3d"
                        else calculate_angle(lm2d[a], lm2d[b], lm2d[c])
                    )
                    abs_errors.append(abs(measured - true_angle))

                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                avg_frame_ms = elapsed_ms / max(1, len(frames))
                angle_mae = sum(abs_errors) / max(1, len(abs_errors))
                angle_max_err = max(abs_errors) if abs_errors else 0.0
                rep_err = abs(snap.reps - reps)
                rep_acc = max(0.0, 100.0 * (1.0 - rep_err / max(1, reps)))

                rows.append(
                    BenchmarkRow(
                        exercise=ex_key,
                        exercise_name_ar=spec.name_ar,
                        camera_yaw_deg=yaw_deg,
                        mode=mode,
                        expected_reps=reps,
                        counted_reps=snap.reps,
                        rep_error=rep_err,
                        rep_accuracy_pct=round(rep_acc, 1),
                        angle_mae_deg=round(angle_mae, 2),
                        angle_max_err_deg=round(angle_max_err, 2),
                        avg_form_score=round(snap.avg_form_score, 1),
                        avg_frame_ms=round(avg_frame_ms, 4),
                    )
                )

    return rows


def run_video_benchmark(
    video_path: Path,
    exercise: str,
    expected_reps: int,
) -> dict[str, Any]:
    import cv2

    from coach.pose_engine import PoseEngine

    if not video_path.is_file():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if exercise not in EXERCISE_SPECS:
        raise ValueError(f"Unsupported exercise: {exercise}")

    engine = PoseEngine(ROOT_DIR / "models")
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    t_2d = ExerciseTracker(exercise, smooth_alpha=0.38, hold_frames=2, prefer_3d=False)
    t_3d = ExerciseTracker(exercise, smooth_alpha=0.38, hold_frames=2, prefer_3d=True)

    frame_count = 0
    detected_frames = 0
    t_start = time.perf_counter()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            ts = frame_count / fps
            pose = engine.detect_pose(frame)
            if pose is not None:
                detected_frames += 1
                t_2d.update(pose.landmarks_2d, world_landmarks=None, timestamp=ts)
                t_3d.update(pose.landmarks_2d, world_landmarks=pose.world_landmarks_3d, timestamp=ts)
            else:
                t_2d.update(None, timestamp=ts)
                t_3d.update(None, timestamp=ts)
            frame_count += 1
    finally:
        cap.release()
        engine.close()

    total_sec = max(1e-6, time.perf_counter() - t_start)
    s2 = t_2d.snapshot()
    s3 = t_3d.snapshot()

    def _acc(counted: int) -> float:
        return round(max(0.0, 100.0 * (1.0 - abs(counted - expected_reps) / max(1, expected_reps))), 1)

    return {
        "video": str(video_path),
        "exercise": exercise,
        "expected_reps": expected_reps,
        "total_frames": frame_count,
        "detected_frames": detected_frames,
        "detection_rate_pct": round(100.0 * detected_frames / max(1, frame_count), 1),
        "processing_fps": round(frame_count / total_sec, 1),
        "mode_2d": {
            "counted_reps": s2.reps,
            "rep_error": abs(s2.reps - expected_reps),
            "rep_accuracy_pct": _acc(s2.reps),
            "avg_form_score": round(s2.avg_form_score, 1),
        },
        "mode_3d": {
            "counted_reps": s3.reps,
            "rep_error": abs(s3.reps - expected_reps),
            "rep_accuracy_pct": _acc(s3.reps),
            "avg_form_score": round(s3.avg_form_score, 1),
        },
    }


def _save_csv(rows: list[BenchmarkRow], path: Path) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(asdict(rows[0]).keys()))
        writer.writeheader()
        for r in rows:
            writer.writerow(asdict(r))


def _save_charts(rows: list[BenchmarkRow], out_dir: Path) -> list[str]:
    saved: list[str] = []
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return saved

    yaws = list(YAW_ANGLES_DEG)
    avg_mae_2d = [
        sum(r.angle_mae_deg for r in rows if r.camera_yaw_deg == y and r.mode == "2d") / 4.0
        for y in yaws
    ]
    avg_mae_3d = [
        sum(r.angle_mae_deg for r in rows if r.camera_yaw_deg == y and r.mode == "3d") / 4.0
        for y in yaws
    ]
    avg_acc_2d = [
        sum(r.rep_accuracy_pct for r in rows if r.camera_yaw_deg == y and r.mode == "2d") / 4.0
        for y in yaws
    ]
    avg_acc_3d = [
        sum(r.rep_accuracy_pct for r in rows if r.camera_yaw_deg == y and r.mode == "3d") / 4.0
        for y in yaws
    ]

    # Chart 1: Angle MAE by camera yaw
    fig, ax = plt.subplots(figsize=(8.2, 4.6), dpi=150)
    fig.patch.set_facecolor("#0f172a")
    ax.set_facecolor("#111a2e")
    ax.plot(yaws, avg_mae_2d, marker="o", linewidth=2.6, color="#f59e0b", label="2D Projection")
    ax.plot(yaws, avg_mae_3d, marker="s", linewidth=2.6, color="#10b981", label="3D World Landmarks")
    ax.set_title("Joint Angle Error (MAE) vs Camera Yaw Angle", color="#f8fafc", fontsize=13, pad=12)
    ax.set_xlabel("Camera Yaw Angle (degrees)  [0° = front view, 75° ≈ side view]", color="#cbd5e1")
    ax.set_ylabel("Mean Absolute Error (degrees)", color="#cbd5e1")
    ax.set_xticks(yaws)
    ax.grid(color="#243452", linestyle="--", alpha=0.6)
    ax.tick_params(colors="#cbd5e1")
    for spine in ax.spines.values():
        spine.set_color("#334155")
    ax.legend(facecolor="#17233b", edgecolor="#334155", labelcolor="#f8fafc")
    plt.tight_layout()
    p1 = out_dir / "chart_angle_mae_by_yaw.png"
    fig.savefig(p1, facecolor=fig.get_facecolor())
    plt.close(fig)
    saved.append(p1.name)

    # Chart 2: Rep counting accuracy by camera yaw
    fig, ax = plt.subplots(figsize=(8.2, 4.6), dpi=150)
    fig.patch.set_facecolor("#0f172a")
    ax.set_facecolor("#111a2e")
    x = list(range(len(yaws)))
    w = 0.36
    ax.bar([i - w / 2 for i in x], avg_acc_2d, width=w, color="#f59e0b", label="2D Projection")
    ax.bar([i + w / 2 for i in x], avg_acc_3d, width=w, color="#10b981", label="3D World Landmarks")
    ax.set_title("Rep Counting Accuracy vs Camera Yaw Angle", color="#f8fafc", fontsize=13, pad=12)
    ax.set_xlabel("Camera Yaw Angle (degrees)", color="#cbd5e1")
    ax.set_ylabel("Rep Counting Accuracy (%)", color="#cbd5e1")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{int(y)}°" for y in yaws])
    ax.set_ylim(0, 112)
    ax.grid(axis="y", color="#243452", linestyle="--", alpha=0.6)
    ax.tick_params(colors="#cbd5e1")
    for spine in ax.spines.values():
        spine.set_color("#334155")
    ax.legend(facecolor="#17233b", edgecolor="#334155", labelcolor="#f8fafc")
    plt.tight_layout()
    p2 = out_dir / "chart_rep_accuracy_by_yaw.png"
    fig.savefig(p2, facecolor=fig.get_facecolor())
    plt.close(fig)
    saved.append(p2.name)

    return saved


def _write_markdown_report(
    rows: list[BenchmarkRow],
    charts: list[str],
    out_path: Path,
    reps: int,
    noise_sigma_m: float,
) -> None:
    overall_mae_2d = sum(r.angle_mae_deg for r in rows if r.mode == "2d") / sum(1 for r in rows if r.mode == "2d")
    overall_mae_3d = sum(r.angle_mae_deg for r in rows if r.mode == "3d") / sum(1 for r in rows if r.mode == "3d")
    overall_acc_2d = sum(r.rep_accuracy_pct for r in rows if r.mode == "2d") / sum(1 for r in rows if r.mode == "2d")
    overall_acc_3d = sum(r.rep_accuracy_pct for r in rows if r.mode == "3d") / sum(1 for r in rows if r.mode == "3d")
    overall_ms_2d = sum(r.avg_frame_ms for r in rows if r.mode == "2d") / sum(1 for r in rows if r.mode == "2d")
    overall_ms_3d = sum(r.avg_frame_ms for r in rows if r.mode == "3d") / sum(1 for r in rows if r.mode == "3d")

    lines = [
        "# تقرير تقييم ومقارنة التتبّع ثنائي الأبعاد (2D) مقابل ثلاثي الأبعاد (3D)",
        "",
        "## منهجية التجربة",
        f"- **النوع:** محاكاة حركية ثلاثية الأبعاد مُتحكَّم بها (`seed=42`) مع إسقاط منظوري ثنائي الأبعاد وضوضاء غاوسية (`σ = {noise_sigma_m} m`).",
        f"- **التمارين:** القرفصاء، الضغط، عضلة الباي، اللانجز ({reps} تكرارات صحيحة مرجعية لكل تجربة).",
        "- **زوايا الكاميرا المختبرة (Yaw):** `0°` (أمامية)، `25°`، `45°`، `60°`، `75°` (قريبة من الجانبية).",
        "- **ملاحظة أكاديمية:** يمكن إعادة تشغيل نفس السكربت على فيديوهات حقيقية عبر الخيار `--video` لإضافة نتائج التجارب الميدانية في الصالة الرياضية.",
        "",
        "## الملخص التنفيذي",
        "",
        "| المؤشر | الوضع 2D | الوضع 3D | التحسّن |",
        "| :--- | :---: | :---: | :---: |",
        f"| متوسط خطأ الزاوية (MAE) | `{overall_mae_2d:.2f}°` | **`{overall_mae_3d:.2f}°`** | خفض الخطأ بمقدار `{max(0.0, overall_mae_2d - overall_mae_3d):.2f}°` |",
        f"| متوسط دقة عدّ التكرارات | `{overall_acc_2d:.1f}%` | **`{overall_acc_3d:.1f}%`** | `+{overall_acc_3d - overall_acc_2d:.1f}%` |",
        f"| متوسط زمن تحديث الإطار (Tracking) | `{overall_ms_2d:.4f} ms` | `{overall_ms_3d:.4f} ms` | فارق شبه معدوم |",
        "",
        "## النتائج حسب زاوية الكاميرا (متوسط التمارين الأربعة)",
        "",
        "| زاوية الكاميرا (Yaw) | خطأ الزاوية 2D | خطأ الزاوية 3D | دقة العدّ 2D | دقة العدّ 3D |",
        "| :---: | :---: | :---: | :---: | :---: |",
    ]

    for y in YAW_ANGLES_DEG:
        m2 = sum(r.angle_mae_deg for r in rows if r.camera_yaw_deg == y and r.mode == "2d") / 4.0
        m3 = sum(r.angle_mae_deg for r in rows if r.camera_yaw_deg == y and r.mode == "3d") / 4.0
        a2 = sum(r.rep_accuracy_pct for r in rows if r.camera_yaw_deg == y and r.mode == "2d") / 4.0
        a3 = sum(r.rep_accuracy_pct for r in rows if r.camera_yaw_deg == y and r.mode == "3d") / 4.0
        lines.append(f"| `{int(y)}°` | `{m2:.2f}°` | **`{m3:.2f}°`** | `{a2:.1f}%` | **`{a3:.1f}%`** |")

    if charts:
        lines.extend(["", "## الرسوم البيانية"])
        for ch in charts:
            lines.append(f"![{ch}]({ch})")

    lines.extend([
        "",
        "## كيفية اختبار فيديوهات حقيقية",
        "```powershell",
        "python evaluation/benchmark_2d_vs_3d.py --video path\\to\\squat.mp4 --exercise squat --expected-reps 10",
        "```",
        "",
    ])
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark 2D vs 3D pose tracking accuracy.")
    parser.add_argument("--video", type=str, default=None, help="Optional real workout video path.")
    parser.add_argument("--exercise", type=str, default="squat", choices=list(EXERCISE_SPECS.keys()))
    parser.add_argument("--expected-reps", type=int, default=10)
    parser.add_argument("--noise", type=float, default=0.008, help="3D Gaussian noise sigma (meters).")
    parser.add_argument("--out-dir", type=str, default=str(RESULTS_DIR))
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.video:
        result = run_video_benchmark(Path(args.video), args.exercise, args.expected_reps)
        out_json = out_dir / f"video_{Path(args.video).stem}.json"
        out_json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        print(f"Saved: {out_json}")
        return 0

    rows = run_synthetic_benchmark(reps=args.expected_reps, noise_sigma_m=args.noise)
    _save_csv(rows, out_dir / "metrics.csv")
    (out_dir / "metrics.json").write_text(
        json.dumps([asdict(r) for r in rows], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    charts = _save_charts(rows, out_dir)
    _write_markdown_report(rows, charts, out_dir / "report.md", reps=args.expected_reps, noise_sigma_m=args.noise)

    print(f"Generated {len(rows)} benchmark rows in {out_dir}")
    print(f"Charts: {charts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
