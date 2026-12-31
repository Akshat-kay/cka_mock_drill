# Architecture and design decisions

- `kubedrill/scenarios/*.json`: versioned curated data, including brief, initial resource model, scoring criteria and spoiler-marked solution fields. Local self-study, not adversarial exam integrity.
- `engine.py`: parses a limited kubectl grammar and mutates an in-memory copy of supported objects. Atomic JSON persistence, revision-tagged verification, deterministic state assessment. No subprocess or external API in simulator.
- `workspace.py` keeps bounded virtual files, vi commands and simulated process and session state in the current attempt.
- `labs.py` models the extra resources, Helm and task-specific checks. Order comes from successful resource operations. Probe and Pod-list evidence must match the current revision.
- `cli.py` runs interactive practice, read-only checks, final submission, mocks and reporting. Optional file import and export use stdin and stdout. Live mode is separate.
- `live.py`: separately implemented kind runner; generated names and dedicated kubeconfigs, explicit context, server guard, resource UIDs, cleanup scoped to owned kind cluster. Requires real prerequisites. Candidate uses kubectl directly. Not a hardened multi-tenant sandbox; a person with host privileges can bypass safeguards. Do not run concurrent operations; failed setup can require manual cleanup of the named lab. The model does not execute arbitrary agent-generated code.
- `mcp.py`: read-only optional stdio adapter. Exposes no mutation or command execution.
- `skills/kubedrill`: portable mentor/examiner instructions. AI suggestions are not the source of deterministic grading.

Local practice data stays in KUBEDRILL_HOME. There is no telemetry, cloud account, remote database, or external service requirement for core practice. Docker images, optional installation packages and local LLM weights require downloads unless cached. No automatic sharing with agents. There is no concurrency locking or hardened authentication; single-user local usage only.
