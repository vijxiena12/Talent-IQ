import threading
import time
from typing import Optional

from monitoring_system.logic.rules import BehaviorEngine

# Shared stateless/ML detector instances (thread-safe lazy loaded)
_model_lock = threading.Lock()
yolo = None
face_monitor = None
pose_analyzer = None

# Per-session isolated proctoring state with TTL cleanup
_session_lock = threading.Lock()
_session_states: dict[str, dict] = {}
SESSION_TTL_SECONDS = 4 * 3600  # 4 hours


def _cleanup_expired_sessions(now: float) -> None:
    expired = [
        sid
        for sid, entry in _session_states.items()
        if now - entry["last_access"] > SESSION_TTL_SECONDS
    ]
    for sid in expired:
        _session_states.pop(sid, None)


def get_session_behavior_engine(session_id: Optional[str] = None) -> BehaviorEngine:
    """Return an isolated BehaviorEngine instance scoped to session_id."""
    if not session_id:
        return BehaviorEngine()

    now = time.time()
    with _session_lock:
        _cleanup_expired_sessions(now)
        entry = _session_states.get(session_id)
        if entry is None:
            entry = {
                "engine": BehaviorEngine(),
                "lock": threading.Lock(),
                "last_access": now,
            }
            _session_states[session_id] = entry
        else:
            entry["last_access"] = now
        return entry["engine"]


def get_session_proctor_lock(session_id: Optional[str]) -> threading.Lock:
    if not session_id:
        return threading.Lock()
    get_session_behavior_engine(session_id)
    with _session_lock:
        return _session_states[session_id]["lock"]


def cleanup_session_proctoring(session_id: str) -> None:
    with _session_lock:
        _session_states.pop(session_id, None)


def get_detectors(session_id: Optional[str] = None):
    global yolo, face_monitor, pose_analyzer
    if yolo is None:
        with _model_lock:
            if yolo is None:
                from monitoring_system.detection.yolo import YOLODetector
                from monitoring_system.detection.mediapipe_utils import FaceMonitor
                from monitoring_system.detection.pose_analyzer import PoseAnalyzer

                yolo = YOLODetector()
                face_monitor = FaceMonitor()
                pose_analyzer = PoseAnalyzer()
    rules = get_session_behavior_engine(session_id)
    return yolo, face_monitor, pose_analyzer, rules
