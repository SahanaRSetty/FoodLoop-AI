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
});
