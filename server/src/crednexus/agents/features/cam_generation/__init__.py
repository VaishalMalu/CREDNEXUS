"""CAM Generation feature package exports."""

from crednexus.agents.features.cam_generation.agent import CamGenerationAgent
from crednexus.agents.features.cam_generation.prompts import (
    CAM_AGENT_INSTRUCTIONS,
    CAM_AGENT_NAME,
    CAM_AGENT_ROLE,
    CAM_SYSTEM_PROMPT,
)
from crednexus.agents.features.cam_generation.schemas import CamGenerationOutput
from crednexus.agents.features.cam_generation.tools import CamGenerationToolkit

__all__ = [
    "CAM_AGENT_INSTRUCTIONS",
    "CAM_AGENT_NAME",
    "CAM_AGENT_ROLE",
    "CAM_SYSTEM_PROMPT",
    "CamGenerationAgent",
    "CamGenerationOutput",
    "CamGenerationToolkit",
]
