"""python -m agentlab.rag: ask questions about the document."""

from agentlab.cli import chat, load_config
from agentlab.models import get_chat_model, get_embeddings
from agentlab.prompts import load_prompt
from agentlab.rag.agent import build_graph
from agentlab.rag.ingest import ensure_store
from agentlab.rag.retrieve import make_retrieve_tool, store_search


def main() -> None:
    config = load_config()
    print(f"Opening the store for {config.rag_document.name} …")
    try:
        store, rebuilt = ensure_store(config, get_embeddings(config))
    except FileNotFoundError as error:
        raise SystemExit(str(error)) from None
    print("Built the store." if rebuilt else "Reusing the store.")

    prompt = load_prompt("rag", config.prompts_dir)
    tool = make_retrieve_tool(store_search(store, config.retriever_k))
    graph = build_graph(get_chat_model(config), tool, prompt.text, max_steps=config.max_steps)
    chat(graph, f"RAG agent ({config.llm_provider}:{config.llm_model})")


if __name__ == "__main__":
    main()
