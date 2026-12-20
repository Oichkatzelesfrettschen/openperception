"""Tests for source-cache related-doc link validation."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from source_cache_links import validate_source_cache_links


def write_source_cache(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def test_validate_source_cache_links_accepts_report_and_notes_links(
    tmp_path: Path,
) -> None:
    source_cache = tmp_path / "docs" / "external_sources" / "topic_source_cache.md"
    report = tmp_path / "research" / "topic" / "REPORT.md"
    notes = tmp_path / "research" / "topic" / "primary_source_notes.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(f"# report\n\n- [Cache]({source_cache})\n", encoding="utf-8")
    notes.write_text(f"# notes\n\n- [Cache]({source_cache})\n", encoding="utf-8")
    write_source_cache(
        source_cache,
        "\n".join(
            [
                "# Topic Source Cache",
                "",
                f"- [Report]({report})",
                f"- [Notes]({notes})",
            ]
        ),
    )

    assert validate_source_cache_links(tmp_path) == []


def test_validate_source_cache_links_accepts_single_papers_link(tmp_path: Path) -> None:
    source_cache = tmp_path / "docs" / "external_sources" / "topic_source_cache.md"
    paper_doc = tmp_path / "papers" / "topic_compendium.md"
    paper_doc.parent.mkdir(parents=True, exist_ok=True)
    paper_doc.write_text(
        f"# compendium\n\n- [Cache]({source_cache})\n", encoding="utf-8"
    )
    write_source_cache(
        source_cache,
        f"# Topic Source Cache\n\n- [Compendium]({paper_doc})\n",
    )

    assert validate_source_cache_links(tmp_path) == []


def test_validate_source_cache_links_rejects_registry_only_links(
    tmp_path: Path,
) -> None:
    registry = tmp_path / "docs" / "external_sources" / "paper_corpus_registry.md"
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text("# registry\n", encoding="utf-8")
    write_source_cache(
        tmp_path / "docs" / "external_sources" / "topic_source_cache.md",
        f"# Topic Source Cache\n\n- [Registry]({registry})\n",
    )

    errors = validate_source_cache_links(tmp_path)

    assert any(
        "must link to at least one research-facing repo doc" in error
        for error in errors
    )


def test_validate_source_cache_links_rejects_missing_target(tmp_path: Path) -> None:
    missing = tmp_path / "research" / "topic" / "REPORT.md"
    write_source_cache(
        tmp_path / "docs" / "external_sources" / "topic_source_cache.md",
        f"# Topic Source Cache\n\n- [Missing]({missing})\n",
    )

    errors = validate_source_cache_links(tmp_path)

    assert any("links to missing repo path" in error for error in errors)


def test_validate_source_cache_links_rejects_master_index_only(tmp_path: Path) -> None:
    master_index = tmp_path / "MASTER_INDEX.md"
    master_index.write_text("# index\n", encoding="utf-8")
    write_source_cache(
        tmp_path / "docs" / "external_sources" / "topic_source_cache.md",
        f"# Topic Source Cache\n\n- [Index]({master_index})\n",
    )

    errors = validate_source_cache_links(tmp_path)

    assert any(
        "must link to at least one research-facing repo doc" in error
        for error in errors
    )


def test_validate_source_cache_links_rejects_missing_backlink(tmp_path: Path) -> None:
    source_cache = tmp_path / "docs" / "external_sources" / "topic_source_cache.md"
    report = tmp_path / "research" / "topic" / "REPORT.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("# report\n", encoding="utf-8")
    write_source_cache(
        source_cache,
        f"# Topic Source Cache\n\n- [Report]({report})\n",
    )

    errors = validate_source_cache_links(tmp_path)

    assert any("must link back to its source-cache doc" in error for error in errors)


def test_validate_source_cache_links_accepts_relative_links(tmp_path: Path) -> None:
    source_cache = tmp_path / "docs" / "external_sources" / "topic_source_cache.md"
    report = tmp_path / "research" / "topic" / "REPORT.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        "# report\n\n- [Cache](../../docs/external_sources/topic_source_cache.md)\n",
        encoding="utf-8",
    )
    write_source_cache(
        source_cache,
        "# Topic Source Cache\n\n- [Report](../../research/topic/REPORT.md#scope)\n",
    )

    assert validate_source_cache_links(tmp_path) == []


def test_validate_source_cache_links_rejects_missing_relative_target(
    tmp_path: Path,
) -> None:
    write_source_cache(
        tmp_path / "docs" / "external_sources" / "topic_source_cache.md",
        "# Topic Source Cache\n\n- [Missing](../../research/topic/REPORT.md)\n",
    )

    errors = validate_source_cache_links(tmp_path)

    assert any("links to missing repo path" in error for error in errors)


def test_validate_source_cache_links_skips_external_urls(tmp_path: Path) -> None:
    write_source_cache(
        tmp_path / "docs" / "external_sources" / "topic_source_cache.md",
        "# Topic Source Cache\n\n- [Paper](https://doi.org/10.1000/x)\n",
    )

    errors = validate_source_cache_links(tmp_path)

    assert not any("links to missing repo path" in error for error in errors)
    assert any(
        "must link to at least one research-facing repo doc" in error
        for error in errors
    )


def _cache_with_report(tmp_path: Path, link_line: str) -> None:
    report = tmp_path / "research" / "topic" / "REPORT MAIN.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        "# report\n\n- [Cache](<../../docs/external_sources/topic_source_cache.md>)\n",
        encoding="utf-8",
    )
    write_source_cache(
        tmp_path / "docs" / "external_sources" / "topic_source_cache.md",
        f"# Topic Source Cache\n\n{link_line}\n",
    )


@pytest.mark.parametrize(
    "link_line",
    [
        '- [Report](<../../research/topic/REPORT MAIN.md> "the report")',
        "- [Report](../../research/topic/REPORT%20MAIN.md)",
        "- [Report][report]\n\n[report]: <../../research/topic/REPORT MAIN.md>",
    ],
)
def test_validate_source_cache_links_reads_renderer_link_forms(
    tmp_path: Path, link_line: str
) -> None:
    _cache_with_report(tmp_path, link_line)

    assert validate_source_cache_links(tmp_path) == []


@pytest.mark.parametrize(
    "example",
    [
        "`[Example](../../research/topic/MISSING.md)`",
        "```markdown\n[Example](../../research/topic/MISSING.md)\n```",
        "<!-- [Example](../../research/topic/MISSING.md) -->",
    ],
)
def test_validate_source_cache_links_ignores_code_and_comments(
    tmp_path: Path, example: str
) -> None:
    _cache_with_report(
        tmp_path,
        f"{example}\n\n- [Report](<../../research/topic/REPORT MAIN.md>)",
    )

    assert validate_source_cache_links(tmp_path) == []


def test_validate_source_cache_links_reads_git_tracked_pages_through_symlink(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    _cache_with_report(repo, "- [Report](<../../research/topic/REPORT MAIN.md>)")
    untracked = repo / "docs" / "external_sources" / "untracked_source_cache.md"
    untracked.write_text("# Untracked\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "add", "docs/external_sources/topic_source_cache.md"],
        check=True,
    )
    link = tmp_path / "link"
    link.symlink_to(repo, target_is_directory=True)

    assert validate_source_cache_links(link) == []


@pytest.mark.parametrize(
    "text",
    [
        "One `tick opens here.\n\n- [Report](<../../research/topic/REPORT MAIN.md>)\n\nA `tick closes here.",
        "Mention `<!--` in code.\n\n- [Report](<../../research/topic/REPORT MAIN.md>)\n\nThen `-->` again.",
        "~~~\n[Example](../../research/topic/MISSING.md)\n~~~~\n\n- [Report](<../../research/topic/REPORT MAIN.md>)",
        "- [Report](../../research/topic/REPORT%20MAIN.md?plain=1#scope)",
    ],
)
def test_validate_source_cache_links_keeps_real_links_beside_code(
    tmp_path: Path, text: str
) -> None:
    _cache_with_report(tmp_path, text)

    assert validate_source_cache_links(tmp_path) == []


def test_validate_source_cache_links_reads_drive_letter_as_path(tmp_path: Path) -> None:
    _cache_with_report(
        tmp_path,
        "- [Report](<../../research/topic/REPORT MAIN.md>)\n- [Drive](C:/MISSING.md)",
    )

    errors = validate_source_cache_links(tmp_path)

    assert any(
        "links to missing repo path" in error and "MISSING.md" in error
        for error in errors
    )
