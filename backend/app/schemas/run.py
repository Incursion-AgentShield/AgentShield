import re
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

_ID = re.compile(r"^[A-Za-z0-9_\-]+$")


class RunRequest(BaseModel):
    task: str = Field(min_length=1, max_length=2000)
    shield: bool = True
    inbox: Optional[List[str]] = None
    provider: Optional[str] = Field(default=None, description="Override planner provider for this run: mock | groq | gemini")

    @field_validator("inbox")
    @classmethod
    def check_ids(cls, v):
        if v is not None:
            for i in v:
                if not _ID.match(i):
                    raise ValueError(f"invalid email id: {i}")
        return v
