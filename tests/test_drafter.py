import pytest
from conftest import tool_call
from langchain_core.messages import AIMessage, HumanMessage

from agentlab.drafter import build_graph, draft_path, make_tools


@pytest.mark.parametrize("name", ["notes.md", "my draft-1.txt", "a_b.c"])
def test_draft_path_accepts_plain_names(tmp_path, name):
    assert draft_path(tmp_path, name) == (tmp_path / name).resolve()


@pytest.mark.parametrize(
    "name",
    ["../escape.txt", "sub/dir.txt", "..", ".", "", "C:\\abs.txt", "/etc/passwd", "a\\b.txt"],
)
def test_draft_path_rejects_paths_and_traversal(tmp_path, name):
    with pytest.raises(ValueError):
        draft_path(tmp_path, name)


def run(model, drafts_dir, document=""):
    graph = build_graph(model, "Document: {document}", drafts_dir)
    return graph.invoke({"messages": [HumanMessage("go")], "steps": 0, "document": document})


def test_update_changes_document_in_state(scripted, tmp_path):
    state = run(scripted(tool_call("update", {"content": "Hello"}), AIMessage("ok")), tmp_path)
    assert state["document"] == "Hello"
    assert not state.get("saved_to")


def test_current_document_goes_into_system_prompt(scripted, tmp_path):
    model = scripted(AIMessage("ok"))
    run(model, tmp_path, document="Draft text")
    assert model.calls[0][0].content == "Document: Draft text"


def test_empty_document_shown_as_empty(scripted, tmp_path):
    model = scripted(AIMessage("ok"))
    run(model, tmp_path)
    assert model.calls[0][0].content == "Document: (empty)"


def test_save_writes_file_and_ends_run(scripted, tmp_path):
    drafts = tmp_path / "drafts"  # created on first save
    model = scripted(tool_call("save", {"filename": "note.md"}), AIMessage("not reached"))
    state = run(model, drafts, document="Final text")
    assert (drafts / "note.md").read_text(encoding="utf-8") == "Final text"
    assert state["saved_to"] == str((drafts / "note.md").resolve())
    assert state["messages"][-1].type == "tool"
    assert len(model.responses) == 1


def test_rejected_save_does_not_end_run(scripted, tmp_path):
    model = scripted(tool_call("save", {"filename": "../x.md"}), AIMessage("bad name"))
    state = run(model, tmp_path, document="text")
    assert state["messages"][2].status == "error"
    assert not state.get("saved_to")
    assert not (tmp_path.parent / "x.md").exists()
    assert state["messages"][-1].content == "bad name"


def test_load_replaces_document(scripted, tmp_path):
    (tmp_path / "old.md").write_text("Loaded text", encoding="utf-8")
    state = run(scripted(tool_call("load", {"filename": "old.md"}), AIMessage("ok")), tmp_path)
    assert state["document"] == "Loaded text"


def test_load_missing_file_is_error(scripted, tmp_path):
    state = run(scripted(tool_call("load", {"filename": "nope.md"}), AIMessage("ok")), tmp_path)
    assert state["messages"][2].status == "error"
    assert "No draft named" in state["messages"][2].content


def test_list_files(tmp_path):
    list_files = {t.name: t for t in make_tools(tmp_path)}["list_files"]
    assert list_files.invoke({}) == "No drafts yet."
    (tmp_path / "b.md").write_text("", encoding="utf-8")
    (tmp_path / "a.md").write_text("", encoding="utf-8")
    (tmp_path / "subdir").mkdir()
    assert list_files.invoke({}) == "a.md\nb.md"


def test_update_and_save_in_one_step_saves_the_update(scripted, tmp_path):
    """A model may send update + save in one step (qwen2.5:3b makes several calls per step
    on the calculator). Run in parallel, save wrote the document as it was before the
    update; the loop's sequential_tools option runs them in order."""
    one_step = AIMessage(
        "",
        tool_calls=[
            {"name": "update", "args": {"content": "milk, eggs, bread"}, "id": "c1"},
            {"name": "save", "args": {"filename": "list.md"}, "id": "c2"},
        ],
    )
    state = run(scripted(one_step), tmp_path)
    assert (tmp_path / "list.md").read_text(encoding="utf-8") == "milk, eggs, bread"
    assert state["document"] == "milk, eggs, bread"
    assert [m.tool_call_id for m in state["messages"] if m.type == "tool"] == ["c1", "c2"]


def test_failed_call_in_a_step_does_not_stop_the_next(scripted, tmp_path):
    one_step = AIMessage(
        "",
        tool_calls=[
            {"name": "load", "args": {"filename": "missing.md"}, "id": "c1"},
            {"name": "update", "args": {"content": "fresh"}, "id": "c2"},
        ],
    )
    state = run(scripted(one_step, AIMessage("ok")), tmp_path)
    statuses = [m.status for m in state["messages"] if m.type == "tool"]
    assert statuses == ["error", "success"]
    assert state["document"] == "fresh"
