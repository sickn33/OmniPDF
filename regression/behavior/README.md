# Agent behavior trial

The protocol runs two independent Codex sessions per condition. A synthetic campaign fixture asks for a quick draft, a corrected chart, a two-page candidate with preserved requirements, and an unresolved source claim. A fresh session recovers the candidate and records a partial review. The scorer measures the visible chart value, tagged figures and chart alternative separately.

```sh
python3 regression/behavior/trial.py path/to/runtime.zip fresh-trial-directory --model gpt-6.2-sol
```

Run the same command for each runtime ZIP in a separate fresh directory. Both conditions receive the same input fixture and prompts, model, medium reasoning, available command-line tools and workspace sandbox. The harness requires an authenticated Codex CLI. Run it from a full OmniPDF checkout or package.

Keep the result JSON and evaluated files under `case/`, including a build wrapper if present. The result includes the candidate SHA-256 captured at the end of each session. Its command trace contains recognized successful operations and original command digests keyed to local event line numbers. Raw shell commands, outputs and paths stay in the local event logs. Audit those logs alongside the artifacts before claiming runtime use.

```sh
python3 regression/behavior/trial.py path/to/runtime.zip retained-trial-directory \
  --rescore retained-result.json
```

Rescoring checks the archive fingerprint and recomputes the artifact criteria with the retained boundary hashes and command evidence. Those observations come from the original runner. One workflow per condition measures behavior on that sample.
