"""AI Fitness Coach core package."""

from .angles import AngleSmoother, calculate_angle, calculate_angle_3d
from .exercises import EXERCISE_SPECS, ExerciseTracker, list_exercise_specs
from .session_store import SessionStore

__all__ = [
    "AngleSmoother",
    "EXERCISE_SPECS",
    "ExerciseTracker",
    "SessionStore",
    "calculate_angle",
    "calculate_angle_3d",
    "list_exercise_specs",
]
