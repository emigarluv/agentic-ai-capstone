"""All the tasks, found by number. To add a task, add its file and list it here."""

from tasks import t01_hello, t02_blink

TASKS = {task.id: task for task in (
    t01_hello.TASK,
    t02_blink.TASK,
)}
