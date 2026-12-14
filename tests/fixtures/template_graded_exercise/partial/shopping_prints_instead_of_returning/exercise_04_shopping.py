# Exercise 4 — Shopping, printing the total instead of returning it: both tests fail.
def total_price(prices: list[float], discount: float = 0) -> None:
    print(sum(prices) * (100 - discount) / 100)
