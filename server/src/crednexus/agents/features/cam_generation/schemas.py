"""Pydantic schemas for CAM Generation feature."""

from __future__ import annotations

from pydantic import BaseModel


class CamGenerationOutput(BaseModel):
    cam_id: str
    ai_recommendation: str
