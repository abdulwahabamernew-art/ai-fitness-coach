"""Exercise specs and 3D-aware state-machine rep counters for Squat, Push-up, Bicep Curl, and Lunges."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Sequence

from .angles import AngleSmoother, calculate_angle, calculate_angle_3d

# Standard MediaPipe Pose landmark indices
LM_NOSE = 0
LM_LEFT_SHOULDER = 11
LM_RIGHT_SHOULDER = 12
LM_LEFT_ELBOW = 13
LM_RIGHT_ELBOW = 14
LM_LEFT_WRIST = 15
LM_RIGHT_WRIST = 16
LM_LEFT_HIP = 23
LM_RIGHT_HIP = 24
LM_LEFT_KNEE = 25
LM_RIGHT_KNEE = 26
LM_LEFT_ANKLE = 27
LM_RIGHT_ANKLE = 28

PointTuple = Sequence[float]


@dataclass(frozen=True)
class ExerciseSpec:
    key: str
    name_ar: str
    name_en: str
    description_ar: str
    tip_ar: str
    down_angle: float
    up_angle: float
    primary_label_ar: str
    # Triplets of (left, right) landmarks for primary angle: (A, B_vertex, C)
    left_triplet: tuple[int, int, int]
    right_triplet: tuple[int, int, int]
    calories_per_rep: float
    bilateral: bool = False
    asymmetry_threshold_deg: float = 18.0
    min_rep_duration_sec: float = 0.65
    guide_image: str = ""
    guide_diagram: str = ""
    guide_video: str = ""
    form_points_ar: tuple[str, ...] = ()


EXERCISE_SPECS: dict[str, ExerciseSpec] = {
    "squat": ExerciseSpec(
        key="squat",
        name_ar="القرفصاء (Squat)",
        name_en="Squat",
        description_ar="يقيس زاوية الركبة ثلاثية الأبعاد مع فحص استقامة الظهر وتوازن الجهتين.",
        tip_ar="قف بزاوية جانبية أو نصف جانبية بحيث يظهر الورك والركبة والكاحل.",
        down_angle=95.0,
        up_angle=160.0,
        primary_label_ar="زاوية الركبة",
        left_triplet=(LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE),
        right_triplet=(LM_RIGHT_HIP, LM_RIGHT_KNEE, LM_RIGHT_ANKLE),
        calories_per_rep=0.32,
        bilateral=True,
        asymmetry_threshold_deg=18.0,
        min_rep_duration_sec=0.75,
        guide_image="/static/guides/squat.jpg",
        guide_diagram="/static/guides/squat.svg",
        guide_video="/static/guides/squat.webp",
        form_points_ar=(
            "أبعد قدميك بمقدار عرض الكتفين مع توجيه الأصابع للخارج قليلًا.",
            "ارجع بالورك للخلف والأسفل حتى تصبح الفخذان بمستوى موازٍ للأرض.",
            "حافظ على استقامة الظهر ورفع الصدر وثبات الكعبين على الأرض.",
        ),
    ),
    "pushup": ExerciseSpec(
        key="pushup",
        name_ar="الضغط (Push-up)",
        name_en="Push-up",
        description_ar="يقيس زاوية المرفق ثلاثية الأبعاد مع فحص استقامة الجسم وتوازن الذراعين.",
        tip_ar="ضع الكاميرا بجانب الجسم لمتابعة المرفق والظهر بشكل أوضح.",
        down_angle=90.0,
        up_angle=160.0,
        primary_label_ar="زاوية المرفق",
        left_triplet=(LM_LEFT_SHOULDER, LM_LEFT_ELBOW, LM_LEFT_WRIST),
        right_triplet=(LM_RIGHT_SHOULDER, LM_RIGHT_ELBOW, LM_RIGHT_WRIST),
        calories_per_rep=0.29,
        bilateral=True,
        asymmetry_threshold_deg=20.0,
        min_rep_duration_sec=0.65,
        guide_image="/static/guides/pushup.jpg",
        guide_diagram="/static/guides/pushup.svg",
        guide_video="/static/guides/pushup.webp",
        form_points_ar=(
            "ضع راحتي اليدين أسفل الكتفين مباشرةً مع شد عضلات البطن.",
            "حافظ على خط مستقيم من الرأس حتى الكاحلين دون ارتخاء الورك.",
            "اثنِ المرفقين قريبًا من الجسم بزاوية تقارب 90° ثم ادفع للأعلى بثبات.",
        ),
    ),
    "bicep_curl": ExerciseSpec(
        key="bicep_curl",
        name_ar="عضلة الباي (Bicep Curl)",
        name_en="Bicep Curl",
        description_ar="يقيس زاوية انثناء المرفق ثلاثية الأبعاد مع متابعة ثبات الكتف والجذع.",
        tip_ar="قف أمام الكاميرا أو بزاوية 45 درجة مع إبقاء المرفق قريبًا من الجسم.",
        down_angle=50.0,
        up_angle=155.0,
        primary_label_ar="زاوية المرفق",
        left_triplet=(LM_LEFT_SHOULDER, LM_LEFT_ELBOW, LM_LEFT_WRIST),
        right_triplet=(LM_RIGHT_SHOULDER, LM_RIGHT_ELBOW, LM_RIGHT_WRIST),
        calories_per_rep=0.14,
        bilateral=False,
        asymmetry_threshold_deg=22.0,
        min_rep_duration_sec=0.60,
        guide_image="/static/guides/bicep_curl.jpg",
        guide_diagram="/static/guides/bicep_curl.svg",
        guide_video="/static/guides/bicep_curl.webp",
        form_points_ar=(
            "قف منتصبًا مع ثبات الكتفين للخلف وشد الجذع دون تأرجح.",
            "أبقِ المرفقين ملاصقين لجانبي الجسم طوال حركة الرفع والخفض.",
            "ارفع الوزن بتحكم حتى انقباض العضلة ثم أنزله ببطء لمدّ الذراع كاملًا.",
        ),
    ),
    "lunge": ExerciseSpec(
        key="lunge",
        name_ar="اللانجز (Lunges)",
        name_en="Lunges",
        description_ar="يقيس زاوية الركبة الأمامية ثلاثية الأبعاد مع تنبيه لحفظ توازن الجذع.",
        tip_ar="تأكد من ظهور كامل الجسم من الكتفين حتى الكاحلين على الكاميرا.",
        down_angle=98.0,
        up_angle=160.0,
        primary_label_ar="زاوية الركبة",
        left_triplet=(LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE),
        right_triplet=(LM_RIGHT_HIP, LM_RIGHT_KNEE, LM_RIGHT_ANKLE),
        calories_per_rep=0.30,
        bilateral=False,
        asymmetry_threshold_deg=25.0,
        min_rep_duration_sec=0.70,
        guide_image="/static/guides/lunge.jpg",
        guide_diagram="/static/guides/lunge.svg",
        guide_video="/static/guides/lunge.webp",
        form_points_ar=(
            "تقدّم بخطوة ثابتة للأمام بحيث تنثني كلتا الركبتين بزاوية تقارب 90°.",
            "تأكد من محاذاة الركبة الأمامية فوق الكاحل وعدم تجاوزها المبالغ لأصابع القدم.",
            "حافظ على استقامة الجذع عموديًا وانزل بالركبة الخلفية بالقرب من الأرض دون ارتطام.",
        ),
    ),
}


def list_exercise_specs() -> list[dict[str, Any]]:
    return [
        {
            "key": spec.key,
            "name_ar": spec.name_ar,
            "name_en": spec.name_en,
            "description_ar": spec.description_ar,
            "tip_ar": spec.tip_ar,
            "down_angle": spec.down_angle,
            "up_angle": spec.up_angle,
            "primary_label_ar": spec.primary_label_ar,
            "calories_per_rep": spec.calories_per_rep,
            "bilateral": spec.bilateral,
            "guide_image": spec.guide_image,
            "guide_diagram": spec.guide_diagram,
            "guide_video": spec.guide_video,
            "form_points_ar": list(spec.form_points_ar),
        }
        for spec in EXERCISE_SPECS.values()
    ]


@dataclass
class TrackerSnapshot:
    exercise: str
    reps: int
    stage: str
    angle: float
    progress: float
    form_score: float
    avg_form_score: float
    feedback_ar: str
    calories: float
    highlight_triplet: tuple[int, int, int] = field(default_factory=lambda: (0, 0, 0))
    side: str = "left"
    angle_mode: str = "2d"
    left_angle: float | None = None
    right_angle: float | None = None
    asymmetry_deg: float = 0.0
    last_rep_duration_sec: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "exercise": self.exercise,
            "reps": self.reps,
            "stage": self.stage,
            "angle": round(self.angle, 1),
            "progress": round(self.progress, 1),
            "form_score": round(self.form_score, 1),
            "avg_form_score": round(self.avg_form_score, 1),
            "feedback_ar": self.feedback_ar,
            "calories": round(self.calories, 2),
            "side": self.side,
            "angle_mode": self.angle_mode,
            "left_angle": round(self.left_angle, 1) if self.left_angle is not None else None,
            "right_angle": round(self.right_angle, 1) if self.right_angle is not None else None,
            "asymmetry_deg": round(self.asymmetry_deg, 1),
            "last_rep_duration_sec": round(self.last_rep_duration_sec, 2),
        }


def _visibility(point: PointTuple) -> float:
    if len(point) >= 4:
        return float(point[3])
    if len(point) >= 3:
        return float(point[2])
    return 1.0


def _avg_visibility(landmarks: Sequence[PointTuple], triplet: tuple[int, int, int]) -> float:
    return sum(_visibility(landmarks[i]) for i in triplet) / 3.0


def _is_triplet_in_frame(landmarks_2d: Sequence[PointTuple], triplet: tuple[int, int, int], margin: float = 0.01) -> bool:
    for idx in triplet:
        x, y = float(landmarks_2d[idx][0]), float(landmarks_2d[idx][1])
        if x < margin or x > (1.0 - margin) or y < margin or y > (1.0 - margin):
            return False
    return True


def _pick_best_side(
    landmarks: Sequence[PointTuple],
    spec: ExerciseSpec,
    min_vis: float = 0.35,
) -> tuple[str, tuple[int, int, int]] | None:
    vis_l = _avg_visibility(landmarks, spec.left_triplet)
    vis_r = _avg_visibility(landmarks, spec.right_triplet)
    if max(vis_l, vis_r) < min_vis:
        return None
    if vis_l >= vis_r:
        return "left", spec.left_triplet
    return "right", spec.right_triplet


def _compute_progress(angle: float, up_angle: float, down_angle: float) -> float:
    span = up_angle - down_angle
    if span <= 1e-6:
        return 0.0
    ratio = (up_angle - angle) / span
    return max(0.0, min(100.0, ratio * 100.0))


def _joint_angle(a: PointTuple, b: PointTuple, c: PointTuple, use_3d: bool) -> float:
    return calculate_angle_3d(a, b, c) if use_3d else calculate_angle(a, b, c)


class ExerciseTracker:
    """Tracks repetitions, stage, 3D/2D angles, asymmetry, tempo, and real-time form feedback."""

    def __init__(
        self,
        exercise_key: str = "squat",
        smooth_alpha: float = 0.38,
        hold_frames: int = 2,
        prefer_3d: bool = True,
    ) -> None:
        if exercise_key not in EXERCISE_SPECS:
            raise ValueError(f"Unsupported exercise: {exercise_key}")
        if hold_frames < 1:
            raise ValueError("hold_frames must be >= 1")
        self.spec: ExerciseSpec = EXERCISE_SPECS[exercise_key]
        self.prefer_3d = bool(prefer_3d)
        self.hold_frames = int(hold_frames)
        spike_limit = 40.0 if smooth_alpha < 1.0 else None
        self.smoother = AngleSmoother(alpha=smooth_alpha, max_delta=spike_limit)
        self.left_smoother = AngleSmoother(alpha=smooth_alpha, max_delta=spike_limit)
        self.right_smoother = AngleSmoother(alpha=smooth_alpha, max_delta=spike_limit)

        self.reps: int = 0
        self.stage: str = "ready"  # "ready", "up", "down"
        self.last_angle: float = 0.0
        self.last_left_angle: float | None = None
        self.last_right_angle: float | None = None
        self.last_asymmetry_deg: float = 0.0
        self.last_progress: float = 0.0
        self.last_form_score: float = 100.0
        self.last_rep_duration_sec: float = 0.0
        self.angle_mode: str = "2d"
        self.form_scores: list[float] = []
        self.feedback_ar: str = "استعد داخل إطار الكاميرا"
        self.last_side: str = "left"
        self.last_triplet: tuple[int, int, int] = self.spec.left_triplet

        # Debounce & per-rep tracking
        self._up_streak: int = 0
        self._down_streak: int = 0
        self._rep_started_at: float | None = None
        self._rep_min_angle: float = 180.0
        self._rep_quality_samples: list[float] = []

    def set_exercise(self, exercise_key: str) -> None:
        if exercise_key not in EXERCISE_SPECS:
            raise ValueError(f"Unsupported exercise: {exercise_key}")
        self.spec = EXERCISE_SPECS[exercise_key]
        self.reset()

    def reset(self) -> None:
        self.smoother.reset()
        self.left_smoother.reset()
        self.right_smoother.reset()
        self.reps = 0
        self.stage = "ready"
        self.last_angle = 0.0
        self.last_left_angle = None
        self.last_right_angle = None
        self.last_asymmetry_deg = 0.0
        self.last_progress = 0.0
        self.last_form_score = 100.0
        self.last_rep_duration_sec = 0.0
        self.angle_mode = "2d"
        self.form_scores.clear()
        self.feedback_ar = "استعد داخل إطار الكاميرا"
        self.last_side = "left"
        self.last_triplet = self.spec.left_triplet
        self._up_streak = 0
        self._down_streak = 0
        self._rep_started_at = None
        self._rep_min_angle = 180.0
        self._rep_quality_samples.clear()

    def _evaluate_form(
        self,
        landmarks: Sequence[PointTuple],
        side: str,
        angle: float,
        use_3d: bool,
        asymmetry_deg: float,
    ) -> tuple[float, str]:
        """Return (score_0_100, feedback_ar) based on 3D/2D joint alignment."""
        key = self.spec.key
        score = 100.0
        msg = "أداء ممتاز! واصل بنفس الإيقاع"

        if side == "left":
            shoulder, hip, knee, ankle, elbow = (
                landmarks[LM_LEFT_SHOULDER],
                landmarks[LM_LEFT_HIP],
                landmarks[LM_LEFT_KNEE],
                landmarks[LM_LEFT_ANKLE],
                landmarks[LM_LEFT_ELBOW],
            )
        else:
            shoulder, hip, knee, ankle, elbow = (
                landmarks[LM_RIGHT_SHOULDER],
                landmarks[LM_RIGHT_HIP],
                landmarks[LM_RIGHT_KNEE],
                landmarks[LM_RIGHT_ANKLE],
                landmarks[LM_RIGHT_ELBOW],
            )

        if key == "squat":
            torso_angle = _joint_angle(shoulder, hip, knee, use_3d)
            if self.stage == "down" and angle > self.spec.down_angle + 12:
                score -= 22.0
                msg = "انزل أعمق قليلًا ليكتمل القرفصاء"
            elif torso_angle < 55.0:
                score -= 25.0
                msg = "حافظ على استقامة ظهرك وارفع صدرك"
            elif asymmetry_deg > self.spec.asymmetry_threshold_deg and self.stage == "down":
                score -= 16.0
                msg = "حافظ على توازن الركبتين — أحد الجانبين ينزل أكثر"
            elif self.stage == "down":
                msg = "عمق ممتاز! اصعد ببطء"

        elif key == "pushup":
            body_line = _joint_angle(shoulder, hip, ankle, use_3d)
            if body_line < 150.0:
                score -= 30.0
                msg = "اجعل جسمك مستقيمًا — لا ترخِ الورك"
            elif asymmetry_deg > self.spec.asymmetry_threshold_deg and self.stage == "down":
                score -= 15.0
                msg = "وزّع الضغط بالتساوي بين الذراعين"
            elif self.stage == "down":
                msg = "نزول رائع! ادفع للأعلى بثبات"

        elif key == "bicep_curl":
            shoulder_elbow_angle = _joint_angle(hip, shoulder, elbow, use_3d)
            if shoulder_elbow_angle > 38.0:
                score -= 25.0
                msg = "ثبّت مرفقك بجانب جذعك ولا تتأرجح"
            elif angle < self.spec.down_angle:
                msg = "انقباض ممتاز! أنزل الذراع بتحكم"

        elif key == "lunge":
            torso_angle = _joint_angle(shoulder, hip, knee, use_3d)
            if torso_angle < 65.0:
                score -= 22.0
                msg = "حافظ على استقامة الجذع أثناء اللانجز"
            elif self.stage == "down":
                msg = "توازن ممتاز! ارجع للأعلى بثبات"

        return max(40.0, min(100.0, score)), msg

    def update(
        self,
        landmarks: Sequence[PointTuple] | None,
        world_landmarks: Sequence[PointTuple] | None = None,
        timestamp: float | None = None,
    ) -> TrackerSnapshot:
        """Process one frame's 2D landmarks and optional 3D world landmarks."""
        if not landmarks or len(landmarks) < 29:
            self._up_streak = 0
            self._down_streak = 0
            self.feedback_ar = "لم يتم اكتشاف الجسم كاملًا — ابتعد قليلًا عن الكاميرا"
            return self.snapshot()

        use_3d = (
            self.prefer_3d
            and world_landmarks is not None
            and len(world_landmarks) >= 29
        )
        calc_landmarks: Sequence[PointTuple] = world_landmarks if use_3d and world_landmarks is not None else landmarks
        self.angle_mode = "3d" if use_3d else "2d"

        picked = _pick_best_side(calc_landmarks, self.spec)
        if picked is None:
            # Retry with 2D landmarks if 3D visibility is too low
            if use_3d:
                picked = _pick_best_side(landmarks, self.spec)
                if picked is not None:
                    use_3d = False
                    calc_landmarks = landmarks
                    self.angle_mode = "2d"
            if picked is None:
                self._up_streak = 0
                self._down_streak = 0
                self.feedback_ar = "المفاصل غير واضحة — حسّن الإضاءة أو زاوية التصوير"
                return self.snapshot()

        side, triplet = picked
        self.last_side = side
        self.last_triplet = triplet

        # Framing guard on 2D coordinates so clipped joints don't produce false reps
        if not _is_triplet_in_frame(landmarks, triplet):
            self._up_streak = 0
            self._down_streak = 0
            self.feedback_ar = "أجزاء من الجسم خارج الإطار — ابتعد خطوة عن الكاميرا"
            return self.snapshot()

        vis_l = _avg_visibility(calc_landmarks, self.spec.left_triplet)
        vis_r = _avg_visibility(calc_landmarks, self.spec.right_triplet)
        has_l = vis_l >= 0.35
        has_r = vis_r >= 0.35

        left_angle: float | None = None
        right_angle: float | None = None
        if has_l:
            raw_l = _joint_angle(
                calc_landmarks[self.spec.left_triplet[0]],
                calc_landmarks[self.spec.left_triplet[1]],
                calc_landmarks[self.spec.left_triplet[2]],
                use_3d,
            )
            left_angle = self.left_smoother.update(raw_l)
        if has_r:
            raw_r = _joint_angle(
                calc_landmarks[self.spec.right_triplet[0]],
                calc_landmarks[self.spec.right_triplet[1]],
                calc_landmarks[self.spec.right_triplet[2]],
                use_3d,
            )
            right_angle = self.right_smoother.update(raw_r)

        self.last_left_angle = left_angle
        self.last_right_angle = right_angle

        if has_l and has_r and left_angle is not None and right_angle is not None:
            asymmetry = abs(left_angle - right_angle)
        else:
            asymmetry = 0.0
        self.last_asymmetry_deg = asymmetry

        if self.spec.bilateral and has_l and has_r and left_angle is not None and right_angle is not None:
            raw_primary = (left_angle + right_angle) / 2.0
        else:
            raw_primary = _joint_angle(
                calc_landmarks[triplet[0]],
                calc_landmarks[triplet[1]],
                calc_landmarks[triplet[2]],
                use_3d,
            )
        angle = self.smoother.update(raw_primary)
        self.last_angle = angle
        self.last_progress = _compute_progress(angle, self.spec.up_angle, self.spec.down_angle)

        form_score, msg = self._evaluate_form(calc_landmarks, side, angle, use_3d, asymmetry)
        self.last_form_score = form_score
        self.feedback_ar = msg

        now = float(timestamp) if timestamp is not None else time.monotonic()

        # Debounced state machine transitions (prevents jitter false counts)
        if angle >= self.spec.up_angle:
            self._up_streak += 1
            self._down_streak = 0
            if self._up_streak >= self.hold_frames:
                if self.stage == "down":
                    rep_dur = (now - self._rep_started_at) if self._rep_started_at is not None else 0.0
                    self.last_rep_duration_sec = rep_dur
                    self.reps += 1
                    rep_score = (
                        sum(self._rep_quality_samples) / len(self._rep_quality_samples)
                        if self._rep_quality_samples
                        else form_score
                    )
                    if 0.0 < rep_dur < self.spec.min_rep_duration_sec:
                        rep_score = max(40.0, rep_score - 12.0)
                        self.feedback_ar = f"تكرار رقم {self.reps} سريع قليلًا — تحكّم بالسرعة أكثر"
                    else:
                        self.feedback_ar = f"أحسنت! اكتمل التكرار رقم {self.reps}"
                    self.form_scores.append(rep_score)
                    self._rep_quality_samples.clear()
                    self._rep_min_angle = 180.0
                    self._rep_started_at = None
                self.stage = "up"
        elif angle <= self.spec.down_angle:
            self._down_streak += 1
            self._up_streak = 0
            if self._down_streak >= self.hold_frames:
                if self.stage != "down" and self._rep_started_at is None:
                    self._rep_started_at = now
                self.stage = "down"
                self._rep_min_angle = min(self._rep_min_angle, angle)
                self._rep_quality_samples.append(form_score)
        else:
            self._up_streak = 0
            self._down_streak = 0
            if self.stage in ("up", "down"):
                if self.stage == "up" and self._rep_started_at is None and self.last_progress > 15.0:
                    self._rep_started_at = now
                self._rep_quality_samples.append(form_score)

        return self.snapshot()

    def snapshot(self) -> TrackerSnapshot:
        avg_form = (
            sum(self.form_scores) / len(self.form_scores)
            if self.form_scores
            else self.last_form_score
        )
        return TrackerSnapshot(
            exercise=self.spec.key,
            reps=self.reps,
            stage=self.stage,
            angle=self.last_angle,
            progress=self.last_progress,
            form_score=self.last_form_score,
            avg_form_score=avg_form,
            feedback_ar=self.feedback_ar,
            calories=self.reps * self.spec.calories_per_rep,
            highlight_triplet=self.last_triplet,
            side=self.last_side,
            angle_mode=self.angle_mode,
            left_angle=self.last_left_angle,
            right_angle=self.last_right_angle,
            asymmetry_deg=self.last_asymmetry_deg,
            last_rep_duration_sec=self.last_rep_duration_sec,
        )
