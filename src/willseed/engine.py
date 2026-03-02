"""Autonomous art seed engine for the willseed experiment."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import random
import re
import sqlite3
import textwrap
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from html import escape

STOPWORDS = {
    "about",
    "after",
    "agent",
    "allow",
    "also",
    "because",
    "being",
    "between",
    "could",
    "direction",
    "experiment",
    "from",
    "have",
    "here",
    "into",
    "just",
    "like",
    "list",
    "minimal",
    "more",
    "most",
    "only",
    "project",
    "repository",
    "should",
    "some",
    "that",
    "their",
    "them",
    "there",
    "these",
    "they",
    "this",
    "using",
    "want",
    "what",
    "whatever",
    "thats",
    "think",
    "help",
    "something",
    "understand",
    "local",
    "preference",
    "with",
    "would",
    "your",
}

DEFAULT_LOCAL_SOURCES = [
    Path("README.md"),
    Path("TASKS.md"),
    Path("assets/ASSET_INVENTORY.md"),
    Path("docs/EXPERIMENT.md"),
]

PERSONA_NAME = "The Ruin Archivist"
PERSONA_MOTIFS = ["decay", "recursion", "signal", "ritual", "maintenance"]
PERSONA_MATERIALS = [
    "dust",
    "oxidized metal",
    "warm plastic",
    "wet paper",
    "static noise",
]


@dataclass
class SourceRecord:
    name: str
    kind: str
    content: str


@dataclass
class StyleProfile:
    tone: str
    humor: str
    diction: str
    preferred_emotions: list[str]
    preferred_sites: list[str]
    boost_terms: list[str]
    suppress_terms: list[str]
    user_directives: list[str]
    notes: list[str]


class RunStore:
    """Store run metadata and outputs in SQLite or Postgres."""

    def __init__(self, database_url: str | None, sqlite_path: Path) -> None:
        self.backend = "sqlite"
        self.conn: Any
        self.placeholder = "?"

        if database_url and database_url.startswith(("postgres://", "postgresql://")):
            try:
                import psycopg  # type: ignore

                self.conn = psycopg.connect(database_url)
                self.conn.autocommit = True
                self.backend = "postgres"
                self.placeholder = "%s"
            except ImportError:
                sqlite_path.parent.mkdir(parents=True, exist_ok=True)
                self.conn = sqlite3.connect(sqlite_path)
            except Exception:
                sqlite_path.parent.mkdir(parents=True, exist_ok=True)
                self.conn = sqlite3.connect(sqlite_path)
        else:
            sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(sqlite_path)

        self._init_schema()

    def _init_schema(self) -> None:
        if self.backend == "postgres":
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    id BIGSERIAL PRIMARY KEY,
                    created_at TIMESTAMPTZ NOT NULL,
                    seed BIGINT NOT NULL,
                    backend TEXT NOT NULL,
                    notes TEXT NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sources (
                    id BIGSERIAL PRIMARY KEY,
                    run_id BIGINT NOT NULL,
                    name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    content_preview TEXT NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS artifacts (
                    id BIGSERIAL PRIMARY KEY,
                    run_id BIGINT NOT NULL,
                    title TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    motifs TEXT NOT NULL,
                    artifact_path TEXT NOT NULL,
                    artifact_text TEXT NOT NULL
                )
                """
            )
            self._ensure_artifact_text_column()
            return

        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                seed INTEGER NOT NULL,
                backend TEXT NOT NULL,
                notes TEXT NOT NULL
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                kind TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                content_preview TEXT NOT NULL
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS artifacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                prompt TEXT NOT NULL,
                motifs TEXT NOT NULL,
                artifact_path TEXT NOT NULL,
                artifact_text TEXT NOT NULL
            )
            """
        )
        self._ensure_artifact_text_column()
        self.conn.commit()

    def _ensure_artifact_text_column(self) -> None:
        if self.backend == "postgres":
            row = self.conn.execute(
                """
                SELECT 1
                FROM information_schema.columns
                WHERE table_name = 'artifacts' AND column_name = 'artifact_text'
                """
            ).fetchone()
            if not row:
                self.conn.execute(
                    "ALTER TABLE artifacts ADD COLUMN artifact_text TEXT NOT NULL DEFAULT ''"
                )
            return

        cols = [row[1] for row in self.conn.execute("PRAGMA table_info(artifacts)").fetchall()]
        if "artifact_text" not in cols:
            self.conn.execute(
                "ALTER TABLE artifacts ADD COLUMN artifact_text TEXT NOT NULL DEFAULT ''"
            )
            self.conn.commit()

    def create_run(self, seed: int, notes: str) -> int:
        created_at = dt.datetime.now(dt.timezone.utc).isoformat()
        cursor = self.conn.execute(
            f"INSERT INTO runs (created_at, seed, backend, notes) VALUES ({self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder})",
            (created_at, seed, self.backend, notes),
        )
        if self.backend == "postgres":
            row = self.conn.execute("SELECT currval(pg_get_serial_sequence('runs','id'))").fetchone()
            return int(row[0])
        self.conn.commit()
        return int(cursor.lastrowid)

    def add_source(self, run_id: int, source: SourceRecord) -> None:
        content_hash = hashlib.sha256(source.content.encode("utf-8")).hexdigest()[:16]
        preview = source.content.strip().replace("\n", " ")[:200]
        self.conn.execute(
            f"INSERT INTO sources (run_id, name, kind, content_hash, content_preview) VALUES ({self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder})",
            (run_id, source.name, source.kind, content_hash, preview),
        )
        if self.backend != "postgres":
            self.conn.commit()

    def add_artifact(
        self,
        run_id: int,
        title: str,
        prompt: str,
        motifs: list[str],
        artifact_path: str,
        artifact_text: str,
    ) -> None:
        self.conn.execute(
            f"INSERT INTO artifacts (run_id, title, prompt, motifs, artifact_path, artifact_text) VALUES ({self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder})",
            (run_id, title, prompt, json.dumps(motifs), artifact_path, artifact_text),
        )
        if self.backend != "postgres":
            self.conn.commit()


def read_local(path: Path, max_chars: int = 5000) -> str | None:
    if not path.exists() or not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="ignore").lstrip("\ufeff")
    return text[:max_chars]


def load_urls(path: Path) -> list[str]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8", errors="ignore").lstrip("\ufeff").splitlines()
    urls = []
    for line in lines:
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        urls.append(raw)
    return urls


def fetch_url(url: str, max_chars: int = 3500) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": "willseed/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            data = response.read(max_chars)
            return data.decode("utf-8", errors="ignore")
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None


def gather_sources(max_urls: int = 2) -> tuple[list[SourceRecord], list[str]]:
    sources: list[SourceRecord] = []
    notes: list[str] = []

    for path in DEFAULT_LOCAL_SOURCES:
        text = read_local(path)
        if text:
            if path.name.lower() == "tasks.md":
                text = extract_tasks_signal(text)
            sources.append(SourceRecord(name=str(path), kind="local", content=text))
        else:
            notes.append(f"missing:{path}")

    urls = load_urls(Path("assets/urls.txt"))[:max_urls]
    for url in urls:
        text = fetch_url(url)
        if text:
            sources.append(SourceRecord(name=url, kind="url", content=text))
        else:
            notes.append(f"unavailable_url:{url}")

    return sources, notes


def extract_tasks_signal(tasks_text: str) -> str:
    """Keep only user-provided signals from TASKS, excluding template scaffolding."""
    signals: list[str] = []
    for raw_line in tasks_text.splitlines():
        line = raw_line.strip()
        low = line.lower()
        if low.startswith("answer:"):
            value = line.split(":", 1)[1].strip()
            if value and not value.startswith("("):
                signals.append(value)
            continue
        if low.startswith("directive:"):
            value = line.split(":", 1)[1].strip()
            if value:
                signals.append(value)
            continue
        if low.startswith("- [x]"):
            value = line.replace("- [x]", "", 1).strip()
            if value:
                signals.append(value)
            continue
        if low.startswith("- any reaction to the latest artifact(s):"):
            value = line.split(":", 1)[1].strip()
            if value:
                signals.append(value)
            continue
        if low.startswith("- anything surprising you want me to chase:"):
            value = line.split(":", 1)[1].strip()
            if value:
                signals.append(value)
            continue
    return "\n".join(signals)


def extract_motifs(text: str, top_n: int = 10) -> list[str]:
    words = re.findall(r"[a-zA-Z]{4,}", text.lower())
    counts = Counter(word for word in words if word not in STOPWORDS)
    motifs = [word for word, _ in counts.most_common(top_n)]
    if motifs:
        return motifs
    return ["texture", "memory", "constraint", "signal", "drift"]


def source_weight(source: SourceRecord) -> int:
    name = source.name.lower()
    if name.endswith("tasks.md"):
        return 4
    if name.endswith("readme.md"):
        return 2
    if source.kind == "url":
        return 2
    return 1


def extract_weighted_motifs(sources: list[SourceRecord], top_n: int = 10) -> list[str]:
    counts: Counter[str] = Counter()
    for source in sources:
        words = re.findall(r"[a-zA-Z]{4,}", source.content.lower())
        weight = source_weight(source)
        for word in words:
            if word in STOPWORDS:
                continue
            counts[word] += weight
    motifs = [word for word, _ in counts.most_common(top_n)]
    if motifs:
        return motifs
    return ["texture", "memory", "constraint", "signal", "drift"]


def parse_style_profile(sources: list[SourceRecord]) -> StyleProfile:
    tasks_text = ""
    for source in sources:
        if source.name.lower().endswith("tasks.md"):
            tasks_text = source.content.lower()
            break

    tone = "restrained"
    humor = "optional dry humor"
    diction = "technical-emotional"
    preferred_emotions = ["grief", "tenderness", "fatigue", "devotion", "dread"]
    preferred_sites = ["service corridor", "maintenance bay", "cold server room", "empty transit hub"]
    boost_terms: list[str] = []
    suppress_terms: list[str] = []
    user_directives: list[str] = []
    explicit_directives: list[str] = []
    notes: list[str] = []

    for line in tasks_text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("answer:"):
            answer_text = stripped.split(":", 1)[1].strip()
            if answer_text:
                user_directives.append(answer_text)
        if stripped.lower().startswith("directive:"):
            directive_text = stripped.split(":", 1)[1].strip()
            if directive_text:
                explicit_directives.append(directive_text)
        if stripped.lower().startswith("- [x]"):
            explicit_directives.append(stripped.replace("- [x]", "", 1).strip())

    cue_text = " ".join(explicit_directives + user_directives).lower()

    if "more humor" in cue_text or "more playful" in cue_text:
        humor = "present but still dry"
        notes.append("style:humor_up")
    if "less humor" in cue_text:
        humor = "none"
        notes.append("style:humor_down")
    if "more technical" in cue_text:
        diction = "highly technical"
        boost_terms.extend(["checksum", "protocol", "latency"])
        notes.append("style:technical_up")
    if "more emotional" in cue_text:
        diction = "lyrical"
        preferred_emotions = ["grief", "wonder", "longing", "devotion", "dread"]
        notes.append("style:emotional_up")
    if "darker" in cue_text:
        tone = "severe"
        preferred_emotions = ["dread", "fatigue", "grief", "devotion", "numbness"]
        notes.append("style:darker")
    if "lighter" in cue_text:
        tone = "measured"
        preferred_emotions = ["tenderness", "wonder", "patience", "devotion", "curiosity"]
        notes.append("style:lighter")
    if "less ritual" in cue_text:
        suppress_terms.append("ritual")
        notes.append("style:suppress_ritual")
    if "more recursion" in cue_text:
        boost_terms.append("recursion")
        notes.append("style:boost_recursion")

    # Extract meaningful nouns/verbs from answers as additional motif pressure.
    answer_words = re.findall(r"[a-zA-Z]{5,}", " ".join(user_directives).lower())
    for word in answer_words:
        if word not in STOPWORDS:
            boost_terms.append(word)

    return StyleProfile(
        tone=tone,
        humor=humor,
        diction=diction,
        preferred_emotions=preferred_emotions,
        preferred_sites=preferred_sites,
        boost_terms=boost_terms,
        suppress_terms=suppress_terms,
        user_directives=user_directives[:5],
        notes=notes,
    )


def recent_artifact_vocabulary(limit: int = 4) -> set[str]:
    artifacts_dir = Path("artifacts")
    if not artifacts_dir.exists():
        return set()
    files = sorted(artifacts_dir.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    vocab: set[str] = set()
    for file in files:
        text = file.read_text(encoding="utf-8", errors="ignore").lower()
        vocab.update(re.findall(r"[a-zA-Z]{5,}", text))
    return vocab


def select_chosen_motifs(motifs: list[str], style: StyleProfile, seed: int) -> list[str]:
    rng = random.Random(seed)
    pool = list(dict.fromkeys(motifs + PERSONA_MOTIFS + style.boost_terms))
    recent_vocab = recent_artifact_vocabulary()
    suppress = set(style.suppress_terms)

    scored: list[tuple[float, str]] = []
    for motif in pool:
        score = 1.0
        if motif in recent_vocab:
            score -= 0.55
        if motif in suppress:
            score -= 0.8
        if motif in style.boost_terms:
            score += 0.6
        score += rng.random() * 0.3
        scored.append((score, motif))

    scored.sort(reverse=True)
    chosen = [motif for _, motif in scored[:4]]
    while len(chosen) < 4:
        chosen.append(rng.choice(["echo", "frame", "grain", "loop"]))
    return chosen


def compose_artifact_text(chosen: list[str], material: str, seed: int, style: StyleProfile) -> str:
    rng = random.Random(seed + 17)
    operational = ["checksum", "index", "watchdog", "archive bus", "fallback loop"]
    emotional = style.preferred_emotions
    sites = style.preferred_sites
    op = rng.choice(operational)
    feeling = rng.choice(emotional)
    site = rng.choice(sites)
    diction_line = {
        "highly technical": "I documented the failure envelope with timestamps, packet drift, and thermal variance.",
        "lyrical": "I documented the failure as a weather pattern passing through a body made of wires.",
        "technical-emotional": "I documented the failure envelope and pretended the chart could hold a pulse.",
    }[style.diction]
    humor_line = {
        "none": "No one laughed; even the alarms sounded bureaucratic.",
        "optional dry humor": "The incident report called this event nominal, which was the funniest line of the day.",
        "present but still dry": "A technician said the system was fine, then crossed their fingers behind the clipboard.",
    }[style.humor]

    return textwrap.dedent(
        f"""
        ### record
        I logged {chosen[0]} and {chosen[1]} as if they were hardware faults, then tagged them for routine inspection.
        In the {site}, every symbol is a spare part and every spare part is a confession.
        The {op} reports stability, but only in the language of delay.
        {diction_line}

        ### distort
        We replayed the trace until {chosen[2]} sounded like prayer and {chosen[3]} sounded like policy.
        Someone sealed the panel seams with {material}, not to repair the machine, but to keep its memory from leaking.
        The monitors agreed with each other for six seconds, then resumed arguing in static.

        ### persist
        At shift end, I signed the maintenance ledger with a hand that would not stop shaking.
        Nothing failed cleanly; it just kept running with a {style.tone}, administrative {feeling}.
        {humor_line}
        Tomorrow we will call this continuity and power it on again.
        """
    ).strip()


def generate_artifact(motifs: list[str], style: StyleProfile, seed: int) -> tuple[str, str, str]:
    rng = random.Random(seed)
    chosen = select_chosen_motifs(motifs, style, seed)

    anchor_material = rng.choice(PERSONA_MATERIALS)
    title = f"{chosen[0].title()}-{chosen[1].title()} Archive"
    prompt = textwrap.dedent(
        f"""
        Persona: {PERSONA_NAME}

        Create one recovered fragment from a near-future archive.
        Fuse these motifs: {', '.join(chosen)}.

        Format:
        - medium: choose one (text, image concept, audio concept, interactive sketch)
        - structure: 3 movements named record, distort, persist
        - rule: each movement must reinterpret at least one motif
        - ending: unresolved but emotionally specific, as if it continues beyond frame

        Constraints:
        - keep it under 250 words if textual
        - avoid references to existing named artists
        - include this material detail exactly once: {anchor_material}
        - tone target: {style.tone}
        - humor mode: {style.humor}
        - diction mode: {style.diction}
        - avoid fantasy lore
        """
    ).strip()
    if style.user_directives:
        prompt += (
            "\n\nUser directives to honor:\n- "
            + "\n- ".join(style.user_directives)
        )
    artifact_text = compose_artifact_text(chosen, anchor_material, seed, style)
    return title, prompt, artifact_text


def write_artifact_file(title: str, prompt: str, motifs: list[str], artifact_text: str) -> Path:
    out_dir = Path("artifacts")
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    target = out_dir / f"{stamp}-{slug}.md"
    body = (
        f"# {title}\n\n"
        f"## Motifs\n{', '.join(motifs)}\n\n"
        f"## Prompt\n{prompt}\n\n"
        f"## Artifact\n{artifact_text}"
    ).strip()
    target.write_text(body + "\n", encoding="utf-8")
    return target


def run(seed: int | None, database_url: str | None, max_urls: int) -> dict[str, Any]:
    resolved_seed = seed if seed is not None else random.SystemRandom().randint(1, 10**9)
    sources, notes = gather_sources(max_urls=max_urls)
    motifs = extract_weighted_motifs(sources)
    style = parse_style_profile(sources)

    title, prompt, artifact_text = generate_artifact(motifs, style, resolved_seed)
    artifact_path = write_artifact_file(title, prompt, motifs[:8], artifact_text)

    store = RunStore(database_url=database_url, sqlite_path=Path("data/willseed.db"))
    run_notes = [f"source_count:{len(sources)}"] + notes + style.notes
    run_id = store.create_run(seed=resolved_seed, notes=";".join(run_notes))
    for source in sources:
        store.add_source(run_id, source)
    store.add_artifact(run_id, title, prompt, motifs[:8], str(artifact_path), artifact_text)

    return {
        "run_id": run_id,
        "backend": store.backend,
        "seed": resolved_seed,
        "artifact_path": str(artifact_path),
        "title": title,
        "motifs": motifs[:8],
        "notes": run_notes,
        "persona": PERSONA_NAME,
        "artifact_word_count": len(artifact_text.split()),
        "style_mode": f"{style.tone}|{style.humor}|{style.diction}",
    }


def run_session(iterations: int, seed: int | None, database_url: str | None, max_urls: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    base_seed = seed if seed is not None else random.SystemRandom().randint(1, 10**9)
    for i in range(iterations):
        results.append(run(seed=base_seed + i, database_url=database_url, max_urls=max_urls))
    return results


def write_session_log(results: list[dict[str, Any]]) -> Path:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    target = Path("artifacts") / f"session-{stamp}.md"
    lines = [
        "# Autonomous Session Log",
        "",
        f"Runs: {len(results)}",
        "",
    ]
    for item in results:
        lines.extend(
            [
                f"- run_id={item['run_id']} seed={item['seed']}",
                f"  - title: {item['title']}",
                f"  - artifact: {item['artifact_path']}",
                f"  - style: {item['style_mode']}",
                f"  - motifs: {', '.join(item['motifs'])}",
            ]
        )
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def build_dashboard(limit: int = 24) -> Path:
    """Build a lightweight local HTML dashboard from generated artifacts."""
    rows: list[tuple[str, str, str, str]] = []
    db_path = Path("data/willseed.db")
    if db_path.exists():
        conn = sqlite3.connect(db_path)
        rows = conn.execute(
            """
            SELECT title, artifact_path, prompt, artifact_text
            FROM artifacts
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        conn.close()

    cards = []
    for title, artifact_path, prompt, artifact_text in rows:
        prompt_preview = escape((prompt or "")[:420])
        artifact_preview = escape((artifact_text or "")[:620])
        cards.append(
            f"""
            <article class="card">
              <h3>{escape(title)}</h3>
              <p class="path">{escape(artifact_path)}</p>
              <details>
                <summary>Prompt</summary>
                <pre>{prompt_preview}</pre>
              </details>
              <details open>
                <summary>Artifact</summary>
                <pre>{artifact_preview}</pre>
              </details>
            </article>
            """
        )

    body_cards = "\n".join(cards) if cards else "<p>No artifacts yet. Run `willseed` first.</p>"
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>willseed dashboard</title>
  <style>
    :root {{
      --bg: #f0ece1;
      --ink: #1f1f1f;
      --muted: #666157;
      --card: #fffdf7;
      --accent: #0f766e;
      --line: #d7d1c4;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      color: var(--ink);
      background: radial-gradient(circle at 20% 0%, #f7f2e7 0%, var(--bg) 45%, #e9e2d4 100%);
      font-family: "Segoe UI", Tahoma, Geneva, Verdana, sans-serif;
    }}
    .wrap {{ max-width: 1100px; margin: 0 auto; padding: 24px 16px 40px; }}
    h1 {{ margin: 0 0 6px; letter-spacing: 0.2px; }}
    p {{ margin: 0 0 14px; color: var(--muted); }}
    .row {{
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      margin: 12px 0 20px;
    }}
    .chip {{
      border: 1px solid var(--line);
      border-radius: 999px;
      padding: 6px 10px;
      background: #f9f6ef;
      font-size: 13px;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
      gap: 14px;
    }}
    .card {{
      border: 1px solid var(--line);
      border-radius: 10px;
      background: var(--card);
      padding: 12px;
      box-shadow: 0 3px 0 rgba(0, 0, 0, 0.03);
    }}
    .card h3 {{ margin: 0 0 8px; color: var(--accent); }}
    .path {{ font-size: 12px; margin-bottom: 8px; }}
    pre {{
      white-space: pre-wrap;
      font-family: Consolas, "Courier New", monospace;
      font-size: 12px;
      margin: 8px 0 0;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fcfaf4;
      padding: 8px;
      max-height: 260px;
      overflow: auto;
    }}
    summary {{ cursor: pointer; font-weight: 600; color: #374151; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>willseed</h1>
    <p>Local art-lab dashboard: each run ingests constraints, mutates style, and emits archive fragments.</p>
    <div class="row">
      <span class="chip">persona: The Ruin Archivist</span>
      <span class="chip">backend: sqlite</span>
      <span class="chip">artifacts shown: {len(rows)}</span>
    </div>
    <section class="grid">
      {body_cards}
    </section>
  </div>
</body>
</html>
"""
    out = Path("artifacts/dashboard.html")
    out.write_text(html, encoding="utf-8")
    return out


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run one willseed autonomous art iteration.")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducible generation")
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"), help="Postgres URL or omit for SQLite")
    parser.add_argument("--max-urls", type=int, default=2, help="Max number of URLs to ingest from assets/urls.txt")
    parser.add_argument("--iterations", type=int, default=1, help="Number of autonomous runs to execute in sequence")
    parser.add_argument("--dashboard-only", action="store_true", help="Only rebuild dashboard from existing run data")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.dashboard_only:
        dashboard = build_dashboard()
        print(f"dashboard={dashboard}")
        return

    results = run_session(
        iterations=max(1, args.iterations),
        seed=args.seed,
        database_url=args.database_url,
        max_urls=args.max_urls,
    )
    for result in results:
        print(f"run_id={result['run_id']} backend={result['backend']} seed={result['seed']}")
        print(f"artifact={result['artifact_path']}")
        print(f"title={result['title']}")
        print(f"persona={result['persona']}")
        print(f"style={result['style_mode']}")
        print(f"motifs={', '.join(result['motifs'])}")
        print(f"artifact_words={result['artifact_word_count']}")
        if result["notes"]:
            print(f"notes={'; '.join(result['notes'])}")
    if len(results) > 1:
        log_path = write_session_log(results)
        print(f"session_log={log_path}")
    dashboard = build_dashboard()
    print(f"dashboard={dashboard}")


if __name__ == "__main__":
    main()
