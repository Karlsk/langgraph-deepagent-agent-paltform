"""Dependency-free liveness response."""

from typing import Literal

from pydantic import BaseModel


class LivenessResponse(BaseModel):
    """The process can serve requests, independent of external services."""

    status: Literal["alive"] = "alive"
