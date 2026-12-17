import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/services/api/client";

export interface RagStatusRecord {
    provider: string;
    model: string | null;
    dimension: number;
    available: boolean;
    status_message: string;
    total_documents: number;
    active_documents: number;
    total_chunks: number;
    chunks_with_active_model: number;
    stale_or_missing_chunks: number;
    similarity_threshold: number;
}

export interface RetrievedCitationRecord {
    document_id: string;
    chunk_id: string;
    chunk_index: number;
    title: string;
    source_name: string;
    source_url: string | null;
    jurisdiction: string | null;
    version: string | null;
    passage: string;
    relevance_score: number;
    embedding_model: string | null;
}

export interface RagQueryInput {
    query: string;
    jurisdiction?: string;
    source_name?: string;
    top_k?: number;
    similarity_threshold?: number;
    hybrid_ranking?: boolean;
    use_llm?: boolean;
}

export interface RagQueryRecord {
    query: string;
    retrieval_mode: "vector_semantic" | "lexical_fallback";
    embedding_provider: string;
    embedding_model: string | null;
    confidence: number;
    insufficient_evidence: boolean;
    citations: RetrievedCitationRecord[];
    answer: string;
    llm_used: boolean;
    safety_notice: string;
}

export interface ReembedRecord {
    provider: string;
    model: string | null;
    documents_processed: number;
    chunks_reembedded: number;
    chunks_failed: number;
    status_message: string;
}

export function useRagStatus() {
    return useQuery({
        queryKey: ["rag", "status"] as const,
        queryFn: () => apiClient.get<RagStatusRecord>("/api/v1/rag/status"),
        retry: false,
    });
}

export function useRagQuery() {
    return useMutation({
        mutationFn: (payload: RagQueryInput) =>
            apiClient.post<RagQueryRecord>("/api/v1/rag/query", payload),
    });
}

export function useRagReembed() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: () => apiClient.post<ReembedRecord>("/api/v1/rag/reembed", {}),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: ["rag", "status"] });
        },
    });
}
