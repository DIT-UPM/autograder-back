# Exercise 4 — Shopping
def total_price(prices: list[float], discount: float = 0) -> float:
    return sum(prices) * (100 - discount) / 100
