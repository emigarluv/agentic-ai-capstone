# Also correct: starts with every number, then crosses out the multiples.
is_prime = [True] * 100
for n in range(2, 100):
    if is_prime[n]:
        print(n)
        for multiple in range(n * n, 100, n):
            is_prime[multiple] = False
