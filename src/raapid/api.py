"""FastAPI service: POST /query and GET /health."""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from raapid.config import ConfigError, get_settings
from raapid.pipeline import Pipeline
from raapid.schemas import GroundedAnswer


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    prompt_version: Literal["v1", "v2"] = "v2"
    doc_type: str | None = None


def create_app(pipeline: Pipeline | None = None) -> FastAPI:
    app = FastAPI(
        title="RAAPID Grounded GenAI Micro-Service",
        description="Synthetic-data prototype. Not HIPAA-compliant. Every code needs coder approval.",
        version="0.1.0",
    )
    state: dict[str, Pipeline | str | None] = {"pipeline": pipeline, "startup_error": None}

    def get_pipeline() -> Pipeline:
        if state["pipeline"] is None:
            try:
                state["pipeline"] = Pipeline.from_settings()
            except (ConfigError, FileNotFoundError, RuntimeError) as exc:
                state["startup_error"] = str(exc)
                raise HTTPException(status_code=503, detail=str(exc)) from exc
        return state["pipeline"]  # type: ignore[return-value]

    @app.get("/health")
    def health() -> dict:
        s = get_settings()
        p = state["pipeline"]
        return {
            "status": "ok",
            "provider": s.llm_provider,
            "pipeline_loaded": p is not None,
            "chunks_indexed": len(p.retriever.store) if p else None,  # type: ignore[union-attr]
            "startup_error": state["startup_error"],
        }

    @app.post("/query", response_model=GroundedAnswer)
    def query(req: QueryRequest) -> GroundedAnswer:
        return get_pipeline().answer(req.question, prompt_version=req.prompt_version, doc_type=req.doc_type)

    return app


app = create_app()
