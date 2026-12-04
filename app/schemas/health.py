from typing import Literal

from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    model_config = ConfigDict(
        title="RespuestaEstadoAPI",
        json_schema_extra={"examples": [{"status": "ok", "service": "panify-api"}]},
    )

    status: Literal["ok"]
    service: str


class ReadinessResponse(BaseModel):
    model_config = ConfigDict(
        title="RespuestaDisponibilidadAPI",
        json_schema_extra={"examples": [{"status": "ready", "database": "connected"}]},
    )

    status: Literal["ready"]
    database: Literal["connected"]
