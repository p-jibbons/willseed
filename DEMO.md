# Demo Guide

## What This Is
`willseed` is a local autonomous art lab.
It reads your constraints from repo files, mutates style over runs, and produces artifacts (prompt + generated piece) with an auditable trail.

## Why It Is Novel
- It is not a one-shot prompt generator; it keeps state across runs.
- It blends fixed persona rules with your evolving responses in `TASKS.md`.
- It intentionally introduces interpretation friction while preserving reproducibility (seeded runs).

## How To Give Input
1. Update `TASKS.md`:
- Fill any `Answer:` lines.
- Add `Directive: ...` lines for quick steering.
- Check `[x]` directive boxes when desired.

2. Optional context:
- Update `README.md` for long-term charter/persona shifts.
- Add URLs to `assets/urls.txt` for additional source material.

## How To Run
```powershell
.\.venv\Scripts\Activate.ps1
pip install -e .
willseed --iterations 3
```

## How To View Output
- Artifact files: `artifacts/*.md`
- Session log: `artifacts/session-*.md`
- Visual dashboard: `artifacts/dashboard.html`

Open dashboard in browser from PowerShell:
```powershell
Start-Process .\artifacts\dashboard.html
```

## Minimal User Flow
1. Write 2-5 answers in `TASKS.md`.
2. Run `willseed --iterations 3`.
3. Open `artifacts/dashboard.html`.
4. Leave one reaction in `TASKS.md`.
5. Run again.

## Useful Commands
- Run once: `willseed`
- Run many: `willseed --iterations 8`
- Rebuild UI only: `willseed --dashboard-only`
