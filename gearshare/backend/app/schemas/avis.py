from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AvisCreate(BaseModel):
    note: int = Field(strict=True, ge=1, le=5)
    commentaire: str | None = Field(default=None, max_length=500)


class AvisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reservation_id: int
    note: int
    commentaire: str | None
    created_at: datetime


class AvisPublicRead(BaseModel):
    reservation_id: int
    note: int
    commentaire: str | None
    created_at: datetime
    display_name: str


class ItemAvisRead(BaseModel):
    avis_count: int
    avis_average: float | None
    avis: list[AvisPublicRead]
