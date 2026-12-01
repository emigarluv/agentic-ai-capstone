---
name: memory-safe-loops
description: How to write loops that end and don't use too much memory.
---

# Write loops that end

1. If you know how many times to repeat something, use `for` with `range(count)`.
2. `range(start, stop)` doesn't include `stop`.
3. Every `while` loop needs a condition that will become false, or a `break` it will
   reach. The program must end by itself.
4. Change the value in the condition inside the loop.
5. Add up all the waits in the loop. The total must fit within the time limit.

# Use less memory

1. Use or print each value as you get it. Don't save them all in a list unless you need
   them later.
2. Don't make text longer and longer inside a loop.
3. Create things such as pins once, before the loop.
