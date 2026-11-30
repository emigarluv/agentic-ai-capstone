# A common mistake: skips every even number, but 2 is a prime.
for n in range(3, 100, 2):
    if all(n % d for d in range(2, n)):
        print(n)
