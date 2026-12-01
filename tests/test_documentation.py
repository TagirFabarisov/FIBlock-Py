"""The documentation is executed, so that it cannot drift from the library.

* Every ```` ```python ```` block of ``README.md``, ``docs/*.md`` and
  ``examples/README.md`` is run on its own, in a fresh namespace, as a reader
  who pastes it into a file would run it.
* When such a block is directly followed by a ```` ```text ```` block, that
  block is the printed output and must match exactly.
* Every relative link must lead to an existing file, and every link to a
  section of a document to an existing heading.
* The tables of the reference list every fault type, event, effect and
  distribution of the library with the parameters it really has.

The documents are looked for next to the ``tests`` directory, as in the
repository and in the source distribution. When the tests are copied
elsewhere without them, these tests are skipped.
"""
import contextlib
import io
import re
from pathlib import Path

import pytest

import fiblock
import fiblock.core.spec as spec_module
from fiblock._catalogue import signature

ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS = [p for p in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md")), ROOT / "examples" / "README.md",
                         ROOT / "CHANGELOG.md"] if p.is_file()]

pytestmark = pytest.mark.skipif(not (ROOT / "README.md").is_file() or not (ROOT / "docs").is_dir(),
                                reason="README.md and docs/ are not next to the tests directory")


def read(path):
    return path.read_text(encoding="utf-8")


def code_blocks(path):
    """``(line number, language, text, following block or None)`` for every fenced block of a document."""
    lines = read(path).splitlines()
    blocks, i = [], 0
    while i < len(lines):
        if lines[i].startswith("```") and lines[i].strip() != "```":
            language, start, body = lines[i].strip()[3:], i + 1, []
            i += 1
            while i < len(lines) and lines[i].strip() != "```":
                body.append(lines[i])
                i += 1
            blocks.append([start, language, "\n".join(body), None, i + 1])
        i += 1
    for block, following in zip(blocks, blocks[1:]):
        between = lines[block[4]:following[0] - 1]
        if all(not line.strip() for line in between):
            block[3] = following
    return [(start, language, text, None if nxt is None else (nxt[1], nxt[2])) for start, language, text, nxt, _ in blocks]


PYTHON_BLOCKS = [pytest.param(path, start, text, following, id=f"{path.relative_to(ROOT).as_posix()}:{start}")
                 for path in DOCUMENTS for start, language, text, following in code_blocks(path) if language == "python"]


def test_the_documents_contain_python_blocks_to_run():
    names = {p.values[0].relative_to(ROOT).as_posix() for p in PYTHON_BLOCKS}
    assert {"README.md", "docs/USER_GUIDE.md", "docs/REFERENCE.md"} <= names


@pytest.mark.parametrize("path, start, text, following", PYTHON_BLOCKS)
def test_python_block_runs_on_its_own_and_prints_what_the_document_shows(path, start, text, following, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)                        # a block that writes a file writes it here
    built_in = {name: cls for name, cls in spec_module._REGISTRY.items() if cls.__module__.startswith("fiblock.")}
    monkeypatch.setattr(spec_module, "_REGISTRY", built_in)   # as in a new process: no class registered by another test
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        exec(compile(text, f"{path.name}, line {start}", "exec"), {"__name__": "__main__"})
    if following is not None and following[0] == "text":
        shown = [line.rstrip() for line in following[1].strip("\n").splitlines()]
        got = [line.rstrip() for line in printed.getvalue().strip("\n").splitlines()]
        assert got == shown, f"{path.name}, line {start}: the printed output differs from the block shown after the code"


# --------------------------------------------------------------------- links
def heading_anchors(path):
    """The anchors GitHub gives to the headings of a Markdown document."""
    anchors, in_code = set(), False
    for line in read(path).splitlines():
        if line.startswith("```"):
            in_code = not in_code
        if in_code or not line.startswith("#"):
            continue
        title = re.sub(r"`", "", line.lstrip("#").strip()).lower()
        anchors.add(re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", title)))
    return anchors


def links(path):
    text = re.sub(r"```.*?```", "", read(path), flags=re.S)
    return re.findall(r"\[[^\]]*\]\(([^)\s]+)\)", text)


@pytest.mark.parametrize("path", DOCUMENTS, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_relative_links_lead_somewhere(path):
    broken = []
    for target in links(path):
        if re.match(r"[a-z]+:", target):               # http:, https:, mailto: are not followed here
            continue
        file_part, _, anchor = target.partition("#")
        destination = path if not file_part else (path.parent / file_part)
        if not destination.exists():
            broken.append(target)
        elif anchor and destination.suffix == ".md" and anchor not in heading_anchors(destination):
            broken.append(target)
    assert not broken, f"{path.name}: links that lead nowhere: {broken}"


@pytest.mark.parametrize("path", DOCUMENTS, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_no_path_of_one_particular_computer(path):
    assert not re.search(r"/Users/|/home/|[A-Z]:\\\\Users", read(path))


# ------------------------------------------- the reference against the library
def test_the_reference_lists_every_building_block_with_its_real_parameters():
    reference = read(ROOT / "docs" / "REFERENCE.md")
    missing = [signature(cls) for group in fiblock.catalogue().values() for cls in group.values()
               if cls.__module__.startswith("fiblock.") and f"`{signature(cls)}`" not in reference]
    assert not missing, f"docs/REFERENCE.md does not show these as they are in the library: {missing}"
    for cls in (fiblock.Trigger, fiblock.TabulatedRate):
        assert f"`{signature(cls)}`" in reference


def test_the_reference_names_every_public_name():
    reference = read(ROOT / "docs" / "REFERENCE.md")
    absent = [name for name in fiblock.__all__ if not re.search(rf"\b{re.escape(name)}\b", reference)]
    assert not absent, f"public names that docs/REFERENCE.md never mentions: {absent}"


def test_the_version_is_the_same_everywhere():
    changelog = read(ROOT / "CHANGELOG.md")
    assert re.search(rf"^## {re.escape(fiblock.__version__)}\b", changelog, flags=re.M), "CHANGELOG.md has no section for this version"
    citation = ROOT / "CITATION.cff"
    if citation.is_file():
        assert re.search(rf'^version: "?{re.escape(fiblock.__version__)}"?\s*$', read(citation), flags=re.M)
