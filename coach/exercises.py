"""Exercise specs and state-machine rep counters for Squat, Push-up, Bicep Curl, and Lunges."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .angles import AngleSmoother, calculate_angle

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


EXERCISE_SPECS: dict[str, ExerciseSpec] = {
    "squat": ExerciseSpec(
        key="squat",
        name_ar="القرفصاء (Squat)",
        name_en="Squat",
        description_ar="يقيس زاوية الركبة مع فحص استقامة الظهر والورك.",
        tip_ar="قف بزاوية جانبية أو نصف جانبية بحيث يظهر الورك والركبة والكاحل.",
        down_angle=95.0,
        up_angle=160.0,
        primary_label_ar="زاوية الركبة",
        left_triplet=(LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE),
        right_triplet=(LM_RIGHT_HIP, LM_RIGHT_KNEE, LM_RIGHT_ANKLE),
        calories_per_rep=0.32,
    ),
    "pushup": ExerciseSpec(
        key="pushup",
        name_ar="الضغط (Push-up)",
        name_en="Push-up",
        description_ar="يقيس زاوية المرفق مع فحص استقامة الجسم (الكتف - الورك - الكاحل).",
        tip_ar="ضع الكاميرا بجانب الجسم لمتابعة المرفق والظهر بشكل أوضح.",
        down_angle=90.0,
        up_angle=160.0,
        primary_label_ar="زاوية المرفق",
        left_triplet=(LM_LEFT_SHOULDER, LM_LEFT_ELBOW, LM_LEFT_WRIST),
        right_triplet=(LM_RIGHT_SHOULDER, LM_RIGHT_ELBOW, LM_RIGHT_WRIST),
        calories_per_rep=0.29,
    ),
    "bicep_curl": ExerciseSpec(
        key="bicep_curl",
        name_ar="عضلة الباي (Bicep Curl)",
        name_en="Bicep Curl",
        description_ar="يقيس زاوية انثناء المرفق مع متابعة ثبات الكتف والجذع.",
        tip_ar="قف أمام الكاميرا أو بزاوية 45 درجة مع إبقاء المرفق قريبًا من الجسم.",
        down_angle=50.0,
        up_angle=155.0,
        primary_label_ar="زاوية المرفق",
        left_triplet=(LM_LEFT_SHOULDER, LM_LEFT_ELBOW, LM_LEFT_WRIST),
        right_triplet=(LM_RIGHT_SHOULDER, LM_RIGHT_ELBOW, LM_RIGHT_WRIST),
        calories_per_rep=0.14,
    ),
    "lunge": ExerciseSpec(
        key="lunge",
        name_ar="اللانجز (Lunges)",
        name_en="Lunges",
        description_ar="يقيس زاوية الركبة الأمامية مع تنبيه لحفظ توازن الجذع.",
        tip_ar="تأكد من ظهور كامل الجسم من الكتفين حتى الكاحلين على الكاميرا.",
        down_angle=98.0,
        up_angle=160.0,
        primary_label_ar="زاوية الركبة",
        left_triplet=(LM_LEFT_HIP, LM_LEFT_KNEE, LM_LEFT_ANKLE),
        right_triplet=(LM_RIGHT_HIP, LM_RIGHT_KNEE, LM_RIGHT_ANKLE),
        calories_per_rep=0.30,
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
        }


def _avg_visibility(landmarks: list[tuple[float, float, float]], triplet: tuple[int, int, int]) -> float:
    return sum(landmarks[i][2] for i in triplet) / 3.0


def _pick_best_side(
    landmarks: list[tuple[float, float, float]],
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


class ExerciseTracker:
    """Tracks repetitions, stage, angle, and real-time form feedback for one exercise."""

    def __init__(self, exercise_key: str = "squat", smooth_alpha: float = 0.38) -> None:
        if exercise_key not in EXERCISE_SPECS:
            raise ValueError(f"Unsupported exercise: {exercise_key}")
        self.spec: ExerciseSpec = EXERCISE_SPECS[exercise_key]
        self.smoother = AngleSmoother(alpha=smooth_alpha)
        self.reps: int = 0
        self.stage: str = "ready"  # "ready", "up", "down"
        self.last_angle: float = 0.0
        self.last_progress: float = 0.0
        self.last_form_score: float = 100.0
        self.form_scores: list[float] = []
        self.feedback_ar: str = "استعد داخل إطار الكاميرا"
        self.last_side: str = "left"
        self.last_triplet: tuple[int, int, int] = self.spec.left_triplet
        # Per-rep form tracking
        self._rep_min_angle: float = 180.0
        self._rep_quality_samples: list[float] = []

    def set_exercise(self, exercise_key: str) -> None:
        if exercise_key not in EXERCISE_SPECS:
            raise ValueError(f"Unsupported exercise: {exercise_key}")
        self.spec = EXERCISE_SPECS[exercise_key]
        self.reset()

    def reset(self) -> None:
        self.smoother.reset()
        self.reps = 0
        self.stage = "ready"
        self.last_angle = 0.0
        self.last_progress = 0.0
        self.last_form_score = 100.0
        self.form_scores.clear()
        self.feedback_ar = "استعد داخل إطار الكاميرا"
        self._rep_min_angle = 180.0
        self._rep_quality_samples.clear()

    def _evaluate_form(
        self,
        landmarks: list[tuple[float, float, float]],
        side: str,
        angle: float,
    ) -> tuple[float, str]:
        """Return (score_0_100, feedback_ar) based on joint alignment."""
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
            torso_angle = calculate_angle(shoulder, hip, knee)
            if self.stage == "down" and angle > self.spec.down_angle + 12:
                score -= 22.0
                msg = "انزل أعمق قليلًا ليكتمل القرفصاء"
            elif torso_angle < 55.0:
                score -= 25.0
                msg = "حافظ على استقامة ظهرك وارفع صدرك"
            elif self.stage == "down":
                msg = "عمق ممتاز! اصعد ببطء"

        elif key == "pushup":
            body_line = calculate_angle(shoulder, hip, ankle)
            if body_line < 150.0:
                score -= 30.0
                msg = "اجعل جسمك مستقيمًا — لا ترخِ الورك"
            elif self.stage == "down":
                msg = "نزول رائع! ادفع للأعلى بثبات"

        elif key == "bicep_curl":
            # Check elbow stays close to torso horizontally
            shoulder_elbow_angle = calculate_angle(hip, shoulder, elbow)
            if shoulder_elbow_angle > 38.0:
                score -= 25.0
                msg = "ثبّت مرفقك بجانب جذعك ولا تتأرجح"
            elif angle < self.spec.down_angle:
                msg = "انقباض ممتاز! أنزل الذراع بتحكم"

        elif key == "lunge":
            torso_angle = calculate_angle(shoulder, hip, knee)
            if torso_angle < 65.0:
                score -= 22.0
                msg = "حافظ على استقامة الجذع أثناء اللانجز"
            elif self.stage == "down":
                msg = "توازن ممتاز! ارجع للأعلى بثبات"

        return max(40.0, min(100.0, score)), msg

    def update(self, landmarks: list[tuple[float, float, float]] | None) -> TrackerSnapshot:
        """Process a single frame's 33 normalized landmarks [(x, y, visibility), ...]."""
        if not landmarks or len(landmarks) < 29:
            self.feedback_ar = "لم يتم اكتشاف الجسم كاملًا — ابتعد قليلًا عن الكاميرا"
            return self.snapshot()

        picked = _pick_best_side(landmarks, self.spec)
        if picked is None:
            self.feedback_ar = "المفاصل غير واضحة — حسّن الإضاءة أو زاوية التصوير"
            return self.snapshot()

        side, triplet = picked
        self.last_side = side
        self.last_triplet = triplet

        raw_angle = calculate_angle(landmarks[triplet[0]], landmarks[triplet[1]], landmarks[triplet[2]])
        angle = self.smoother.update(raw_angle)
        self.last_angle = angle
        self.last_progress = _compute_progress(angle, self.spec.up_angle, self.spec.down_angle)

        form_score, msg = self._evaluate_form(landmarks, side, angle)
        self.last_form_score = form_score
        self.feedback_ar = msg

        # State machine transitions
        if angle >= self.spec.up_angle:
            if self.stage == "down":
                self.reps += 1
                rep_score = (
                    sum(self._rep_quality_samples) / len(self._rep_quality_samples)
                    if self._rep_quality_samples
                    else form_score
                )
                self.form_scores.append(rep_score)
                self.feedback_ar = f"أحسنت! اكتمل التكرار رقم {self.reps}"
                self._rep_quality_samples.clear()
                self._rep_min_angle = 180.0
            self.stage = "up"
        elif angle <= self.spec.down_angle:
            self.stage = "down"
            self._rep_min_angle = min(self._rep_min_angle, angle)
            self._rep_quality_samples.append(form_score)
        elif self.stage in ("up", "down"):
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
        )
