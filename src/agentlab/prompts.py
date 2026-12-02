"""Versioned prompts, one Markdown file per agent in `prompts/`.

Each file starts with a version line, `<!-- version: N -->`, which is stripped from the text
and recorded in every eval result.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

VERSION_LINE = re.compile(r"^<!--\s*version:\s*(\S+)\s*-->\s*$")


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    text: str


def load_prompt(name: str, prompts_dir: Path) -> Prompt:
    path = prompts_dir / f"{name}.md"
    first, _, rest = path.read_text(encoding="utf-8").partition("\n")
    match = VERSION_LINE.match(first)
    if match is None:
        raise ValueError(f"{path} must start with a '<!-- version: N -->' line")
    return Prompt(name=name, version=match.group(1), text=rest.strip())
