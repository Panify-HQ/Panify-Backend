from typing import Literal

from pydantic import BaseModel, Field


class NotificationSyncItem(BaseModel):
    id: str = Field(min_length=1, max_length=191)
    tipo: Literal["warning", "info", "success"]
    texto: str = Field(min_length=1, max_length=2000)
    hora: str = Field(default="", max_length=100)
    sinLeer: bool


class NotificationSyncRequest(BaseModel):
    notificaciones: list[NotificationSyncItem] = Field(max_length=500)


class NotificationResponse(BaseModel):
    id: str
    tipo: str
    texto: str
    hora: str
    sinLeer: bool
