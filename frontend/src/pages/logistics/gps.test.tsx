import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { GpsDeviceManager } from "@/pages/logistics/GpsDeviceManager";
import { LiveTrackingPanel } from "@/pages/logistics/LiveTrackingPanel";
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
    status: "in_transit",
    assigned_at: "2026-12-17T09:00:00Z",
    picked_up_at: "2026-12-17T09:30:00Z",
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

describe("Phase 21 Live GPS Tracking & Device Management", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
        sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "test-token");
    });

    it("renders LIVE GPS badge, stale warning, disconnected device, and empty state", async () => {
        let mode: "live" | "empty" = "live";
        fetchMock.mockImplementation((input: RequestInfo | URL) => {
            const url = typeof input === "string" ? input : input.toString();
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
            if (url.endsWith("/api/v1/gps/status")) {
                return Promise.resolve(
                    jsonResponse({
                        configured_mode: "simulation",
                        provider_name: "deterministic_simulation",
                        stale_after_seconds: 300,
                        max_speed_kmh: 180,
                        active_devices: 1,
                        revoked_devices: 0,
                    }),
                );
            }
            if (url.includes("/progress")) {
                if (mode === "empty") {
                    return Promise.resolve(
                        jsonResponse({
                            assignment_id: SAMPLE_ASSIGNMENT.id,
                            assignment_status: "in_transit",
                            execution_mode: "simulation",
                            tracking_source_badge: "SIMULATION",
                            device_id: null,
                            device_connected: false,
                            is_stale: false,
                            last_gps_update_at: null,
                            latest_location: null,
                            stops: [],
                            completed_stops: 0,
                            total_stops: 0,
                            progress_pct: 0,
                            remaining_distance_km: null,
                            estimated_duration_min: null,
                            estimated_arrival_at: null,
                            is_road_distance: false,
                            estimate_note: null,
                            delivery_confirmed: false,
                        }),
                    );
                }
                return Promise.resolve(
                    jsonResponse({
                        assignment_id: SAMPLE_ASSIGNMENT.id,
                        assignment_status: "in_transit",
                        execution_mode: "simulation",
                        tracking_source_badge: "LIVE GPS",
                        device_id: "dev-1",
                        device_connected: false,
                        is_stale: true,
                        last_gps_update_at: "2026-12-17T09:35:00Z",
                        latest_location: {
                            id: "loc-1",
                            device_id: "dev-1",
                            assignment_id: SAMPLE_ASSIGNMENT.id,
                            vehicle_id: SAMPLE_ASSIGNMENT.vehicle_id,
                            latitude: "12.971600",
                            longitude: "77.594600",
                            recorded_at: "2026-12-17T09:35:00Z",
                            received_at: "2026-12-17T09:35:01Z",
                            speed_kmh: "30.00",
                            heading_deg: "90.00",
                            accuracy_m: "5.00",
                            provider_source: "device",
                            validation_status: "accepted",
                            created_at: "2026-12-17T09:35:01Z",
                        },
                        stops: [
                            {
                                stop_type: "pickup",
                                location_id: "loc-p",
                                label: "Bakery",
                                city: "Bengaluru",
                                latitude: "12.971600",
                                longitude: "77.594600",
                                status: "completed",
                            },
                            {
                                stop_type: "dropoff",
                                location_id: "loc-d",
                                label: "NGO Hub",
                                city: "Bengaluru",
                                latitude: "12.978400",
                                longitude: "77.640800",
                                status: "pending",
                            },
                        ],
                        completed_stops: 1,
                        total_stops: 2,
                        progress_pct: 50,
                        remaining_distance_km: 6.5,
                        estimated_duration_min: 15,
                        estimated_arrival_at: "2026-12-17T09:50:00Z",
                        is_road_distance: false,
                        estimate_note: "Estimated geodesic distance.",
                        delivery_confirmed: false,
                    }),
                );
            }
            return Promise.resolve(jsonResponse({}));
        });

        const { unmount } = wrap(
            <LiveTrackingPanel
                assignments={[SAMPLE_ASSIGNMENT]}
                selectedAssignmentId={SAMPLE_ASSIGNMENT.id}
                onSelectAssignment={() => {}}
            />,
        );

        expect(await screen.findByText("LIVE GPS")).toBeInTheDocument();
        expect(screen.getByText(/Stale GPS reading/i)).toBeInTheDocument();
        expect(screen.getByText(/Device disconnected/i)).toBeInTheDocument();
        expect(screen.getByText(/Progress: 1\/2 stops \(50%\)/i)).toBeInTheDocument();

        mode = "empty";
        unmount();
        wrap(
            <LiveTrackingPanel
                assignments={[SAMPLE_ASSIGNMENT]}
                selectedAssignmentId={SAMPLE_ASSIGNMENT.id}
                onSelectAssignment={() => {}}
            />,
        );
        expect(await screen.findByText("No GPS coordinates received yet")).toBeInTheDocument();
    });

    it("enforces permissions on GpsDeviceManager and displays one-time credential on registration", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let role = "donor";

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            const method = init?.method ?? "GET";
            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({
                        id: "u-1",
                        email: "user@example.test",
                        full_name: "User",
                        roles: [role],
                    }),
                );
            }
            if (url.endsWith("/api/v1/gps/devices") && method === "GET") {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.endsWith("/api/v1/gps/devices") && method === "POST") {
                return Promise.resolve(
                    jsonResponse(
                        {
                            id: "dev-1",
                            device_identifier: "van-01-gps",
                            label: "Cold Van #1",
                            partner_id: SAMPLE_ASSIGNMENT.partner_id,
                            vehicle_id: SAMPLE_ASSIGNMENT.vehicle_id,
                            credential_prefix: "flgps_test",
                            is_active: true,
                            is_revoked: false,
                            revoked_at: null,
                            revoked_reason: null,
                            last_seen_at: null,
                            device_metadata: null,
                            created_at: "2026-12-17T09:00:00Z",
                            updated_at: "2026-12-17T09:00:00Z",
                            device_secret: "flgps_one_time_secret_value",
                        },
                        201,
                    ),
                );
            }
            return Promise.resolve(jsonResponse({}));
        });

        const { unmount } = wrap(<GpsDeviceManager />);
        expect(await screen.findByText("GPS device management restricted")).toBeInTheDocument();
        unmount();

        role = "platform_admin";
        wrap(<GpsDeviceManager />);
        expect(await screen.findByText("GPS Device Registry & Credentials")).toBeInTheDocument();

        fireEvent.change(screen.getByLabelText("Device identifier"), {
            target: { value: "van-01-gps" },
        });
        fireEvent.change(screen.getByLabelText("Device label"), {
            target: { value: "Cold Van #1" },
        });
        fireEvent.change(screen.getByLabelText("Partner UUID"), {
            target: { value: SAMPLE_ASSIGNMENT.partner_id },
        });
        fireEvent.change(screen.getByLabelText("Vehicle UUID"), {
            target: { value: SAMPLE_ASSIGNMENT.vehicle_id },
        });

        await user.click(screen.getByRole("button", { name: /register device/i }));
        await waitFor(() => {
            expect(screen.getByText("flgps_one_time_secret_value")).toBeInTheDocument();
        });
    });
});
