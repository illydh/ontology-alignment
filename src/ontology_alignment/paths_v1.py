"""Versioned run locations shared by alignment and benchmark commands."""

from datetime import datetime
from pathlib import Path
import re
from zoneinfo import ZoneInfo

PIPELINE_VERSION = "v1"
MODEL_CACHE = Path.home() / ".cache/ontology-alignment/models"
OUTPUT_ROOT = Path("outputs/runs")
RUN_TIMEZONE = ZoneInfo("America/Los_Angeles")


def create_run_directory(root=OUTPUT_ROOT, label="alignment", now=None):
    now = (now or datetime.now(RUN_TIMEZONE)).astimezone(RUN_TIMEZONE)
    label = re.sub(r"[^a-zA-Z0-9_-]+", "-", label).strip("-") or "alignment"
    path = Path(root) / now.strftime("%Y-%m-%d") / f"{now:%H%M%S-%f}-{PIPELINE_VERSION}-{label}"
    path.mkdir(parents=True, exist_ok=False)
    return path
