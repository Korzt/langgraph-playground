"""HTTP API for the RAG agent.

    uvicorn agentlab.api:app --port 8000

- `POST /ask` `{"question": "..."}` → the answer, the pages it cites, the pages retrieved,
  and whether it refused.
- `GET /health` → 200 once the vector store is ready (it's built at start-up if missing).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

from agentlab.config import Config
from agentlab.prompts import Prompt
from agentlab.rag.agent import build_graph, cited_pages, is_refusal
from agentlab.rag.retrieve import Search, make_retrieve_tool

log = logging.getLogger("agentlab.api")


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class AskResponse(BaseModel):
    answer: str
    citations: list[int] = Field(description="Pages the answer cites")
    retrieved_pages: list[int] = Field(description="Pages the agent retrieved")
    refused: bool
    steps: int
    model: str
    prompt_version: str


@dataclass
class RagService:
    model: BaseChatModel
    model_name: str
    search: Search
    prompt: Prompt
    max_steps: int = 10

    def ask(self, question: str) -> AskResponse:
        retrieved: list[Document] = []

        def recording_search(query: str) -> list[Document]:
            docs = self.search(query)
            retrieved.extend(docs)
            return docs

        # A graph per request, so each one records only its own retrievals.
        graph = build_graph(
            self.model,
            make_retrieve_tool(recording_search),
            self.prompt.text,
            max_steps=self.max_steps,
        )
        state = graph.invoke({"messages": [HumanMessage(question)], "steps": 0})
        answer = str(state["messages"][-1].content)
        return AskResponse(
            answer=answer,
            citations=sorted(cited_pages(answer)),
            retrieved_pages=sorted({doc.metadata["page"] for doc in retrieved}),
            refused=is_refusal(answer),
            steps=state.get("steps", 0),
            model=self.model_name,
            prompt_version=self.prompt.version,
        )


def service_from_env() -> RagService:
    """Build the service from the environment: open (or build) the store, load the model."""
    from agentlab.models import get_chat_model, get_embeddings
    from agentlab.prompts import load_prompt
    from agentlab.rag.ingest import ensure_store
    from agentlab.rag.retrieve import store_search

    config = Config.from_env()
    store, rebuilt = ensure_store(config, get_embeddings(config))
    log.info("Vector store %s for %s", "built" if rebuilt else "reused", config.rag_document.name)
    return RagService(
        model=get_chat_model(config),
        model_name=f"{config.llm_provider}:{config.llm_model}",
        search=store_search(store, config.retriever_k),
        prompt=load_prompt("rag", config.prompts_dir),
        max_steps=config.max_steps,
    )


def get_service(request: Request) -> RagService:
    return request.app.state.service


# Module level: FastAPI resolves these (string) annotations against module globals.
Service = Annotated[RagService, Depends(get_service)]


def create_app(make_service: Callable[[], RagService] = service_from_env) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = make_service()
        yield

    app = FastAPI(title="agentlab", summary="RAG over the CBO outlook", lifespan=lifespan)

    @app.get("/health")
    def health(service: Service) -> dict:
        return {"status": "ok", "model": service.model_name}

    @app.post("/ask")
    def ask(body: AskRequest, service: Service) -> AskResponse:
        try:
            return service.ask(body.question)
        except Exception as error:
            log.exception("Answering failed")
            # Most often the model server is down or the model isn't pulled yet.
            raise HTTPException(502, f"The model failed to answer: {error}") from None

    return app


app = create_app()
