"""All the tasks, found by number. To add a task, add its file and list it here.

Tasks 5 to 7, 11, and 12 were ideas in the plan that we didn't build.
"""

from tasks import (t01_hello, t02_blink, t03_sos, t04_primes, t08_screen_hello,
                   t09_count_blink, t10_countdown)

TASKS = {task.id: task for task in (
    t01_hello.TASK,
    t02_blink.TASK,
    t03_sos.TASK,
    t04_primes.TASK,
    t08_screen_hello.TASK,
    t09_count_blink.TASK,
    t10_countdown.TASK,
)}
