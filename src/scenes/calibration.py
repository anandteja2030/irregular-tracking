"""Per-camera calibration: start, warm-up, sufficiency, completion, reset.

Calibration is measured for one camera profile. It is never copied from
another camera automatically, and a reset keeps every earlier version in the
history instead of deleting it.

The sufficiency score is the weakest of three ratios (movement samples,
distinct tracks, observed seconds). A scene whose calibration is not
sufficient gets a gate that stops strong conclusions: the pipeline reports at
most `Suspicious`, never `Irregular`, and every affected observation carries
the calibration state.
"""
from __future__ import annotations

import math

import numpy as np

from src.analysis.features import _octant
from src.scenes import store
from src.scenes.model import (DEFAULT_WARMUP, SCENE_TYPES, SceneProfile,
                              apply_measurements, now_iso)

OCTANT_CENTRES = {"E": 0.0, "NE": 45.0, "N": 90.0, "NW": 135.0,
                  "W": 180.0, "SW": 225.0, "S": 270.0, "SE": 315.0}
MAX_STORED_SAMPLES = 20_000
GATE_LEVEL = "Suspicious"


class CalibrationError(Exception):
    """A calibration request that cannot be honoured, with an API code."""

    def __init__(self, message: str, *, code: str = "calibration_error",
                 status_code: int = 409):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def _finite(value) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _profile(profile_id: str) -> SceneProfile:
    profile = store.get_profile(profile_id)
    if profile is None:
        raise CalibrationError(f"No scene profile with id {profile_id!r}.",
                               code="scene_not_found", status_code=404)
    return profile


def _requirements(profile: SceneProfile, overrides: dict | None) -> dict:
    base = {**DEFAULT_WARMUP, **(profile.calibration or {})}
    out = {}
    for key in ("warmup_seconds", "min_samples", "min_tracks"):
        value = _finite((overrides or {}).get(key, base.get(key)))
        minimum = 1 if key != "warmup_seconds" else 0.5
        if value is None or value < minimum:
            raise CalibrationError(
                f"calibration.{key} must be at least {minimum}.",
                code="invalid_calibration_requirement", status_code=422)
        out[key] = value
    return out


# ------------------------------------------------------------------- measure
def _speed_block(record: dict) -> dict:
    if record.get("speed"):
        return dict(record["speed"])
    speeds = [float(v) for v in record.get("speeds", []) if _finite(v)
              is not None]
    if not speeds:
        return {"samples": 0, "p10": None, "p50": None, "p90": None,
                "mean": None, "std": None}
    values = np.asarray(speeds, dtype=float)
    return {
        "samples": int(values.size),
        "p10": round(float(np.percentile(values, 10)), 2),
        "p50": round(float(np.percentile(values, 50)), 2),
        "p90": round(float(np.percentile(values, 90)), 2),
        "mean": round(float(np.mean(values)), 2),
        "std": round(float(np.std(values)), 2),
    }


def _direction_hist(record: dict) -> dict:
    if record.get("direction_hist"):
        return {str(k): round(float(v), 4)
                for k, v in record["direction_hist"].items()}
    counts: dict[str, int] = {}
    for value in record.get("directions", []):
        angle = _finite(value)
        if angle is None:
            continue
        label = _octant(angle)
        counts[label] = counts.get(label, 0) + 1
    total = sum(counts.values())
    return ({k: round(v / total, 4) for k, v in sorted(counts.items())}
            if total else {})


def _normal_directions(record: dict) -> list[float]:
    hist = _direction_hist(record)
    if not hist:
        return []
    ranked = sorted(hist.items(), key=lambda kv: -kv[1])
    chosen = [label for label, share in ranked
              if share >= 0.20 and label in OCTANT_CENTRES][:2]
    return [OCTANT_CENTRES[label] for label in chosen]


def sufficiency(record: dict) -> dict:
    """How sufficient this calibration is, with every input visible."""
    req = {**DEFAULT_WARMUP, **(record.get("requirements") or {})}
    samples = int(record.get("n_samples") or
                  len(record.get("speeds") or []))
    tracks = int(record.get("n_tracks") or
                 len(record.get("track_ids") or []))
    seconds = float(record.get("observed_seconds") or 0.0)
    ratios = {
        "samples": min(1.0, samples / max(req["min_samples"], 1e-9)),
        "tracks": min(1.0, tracks / max(req["min_tracks"], 1e-9)),
        "observed_seconds": min(1.0, seconds / max(req["warmup_seconds"], 1e-9)),
    }
    score = round(min(ratios.values()), 4)
    return {
        "score": score,
        "label": ("sufficient" if score >= 1.0
                  else "partial" if score > 0 else "insufficient"),
        "samples": samples, "tracks": tracks,
        "observed_seconds": round(seconds, 2),
        "required": {
            "min_samples": req["min_samples"],
            "min_tracks": req["min_tracks"],
            "warmup_seconds": req["warmup_seconds"],
        },
        "met": {key: value >= 1.0 for key, value in ratios.items()},
        "ratios": {key: round(value, 4) for key, value in ratios.items()},
    }


def _sync_profile(profile: SceneProfile, record: dict) -> SceneProfile:
    """Write measured normal behaviour and the calibration state to the profile."""
    speed = _speed_block(record)
    directions = _normal_directions(record)
    apply_measurements(
        profile,
        speeds={**speed, "source": ("session_snapshot"
                                    if record.get("derived_from_session")
                                    else "run_calibration")},
        directions=({"normal_directions": directions,
                     "source": ("session_snapshot"
                                if record.get("derived_from_session")
                                else "run_calibration")}
                    if directions else None))
    profile.calibration = {
        **{k: v for k, v in (profile.calibration or {}).items()
           if k not in ("status", "version", "started_ts", "completed_ts")},
        "status": record["status"],
        "version": int(record["version"]),
        "started_ts": record.get("started_ts"),
        "completed_ts": record.get("completed_ts"),
    }
    return store.save_profile(profile)


def _public(record: dict, *, include_samples: bool = False) -> dict:
    payload = {
        "profile_id": record["profile_id"],
        "camera_id": record["camera_id"],
        "version": int(record["version"]),
        "status": record["status"],
        "started_ts": record.get("started_ts"),
        "completed_ts": record.get("completed_ts"),
        "reset_ts": record.get("reset_ts"),
        "reset_reason": record.get("reset_reason"),
        "source": record.get("source"),
        "source_session": record.get("source_session"),
        "derived_from_session": bool(record.get("derived_from_session")),
        "requirements": record.get("requirements"),
        "sufficiency": sufficiency(record),
        "speed": _speed_block(record),
        "direction_hist": _direction_hist(record),
        "normal_directions": _normal_directions(record),
        "n_samples": int(record.get("n_samples") or
                         len(record.get("speeds") or [])),
        "n_tracks": int(record.get("n_tracks") or
                        len(record.get("track_ids") or [])),
        "observed_seconds": round(float(record.get("observed_seconds") or 0),
                                  2),
        "notes": list(record.get("notes") or []),
    }
    if include_samples:
        payload["samples"] = {
            "speeds": list(record.get("speeds") or [])[:500],
            "directions": list(record.get("directions") or [])[:500],
            "track_ids": list(record.get("track_ids") or [])[:200],
        }
    return payload


# ------------------------------------------------------------------- actions
def start(profile_id: str, *, warmup_seconds: float | None = None,
          min_samples: int | None = None, min_tracks: int | None = None,
          note: str | None = None) -> dict:
    """Start a new calibration version for this camera."""
    profile = _profile(profile_id)
    overrides = {k: v for k, v in {
        "warmup_seconds": warmup_seconds, "min_samples": min_samples,
        "min_tracks": min_tracks}.items() if v is not None}
    requirements = _requirements(profile, overrides)
    # A warm-up that was never completed is superseded, not silently reused.
    for old in store.calibration_history(profile_id):
        if old.get("status") in ("warming_up",):
            old["status"] = "superseded"
            store.save_calibration(old)
    version = store.next_version(profile_id)
    record = {
        "profile_id": profile_id, "camera_id": profile.camera_id,
        "version": version, "status": "warming_up",
        "started_ts": now_iso(), "completed_ts": None,
        "requirements": requirements,
        "source": "live_samples",
        "speeds": [], "directions": [], "track_ids": [],
        "observed_seconds": 0.0,
        "n_samples": 0, "n_tracks": 0,
        "notes": [note] if note else [],
        "created_ts": now_iso(),
    }
    store.save_calibration(record)
    profile.calibration = {**profile.calibration, "status": "warming_up",
                           "version": version,
                           "started_ts": record["started_ts"],
                           "completed_ts": None}
    store.save_profile(profile)
    return {
        "profile_id": profile_id, "camera_id": profile.camera_id,
        "calibration": _public(record),
        "gate": gate(profile_id),
    }


def add_samples(profile_id: str, samples: list[dict], *,
                observed_seconds: float | None = None,
                track_ids: list[str] | None = None) -> dict:
    """Add measured movement samples to the running warm-up."""
    _profile(profile_id)
    record = store.active_calibration(profile_id)
    if record is None or record.get("status") == "reset":
        raise CalibrationError(
            "Calibration has not been started for this camera. Start a "
            "warm-up before adding samples.",
            code="calibration_not_started", status_code=409)
    if record.get("status") != "warming_up":
        raise CalibrationError(
            f"Calibration is {record.get('status')}; start a new warm-up to "
            "measure this camera again.",
            code="calibration_not_warming_up", status_code=409)
    if not samples and observed_seconds is None and not track_ids:
        raise CalibrationError("No samples were supplied.",
                               code="no_samples", status_code=422)

    speeds: list[float] = list(record.get("speeds") or [])
    directions: list[float] = list(record.get("directions") or [])
    for index, sample in enumerate(samples):
        speed = _finite(sample.get("speed_px_s"))
        direction = sample.get("direction_deg")
        if speed is None or speed < 0:
            raise CalibrationError(
                f"sample {index}: speed_px_s must be a non-negative number.",
                code="invalid_calibration_sample", status_code=422)
        if speed > 0 and len(speeds) < MAX_STORED_SAMPLES:
            speeds.append(round(speed, 3))
        if direction is not None:
            angle = _finite(direction)
            if angle is None or not (0.0 <= angle < 360.0):
                raise CalibrationError(
                    f"sample {index}: direction_deg must be 0..360.",
                    code="invalid_calibration_sample", status_code=422)
            if len(directions) < MAX_STORED_SAMPLES:
                directions.append(round(angle, 2))

    track_set = {str(t) for t in (record.get("track_ids") or [])}
    for value in (track_ids or []):
        if len(track_set) >= 500:
            break
        track_set.add(str(value))
    for sample in samples:
        value = sample.get("track_id")
        if value is not None and len(track_set) < 500:
            track_set.add(str(value))

    record["speeds"] = speeds
    record["directions"] = directions
    record["track_ids"] = sorted(track_set)
    record["n_samples"] = len(speeds)
    record["n_tracks"] = len(track_set)
    record["observed_seconds"] = round(
        float(record.get("observed_seconds") or 0.0)
        + max(0.0, float(observed_seconds or 0.0)), 3)
    record["speed"] = None          # recompute from the samples
    state = sufficiency(record)
    if state["score"] >= 1.0 and record["status"] == "warming_up":
        record["status"] = "calibrated"
        record["completed_ts"] = now_iso()
        record["notes"] = list(record.get("notes") or []) + [
            f"Calibration completed from {state['samples']} samples over "
            f"{state['tracks']} tracks."]
        store.save_calibration(record)
        _sync_profile(_profile(profile_id), record)
    else:
        store.save_calibration(record)
    return {"calibration": _public(record, include_samples=True),
            "gate": gate(profile_id)}


def complete(profile_id: str) -> dict:
    """Close the warm-up; refuse while the evidence is insufficient."""
    profile = _profile(profile_id)
    record = store.active_calibration(profile_id)
    if record is None:
        raise CalibrationError("Calibration has not been started.",
                               code="calibration_not_started")
    state = sufficiency(record)
    if state["score"] < 1.0:
        raise CalibrationError(
            "Calibration is not sufficient yet: "
            f"{state['samples']}/{state['required']['min_samples']} samples, "
            f"{state['tracks']}/{state['required']['min_tracks']} tracks, "
            f"{state['observed_seconds']}/"
            f"{state['required']['warmup_seconds']} s. Add more measured "
            "movement or lower the requirement deliberately.",
            code="insufficient_calibration", status_code=409)
    if record["status"] == "calibrated":
        return {"calibration": _public(record), "gate": gate(profile_id),
                "already_complete": True}
    record["status"] = "calibrated"
    record["completed_ts"] = record.get("completed_ts") or now_iso()
    store.save_calibration(record)
    _sync_profile(profile, record)
    return {"calibration": _public(record), "gate": gate(profile_id),
            "already_complete": False}


def reset(profile_id: str, reason: str = "") -> dict:
    """Reset the camera's calibration; earlier versions stay in history."""
    profile = _profile(profile_id)
    record = store.active_calibration(profile_id)
    if record is None:
        raise CalibrationError("There is no calibration to reset.",
                               code="nothing_to_reset", status_code=409)
    if record.get("status") == "reset":
        raise CalibrationError("The latest calibration is already reset.",
                               code="nothing_to_reset", status_code=409)
    record["status"] = "reset"
    record["reset_ts"] = now_iso()
    record["reset_reason"] = reason or "operator reset"
    store.save_calibration(record)
    profile.calibration = {**profile.calibration, "status": "not_started",
                           "version": int(record["version"]),
                           "completed_ts": None,
                           "started_ts": None}
    store.save_profile(profile)
    return {"calibration": _public(record), "gate": gate(profile_id)}


def import_session_calibration(profile_id: str, session_id: str, *,
                               confirm_camera: bool = False,
                               note: str | None = None) -> dict:
    """Explicitly adopt a stored session's calibration for this camera.

    This is never automatic. The caller states that the session footage came
    from this camera, and the source session is recorded in the history.
    """
    profile = _profile(profile_id)
    if not confirm_camera:
        raise CalibrationError(
            "Confirm that this session was recorded by this camera. "
            "Calibration is never transferred between cameras automatically.",
            code="camera_confirmation_required", status_code=422)
    from src.api import repository as repo
    snapshot, problem = repo.read_calibration_snapshot(session_id)
    if snapshot is None:
        raise CalibrationError(
            problem or f"Session {session_id!r} has no usable calibration "
            "snapshot.", code="calibration_unavailable", status_code=404)
    recorded = snapshot.get("calibration") or {}
    requirements = _requirements(profile, None)
    speeds = {
        "samples": int(recorded.get("n_samples") or 0),
        "p10": _finite(recorded.get("speed_p10")),
        "p50": _finite(recorded.get("speed_p50")),
        "p90": _finite(recorded.get("speed_p90")),
        "mean": _finite(recorded.get("speed_mean")),
        "std": _finite(recorded.get("speed_std")),
    }
    if any(speeds[k] is None for k in ("p10", "p50", "p90")):
        raise CalibrationError(
            "The session snapshot has no usable speed distribution.",
            code="calibration_unavailable", status_code=422)
    version = store.next_version(profile_id)
    record = {
        "profile_id": profile_id, "camera_id": profile.camera_id,
        "version": version, "status": "warming_up",
        "started_ts": snapshot.get("captured_ts") or now_iso(),
        "completed_ts": None,
        "requirements": requirements,
        "source": f"session:{session_id}",
        "source_session": session_id,
        "derived_from_session": True,
        "speed": speeds,
        "direction_hist": {str(k): float(v) for k, v in
                           (recorded.get("direction_hist") or {}).items()},
        "speeds": [], "directions": [], "track_ids": [],
        "n_samples": speeds["samples"],
        "n_tracks": int(recorded.get("n_tracks") or 0),
        "observed_seconds": float(recorded.get("observed_seconds") or 0.0),
        "notes": [note] if note else [],
        "created_ts": now_iso(),
    }
    state = sufficiency(record)
    if state["score"] >= 1.0 and bool(recorded.get("ready")):
        record["status"] = "calibrated"
        record["completed_ts"] = now_iso()
    else:
        record["notes"] = record["notes"] + [
            "Imported from a session snapshot; the stored evidence does not "
            "meet this camera's sufficiency requirement."]
    store.save_calibration(record)
    _sync_profile(profile, record)
    return {"calibration": _public(record), "gate": gate(profile_id),
            "source_session": session_id}


# -------------------------------------------------------------------- queries
def gate(profile_id: str) -> dict:
    """May this camera's results carry strong conclusions right now?"""
    record = store.active_calibration(profile_id)
    if record is None:
        return {"profile_id": profile_id, "allowed": False,
                "status": "not_started", "version": None,
                "camera_id": None, "max_level": GATE_LEVEL,
                "note": "No calibration exists for this camera; anomaly "
                        "conclusions are provisional."}
    state = sufficiency(record)
    allowed = (record.get("status") == "calibrated"
               and state["score"] >= 1.0)
    note = None
    if not allowed:
        note = (f"Calibration is {record.get('status')} "
                f"({state['label']}, score {state['score']:.2f}); "
                "Irregular conclusions are withheld until this camera is "
                "calibrated.")
    return {
        "profile_id": profile_id, "camera_id": record.get("camera_id"),
        "allowed": bool(allowed), "status": record.get("status"),
        "version": int(record["version"]),
        "max_level": None if allowed else GATE_LEVEL,
        "sufficiency": state, "note": note,
    }


def current_calibration(profile_id: str) -> dict | None:
    record = store.active_calibration(profile_id)
    return _public(record) if record else None


def history(profile_id: str) -> list[dict]:
    return [_public(record) for record in store.calibration_history(profile_id)]


def status_payload(profile_id: str) -> dict:
    profile = store.get_profile(profile_id)
    if profile is None:
        raise CalibrationError(f"No scene profile with id {profile_id!r}.",
                               code="scene_not_found", status_code=404)
    record = store.active_calibration(profile_id)
    return {
        "profile_id": profile_id,
        "camera": {"camera_id": profile.camera_id,
                   "label": profile.camera_label,
                   "location": profile.location},
        "scene_type": profile.scene_type,
        "calibration": _public(record) if record else None,
        "gate": gate(profile_id),
        "history": [{"version": item["version"], "status": item["status"],
                     "started_ts": item["started_ts"],
                     "completed_ts": item["completed_ts"],
                     "reset_ts": item["reset_ts"],
                     "n_samples": item["n_samples"],
                     "n_tracks": item["n_tracks"],
                     "sufficiency": item["sufficiency"]["score"],
                     "source": item["source"]}
                    for item in history(profile_id)],
        "scene_types": list(SCENE_TYPES),
    }
