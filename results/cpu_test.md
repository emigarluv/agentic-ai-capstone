# Short CPU test

**7B can run without the GPU on our Mac, but it's slower.** This was a speed test, not
another agent evaluation. It didn't use the board, and nothing was graded.

We ran it on December 1, 2026, after the final evaluation. We used two saved prompts from
`runs/2026-12-01_043949_agent_task02_seed42`, once each:
- **Normal prompt:** `request_01`
- **Repair prompt:** `request_03`

| Prompt | Where it ran | Prompt tokens | Reply tokens | Total time | Prompt speed | Reply speed |
|---|---|---|---|---|---|---|
| Normal | CPU | 629 | 84 | 34.4 s | 26.4 tokens/s | 7.9 tokens/s |
| Normal | GPU | 629 | 88 | 7.2 s | 286.1 tokens/s | 26.6 tokens/s |
| Repair | CPU | 289 | 97 | 16.5 s | 27.6 tokens/s | 16.0 tokens/s |
| Repair | GPU | 289 | 97 | 4.7 s | 263.5 tokens/s | 27.6 tokens/s |

- **Time:** the CPU took 4.8 times as long for the normal prompt and 3.5 times as long for
  the repair prompt.
- **Memory:** the CPU server used about 8.5 GiB (9.1 GB). `server_rss_gb` in
  `cpu_test.json` is in GiB. This is its resident memory (RSS), which can include the
  model file it shares with the other server.
- **Repair reply:** both gave exactly the same reply, which added the missing
  `import time`.

## How we ran it

- **Computer:** Apple M3 Pro with 18 GB of memory, llama.cpp build 11429, and the same
  model file as the evaluation
- **Requests:** seed 42, temperature 0.2, up to 1,024 reply tokens, and no saved prompt
  cache
- **CPU server:** we used the options below to turn off the GPU. The log says it used 5
  threads, but it doesn't list the devices it used

```bash
llama-server -m ~/models/qwen2.5-coder-7b-instruct-q4_k_m.gguf -c 4096 -np 1 --device none -ngl 0 --host 127.0.0.1 --port 8099
```

- **GPU server:** the same server as the evaluation, with a 32,768-token context

## Limits

- We only sent each prompt once, so the speeds can change. The CPU's reply speed was very
  different between the two prompts.
- The CPU server used a smaller context (4,096 tokens) to save memory. Both servers were
  open, but they didn't answer at the same time.
- We didn't run a whole task on the CPU. Agent runs have many requests, so they would take
  longer. We haven't tested this on a computer without a GPU.

The exact numbers are in `cpu_test.json`.
