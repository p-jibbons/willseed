from willseed.engine import (
    PERSONA_NAME,
    SourceRecord,
    extract_motifs,
    extract_tasks_signal,
    extract_weighted_motifs,
    generate_artifact,
    parse_style_profile,
    run_session,
    select_chosen_motifs,
)


def test_extract_motifs_returns_signal_words() -> None:
    text = "memory memory signal texture memory drift signal archive"
    motifs = extract_motifs(text, top_n=3)
    assert motifs[0] == "memory"
    assert "signal" in motifs


def test_generate_artifact_is_deterministic_with_seed() -> None:
    motifs = ["memory", "texture", "signal", "drift", "archive"]
    sources = [SourceRecord(name="TASKS.md", kind="local", content="")]
    style = parse_style_profile(sources)
    title1, prompt1, piece1 = generate_artifact(motifs, style, seed=42)
    title2, prompt2, piece2 = generate_artifact(motifs, style, seed=42)
    assert title1 == title2
    assert prompt1 == prompt2
    assert piece1 == piece2
    assert PERSONA_NAME in prompt1
    assert "record, distort, persist" in prompt1


def test_generated_artifact_has_three_movements() -> None:
    style = parse_style_profile([SourceRecord(name="TASKS.md", kind="local", content="")])
    _, _, piece = generate_artifact(["memory", "texture", "signal", "drift"], style, seed=7)
    assert "### record" in piece
    assert "### distort" in piece
    assert "### persist" in piece


def test_weighted_motifs_prioritize_tasks_signal() -> None:
    sources = [
        SourceRecord(name="README.md", kind="local", content="anchor anchor drift"),
        SourceRecord(name="TASKS.md", kind="local", content="spark spark spark"),
    ]
    motifs = extract_weighted_motifs(sources, top_n=2)
    assert motifs[0] == "spark"


def test_parse_style_profile_applies_task_cues() -> None:
    sources = [
        SourceRecord(
            name="TASKS.md",
            kind="local",
            content="Directive: more technical\nDirective: less humor\nDirective: darker",
        ),
    ]
    style = parse_style_profile(sources)
    assert style.diction == "highly technical"
    assert style.humor == "none"
    assert style.tone == "severe"


def test_parse_style_profile_reads_answer_lines() -> None:
    sources = [
        SourceRecord(name="TASKS.md", kind="local", content="Answer: documentary realism\nAnswer: strong intensity"),
    ]
    style = parse_style_profile(sources)
    assert "documentary realism" in style.user_directives
    assert "intensity" in " ".join(style.boost_terms)


def test_select_chosen_motifs_respects_suppression() -> None:
    sources = [
        SourceRecord(name="TASKS.md", kind="local", content="Directive: less ritual"),
    ]
    style = parse_style_profile(sources)
    chosen = select_chosen_motifs(["ritual", "signal", "decay", "memory"], style, seed=99)
    assert "ritual" not in chosen[:2]


def test_template_text_does_not_trigger_without_explicit_input() -> None:
    template_like = "Write explicit directives as `Directive: ...` lines.\n- [ ] more technical\n- [ ] less humor"
    style = parse_style_profile([SourceRecord(name="TASKS.md", kind="local", content=template_like)])
    assert style.diction == "technical-emotional"
    assert style.humor == "optional dry humor"


def test_extract_tasks_signal_only_returns_user_content() -> None:
    raw = (
        "1. Which output form?\n"
        "Answer: interactive sketch\n"
        "- [ ] more technical\n"
        "- [x] darker\n"
        "Directive: less humor\n"
    )
    signal = extract_tasks_signal(raw)
    assert "interactive sketch" in signal
    assert "darker" in signal
    assert "less humor" in signal
    assert "Which output form" not in signal


def test_run_session_returns_multiple_results() -> None:
    results = run_session(iterations=2, seed=900, database_url=None, max_urls=0)
    assert len(results) == 2
    assert results[0]["seed"] == 900
    assert results[1]["seed"] == 901
