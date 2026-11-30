# The right numbers, but it also prints a title.
print("Prime numbers below 100:")
for n in range(2, 100):
    if all(n % d for d in range(2, n)):
        print(n)
