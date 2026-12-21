"""Test-wide defaults.

The historical suite exercises the analysis API without accounts. Stage 11
adds authentication that is ON by default; these tests explicitly select the
documented open mode so they keep testing the same behaviour. Authentication
tests set ``NEURAL_AUTH_MODE=on`` themselves and use real accounts.
"""
from __future__ import annotations

import os

os.environ.setdefault("NEURAL_AUTH_MODE", "off")
