# FoodLoop AI — Phase 10 Architecture (Orchestration, LLM, RAG, MCP)

## 1. LangGraph Multi-Agent Orchestration
- **Implementation**: `backend/app/agents/orchestrator/` (`state.py`, `graph.py`, `service.py`).
- **Graph**: `langgraph.graph.StateGraph(OrchestrationGraphState)` coordinating all seven Phase 9 agents (`surplus_food_analysis` -> `food_safety_compliance` -> `ngo_matching` -> `logistics_optimization` -> `transportation_coordination` -> `distribution_verification` -> `impact_analytics`).
- **Conditional Routing & Human-in-the-Loop**:
  - `requires_donor_clarification` (when `stop_on_donor_clarification=True`) -> `waiting_for_human` (`donor_clarification`).
  - `safety_rejected` / `fail` -> `blocked`.
  - Unapproved donation -> `waiting_for_human` (`human_safety_review`).
  - No eligible NGOs -> `blocked`.
  - Unmatched donation -> `waiting_for_human` (`match_decision`).
  - Logistics/transport `blocked` -> `blocked`; `ready` -> `waiting_for_human` (`transport_assignment`).
  - Missing delivery confirmation or unverified distribution -> `waiting_for_human` (`delivery_confirmation` / `human_distribution_verification`).
  - Completed -> `completed` or `completed_with_warnings`.
- **State Persistence**: Stored in Redis (`orch:state:<workflow_id>`, TTL `ORCHESTRATION_STATE_TTL_S`) with process-local fallback and `AuditEvent` logging.

## 2. LLM Provider Integration & Deterministic Fallback
- **Implementation**: `backend/app/agents/shared/llm.py` (`LLMProvider`, `AnthropicLLMProvider`, `LLMGateway`).
- **Configuration**: `LLM_PROVIDER`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `LLM_ENABLED`, `LLM_TIMEOUT_S`, `LLM_MAX_RETRIES`.
- **Fallback**: Automatically falls back to deterministic logic on missing API key, `LLM_ENABLED=false`, timeouts, rate limits, provider errors, or Pydantic schema validation failures, and accurately reports `llm_used=false`.

## 3. RAG Pipeline & Food Safety Knowledge Base
- **Database Tables** (Migration `0006` on `foodloop_test`): `knowledge_documents` and `knowledge_chunks` (`vector(384)` via `pgvector`).
- **Pipeline**:
  - Cleaning & overlapping chunking (`backend/app/rag/ingestion/pipeline.py`).
  - Configurable embeddings (`backend/app/rag/embeddings/provider.py`): `DeterministicTestEmbeddingProvider` or `UnavailableEmbeddingProvider` (never fabricates embeddings).
  - Retrieval (`backend/app/rag/retrieval/retriever.py`): pgvector cosine distance when embeddings exist, or clearly disclosed `lexical_fallback`.
  - Citations: Every retrieved passage retains `document_id`, `title`, `source_name`, `source_url`, `jurisdiction`, `version`, and `relevance_score`.
- **Food Safety Guarantee**: Neither RAG nor LLM responses can certify food as safe or override human safety review.

## 4. MCP Integration
- **Implementation**: `backend/app/mcp/tools.py` and `backend/app/mcp/server.py` (using `mcp` SDK `mcp.types.Tool` and `FastMCP`).
- **Registered Read-Only Tools**: `get_donation_details`, `get_food_safety_rules`, `retrieve_food_safety_guidance`, `find_eligible_ngos`, `get_transportation_status`, `get_distribution_status`, `get_impact_summary`.
- **Security**: Pydantic argument validation, role/organisation permission checks, 15s execution timeout, and `AuditEvent` logging.

## 5. API Endpoints
- `GET /api/v1/llm/status`
- `POST /api/v1/orchestrations`
- `GET /api/v1/orchestrations/{workflow_id}`
- `POST /api/v1/orchestrations/{workflow_id}/resume`
- `POST /api/v1/orchestrations/{workflow_id}/cancel`
- `GET /api/v1/rag/documents`
- `POST /api/v1/rag/documents`
- `GET /api/v1/rag/status`
- `POST /api/v1/rag/reembed`
- `POST /api/v1/rag/query`
- `GET /api/v1/mcp/tools`
- `POST /api/v1/mcp/tools/{tool_name}/execute`

## 6. Phase 19 — Neural RAG Embeddings & Semantic Retrieval
- **Default Embedding Model**: `sentence-transformers/all-MiniLM-L6-v2` (384-dimensional L2-normalized vectors) executed locally on CPU via `fastembed` (`onnxruntime`), matching `knowledge_chunks.embedding Vector(384)`.
- **Vector Index**: Alembic migration `0012_rag_vector_index` adds an HNSW cosine-similarity index (`ix_knowledge_chunks_embedding_hnsw` with `vector_cosine_ops`) on `knowledge_chunks.embedding`.
- **Provider Abstraction & Caching**: `NeuralEmbeddingProvider` caches the loaded ONNX model singleton, caches recent query embeddings in memory (256-entry FIFO), and bounds CPU inference concurrency with `asyncio.Semaphore` and `asyncio.to_thread`.
- **Model Isolation & Re-embedding**: `retrieve_passages` filters pgvector queries to `KnowledgeChunk.embedding_model == provider.model_name` so different vector spaces are never mixed. `POST /api/v1/rag/reembed` (admin/operator/human_reviewer) safely re-embeds missing or stale chunks in batches.
- **Hybrid Ranking & Fallback**: Semantic cosine similarity is filtered by `RAG_SIMILARITY_THRESHOLD` (default `0.25`) and combined with lexical overlap (`RAG_HYBRID_WEIGHT_SEMANTIC=0.75`). If the neural provider is unavailable or no chunks match the active model, retrieval falls back transparently to `lexical_fallback` and discloses this in the API and UI.
- **Safety Boundaries**: Retrieved passages and similarity scores are informational only; RAG never certifies food as safe and human safety review remains mandatory.

## 7. Test Commands & Known Limitations
- Run Phase 10 tests: `pytest tests/unit/test_phase10_llm_rag_mcp.py tests/integration/test_phase10_orchestration_rag_mcp.py -q`
- Run Phase 19 neural RAG tests: `pytest tests/unit/test_neural_embeddings.py tests/integration/test_phase19_neural_rag.py -q`
- **Limitations**: Local CPU model weights are downloaded from Hugging Face on first use (or loaded from `EMBEDDING_CACHE_DIR` if pre-cached). Set `EMBEDDING_PROVIDER=unavailable` or `lexical_fallback` in offline environments without cached weights.
