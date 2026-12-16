import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { LogisticsDashboardPage } from "@/pages/logistics/LogisticsDashboardPage";
import { jsonResponse } from "@/test/mockFetch";
import { renderWithProviders } from "@/test/render";

describe("LogisticsDashboardPage", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
    });

    it("renders tracking timeline controls and allows verifier to review pending verification", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let reviewBody: Record<string, unknown> | null = null;
        let trackingEventBody: Record<string, unknown> | null = null;

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            const method = init?.method ?? "GET";

            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({ id: "v1", roles: ["verifier", "logistics_coordinator"] }),
                );
            }
            if (url.includes("/api/v1/logistics/pickup-plans")) {
                return Promise.resolve(
                    jsonResponse({
                        items: [
                            {
                                id: "plan-1",
                                donation_id: "don-1",
                                ngo_profile_id: "ngo-1",
                                pickup_location_id: "loc-1",
                                dropoff_location_id: "loc-2",
                                status: "scheduled",
                                scheduled_pickup_at: "2026-12-17T04:30:00Z",
                                scheduled_dropoff_at: "2026-12-17T06:30:00Z",
                                estimated_distance_km: null,
                                estimated_duration_min: null,
                            },
                        ],
                        total: 1,
                        limit: 20,
                        offset: 0,
                    }),
                );
            }
            if (url.includes("/api/v1/logistics/assignments/assign-1/tracking") && method === "POST") {
                trackingEventBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
                return Promise.resolve(
                    jsonResponse({
                        assignment_id: "assign-1",
                        donation_id: "don-1",
                        current_status: "picked_up",
                        execution_mode: "simulation",
                        simulation_label: "SIMULATION",
                        tracking_mode: "event_based",
                        gps_notice: "Event-based tracking only.",
                        assigned_at: null,
                        picked_up_at: "2026-12-16T12:00:00Z",
                        delivered_at: null,
                        timeline: [],
                    }),
                );
            }
            if (url.includes("/api/v1/logistics/assignments/assign-1/tracking")) {
                return Promise.resolve(
                    jsonResponse({
                        assignment_id: "assign-1",
                        donation_id: "don-1",
                        current_status: "en_route_pickup",
                        execution_mode: "simulation",
                        simulation_label: "SIMULATION",
                        tracking_mode: "event_based",
                        gps_notice: "Event-based tracking only.",
                        assigned_at: null,
                        picked_up_at: null,
                        delivered_at: null,
                        timeline: [
                            {
                                event_id: "ev-1",
                                event_type: "en_route_pickup",
                                from_status: "accepted",
                                to_status: "en_route_pickup",
                                actor_type: "user",
                                reason: "SIMULATION: En route",
                                simulation_label: "SIMULATION",
                                occurred_at: "2026-12-16T11:55:00Z",
                            },
                        ],
                    }),
                );
            }
            if (url.includes("/api/v1/logistics/assignments")) {
                return Promise.resolve(
                    jsonResponse({
                        items: [
                            {
                                id: "assign-1",
                                donation_id: "don-1",
                                pickup_plan_id: "plan-1",
                                partner_id: "part-1",
                                vehicle_id: "veh-1",
                                execution_mode: "simulation",
                                status: "en_route_pickup",
                                assigned_at: null,
                                picked_up_at: null,
                                delivered_at: null,
                            },
                        ],
                        total: 1,
                        limit: 20,
                        offset: 0,
                    }),
                );
            }
            if (url.includes("/api/v1/verifications/verif-1/review") && method === "POST") {
                reviewBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
                return Promise.resolve(
                    jsonResponse({
                        id: "verif-1",
                        donation_id: "don-1",
                        assignment_id: "assign-1",
                        delivery_confirmation_id: "conf-1",
                        verified_by_user_id: "v1",
                        status: "verified",
                        verified_weight_kg: "10.00",
                        discrepancy_pct: "0.00",
                        counts_toward_verified_metrics: false,
                        verification_notes: null,
                        verified_at: "2026-12-16T12:10:00Z",
                    }),
                );
            }
            if (url.includes("/api/v1/verifications")) {
                return Promise.resolve(
                    jsonResponse({
                        items: [
                            {
                                id: "verif-1",
                                donation_id: "don-1",
                                assignment_id: "assign-1",
                                delivery_confirmation_id: "conf-1",
                                verified_by_user_id: null,
                                status: "pending",
                                verified_weight_kg: "10.00",
                                discrepancy_pct: null,
                                counts_toward_verified_metrics: false,
                                verification_notes: null,
                                verified_at: null,
                            },
                        ],
                        total: 1,
                        limit: 20,
                        offset: 0,
                    }),
                );
            }
            if (url.includes("/api/v1/exceptions") || url.includes("/api/v1/donations") || url.includes("/api/v1/ngos")) {
                return Promise.resolve(jsonResponse({ items: [], total: 0, limit: 20, offset: 0 }));
            }
            return Promise.resolve(jsonResponse([]));
        });

        renderWithProviders(<LogisticsDashboardPage />);

        // Track assignment & record picked_up event
        await user.click(await screen.findByRole("button", { name: "Track" }));
        await user.click(await screen.findByRole("button", { name: /mark picked up/i }));
        await waitFor(() => {
            expect(trackingEventBody).toMatchObject({ event_type: "picked_up" });
        });

        // Approve pending distribution verification (simulated excluded from verified real-world impact)
        expect(
            screen.getByText(/Excluded \/ Simulated \(never counted as verified real-world impact\)/i),
        ).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: /approve verification/i }));
        await waitFor(() => {
            expect(reviewBody).toMatchObject({
                status: "verified",
                verified_weight_kg: 10,
            });
        });
    });
});
