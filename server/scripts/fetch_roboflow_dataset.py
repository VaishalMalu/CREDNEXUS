"""Fetch an Aadhaar / ID dataset from Roboflow Universe using ROBOFLOW_API_KEY."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def main() -> int:
    api_key = os.getenv("ROBOFLOW_API_KEY")
    if not api_key:
        print("Error: ROBOFLOW_API_KEY environment variable is not set.", file=sys.stderr)
        print("Get your free API key from https://app.roboflow.com/settings/api", file=sys.stderr)
        return 1

    workspace = os.getenv("ROBOFLOW_WORKSPACE", "aadhar-card")
    project_name = os.getenv("ROBOFLOW_PROJECT", "aadhar-card-detection")
    version = int(os.getenv("ROBOFLOW_VERSION", "1"))
    export_format = os.getenv("ROBOFLOW_FORMAT", "yolov8")
    out_dir = Path(os.getenv("ROBOFLOW_OUT_DIR", "./data/roboflow_aadhaar"))
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        from roboflow import Roboflow
    except ImportError:
        print("Error: roboflow package not installed. Run: pip install roboflow", file=sys.stderr)
        return 1

    rf = Roboflow(api_key=api_key)
    project = rf.workspace(workspace).project(project_name)
    dataset = project.version(version).download(export_format, location=str(out_dir))
    print(f"Downloaded dataset to: {dataset.location}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
