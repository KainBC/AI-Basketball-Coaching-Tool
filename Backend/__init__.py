"""Backend package init.

Load ``Backend/.env`` into the process environment as early as possible — this
module runs before any submodule (``api``/``worker``/``src``) is imported, so
config reads in ``auth``, ``r2``, ``celery_app``, etc. see the values.

``load_dotenv`` does not override variables already set in the environment
(``override=False`` is the default), so shell exports and test-set vars still
win. It is a no-op when ``Backend/.env`` is absent (e.g. CI), and dotenv is
imported defensively so a missing dependency never breaks imports.
"""
from __future__ import annotations

import os

try:
    from dotenv import load_dotenv
except ImportError:  # dotenv is optional; skip loading if unavailable
    load_dotenv = None

if load_dotenv is not None:
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
