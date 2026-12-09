"""Project identity, scope and the four CCTV surveillance profiles."""
from __future__ import annotations

from src.profiles.catalog import (PROFILES, PROFILE_RULES, SEVERITIES,
                                  ZONE_TYPES, SceneProfile, ZoneTemplate,
                                  catalog_problems, get_profile, list_profiles,
                                  project_document)
from src.profiles.identity import (ANALYSIS_CHAIN, APPLICATION_PROFILES,
                                   DOMAIN, HONESTY, NON_GOALS, PROJECT_NAME,
                                   PROJECT_SUBTITLE, PROJECT_TITLE, PURPOSE,
                                   SCOPE_GUARDRAILS)

__all__ = [
    "ANALYSIS_CHAIN", "APPLICATION_PROFILES", "DOMAIN", "HONESTY", "NON_GOALS",
    "PROFILES", "PROFILE_RULES", "PROJECT_NAME", "PROJECT_SUBTITLE",
    "PROJECT_TITLE", "PURPOSE", "SCOPE_GUARDRAILS", "SEVERITIES",
    "SceneProfile", "ZONE_TYPES", "ZoneTemplate", "catalog_problems",
    "get_profile", "list_profiles", "project_document",
]
