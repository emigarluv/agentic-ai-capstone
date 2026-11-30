# Tries to divide each number by every smaller number from 2 up.
for n in range(2, 100):
    if all(n % d for d in range(2, n)):
        print(n)
