"""AI Fitness Coach core package."""

from .angles import AngleSmoother, calculate_angle
from .exercises import EXERCISE_SPECS, ExerciseTracker, list_exercise_specs
from .session_store import SessionStore

__all__ = [
    "AngleSmoother",
    "EXERCISE_SPECS",
    "ExerciseTracker",
    "SessionStore",
    "calculate_angle",
    "list_exercise_specs",
]
