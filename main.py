import asyncio
import json
import logging
import sys
from datetime import datetime, timezone
from enum import Enum
from time import perf_counter
from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, Field


class Drink(str, Enum):
    ESPRESSO = "espresso"
    CAPPUCCINO = "cappuccino"
    TEA = "tea"


class OrderStatus(str, Enum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class OrderRequest(BaseModel):
    drink: Drink
    quantity: Annotated[int, Field(strict=True, ge=1, le=10)]


class Order(OrderRequest):
    id: str
    total: int
    status: OrderStatus


class OrderLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
                "level": record.levelname,
                "event": record.getMessage(),
                "order_id": record.order_id,
            },
            ensure_ascii=False,
        )


PRICES = {Drink.ESPRESSO: 150, Drink.CAPPUCCINO: 220, Drink.TEA: 120}
ORDERS_PATH = "/orders"
COMPLETE_PATH = "/orders/{order_id}/complete"
EXCLUDED_PATHS = {"/metrics", "/health"}

orders: dict[str, Order] = {}
app = FastAPI(title="Кофейня")

logger = logging.getLogger("coffee.orders")
handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(OrderLogFormatter())
logger.addHandler(handler)
logger.setLevel(logging.INFO)
logger.propagate = False

HTTP_REQUESTS = Counter(
    "http_requests_total", "Обработанные HTTP-запросы", ("method", "path", "status")
)
HTTP_DURATION = Histogram(
    "http_request_duration_seconds",
    "Длительность обработки HTTP-запроса в секундах",
    ("method", "path"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.2, 0.225, 0.25, 0.5, 1, 2.5, 5),
)
ORDERS_CREATED = Counter("orders_created_total", "Созданные заказы", ("drink",))
ORDERS_IN_PROGRESS = Gauge("orders_in_progress", "Заказы в работе")

# Нулевые значения доступны Prometheus до первого заказа.
for route_path, success_status in ((ORDERS_PATH, "201"), (COMPLETE_PATH, "200")):
    HTTP_REQUESTS.labels("POST", route_path, success_status)
    HTTP_DURATION.labels("POST", route_path)

for drink in Drink:
    ORDERS_CREATED.labels(drink.value)


@app.middleware("http")
async def record_http_metrics(request: Request, call_next):
    if request.url.path in EXCLUDED_PATHS:
        return await call_next(request)

    started_at = perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")
        HTTP_REQUESTS.labels(request.method, path, str(status_code)).inc()
        HTTP_DURATION.labels(request.method, path).observe(perf_counter() - started_at)


@app.post(ORDERS_PATH, response_model=Order, status_code=201)
async def create_order(data: OrderRequest) -> Order:
    order_id = str(uuid4())
    await asyncio.sleep(0.2)

    order = Order(
        id=order_id,
        drink=data.drink,
        quantity=data.quantity,
        total=PRICES[data.drink] * data.quantity,
        status=OrderStatus.IN_PROGRESS,
    )
    orders[order_id] = order
    ORDERS_CREATED.labels(order.drink.value).inc()
    ORDERS_IN_PROGRESS.inc()
    logger.info("order_created", extra={"order_id": order_id})
    return order


@app.post(COMPLETE_PATH, response_model=Order)
async def complete_order(order_id: str) -> Order:
    order = orders.get(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Заказ не найден")
    if order.status == OrderStatus.COMPLETED:
        raise HTTPException(status_code=409, detail="Заказ уже выполнен")

    order.status = OrderStatus.COMPLETED
    ORDERS_IN_PROGRESS.dec()
    logger.info("order_completed", extra={"order_id": order_id})
    return order


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
