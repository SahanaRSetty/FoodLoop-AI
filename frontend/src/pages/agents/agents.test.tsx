import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { AgentsControlCenterPage } from "@/pages/agents/AgentsControlCenterPage";
import { jsonResponse } from "@/test/mockFetch";

const SAMPLE_AGENTS = [
    {
        agent_id: "surplus_food_analysis",
        name: "Surplus Food Analysis",
        description: "Analyses donation metadata.",
        responsibilities: ["Inspect items"],
        supported_execution_modes: ["deterministic"],
        requires_human_approval: false,
    },
    {
        agent_id: "food_safety_compliance",
        name: "Food Safety Compliance",
        description: "Evaluates food safety rules.",
        responsibilities: ["Check rules"],
        supported_execution_modes: ["deterministic"],
        requires_human_approval: true,
    },
];

describe("AgentsControlCenterPage", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
    });

    it("updates selectedAgentId when initialAgentId changes and executes selected agent", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let executedUrl = "";

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            const method = init?.method ?? "GET";

            if (url.endsWith("/api/v1/agents") && method === "GET") {
                return Promise.resolve(jsonResponse(SAMPLE_AGENTS));
            }
            if (url.endsWith("/api/v1/rag/status") && method === "GET") {
                return Promise.resolve(
                    jsonResponse({
                        provider: "neural",
                        model: "sentence-transformers/all-MiniLM-L6-v2",
                        dimension: 384,
                        available: true,
                        status_message: "Ready",
                        total_documents: 2,
                        active_documents: 2,
                        total_chunks: 4,
                        chunks_with_active_model: 4,
                        stale_or_missing_chunks: 0,
                        similarity_threshold: 0.25,
                    }),
                );
            }
            if (url.includes("/execute") && method === "POST") {
                executedUrl = url;
                return Promise.resolve(
                    jsonResponse({
                        execution_id: "exec-1",
                        agent_id: "food_safety_compliance",
                        agent_name: "Food Safety Compliance",
                        status: "needs_human_review",
                        execution_mode: "deterministic",
                        llm_used: false,
                        duration_ms: 12.5,
                        tools_invoked: ["get_donation"],
                        output: { permitted_verdict: "pass_pending_human" },
                        warnings: [],
                        error: null,
                        completed_at: "2026-12-16T12:00:00Z",
                    }),
                );
            }
            return Promise.resolve(jsonResponse({}));
        });

        const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        const wrapper = ({ children }: { children: React.ReactNode }) => (
            <QueryClientProvider client={qc}>
                <MemoryRouter>{children}</MemoryRouter>
            </QueryClientProvider>
        );

        const { rerender } = render(
            <AgentsControlCenterPage initialAgentId="surplus_food_analysis" />,
            { wrapper },
        );
        expect(await screen.findByText("Surplus Food Analysis")).toBeInTheDocument();

        rerender(<AgentsControlCenterPage initialAgentId="food_safety_compliance" />);
        fireEvent.change(screen.getByPlaceholderText(/Donation UUID/i), {
            target: { value: "c703e90f-ef88-40fc-96a5-6eeab462bc2d" },
        });
        await user.click(screen.getByRole("button", { name: /execute agent/i }));

        await waitFor(() => {
            expect(executedUrl).toContain("/api/v1/agents/food_safety_compliance/execute");
        });
        expect(await screen.findByText(/needs_human_review/i)).toBeInTheDocument();
    });

    it("renders RAG knowledge search status, semantic citations, and lexical fallback notice", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let callCount = 0;

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            const method = init?.method ?? "GET";

            if (url.endsWith("/api/v1/agents") && method === "GET") {
                return Promise.resolve(jsonResponse(SAMPLE_AGENTS));
            }
            if (url.endsWith("/api/v1/rag/status") && method === "GET") {
                return Promise.resolve(
                    jsonResponse({
                        provider: "neural",
                        model: "sentence-transformers/all-MiniLM-L6-v2",
                        dimension: 384,
                        available: true,
                        status_message: "Ready",
                        total_documents: 1,
                        active_documents: 1,
                        total_chunks: 2,
                        chunks_with_active_model: 2,
                        stale_or_missing_chunks: 0,
                        similarity_threshold: 0.25,
                    }),
                );
            }
            if (url.endsWith("/api/v1/rag/query") && method === "POST") {
                callCount += 1;
                if (callCount === 1) {
                    return Promise.resolve(
                        jsonResponse({
                            query: "chilled transport temperature",
                            retrieval_mode: "vector_semantic",
                            embedding_provider: "neural",
                            embedding_model: "sentence-transformers/all-MiniLM-L6-v2",
                            confidence: 0.82,
                            insufficient_evidence: false,
                            citations: [
                                {
                                    document_id: "doc-1",
                                    chunk_id: "chunk-1",
                                    chunk_index: 0,
                                    title: "FSSAI Cold Chain Guidance",
                                    source_name: "FSSAI",
                                    source_url: null,
                                    jurisdiction: "India",
                                    version: "2024",
                                    passage: "Maintain chilled storage during transport.",
                                    relevance_score: 0.82,
                                    embedding_model: "sentence-transformers/all-MiniLM-L6-v2",
                                },
                            ],
                            answer: "Retrieved guidance",
                            llm_used: false,
                            safety_notice:
                                "Retrieved guidance is informational only. Human review remains mandatory.",
                        }),
                    );
                }
                return Promise.resolve(
                    jsonResponse({
                        query: "unknown topic",
                        retrieval_mode: "lexical_fallback",
                        embedding_provider: "unavailable",
                        embedding_model: null,
                        confidence: 0.0,
                        insufficient_evidence: true,
                        citations: [],
                        answer: "Insufficient authoritative food-safety evidence was found.",
                        llm_used: false,
                        safety_notice:
                            "Retrieved guidance is informational only. Human review remains mandatory.",
                    }),
                );
            }
            return Promise.resolve(jsonResponse({}));
        });

        const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        const wrapper = ({ children }: { children: React.ReactNode }) => (
            <QueryClientProvider client={qc}>
                <MemoryRouter>{children}</MemoryRouter>
            </QueryClientProvider>
        );

        render(<AgentsControlCenterPage />, { wrapper });
        expect(await screen.findByText(/Provider: neural/i)).toBeInTheDocument();
        expect(screen.getByText("2/2 indexed")).toBeInTheDocument();

        fireEvent.change(screen.getByLabelText("Knowledge search query"), {
            target: { value: "chilled transport temperature" },
        });
        await user.click(screen.getByRole("button", { name: /^search$/i }));

        expect(await screen.findByText("Mode: vector_semantic")).toBeInTheDocument();
        expect(screen.getByText(/FSSAI Cold Chain Guidance/i)).toBeInTheDocument();
        expect(screen.getByText(/Similarity 82.0%/i)).toBeInTheDocument();

        fireEvent.change(screen.getByLabelText("Knowledge search query"), {
            target: { value: "unknown topic" },
        });
        await user.click(screen.getByRole("button", { name: /^search$/i }));

        expect(await screen.findByText("Mode: lexical_fallback")).toBeInTheDocument();
        expect(screen.getByText(/Lexical fallback active/i)).toBeInTheDocument();
        expect(screen.getByText("No matching citations found")).toBeInTheDocument();
    });
});
