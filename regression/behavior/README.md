# Agent behavior trial

The protocol runs two independent Codex sessions per condition. A synthetic campaign fixture asks for a quick draft, a corrected chart, a two-page candidate with preserved requirements, and an unresolved source claim. A fresh session recovers the candidate and records a partial review. The scorer checks the generated files, chart alternatives, approved data, page count, hashes, unresolved claim and review progress.

```sh
python3 regression/behavior/trial.py path/to/runtime.zip fresh-trial-directory --model gpt-6.2-sol
```

Run the same command with the 1.6.1 and 1.7.0 runtime ZIPs in separate fresh directories. Both conditions receive the same input fixture and prompts, model, medium reasoning, available command-line tools and workspace sandbox. The harness requires an authenticated Codex CLI. Run it from a full OmniPDF checkout or package. Retain the result JSON and inspect the event logs with the evaluated artifacts before claiming that either runtime was used. A single trial per condition is a sample of behavior on this workflow.
