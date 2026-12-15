"""Read a SKILL.md the way a skill author thinks about it.

OpenMinion has its own parser; this one is deliberately independent so Rehearsal can
compare "what the author wrote" with "what the runtime kept and delivered".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*\S)\s*$")
_CHECK_SECTION = re.compile(r"^(checks?|acceptance( criteria)?|success criteria|verification|definition of done|stop conditions|expected output)$", re.I)
_PROCEDURE_SECTION = re.compile(r"^(procedure|steps|workflow|instructions|how to|recipe)$", re.I)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z`\"'(])")
_TRIGGER_LINE = re.compile(r"\*\*triggers?:\*\*\s*(.+)$", re.I)


def normalize(text: str) -> str:
    """Lowercase, drop markdown punctuation and collapse whitespace for substring checks."""
    text = re.sub(r"[`*_>#:]", " ", text.lower())
    text = re.sub(r"^\s*(?:[-+]|\d+[.)])\s+", " ", text, flags=re.M)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class SkillDoc:
    path: Path
    front_matter: dict[str, Any]
    body: str
    sections: dict[str, str]
    declared_id: str
    title: str
    description: str
    triggers: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)

    @property
    def folder(self) -> Path:
        return self.path.parent

    @property
    def approx_tokens(self) -> int:
        return approx_tokens(self.body)

    def recipe_units(self) -> list[tuple[str, str]]:
        """The parts a model needs to follow the recipe: every step and every check."""
        units = [("step", s) for s in self.steps]
        units += [("check", c) for c in self.checks]
        return units


def approx_tokens(text: str) -> int:
    return max(1, round(len(text) / 4)) if text else 0


def _split_sections(body: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {}
    current = "_preamble"
    sections[current] = []
    for line in body.splitlines():
        m = _HEADING.match(line)
        if m and len(m.group(1)) == 1:
            current = m.group(2).strip()
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip() or k != "_preamble"}


def _list_items(text: str) -> list[str]:
    return [m.group(1).strip() for line in text.splitlines() if (m := _LIST_ITEM.match(line))]


def _sentences(text: str) -> list[str]:
    """Prose sections (no list, no sub-headings): each sentence is one part of the recipe."""
    flat = " ".join(line.strip() for line in text.splitlines() if line.strip() and not _HEADING.match(line))
    return [s.strip() for s in _SENTENCE.split(flat) if len(s.strip()) > 12]


def _steps(text: str) -> list[str]:
    """Steps are H2/H3 headings (with their first line) or numbered/bulleted items."""
    lines = text.splitlines()
    steps: list[str] = []
    for i, line in enumerate(lines):
        m = _HEADING.match(line)
        if m and len(m.group(1)) >= 2:
            detail = next((l.strip() for l in lines[i + 1 :] if l.strip() and not _HEADING.match(l)), "")
            steps.append(f"{m.group(2).strip()}: {detail}" if detail else m.group(2).strip())
    return steps or _list_items(text) or _sentences(text)


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    return [str(value)]


def load_skill(path: str | Path) -> SkillDoc:
    p = Path(path)
    if p.is_dir():
        p = p / "SKILL.md"
    if not p.is_file():
        raise FileNotFoundError(f"no SKILL.md at {p}")
    text = p.read_text(encoding="utf-8")
    fm: dict[str, Any] = {}
    body = text
    m = _FRONT_MATTER.match(text)
    if m:
        loaded = yaml.safe_load(m.group(1)) or {}
        fm = loaded if isinstance(loaded, dict) else {}
        body = text[m.end() :]
    sections = _split_sections(body)

    checks: list[str] = []
    steps: list[str] = []
    for heading, content in sections.items():
        if not checks and _CHECK_SECTION.match(heading):
            checks = _list_items(content) or _sentences(content)
        if not steps and _PROCEDURE_SECTION.match(heading):
            steps = _steps(content)

    triggers = _as_list(fm.get("when_to_use")) + _as_list(fm.get("triggers"))
    for content in sections.values():
        for line in content.splitlines():
            tm = _TRIGGER_LINE.search(line)
            if tm:
                triggers += [t.strip(" .") for t in tm.group(1).split(",") if t.strip(" .")]

    declared = str(fm.get("id") or fm.get("skill_id") or "").strip()
    if not declared:
        meta_id = re.search(r"`skill_id`:\s*`([^`]+)`", body)
        declared = meta_id.group(1) if meta_id else p.parent.name
    title = str(fm.get("name") or fm.get("title") or declared).strip()
    description = str(fm.get("description") or "").strip()
    if not description:
        purpose = sections.get("Purpose") or sections.get("_preamble") or ""
        description = " ".join(purpose.split())[:300]

    return SkillDoc(
        path=p,
        front_matter=fm,
        body=body,
        sections=sections,
        declared_id=declared,
        title=title,
        description=description,
        triggers=list(dict.fromkeys(triggers)),
        checks=checks,
        steps=steps,
    )
