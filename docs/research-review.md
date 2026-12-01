# Research review

**Using an LLM to program a real board, with hardware feedback, isn't a new idea. We
don't claim that our agent goes beyond the state of the art.** Our contribution is a
small local system that combines ideas from class with one simple repair method. We
tested it on a real ESP32 and report every planned result.

This is a short review, not a full survey. For the six papers, we read only the
abstracts. We read parts of the Aider article. We searched on December 1, 2026, so there
may be related work we didn't find.

## Related work

| Work | What it does | How our project is different |
|---|---|---|
| [Englhardt et al., 2023](https://arxiv.org/abs/2307.03817) | Tests GPT-3.5, GPT-4, and PaLM 2 on embedded systems. Uses sensors and actuators to check the code on real hardware | We use one small local model. Our spies check the LED pin and the text sent to the screen |
| [Embedded Arena, 2026](https://arxiv.org/abs/2606.16190) | Agents improve AI models and board software using results from real hardware. The large models it names, including Claude Opus 4.7 and Gemini 3.1 Pro, never succeeded without hardware feedback | We use much simpler tasks and one small local model. We study how it fixes short programs |
| [IoT-SkillsBench, 2026](https://arxiv.org/abs/2603.19583) | Tests agent skills with 42 tasks on three embedded platforms, using real hardware. Short skills written by human experts led to success rates close to 100% | Our test is much smaller. An AI assistant wrote our skills, and a person reviewed some of them |
| [Olausson et al., 2023](https://arxiv.org/abs/2306.09896) | Studies self-repair with Code Llama, GPT-3.5, and GPT-4. When the cost of repair is counted, gains are often modest and sometimes there are none. The authors think the limit is how well a model can give feedback on its own code | Our feedback comes from the board and fixed checkers, not another model |
| [Reflexion, 2023](https://arxiv.org/abs/2303.11366) | An agent writes about its feedback and saves it for later tries | Our agent states the cause in one sentence, then fixes the code in the same reply. Later repair prompts don't include that sentence |
| [ReAct, 2022](https://arxiv.org/abs/2210.03629) | A model switches between reasoning and actions, such as getting information | Our agent uses an action and result loop from class. Its tool requests don't include written reasoning |
| [Aider, 2024](https://aider.chat/2024/08/14/code-in-json.html) | Its benchmark found that the models it tested wrote worse code in JSON than in Markdown | We saw a similar problem in a small check with 7B, described below. We didn't repeat their benchmark |

There are also open source tools that connect AI assistants to MicroPython boards using
MCP. We found some in search results but didn't read or test them. **Using MCP with an
ESP32 isn't a new idea either.**

## What's different about our project

We didn't find this exact combination in our short search. That doesn't prove nobody has
done it:

1. **One small model does all the work.** It's a 7B model on a laptop, and our system
   doesn't use a cloud model.
2. **The model chooses the tools, but our code makes the rules.** A safety filter checks
   all of its code, and each run has fixed limits. Spies read the LED pin and the text
   sent to the screen, so printed text can't fake either one. Fixed checkers decide
   whether it passes.
3. **Repair uses a different format from normal tool requests.** Normally, 7B writes its
   code inside a JSON tool request. If it sends an exact copy of a failed program, Coder
   Model gives it a short prompt with the task, program, and real result. If it looked
   up help, the prompt includes that too. 7B says what caused the result, then writes
   normal Python. Coder Model puts that code in a request without changing it.

This combines a fixed workflow with model choices, as we learned in Week 3. The repair
prompt is based on our Week 3 homework, which gives the model a program and its test
results. Asking for the cause first was inspired by Reflexion.

## How we chose the repair prompt

In step 7, the agent often copied its failed program. We saved four failures from those
seed 42 runs: three missing imports and one wrong SOS pattern. We tried each prompt once
on each failure. **We didn't run the new code on the board.** We only checked whether it
fixed the problem we saw.

| Prompt | What happened |
|---|---|
| Short prompt with a Python block, plus the agent's instructions and tool list | 7B changed 3 of 4 programs and fixed 2 of 3 missing imports. All four replies used Python instead of the required JSON |
| Short conversation that asked for JSON | All 4 replies were valid, but 7B copied 3 programs and deleted all the code in the other |
| One message that asked for JSON | 2 of 4 replies were valid. 7B copied one program and deleted all the code in the other. The other two replies were invalid |
| **Final prompt:** no tool list. Asked for one sentence about the cause, then one Python block | 7B changed all 4 programs and correctly fixed all 3 missing imports. It didn't fix the SOS pattern |

We used the fourth prompt and didn't change its wording after that. We also didn't add
any answers or hints about specific tasks.

**Limits:** we chose the prompt using these four failures, so this isn't proof that it
works better. The last prompt changed more than the format: it also removed the tool
list and asked for the cause. **We can't say JSON alone caused the problem.** The final
evaluation uses seeds we didn't use during development, but it includes the tasks that
caused these failures. A stronger test would also use new tasks.
