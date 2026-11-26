from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Localized(BaseModel):
    """Text available in English (UI) and French (PDF reports)."""

    en: str
    fr: str


def L(en: str, fr: str) -> Localized:
    return Localized(en=en, fr=fr)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int
