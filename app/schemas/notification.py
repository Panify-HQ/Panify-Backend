from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class NotificationSyncItem(BaseModel):
    model_config = ConfigDict(
        title="ElementoSincronizacionNotificacion",
        json_schema_extra={
            "examples": [
                {
                    "id": "stock-42",
                    "tipo": "warning",
                    "texto": "Un producto está agotado",
                    "hora": "",
                    "sinLeer": True,
                },
                {
                    "id": "pedido-101",
                    "tipo": "info",
                    "texto": "Se registró un nuevo pedido",
                    "hora": "10:30",
                    "sinLeer": True,
                },
            ]
        },
    )

    id: str = Field(min_length=1, max_length=191)
    tipo: Literal["warning", "info", "success"]
    texto: str = Field(min_length=1, max_length=2000)
    hora: str = Field(default="", max_length=100)
    sinLeer: bool


class NotificationSyncRequest(BaseModel):
    model_config = ConfigDict(
        title="SolicitudSincronizarNotificaciones",
        json_schema_extra={
            "examples": [
                {
                    "notificaciones": [
                        {
                            "id": "stock-42",
                            "tipo": "warning",
                            "texto": "Un producto está agotado",
                            "hora": "",
                            "sinLeer": True,
                        }
                    ]
                },
                {
                    "notificaciones": [
                        {
                            "id": "pedido-101",
                            "tipo": "info",
                            "texto": "Se registró un nuevo pedido",
                            "hora": "10:30",
                            "sinLeer": True,
                        }
                    ]
                },
            ]
        },
    )

    notificaciones: list[NotificationSyncItem] = Field(max_length=500)


class NotificationResponse(BaseModel):
    id: str
    tipo: str
    texto: str
    hora: str
    sinLeer: bool
