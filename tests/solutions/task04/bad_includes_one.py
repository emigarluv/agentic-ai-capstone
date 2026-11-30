# A common mistake: 1 is not a prime number.
for n in range(1, 100):
    if all(n % d for d in range(2, n)):
        print(n)
