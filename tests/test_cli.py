import pytest
from langchain_core.messages import AIMessage

from agentlab import cli, react


def feed(monkeypatch, *lines):
    """Make input() return these lines, then raise EOFError."""
    answers = iter(lines)

    def fake_input(prompt=""):
        try:
            return next(answers)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", fake_input)


@pytest.mark.parametrize("line", ["exit", "QUIT", "   "])
def test_exit_words(monkeypatch, line):
    feed(monkeypatch, line)
    assert cli.read_line("> ") is None


def test_keyboard_interrupt_exits(monkeypatch):
    def interrupt(prompt=""):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupt)
    assert cli.read_line("> ") is None


def test_chat_keeps_history_and_resets_steps(monkeypatch, scripted, capsys):
    feed(monkeypatch, "first", "second")
    model = scripted(AIMessage("one"), AIMessage("two"))
    state = cli.chat(react.build_graph(model, "calc"), "Test")
    second_call = model.calls[1]
    assert [m.content for m in second_call[1:]] == ["first", "one", "second"]
    assert state["steps"] == 1
    out = capsys.readouterr().out
    assert "Agent: one" in out and "Agent: two" in out


def test_chat_carry_and_stop(monkeypatch, scripted):
    feed(monkeypatch, "a", "b", "c")
    seen = []

    class Graph:
        async def ainvoke(self, run_input):
            seen.append(run_input.get("extra"))
            turn = len(seen)
            return {"messages": [AIMessage(f"turn {turn}")], "extra": turn}

    state = cli.chat(
        Graph(), "Test", carry=lambda s: {"extra": s.get("extra")}, stop=lambda s: s["extra"] == 2
    )
    assert seen == [None, 1]
    assert state["extra"] == 2


def test_load_config_error_exits(monkeypatch):
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    with pytest.raises(SystemExit, match="Configuration error"):
        cli.load_config()


def test_react_main_runs_a_conversation(monkeypatch, scripted, capsys):
    import agentlab.models

    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    model = scripted(AIMessage("Answer: 4"))
    monkeypatch.setattr(agentlab.models, "get_chat_model", lambda config: model)
    feed(monkeypatch, "2+2")
    react.main()
    assert "Agent: Answer: 4" in capsys.readouterr().out
