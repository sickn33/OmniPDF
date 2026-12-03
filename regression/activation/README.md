# Skill selection probes

The [case matrix](cases.json) has 30 prompts across Italian and English. The 18 positive cases depend on a PDF property or operation. The 12 controls mention a PDF while asking for work that requires no access to the document. Each turn starts fresh, without naming or explicitly invoking OmniPDF. The only task file is a synthetic two-page PDF copied as `issue.pdf`.

```bash
python3 regression/activation/probe.py --catalog installed --jobs 3
python3 regression/activation/probe.py --catalog focused --jobs 3
python3 regression/activation/probe.py --host opencode --jobs 3
```

These optional probes use authenticated model providers and may consume quota. Use `--case geometry --case formula` for one positive and one control. The Codex probe uses CLI 0.172.0 with GPT-6.2-sol at medium reasoning. Each project exposes the skill in `.agents/skills/omnipdf`. The installed condition retains the host skill catalog, with user CLI configuration disabled. The focused condition retains a set of competing document skills and disables unrelated skill names discovered in conventional user directories for those processes. OpenCode uses the free DeepSeek V4.1 Flash model, with the project skill and the existing OpenCode catalog. Edit, shell, delegation and external-directory permissions are denied for the probe.

Codex records a successful completed command event that reads the OmniPDF `SKILL.md`. OpenCode records a completed native `skill` event for OmniPDF or a completed native `read` event for its `SKILL.md`. A tool announcement, skill name in a response, or correct generic answer cannot earn a read. These observations measure selection as visible to each host's CLI and have no downstream quality score. A read through a mechanism that emits neither supported event can escape detection. Exit codes are 0 for agreement, 1 for an observed mismatch, and 2 for an unavailable or incomplete run.

## Observed results

| Host and catalog | Expected reads observed | Expected absences observed | Catalog truncation |
|---|---:|---:|---:|
| Codex 0.172.0, installed | 18/18 | 12/12 | 30/30 turns |
| Codex 0.172.0, focused | 18/18 | 12/12 | 0/30 turns |
| OpenCode 2.4.4, installed, first attempt | 15/18, including three timeouts | 12/12 | Unreported |
| OpenCode 2.4.4, same three cases retried | 3/3 | — | Unreported |

The per-case Codex outcomes are available for the [installed](results/omnipdf-installed-30.json) and [focused](results/omnipdf-focused-30.json) conditions. Codex reported a catalog context-budget warning in the installed condition and selected OmniPDF on every positive prompt measured in that condition.

The [OpenCode matrix](results/omnipdf-opencode-30.json) records 27 completed turns and three timeouts at 90 seconds. Geometry, batch assembly and prepress inspection each completed with a native OmniPDF activation on a single [retry](results/omnipdf-opencode-retry-3.json) with a 120-second limit. Set `--timeout 90` to reproduce the first attempt limit.

Claude Code 2.1.335's native `system.init` event listed OmniPDF in both `skills` and `slash_commands` from the disposable project's `.claude/skills` folder. Model inference ended with a login requirement, so automatic activation is unmeasured. Gemini CLI 0.71.1 requested an interactive authentication flow for the headless probe and was stopped at that prompt. Neither result enters the activation denominator.
