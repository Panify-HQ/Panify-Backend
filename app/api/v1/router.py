from fastapi import APIRouter

from app.api.v1 import (
    auth,
    deliveries,
    inventory,
    notifications,
    orders,
    receipts,
    uploads,
    users,
)
from app.api.v1.password_reset import router as password_reset_router

api_router = APIRouter()

api_router.include_router(
    password_reset_router, prefix="/auth", tags=["Recuperación de contraseña"]
)

api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(orders.router)
api_router.include_router(receipts.router)
api_router.include_router(inventory.router)
api_router.include_router(deliveries.router)
api_router.include_router(uploads.router)
api_router.include_router(notifications.router)
