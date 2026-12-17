import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import type { TransportBookingRecord } from "@/hooks/api/useBookings";
import { TransportBookingsPanel } from "@/pages/logistics/TransportBookingsPanel";
import { AUTH_TOKEN_STORAGE_KEY } from "@/services/api/client";
import { jsonResponse } from "@/test/mockFetch";
import type { TransportAssignmentItem } from "@/types/logistics";

const SAMPLE_ASSIGNMENT: TransportAssignmentItem = {
    id: "aaaa1111-1111-4111-8111-111111111111",
    donation_id: "bbbb1111-1111-4111-8111-111111111111",
    pickup_plan_id: "cccc1111-1111-4111-8111-111111111111",
    partner_id: "dddd1111-1111-4111-8111-111111111111",
    vehicle_id: "eeee1111-1111-4111-8111-111111111111",
    execution_mode: "simulation",
    status: "offered",
    assigned_at: null,
    picked_up_at: null,
    delivered_at: null,
};

function wrap(node: React.ReactNode) {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={qc}>
            <MemoryRouter>{node}</MemoryRouter>
        </QueryClientProvider>,
    );
}

describe("Phase 22 TransportBookingsPanel", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
        sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "test-token");
    });

    it("shows DEMO warning, requests, confirms, retries failed, and cancels simulated booking", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let bookings: TransportBookingRecord[] = [
            {
                id: "bk-fail-1",
                assignment_id: SAMPLE_ASSIGNMENT.id,
                partner_id: SAMPLE_ASSIGNMENT.partner_id,
                vehicle_id: SAMPLE_ASSIGNMENT.vehicle_id,
                provider_id: "simulation_sandbox",
                provider_mode: "simulation",
                internal_reference: "BK-DEMO-FAIL1",
                provider_booking_reference: null,
                status: "failed",
                simulation_label: "SIMULATION",
                pickup_location_id: null,
                delivery_location_id: null,
                scheduled_pickup_at: null,
                estimated_delivery_at: null,
                actual_pickup_at: null,
                actual_completion_at: null,
                cancelled_at: null,
                cancellation_reason: null,
                failure_reason: "Simulated timeout",
                created_at: "2026-12-17T10:00:00Z",
                updated_at: "2026-12-17T10:00:00Z",
            },
        ];

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            const method = init?.method ?? "GET";

            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({
                        id: "u-1",
                        email: "coord@example.test",
                        full_name: "Coordinator",
                        roles: ["logistics_coordinator"],
                    }),
                );
            }
            if (url.endsWith("/api/v1/transport-providers/status")) {
                return Promise.resolve(
                    jsonResponse({
                        active_provider_id: "simulation_sandbox",
                        active_mode: "simulation",
                        live_booking_enabled: false,
                        sandbox_healthy: true,
                        notice: "DEMO MODE — NO REAL VEHICLES ARE BOOKED OR DISPATCHED.",
                        providers: [],
                    }),
                );
            }
            if (url.endsWith("/api/v1/transport-bookings") && method === "GET") {
                return Promise.resolve(
                    jsonResponse({ items: bookings, total: bookings.length, limit: 20, offset: 0 }),
                );
            }
            if (url.endsWith("/api/v1/transport-bookings/bk-fail-1/retry") && method === "POST") {
                bookings = [{ ...bookings[0], status: "requested", failure_reason: null, provider_booking_reference: "DEMO-SIM-RETRY" }];
                return Promise.resolve(jsonResponse({ ...bookings[0], partner_name: "Demo Fleet", vehicle_type: "van", donation_id: null, latest_gps_location: null, gps_source_badge: null, history: [] }));
            }
            if (url.endsWith("/api/v1/transport-bookings/bk-fail-1/confirm") && method === "POST") {
                bookings = [{ ...bookings[0], status: "confirmed" }];
                return Promise.resolve(jsonResponse({ ...bookings[0], partner_name: "Demo Fleet", vehicle_type: "van", donation_id: null, latest_gps_location: null, gps_source_badge: null, history: [] }));
            }
            if (url.endsWith("/api/v1/transport-bookings/bk-fail-1/cancel") && method === "POST") {
                bookings = [{ ...bookings[0], status: "cancelled", cancellation_reason: "Test cancel" }];
                return Promise.resolve(jsonResponse({ ...bookings[0], partner_name: "Demo Fleet", vehicle_type: "van", donation_id: null, latest_gps_location: null, gps_source_badge: null, history: [] }));
            }
            return Promise.resolve(jsonResponse({}));
        });

        wrap(<TransportBookingsPanel assignments={[SAMPLE_ASSIGNMENT]} />);

        expect(
            await screen.findByText("DEMO MODE — NO REAL VEHICLES ARE BOOKED OR DISPATCHED."),
        ).toBeInTheDocument();
        expect(screen.getByText("SIMULATION — NO REAL TRANSPORT BOOKED")).toBeInTheDocument();
        expect(await screen.findByText("BK-DEMO-FAIL1")).toBeInTheDocument();
        expect(screen.getByText("Simulated timeout")).toBeInTheDocument();

        // Retry -> requested
        await user.click(screen.getByRole("button", { name: /retry/i }));
        expect(await screen.findByText("requested")).toBeInTheDocument();

        // Confirm -> confirmed
        await user.click(screen.getByRole("button", { name: /confirm/i }));
        expect(await screen.findByText("confirmed")).toBeInTheDocument();

        // Cancel -> dialog + reason -> cancelled
        await user.click(screen.getByRole("button", { name: /^cancel$/i }));
        fireEvent.change(screen.getByLabelText("Cancellation reason"), {
            target: { value: "Test cancel reason" },
        });
        await user.click(screen.getByRole("button", { name: /confirm cancellation/i }));
        await waitFor(() => {
            expect(screen.getByText("cancelled")).toBeInTheDocument();
        });
    });
});
