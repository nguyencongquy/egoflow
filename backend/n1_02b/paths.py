"""Resolve data and optional Vite output for a source checkout."""

from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
IN_CHECKOUT = BACKEND_DIR.name == "backend" and (BACKEND_DIR / "pyproject.toml").is_file()
PROJECT_ROOT = BACKEND_DIR.parent if IN_CHECKOUT else BACKEND_DIR
DEFAULT_WEB_DIR = PROJECT_ROOT / "frontend" / "dist" if IN_CHECKOUT else None
