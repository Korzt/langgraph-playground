"""Drafter: a document-editing agent, on the shared loop.

    python -m agentlab.drafter

The document lives in the graph state (no module-level global). Files are confined to
the drafts directory, and the conversation ends when `save` succeeds.
"""

import re
from pathlib import Path
from typing import Annotated

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import ToolMessage
from langchain_core.tools import InjectedToolCallId, tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from agentlab.loop import LoopState, build_tool_agent

FILENAME = re.compile(r"^[\w\-. ]+$")


class DrafterState(LoopState, total=False):
    document: str
    saved_to: str


def draft_path(drafts_dir: Path, filename: str) -> Path:
    """The file's path inside `drafts_dir`. Raises ValueError for anything else."""
    if not FILENAME.match(filename) or filename.strip(". ") == "":
        raise ValueError(
            f"Invalid filename {filename!r}: use letters, digits, spaces, '-', '_' and '.'."
        )
    root = drafts_dir.resolve()
    path = (root / filename).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError(f"{filename!r} is outside the drafts directory.")
    return path


def make_tools(drafts_dir: Path):
    @tool
    def update(content: str, tool_call_id: Annotated[str, InjectedToolCallId]) -> Command:
        """Replace the whole document with `content` (send the complete new text)."""
        return Command(
            update={
                "document": content,
                "messages": [ToolMessage("Document updated.", tool_call_id=tool_call_id)],
            }
        )

    @tool
    def save(
        filename: str,
        state: Annotated[dict, InjectedState],
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> Command:
        """Save the current document to `filename` in the drafts directory."""
        path = draft_path(drafts_dir, filename)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(state.get("document", ""), encoding="utf-8")
        return Command(
            update={
                "saved_to": str(path),
                "messages": [ToolMessage(f"Saved to {path.name}.", tool_call_id=tool_call_id)],
            }
        )

    @tool
    def load(filename: str, tool_call_id: Annotated[str, InjectedToolCallId]) -> Command:
        """Load `filename` from the drafts directory as the current document."""
        path = draft_path(drafts_dir, filename)
        if not path.is_file():
            raise FileNotFoundError(f"No draft named {filename!r}.")
        return Command(
            update={
                "document": path.read_text(encoding="utf-8"),
                "messages": [ToolMessage(f"Loaded {path.name}.", tool_call_id=tool_call_id)],
            }
        )

    @tool
    def list_files() -> str:
        """List the drafts that can be loaded."""
        files = sorted(p.name for p in drafts_dir.glob("*") if p.is_file())
        return "\n".join(files) if files else "No drafts yet."

    return [update, save, load, list_files]


def build_graph(model: BaseChatModel, system: str, drafts_dir: Path, *, max_steps: int = 10):
    """`system` may contain `{document}`, replaced with the current document each turn."""

    def system_for(state) -> str:
        return system.replace("{document}", state.get("document") or "(empty)")

    return build_tool_agent(
        model,
        make_tools(drafts_dir),
        system_for,
        max_steps=max_steps,
        state_schema=DrafterState,
        done=lambda state: bool(state.get("saved_to")),
        sequential_tools=True,  # update-then-save in one step must save the update
    )


def main() -> None:
    from agentlab.cli import chat, load_config
    from agentlab.models import get_chat_model
    from agentlab.prompts import load_prompt

    config = load_config()
    prompt = load_prompt("drafter", config.prompts_dir)
    graph = build_graph(
        get_chat_model(config), prompt.text, config.drafts_dir, max_steps=config.max_steps
    )
    state = chat(
        graph,
        f"Drafter ({config.llm_provider}:{config.llm_model})",
        carry=lambda s: {"document": s.get("document", "")},
        stop=lambda s: bool(s.get("saved_to")),
    )
    if state.get("saved_to"):
        print(f"\nSaved: {state['saved_to']}")


if __name__ == "__main__":
    main()
