# The right numbers, but they're all on one line.
print([n for n in range(2, 100) if all(n % d for d in range(2, n))])
