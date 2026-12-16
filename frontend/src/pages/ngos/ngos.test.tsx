import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { NgoNetworkPage } from "@/pages/ngos/NgoNetworkPage";
import { jsonResponse } from "@/test/mockFetch";
import { renderWithProviders } from "@/test/render";

const DEMO_NGO = {
    id: "9e7e3bde-76e0-4e27-9433-d1e77ceb5cc7",
    organisation_id: "54d24746-9eff-4608-8641-95d9d18771e0",
    organisation_name: "Bengaluru Surplus Food Rescue (DEMO)",
    is_demo: true,
    ngo_type: "community_kitchen",
    primary_location_id: "11111111-1111-4111-8111-111111111111",
    beneficiaries_served_daily: 250,
    has_cold_storage: true,
    has_freezer_storage: false,
    accepts_prepared_food: true,
    is_verified: false,
};

describe("NgoNetworkPage", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
    });

    it("shows all NGOs including pending DEMO NGO by default and filters verified when toggled", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });

        fetchMock.mockImplementation((input: RequestInfo | URL) => {
            const url = typeof input === "string" ? input : input.toString();
            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(jsonResponse({ id: "u1", roles: ["donor"] }));
            }
            if (url.includes("include_unverified=true")) {
                return Promise.resolve(
                    jsonResponse({
                        items: [DEMO_NGO],
                        total: 1,
                        limit: 20,
                        offset: 0,
                    }),
                );
            }
            return Promise.resolve(
                jsonResponse({
                    items: [],
                    total: 0,
                    limit: 20,
                    offset: 0,
                }),
            );
        });

        renderWithProviders(<NgoNetworkPage />);

        expect(await screen.findByText("Bengaluru Surplus Food Rescue (DEMO)")).toBeInTheDocument();
        expect(screen.getByText("DEMO")).toBeInTheDocument();
        expect(screen.getByText("Pending")).toBeInTheDocument();
        expect(screen.getByText("Total: 1")).toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: "Showing all NGOs" }));
        expect(await screen.findByText("Total: 0")).toBeInTheDocument();
    });

    it("allows registering an NGO and verifier reviewing a pending verification", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let registerPayload: Record<string, unknown> | null = null;
        let reviewPayload: Record<string, unknown> | null = null;

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            const method = init?.method ?? "GET";

            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(jsonResponse({ id: "v1", roles: ["verifier"] }));
            }
            if (url.includes("/api/v1/users/me/memberships")) {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.includes("/api/v1/ngo-verifications/") && method === "PATCH") {
                reviewPayload = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
                return Promise.resolve(
                    jsonResponse({
                        id: "verif-1",
                        ngo_profile_id: DEMO_NGO.id,
                        status: "verified",
                        submitted_by_user_id: "u1",
                        reviewed_by_user_id: "v1",
                        document_reference: "DOC-1",
                        review_notes: "Verified",
                        verified_at: "2026-12-16T12:00:00Z",
                        expires_at: null,
                        created_at: "2026-12-16T11:00:00Z",
                    }),
                );
            }
            if (url.includes("/verifications")) {
                return Promise.resolve(
                    jsonResponse([
                        {
                            id: "verif-1",
                            ngo_profile_id: DEMO_NGO.id,
                            status: "pending",
                            submitted_by_user_id: "u1",
                            reviewed_by_user_id: null,
                            document_reference: "DOC-1",
                            review_notes: null,
                            verified_at: null,
                            expires_at: null,
                            created_at: "2026-12-16T11:00:00Z",
                        },
                    ]),
                );
            }
            if (
                url.includes("/api/v1/food-categories") ||
                url.includes("/service-areas") ||
                url.includes("/accepted-categories") ||
                url.includes("/capacity") ||
                url.includes("/availability")
            ) {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.endsWith("/api/v1/ngos") && method === "POST") {
                registerPayload = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
                return Promise.resolve(jsonResponse({ ...DEMO_NGO, id: "new-ngo-1" }, 201));
            }
            return Promise.resolve(
                jsonResponse({
                    items: [DEMO_NGO],
                    total: 1,
                    limit: 20,
                    offset: 0,
                }),
            );
        });

        renderWithProviders(<NgoNetworkPage />);
        expect(await screen.findByText("Bengaluru Surplus Food Rescue (DEMO)")).toBeInTheDocument();

        // Register NGO dialog
        await user.click(screen.getByRole("button", { name: /register ngo/i }));
        fireEvent.change(screen.getByLabelText("NGO Organisation ID"), {
            target: { value: "54d24746-9eff-4608-8641-95d9d18771e0" },
        });
        await user.click(screen.getByRole("button", { name: /^register ngo$/i }));

        await waitFor(() => {
            expect(registerPayload).toMatchObject({
                organisation_id: "54d24746-9eff-4608-8641-95d9d18771e0",
                ngo_type: "community_kitchen",
            });
        });

        // Inspect & review verification
        await user.click(screen.getByRole("button", { name: "Inspect" }));
        expect(await screen.findByText("Review NGO verification")).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: /update verification/i }));

        await waitFor(() => {
            expect(reviewPayload).toMatchObject({ status: "verified" });
        });
    });

    it("manages NGO service areas, accepted categories, capacity, and availability windows", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let areaPayload: Record<string, unknown> | null = null;
        let capPayload: Record<string, unknown> | null = null;
        let availPayload: Record<string, unknown> | null = null;

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            const method = init?.method ?? "GET";

            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(jsonResponse({ id: "u1", roles: ["ngo_user"] }));
            }
            if (url.includes("/api/v1/food-categories")) {
                return Promise.resolve(
                    jsonResponse([{ id: "cat-1", code: "bakery", name: "Bakery & Bread", default_storage: "ambient", default_shelf_life_hours: 24, is_perishable: true }]),
                );
            }
            if (url.includes("/service-areas") && method === "POST") {
                areaPayload = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
                return Promise.resolve(jsonResponse({ id: "sa-1", ngo_profile_id: DEMO_NGO.id, ...areaPayload, is_active: true }, 201));
            }
            if (url.includes("/service-areas")) {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.includes("/accepted-categories") || url.includes("/verifications")) {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.includes("/capacity") && method === "PUT") {
                capPayload = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
                return Promise.resolve(jsonResponse({ id: "cap-1", ngo_profile_id: DEMO_NGO.id, ...capPayload }));
            }
            if (url.includes("/capacity")) {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.includes("/availability") && method === "POST") {
                availPayload = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
                return Promise.resolve(jsonResponse({ id: "av-1", ngo_profile_id: DEMO_NGO.id, ...availPayload, is_active: true }, 201));
            }
            if (url.includes("/availability")) {
                return Promise.resolve(jsonResponse([]));
            }
            return Promise.resolve(jsonResponse({ items: [DEMO_NGO], total: 1, limit: 20, offset: 0 }));
        });

        renderWithProviders(<NgoNetworkPage />);
        await user.click(await screen.findByRole("button", { name: "Inspect" }));

        fireEvent.change(await screen.findByPlaceholderText("City"), { target: { value: "Bengaluru" } });
        fireEvent.change(screen.getByPlaceholderText("Latitude"), { target: { value: "12.9716" } });
        fireEvent.change(screen.getByPlaceholderText("Longitude"), { target: { value: "77.5946" } });
        await user.click(screen.getByRole("button", { name: /add service area/i }));
        await waitFor(() => expect(areaPayload).toMatchObject({ city: "Bengaluru" }));

        await user.click(screen.getByRole("button", { name: /save capacity/i }));
        await waitFor(() => expect(capPayload).toMatchObject({ storage_type: "ambient", max_capacity_kg: 100 }));

        await user.click(screen.getByRole("button", { name: /add availability/i }));
        await waitFor(() => expect(availPayload).toMatchObject({ day_of_week: 0 }));
    });
});
