"""All the tasks, found by number. To add a task, add its file and list it here."""

from tasks import t01_hello, t02_blink, t03_sos, t04_primes

TASKS = {task.id: task for task in (
    t01_hello.TASK,
    t02_blink.TASK,
    t03_sos.TASK,
    t04_primes.TASK,
)}
