import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

_CIN = re.compile(r"^\d{8}$")


class CustomerCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    cin: str = Field(description="Tunisian CIN: 8 digits. Stored encrypted, never returned.")

    @field_validator("full_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("cin")
    @classmethod
    def _cin(cls, v: str) -> str:
        v = v.strip()
        if not _CIN.match(v):
            raise ValueError("CIN must be exactly 8 digits")
        return v


class CustomerOut(BaseModel):
    id: int
    full_name: str
    cin_masked: str
    is_demo: bool
    created_at: datetime
