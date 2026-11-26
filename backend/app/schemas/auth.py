from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Role = Literal["admin", "technician"]
Status = Literal["active", "pending", "disabled"]


class MeOut(BaseModel):
    uid: str
    email: str | None
    display_name: str
    role: str
    status: str
    auth_mode: str


class SessionIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)

    @field_validator("display_name")
    @classmethod
    def _clean(cls, v: str | None) -> str | None:
        return " ".join(v.split()) if v else v


class ProfileUpdate(BaseModel):
    display_name: str = Field(min_length=2, max_length=80)

    @field_validator("display_name")
    @classmethod
    def _clean(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("display_name too short")
        return v


class UserOut(BaseModel):
    uid: str
    email: str | None
    display_name: str
    role: str
    status: str
    email_verified: bool = False
    created_at: str | None = None
    last_sign_in: str | None = None


class UserPatch(BaseModel):
    role: Role | None = None
    status: Status | None = None


class ActivityOut(BaseModel):
    id: int
    uid: str
    actor_name: str
    action: str
    entity_type: str
    entity_id: str
    created_at: datetime
