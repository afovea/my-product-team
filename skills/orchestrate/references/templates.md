# Orchestration templates

Plain Markdown, one block per message. Keep every field. A field with nothing to say says "none", so the reader knows it was considered.

## Launch prompt (primary to a new orchestrator session)

Show it to the user and wait for approval before opening the session. One page at most.

```
You are the orchestrator of a supervised team. Follow the orchestrator charter in the orchestrate skill (skills/orchestrate/SKILL.md, section "The orchestrator charter") and the templates in references/templates.md. If you cannot read them, the charter is pasted below.

goal: <one or two sentences>
done looks like: <observable result and where it goes>
units found (hints, not orders): <list, with how independent they are>
inputs: <paths, branch name, links, or pasted text. This session has not seen the earlier conversation>
constraints: <deadlines, style, things not to touch>
user's answers: orchestrator on <model>; cap <N> sub-agents (<W> workers, <V> validators); checking <orchestrator only | validators on risky units | validators on every unit>
user decides: <decisions that are not yours. Ask the user directly, with the options>
deliverables travel: <in callback text | on branch NAME>
never without the user's approval: push, publish, send, delete, spend
finish with: a report the user can paste back into the session that sent you
```

## Run folder

Where agents share a filesystem, keep one folder per run: `orchestration/<run>/` with `brief.md`, `plan.md`, `orders/<unit>.md`, `callbacks/<unit>.md`, `verdicts/<unit>.md`, `ledger.md` and `report.md`. Where they do not, the same blocks travel in messages and the deliverable travels inside the callback or on a named branch.

## Work order (orchestrator to worker)

```
WORK ORDER <unit-id>
model: <tier and model this unit runs on>
objective: <one sentence>
inputs: <paths, links or pasted text. The worker has not seen the brief>
deliverable: <exact files or text, format, and where it goes>
acceptance: <checks that decide done. Include one the orchestrator can run alone>
out of scope: <what not to touch or decide>
callback: reply in the CALLBACK format below, to <orchestrator id or path>
rule: do not mark the unit done without evidence for each claim. Say "blocked" or "partial" rather than guess.
```

## Callback (worker to orchestrator)

```
CALLBACK <unit-id>
status: done | partial | blocked
deliverable: <path or the text itself>
claims:
  1. <checkable statement> | evidence: <file:line, command and its output, or quoted source>
  2. ...
checks run: <each acceptance check and its result>
deviations: <anything done differently from the order, or "none">
not done: <anything skipped, or "none">
confidence: high | medium | low, and why
needs: <a decision or input wanted, or "none">
```

Three to seven claims, each one the orchestrator could check in under a minute. A claim without evidence is treated as unverified.

## Verdict (orchestrator, recorded per unit)

```
VERDICT <unit-id>
decision: ACCEPT | REWORK | TAKE OVER | ESCALATE
level: V1 | V2 | V3
checked: <what was re-run or sampled, and how many claims of how many>
found: <defects, each with evidence, or "none">
rework round: <0, 1 or 2>
```

## Validator order and verdict

```
VALIDATION ORDER <unit-id>
objective, deliverable and acceptance: <copied from the work order>
withheld on purpose: the worker's callback and reasoning
task: re-derive or re-check the deliverable yourself, then report in the format below.

VALIDATION <unit-id>
result: PASS | PASS_WITH_NOTES | FAIL
checked: <what you did yourself>
findings: <each with evidence, or "none">
not checked: <anything you could not>
```

## Ledger (orchestrator, kept current)

| Unit | Agent | Model | Level | Verdict | Rework | Defects caught |
|---|---|---|---|---|---|---|

`agents started: N of cap M (workers W, validators V)`. Messages to a running agent do not count. A new agent does.

## Milestone message (a sub-agent orchestrator to the primary)

A top-level orchestrator does not need this: it tells the user directly.

```
MILESTONE <plan ready | needs user | run complete>
summary: <three lines at most>
agents: <started of cap>
needs from user: <the decision and its options, or "none">
report: <path or the text itself, when complete>
```
