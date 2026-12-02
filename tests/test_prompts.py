import pytest

from agentlab.config import REPO_ROOT
from agentlab.prompts import load_prompt


def test_parses_version_and_strips_it(tmp_path):
    (tmp_path / "x.md").write_text("<!-- version: 3 -->\n\nBe brief.\n", encoding="utf-8")
    prompt = load_prompt("x", tmp_path)
    assert (prompt.name, prompt.version, prompt.text) == ("x", "3", "Be brief.")


def test_missing_version_line(tmp_path):
    (tmp_path / "x.md").write_text("Be brief.\n", encoding="utf-8")
    with pytest.raises(ValueError, match="version"):
        load_prompt("x", tmp_path)


@pytest.mark.parametrize("name", ["react", "mcp_agent", "drafter", "rag"])
def test_every_agent_prompt_loads(name):
    prompt = load_prompt(name, REPO_ROOT / "prompts")
    assert prompt.version and prompt.text


def test_drafter_prompt_has_document_slot():
    assert "{document}" in load_prompt("drafter", REPO_ROOT / "prompts").text


def test_rag_prompt_states_the_exact_refusal():
    from agentlab.rag.agent import REFUSAL

    assert REFUSAL in load_prompt("rag", REPO_ROOT / "prompts").text
