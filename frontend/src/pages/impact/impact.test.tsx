import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { ImpactAnalyticsPage } from "@/pages/impact/ImpactAnalyticsPage";
import { jsonResponse } from "@/test/mockFetch";
import { renderWithProviders } from "@/test/render";

const SAMPLE_SUMMARY = {
    start_date: null,
    end_date: null,
    total_real_donations: 2,
    total_real_estimated_weight_kg: "50.00",
    donations_by_status: { verified: 1, submitted: 1 },
    verified_ngo_count: 1,
    verified_distributions: {
        total_verified_distributions: 1,
        total_verified_deliveries: 1,
        total_verified_weight_kg: "30.00",
        total_beneficiaries_reached: 60,
        participating_verified_ngos: 1,
        verified_meals_supported: "60.00",
        verified_meals_assumption_version: "v1-fao",
    },
    estimated_impact: {
        real_estimated_meals: "100.00",
        real_estimated_co2e_kg: "125.00",
        real_estimated_water_liters: "50000.00",
        simulated_estimated_meals: "40.00",
        simulated_estimated_co2e_kg: "50.00",
        simulated_estimated_water_liters: "20000.00",
        assumption_sets_used: ["v1-fao"],
    },
    simulated_activity: {
        demo_donations_count: 1,
        simulated_assignments_count: 1,
        simulated_deliveries_count: 1,
        simulated_weight_kg: "20.00",
        simulation_records_count: 3,
    },
    rescued_over_time: [],
    by_food_category: [
        { category_code: "bakery", category_name: "Bakery & Bread", item_count: 2, estimated_weight_kg: "50.00" },
    ],
    data_limitations: [],
    generated_at: "2026-12-16T11:00:00Z",
};

describe("ImpactAnalyticsPage", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
    });

    it("renders verified, estimated, and simulated sections separately", async () => {
        fetchMock.mockImplementation((input: RequestInfo | URL) => {
            const url = String(input);
            if (url.includes("/api/v1/impact/summary")) return Promise.resolve(jsonResponse(SAMPLE_SUMMARY));
            if (url.includes("/api/v1/impact/ngos")) return Promise.resolve(jsonResponse([]));
            if (url.includes("/api/v1/impact/assumption-sets")) return Promise.resolve(jsonResponse([]));
            if (url.includes("/api/v1/impact/report.csv")) {
                return Promise.resolve(jsonResponse({ detail: "Not authenticated" }, 401));
            }
            return Promise.resolve(jsonResponse({}));
        });

        renderWithProviders(<ImpactAnalyticsPage />);

        expect(await screen.findByText("30.00 kg")).toBeInTheDocument();
        expect(screen.getByText("Verified only")).toBeInTheDocument();
        expect(screen.getByText("Estimate")).toBeInTheDocument();
        expect(screen.getByText("SIMULATION")).toBeInTheDocument();
        expect(screen.getByText("125.00 kg")).toBeInTheDocument();
        expect(screen.getByText("20.00 kg")).toBeInTheDocument();
        const exportBtn = screen.getByRole("button", { name: /Export CSV/i });
        expect(exportBtn).toBeInTheDocument();
        await userEvent.setup({ pointerEventsCheck: 0 }).click(exportBtn);
        expect(await screen.findByText(/Sign in to export the impact CSV report/i)).toBeInTheDocument();
    });

    it("shows error state and retries when API fails", async () => {
        fetchMock.mockRejectedValue(new TypeError("Network error"));
        renderWithProviders(<ImpactAnalyticsPage />);

        expect(await screen.findByText("Impact summary unavailable")).toBeInTheDocument();
        const retryBtn = screen.getByRole("button", { name: "Retry" });
        await userEvent.setup().click(retryBtn);
        await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    });
});
