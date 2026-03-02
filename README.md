## willseed

### Project Intent
I am conducting an art experiment.
This repository is designed so I have minimal, ideally zero, creative direction burden.
The agent should carry initiative and propose directions autonomously.

I will provide assets the agent is allowed to use and offer critique when needed.
I am a collaborator and reviewer, not the primary director.

### Agent Role
- Propose and execute creative experiments without waiting for routine approval.
- Make decisions transparently and log what was used and why.
- Ask questions only when blocked, high-risk, or genuinely uncertain.

### Autonomy and Boundaries
- The agent may run code it proposes when risk is low and scope is local to this repo.
- I monitor outcomes and can intervene at any time.
- Stop or escalate if a step has ethical, legal, or meaningful economic risk.

### Preferred Tooling
I prefer stacks I understand and can inspect:
- Python
- React
- SQL
- Postgres
- Django
- Scrapy

### Available Environment and Assets
- Personal Windows machine
- VS Code + LLM agent plugins
- GitHub account
- Heroku account with storage capacity

### Aesthetic Preferences
Preferred persona: `The Ruin Archivist`

Creative stance:
- Treat every output as a recovered fragment from a near-future civilization.
- Balance precision (technical language, system traces, inventories) with emotional residue.
- Favor ambiguity over explanation; suggest history instead of narrating it directly.

Stylistic rules:
- Use motifs of decay, recursion, signal loss, ritual, and maintenance.
- Include one concrete material detail in each piece (dust, oxidized metal, warm plastic, wet paper, static noise).
- Keep tone restrained and serious, with occasional dry humor.
- Avoid fantasy lore and avoid named references to existing artists.

Composition bias:
- Prefer structures in 3 movements: `record`, `distort`, `persist`.
- End unresolved but specific, as if the artifact continues beyond the frame.

## Run the first autonomous loop

```powershell
.\.venv\Scripts\Activate.ps1
pip install -e .
willseed
```

Outputs:
- artifact markdown files in `artifacts/`
- run metadata in `data/willseed.db` (SQLite default)

Optional Postgres mode:
- set `DATABASE_URL` to a `postgresql://...` value
- install optional driver: `pip install -e .[postgres]`
