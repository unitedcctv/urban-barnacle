"""Retry pending picker asset deletions: uv run python scripts/cleanup-colour-picker-assets.py."""

from app.services.colour_picker_state import run_cleanup

if __name__ == "__main__":
    run_cleanup()
