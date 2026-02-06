"""Utility functions."""


def ensure_dir(path):
    """Ensure a directory exists."""
    from pathlib import Path
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p
