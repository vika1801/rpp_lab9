"""Создать пять заказов и завершить первые три через HTTP."""

import json
from time import sleep
from urllib.request import Request, urlopen


def post(path: str, payload: dict | None = None) -> dict:
    body = None if payload is None else json.dumps(payload).encode()
    request = Request(
        f"http://localhost:8000{path}",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        order = json.load(response)
        print(f"POST {path} → {response.status} {json.dumps(order)}", flush=True)
    return order


def main() -> None:
    samples = [("espresso", 2), ("cappuccino", 1), ("tea", 3), ("espresso", 1), ("tea", 2)]
    order_ids = []
    for drink, quantity in samples:
        order = post("/orders", {"drink": drink, "quantity": quantity})
        order_ids.append(order["id"])
        sleep(3)

    for order_id in order_ids[:3]:
        post(f"/orders/{order_id}/complete")
        sleep(3)

    print(f"ORDER_ID={order_ids[0]}")


if __name__ == "__main__":
    main()
