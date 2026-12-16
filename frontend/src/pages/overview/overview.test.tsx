import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { queryKeys } from "@/hooks/api/queryKeys";
import { AgentOverviewGrid } from "@/pages/overview/components/AgentOverviewGrid";
import { ImpactOverview } from "@/pages/overview/components/ImpactOverview";
import { PlatformStatusGrid } from "@/pages/overview/components/PlatformStatusGrid";
import { QuickNavigation } from "@/pages/overview/components/QuickNavigation";
import { RecentActivity } from "@/pages/overview/components/RecentActivity";
import { WelcomeSection } from "@/pages/overview/components/WelcomeSection";
import { WorkflowOverview } from "@/pages/overview/components/WorkflowOverview";
import { OverviewPage } from "@/pages/overview/OverviewPage";
import {
    errorEnvelope,
    installBackendMock,
    jsonResponse,
    notReadyFixture,
    readyFixture,
    requestedUrls,
    systemInfoFixture,
} from "@/test/mockFetch";
import { renderWithProviders } from "@/test/render";

const AGENTS: Array<[string, string]> = [
    ["Surplus Food Analysis", "/agents/surplus-food-analysis"],
    ["Food Safety Compliance", "/agents/food-safety-compliance"],
    ["NGO Matching", "/agents/ngo-matching"],
    ["Logistics Optimization", "/agents/logistics-optimization"],
    ["Transportation Coordination", "/agents/transportation-coordination"],
    ["Distribution Verification", "/agents/distribution-verification"],
    ["Impact Analytics Agent", "/agents/impact-analytics"],
];

const cardFor = (title: string) => screen.getByText(title).closest('[data-slot="card"]') as HTMLElement;

let fetchMock: Mock;

beforeEach(() => {
    fetchMock = installBackendMock();
});

describe("WelcomeSection", () => {
    const greetings: Array<[number, string]> = [
        [5, "Good morning"],
        [11, "Good morning"],
        [12, "Good afternoon"],
        [17, "Good afternoon"],
        [18, "Good evening"],
        [23, "Good evening"],
    ];

    it.each(greetings)("greets at %i:00 with '%s'", (hour, greeting) => {
        vi.useFakeTimers({ toFake: ["Date"] });
        vi.setSystemTime(new Date(2026, 11, 14, hour, 0, 0));
        renderWithProviders(<WelcomeSection />);
        expect(screen.getByText(greeting)).toBeInTheDocument();
    });

    it("shows the title, subtitle and the backend-reported environment", async () => {
        renderWithProviders(<WelcomeSection />);
        expect(screen.getByRole("heading", { level: 1, name: "Welcome to FoodLoop AI" })).toBeInTheDocument();
        expect(
            screen.getByText("Intelligent surplus food redistribution, powered by coordinated AI agents."),
        ).toBeInTheDocument();
        expect(await screen.findByText("development environment")).toBeInTheDocument();
    });

    it("shows no environment badge when system info is unavailable", async () => {
        fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
        const { queryClient } = renderWithProviders(<WelcomeSection />);
        await waitFor(() => expect(queryClient.getQueryState(queryKeys.system.info())?.status).toBe("error"));
        expect(screen.queryByText(/environment$/)).not.toBeInTheDocument();
    });
});

describe("PlatformStatusGrid", () => {
    it("shows four cards with live backend values", async () => {
        renderWithProviders(<PlatformStatusGrid />);
        await waitFor(() => expect(within(cardFor("Backend")).getByText("Online")).toBeInTheDocument());

        expect(within(cardFor("Backend")).getByText("FoodLoop AI")).toBeInTheDocument();
        expect(within(cardFor("Backend")).getByText("0.1.0")).toBeInTheDocument();

        const database = cardFor("Database");
        expect(await within(database).findByText("Healthy")).toBeInTheDocument();
        expect(within(database).getByText("16.test")).toBeInTheDocument();
        expect(within(database).getByText("v1.0.0")).toBeInTheDocument();

        const redis = cardFor("Redis");
        expect(await within(redis).findByText("Healthy")).toBeInTheDocument();
        expect(within(redis).getByText("7.test")).toBeInTheDocument();

        const runtime = cardFor("AI runtime");
        expect(await within(runtime).findByText("Deterministic only (no LLM)")).toBeInTheDocument();
        expect(within(runtime).getByText("SIMULATION")).toBeInTheDocument();
        // The text is lower-case in the DOM; CSS capitalises it for display.
        expect(within(runtime).getByText("development")).toBeInTheDocument();
        expect(within(runtime).getByText("osrm")).toBeInTheDocument();
    });

    it("shows loading placeholders for all four cards while requests are pending", () => {
        fetchMock.mockImplementation(() => new Promise(() => { }));
        renderWithProviders(<PlatformStatusGrid />);
        expect(screen.getAllByRole("status")).toHaveLength(4);
        expect(screen.queryByText("Online")).not.toBeInTheDocument();
    });

    it("shows every card as unavailable when the backend cannot be reached", async () => {
        fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
        renderWithProviders(<PlatformStatusGrid />);
        await waitFor(() => expect(screen.getAllByText("Unavailable")).toHaveLength(4));
        expect(screen.queryByText("Online")).not.toBeInTheDocument();
        expect(screen.queryByText("Healthy")).not.toBeInTheDocument();
    });

    it("shows the backend error message and request id", async () => {
        installBackendMock({
            health: () => jsonResponse(errorEnvelope("internal_error", "An unexpected error occurred", "req-500"), 500),
        });
        renderWithProviders(<PlatformStatusGrid />);
        const backend = cardFor("Backend");
        expect(await within(backend).findByText("An unexpected error occurred")).toBeInTheDocument();
        expect(within(backend).getByText("Request ID: req-500")).toBeInTheDocument();
    });

    it("isolates a partial failure to the affected card", async () => {
        installBackendMock({ info: () => jsonResponse(errorEnvelope("internal_error", "boom", "req-i"), 500) });
        renderWithProviders(<PlatformStatusGrid />);
        expect(await within(cardFor("AI runtime")).findByText("Unavailable")).toBeInTheDocument();
        expect(await within(cardFor("Backend")).findByText("Online")).toBeInTheDocument();
    });

    it("shows a not-ready 503 as a warning and marks the failing dependency, not as healthy", async () => {
        installBackendMock({ ready: () => jsonResponse(notReadyFixture, 503) });
        renderWithProviders(<PlatformStatusGrid />);
        expect(await screen.findByText(/The backend reports it is not ready/)).toBeInTheDocument();
        const redis = cardFor("Redis");
        expect(await within(redis).findByText("ConnectionError")).toBeInTheDocument();
        expect(within(redis).queryByText("Healthy")).not.toBeInTheDocument();
        expect(within(cardFor("Database")).getByText("Healthy")).toBeInTheDocument();
    });

    it("says 'Not reported' when a dependency is missing from the response", async () => {
        installBackendMock({
            ready: () => jsonResponse({ status: "ready", components: [readyFixture.components[0]] }),
        });
        renderWithProviders(<PlatformStatusGrid />);
        expect(await within(cardFor("Redis")).findByText("Not reported")).toBeInTheDocument();
    });

    it("shows the live transport badge, and no SIMULATION, when the backend says live", async () => {
        installBackendMock({ info: () => jsonResponse({ ...systemInfoFixture, transport_mode: "live", llm_mode: "llm" }) });
        renderWithProviders(<PlatformStatusGrid />);
        const runtime = cardFor("AI runtime");
        expect(await within(runtime).findByText("Language model enabled")).toBeInTheDocument();
        expect(within(runtime).getByText("Live")).toBeInTheDocument();
        expect(within(runtime).queryByText("SIMULATION")).not.toBeInTheDocument();
    });

    it("refreshes all three endpoints", async () => {
        renderWithProviders(<PlatformStatusGrid />);
        // Wait until every request has settled, so the Refresh button is enabled again.
        await within(cardFor("Backend")).findByText("Online");
        await within(cardFor("Database")).findByText("Healthy");
        await within(cardFor("AI runtime")).findByText("Deterministic only (no LLM)");
        const button = screen.getByRole("button", { name: /Refresh/ });
        await waitFor(() => expect(button).toBeEnabled());
        expect(fetchMock.mock.calls).toHaveLength(3);

        await userEvent.setup().click(button);
        await waitFor(() => expect(fetchMock.mock.calls).toHaveLength(6));
        const urls = requestedUrls(fetchMock);
        for (const path of ["/api/v1/health", "/api/v1/health/ready", "/api/v1/system/info"]) {
            expect(urls.filter((url) => url.endsWith(path))).toHaveLength(2);
        }
    });

    it("uses only the three real endpoints", async () => {
        renderWithProviders(<PlatformStatusGrid />);
        await within(cardFor("Backend")).findByText("Online");
        const paths = new Set(requestedUrls(fetchMock).map((url) => new URL(url).pathname));
        expect([...paths].sort()).toEqual(["/api/v1/health", "/api/v1/health/ready", "/api/v1/system/info"]);
    });
});

describe("AgentOverviewGrid", () => {
    it("shows all seven agents, each linking to its own page", () => {
        renderWithProviders(<AgentOverviewGrid />);
        for (const [label, path] of AGENTS) {
            expect(screen.getByRole("link", { name: new RegExp(label) })).toHaveAttribute("href", path);
        }
        expect(screen.getAllByRole("link")).toHaveLength(7);
    });

    it("marks every agent as not operational and shows no execution status", () => {
        renderWithProviders(<AgentOverviewGrid />);
        expect(screen.getAllByText("Not operational")).toHaveLength(7);
        expect(screen.getAllByText(/^Planned: Phase/)).toHaveLength(7);
        expect(screen.queryByText(/^(running|active|succeeded|failed|completed|online)$/i)).not.toBeInTheDocument();
    });

    it("says that no agent is running yet", () => {
        renderWithProviders(<AgentOverviewGrid />);
        expect(screen.getByText(/None is running yet/)).toBeInTheDocument();
    });
});

describe("WorkflowOverview", () => {
    it("is labelled as planned, not live", () => {
        renderWithProviders(<WorkflowOverview />);
        expect(screen.getByText("Planned, not live")).toBeInTheDocument();
        expect(screen.getByText(/not completed operations or transactions/)).toBeInTheDocument();
    });

    it("lists the seven steps in order, each with its agent", () => {
        renderWithProviders(<WorkflowOverview />);
        const region = screen.getByRole("region", { name: "How FoodLoop AI will work" });
        expect(within(region).getAllByRole("listitem")).toHaveLength(7);
        expect(within(region).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
            "Step 1: Surplus food identification",
            "Step 2: Food safety review",
            "Step 3: NGO matching",
            "Step 4: Logistics optimization",
            "Step 5: Transportation coordination",
            "Step 6: Distribution verification",
            "Step 7: Impact reporting",
        ]);
        for (const [label] of AGENTS) expect(within(region).getByText(`Agent: ${label}`)).toBeInTheDocument();
    });

    it("states the safety and simulation rules", () => {
        renderWithProviders(<WorkflowOverview />);
        expect(screen.getByText(/No language model certifies food as safe/)).toBeInTheDocument();
        expect(screen.getByText(/marked SIMULATION and never shown as real bookings/)).toBeInTheDocument();
    });
});

describe("RecentActivity", () => {
    it("shows an honest empty state and no records", () => {
        renderWithProviders(<RecentActivity />);
        expect(screen.getByText("No activity to show")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Open Activity" })).toHaveAttribute("href", "/activity");
        expect(screen.queryAllByRole("listitem")).toHaveLength(0);
        expect(screen.queryByRole("table")).not.toBeInTheDocument();
    });
});

describe("ImpactOverview", () => {
    it("shows no numbers anywhere", () => {
        renderWithProviders(<ImpactOverview />);
        const region = screen.getByRole("region", { name: "Impact" });
        expect(region.textContent).not.toMatch(/\d/);
    });

    it("keeps verified and estimated impact in separate, differently styled panels", () => {
        renderWithProviders(<ImpactOverview />);
        const verified = cardFor("Verified distribution");
        const estimated = cardFor("Estimated impact");
        expect(verified).not.toBe(estimated);

        expect(within(verified).getByText("Awaiting data")).toBeInTheDocument();
        for (const label of ["Food rescued", "Meals supported", "NGOs served", "Deliveries completed"]) {
            expect(within(verified).getByText(label)).toBeInTheDocument();
            expect(within(estimated).queryByText(label)).not.toBeInTheDocument();
        }

        expect(within(estimated).getByText("Estimate")).toBeInTheDocument();
        expect(within(estimated).getByText(/CO₂e avoided/)).toBeInTheDocument();
        expect(within(verified).queryByText(/CO₂e/)).not.toBeInTheDocument();
        expect(estimated).toHaveClass("border-dashed");
        expect(verified).not.toHaveClass("border-dashed");
    });

    it("explains that estimates are never added to verified totals and simulated runs are excluded", () => {
        renderWithProviders(<ImpactOverview />);
        expect(screen.getByText(/Never added to verified totals/)).toBeInTheDocument();
        expect(screen.getByText(/Simulated or demo runs are excluded/)).toBeInTheDocument();
    });
});

describe("QuickNavigation", () => {
    it("links to the five main sections", () => {
        renderWithProviders(<QuickNavigation />);
        const expected: Array<[string, string]> = [
            ["Donations", "/donations"],
            ["NGO Network", "/ngo-network"],
            ["Logistics", "/logistics"],
            ["AI Agents", "/agents"],
            ["Impact Analytics", "/impact"],
        ];
        for (const [label, path] of expected) {
            expect(screen.getByRole("link", { name: label })).toHaveAttribute("href", path);
        }
        expect(screen.getAllByRole("link")).toHaveLength(5);
    });
});

describe("OverviewPage", () => {
    it("renders every section in order with one h1", async () => {
        renderWithProviders(<OverviewPage />);
        expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
        const headings = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
        expect(headings).toEqual([
            "Platform status",
            "AI agents",
            "How FoodLoop AI will work",
            "Recent activity",
            "Impact",
            "Quick navigation",
        ]);
        await within(cardFor("Backend")).findByText("Online");
    });

    it("fetches each endpoint once even though several sections use system info", async () => {
        renderWithProviders(<OverviewPage />);
        await within(cardFor("Backend")).findByText("Online");
        await screen.findByText("development environment");
        expect(fetchMock.mock.calls).toHaveLength(3);
    });

    it("never presents food as certified safe, and states the human-review rule", () => {
        fetchMock.mockImplementation(() => new Promise(() => { }));
        renderWithProviders(<OverviewPage />);
        expect(screen.queryByText(/safe to eat|certified safe|verified safe|approved as safe/i)).not.toBeInTheDocument();
        expect(screen.getAllByText(/never certifies food as safe/i)).toHaveLength(1);
        expect(screen.getAllByText(/No language model certifies food as safe/i)).toHaveLength(1);
    });

    it("shows no invented donation, NGO or delivery records", () => {
        fetchMock.mockImplementation(() => new Promise(() => { }));
        renderWithProviders(<OverviewPage />);
        expect(screen.queryByRole("table")).not.toBeInTheDocument();
        expect(screen.getByText("No activity to show")).toBeInTheDocument();
        expect(screen.getAllByText("Awaiting verified deliveries")).toHaveLength(4);
    });
});