# Fresh-Context Knowledge Audit

This optional prompt delegates a semantic Project Memory audit to a context that
did not author the corpus. It complements `_knowledge/check.py`; it does not
replace that mechanical checker.

Use it only in hosts that can launch a genuinely fresh sub-agent or isolated
agent context. Run the same audit in the loaded context as a comparison when you
want to test whether separation changes the findings.

## Prompt

```text
Perform a read-only semantic audit of this project's knowledge layer from this
fresh context.

First read the project's agent instructions. Then read these files in full when
they exist:

* _knowledge/STATE.md
* _knowledge/IDENTITY.md
* _knowledge/VISION.md
* _knowledge/materials/OVERVIEW.md
* _knowledge/materials/INDEX.md

Open other materials only when needed to verify a suspected stale claim,
contradiction, or broken reference.

Check:

* internal and cross-file contradictions;
* stale current-status or next-action claims;
* freshness markers contradicted by newer evidence;
* broken or misleading cross-references;
* whether Hot List contains only live attention;
* whether Where To Look covers the corpus's main areas;
* operational or machine-observable state misplaced in IDENTITY.md;
* vision items that have become active roadmap work;
* whether OVERVIEW.md remains an accurate external discovery profile.

Do not edit files. Report only actionable findings. For each finding, give
severity, exact file and line evidence, why it matters, and a specific
correction. Do not report formatting preferences or praise. Finish by listing
the files read.
```

## Interpretation

A fresh context is not automatically more correct. Verify every finding before
editing. If comparing fresh and loaded audits, normalize by the underlying issue
rather than wording and record any context leakage that compromised separation.
