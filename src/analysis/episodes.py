"""Episode grouping for elevated observations.

A long loitering event is one episode, not one alert per frame. Consecutive
elevated observations on the same track, separated by no more than
`gap_frames`, share an episode id. The id is persisted on the event row, so
the API can group and deduplicate without a second alert engine.
"""
from __future__ import annotations


class EpisodeGrouper:
    def __init__(self, gap_frames: int = 45):
        self.gap_frames = max(1, int(gap_frames))
        self._last: dict[int, tuple[int, str]] = {}
        self._count = 0

    def assign(self, track_id: int, frame_idx: int, level: str) -> str | None:
        if level == "Normal":
            return None
        previous = self._last.get(track_id)
        if previous is not None and frame_idx - previous[0] <= self.gap_frames:
            episode_id = previous[1]
        else:
            self._count += 1
            episode_id = f"EP{self._count:04d}"
        self._last[track_id] = (int(frame_idx), episode_id)
        return episode_id
