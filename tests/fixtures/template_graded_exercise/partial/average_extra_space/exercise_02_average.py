# Exercise 2 — Average, with two spaces after the colon: the `exact` test fails.
with open("data/numbers.txt", encoding="utf-8") as file:
    numbers: list[float] = [float(line) for line in file if line.strip()]
average: float = sum(numbers) / len(numbers)
print(f"Average:  {average:.2f}")
