import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { DonationsPage } from "@/pages/donations/DonationsPage";
import { jsonResponse } from "@/test/mockFetch";
import { renderWithProviders } from "@/test/render";

const SAMPLE_CATEGORIES = [
    {
        id: "11111111-1111-4111-8111-111111111111",
        code: "bakery",
        name: "Bakery & Bread",
        default_storage: "ambient",
        default_shelf_life_hours: 24,
        is_perishable: true,
    },
];

const SAMPLE_MEMBERSHIPS = [
    {
        id: "22222222-2222-4222-8222-222222222222",
        organisation_id: "33333333-3333-4333-8333-333333333333",
        user_id: "44444444-4444-4444-8444-444444444444",
        role: "owner",
        is_active: true,
        created_at: "2026-12-16T00:00:00Z",
        updated_at: "2026-12-16T00:00:00Z",
    },
];

const CREATED_DONATION = {
    id: "55555555-5555-4555-8555-555555555555",
    donor_organisation_id: "33333333-3333-4333-8333-333333333333",
    pickup_location_id: "66666666-6666-4666-8666-666666666666",
    title: "Evening Bakery Loaves",
    description: "Wrapped sourdough loaves",
    status: "draft",
    total_estimated_weight_kg: "10.00",
    pickup_window_start: "2026-12-17T10:00:00.000Z",
    pickup_window_end: "2026-12-17T12:00:00.000Z",
    expires_at: null,
    is_demo: false,
    items: [
        {
            id: "77777777-7777-4777-8777-777777777777",
            food_category_id: "11111111-1111-4111-8111-111111111111",
            name: "Sourdough loaves",
            quantity: "10.00",
            unit: "kg",
            estimated_weight_kg: "10.00",
            storage_requirement: "ambient",
        },
    ],
    created_at: "2026-12-16T12:00:00Z",
};

describe("DonationsPage", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
    });

    it("shows Donations unavailable and hides Create Donation when unauthenticated", async () => {
        fetchMock.mockImplementation(() =>
            Promise.resolve(jsonResponse({ detail: "Not authenticated" }, 401)),
        );

        renderWithProviders(<DonationsPage />);

        expect(await screen.findByText("Donations unavailable")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /create donation/i })).not.toBeInTheDocument();
    });

    it("shows Create Donation for an authenticated donor and submits a draft donation", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let createdPayload: Record<string, unknown> | null = null;

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            const method = init?.method ?? "GET";

            if (url.includes("/safety-evidence") || url.includes("/safety-assessments")) {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.includes("/api/v1/donations") && method === "POST") {
                createdPayload = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
                return Promise.resolve(jsonResponse(CREATED_DONATION, 201));
            }
            if (url.includes("/api/v1/donations")) {
                return Promise.resolve(
                    jsonResponse({
                        items: createdPayload ? [CREATED_DONATION] : [],
                        total: createdPayload ? 1 : 0,
                        limit: 10,
                        offset: 0,
                    }),
                );
            }
            if (url.includes("/api/v1/food-categories")) {
                return Promise.resolve(jsonResponse(SAMPLE_CATEGORIES));
            }
            if (url.includes("/api/v1/users/me/memberships")) {
                return Promise.resolve(jsonResponse(SAMPLE_MEMBERSHIPS));
            }
            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({
                        id: "44444444-4444-4444-8444-444444444444",
                        email: "donor@example.com",
                        full_name: "Donor User",
                        roles: ["donor"],
                    }),
                );
            }
            return Promise.resolve(jsonResponse({}));
        });

        renderWithProviders(<DonationsPage />);

        expect(await screen.findByText("Showing 0 of 0 total")).toBeInTheDocument();
        const createBtn = screen.getByRole("button", { name: /create donation/i });
        await user.click(createBtn);

        expect(await screen.findByText("Create surplus food donation")).toBeInTheDocument();

        // Wait for memberships to pre-fill donor_organisation_id
        await waitFor(() => {
            const orgSelect = screen.getByLabelText("Donor Organisation ID") as HTMLSelectElement;
            expect(orgSelect.value).toBe("33333333-3333-4333-8333-333333333333");
        });

        fireEvent.change(screen.getByLabelText("Pickup Location ID"), {
            target: { value: "66666666-6666-4666-8666-666666666666" },
        });
        fireEvent.change(screen.getByLabelText("Donation Title"), {
            target: { value: "Evening Bakery Loaves" },
        });
        fireEvent.change(screen.getByLabelText("Pickup Window Start"), {
            target: { value: "2026-12-17T10:00" },
        });
        fireEvent.change(screen.getByLabelText("Pickup Window End"), {
            target: { value: "2026-12-17T12:00" },
        });
        fireEvent.change(screen.getByLabelText("Item Name"), {
            target: { value: "Sourdough loaves" },
        });

        await user.click(screen.getByRole("button", { name: /create draft donation/i }));

        await waitFor(() => {
            expect(createdPayload).not.toBeNull();
        });

        expect(createdPayload).toMatchObject({
            donor_organisation_id: "33333333-3333-4333-8333-333333333333",
            pickup_location_id: "66666666-6666-4666-8666-666666666666",
            title: "Evening Bakery Loaves",
        });
        expect(await screen.findByText("Showing 1 of 1 total")).toBeInTheDocument();
    });

    it("renders item safety metadata editor, evidence upload, assessment history, and human review gate", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let patchedBody: Record<string, unknown> | null = null;
        let evidenceBody: Record<string, unknown> | null = null;

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            const method = init?.method ?? "GET";

            if (url.includes("/items/") && method === "PATCH") {
                patchedBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
                return Promise.resolve(
                    jsonResponse({
                        ...CREATED_DONATION,
                        items: [
                            {
                                ...CREATED_DONATION.items[0],
                                allergens: ["wheat", "gluten"],
                                packaging_condition: "Sealed food-grade crate",
                            },
                        ],
                    }),
                );
            }
            if (url.includes("/safety-evidence") && method === "POST") {
                evidenceBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
                return Promise.resolve(
                    jsonResponse(
                        {
                            id: "88888888-8888-4888-8888-888888888888",
                            donation_id: CREATED_DONATION.id,
                            assessment_id: null,
                            uploaded_by_user_id: "44444444-4444-4444-8444-444444444444",
                            evidence_type: "packaging_label",
                            file_path: null,
                            content_hash: null,
                            summary: evidenceBody.summary,
                            extra_metadata: null,
                            created_at: "2026-12-16T12:10:00Z",
                        },
                        201,
                    ),
                );
            }
            if (url.includes("/safety-evidence")) {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.includes("/safety-assessments")) {
                return Promise.resolve(
                    jsonResponse([
                        {
                            id: "99999999-9999-4999-8999-999999999999",
                            donation_id: CREATED_DONATION.id,
                            assessment_seq: 1,
                            verdict: "needs_info",
                            risk_score: null,
                            agent_name: "food_safety_compliance_agent",
                            model_version: null,
                            rationale: "Deterministic evaluation; human review required.",
                            findings: { missing_information: ["allergens"], evidence_count: 0 },
                            rule_evaluations: [
                                {
                                    safety_rule_id: "aaaa1111-1111-4111-8111-111111111111",
                                    rule_code: "RULE_FSSAI_ALLERGEN_DISCLOSURE",
                                    title: "FSSAI Allergen Declaration Check",
                                    passed: null,
                                    notes: "Allergen declaration is missing.",
                                    source_name:
                                        "FSSAI — Food Safety and Standards (Labelling and Display) Regulations, 2020",
                                    authority: "FSSAI",
                                    jurisdiction: "India",
                                    document_url: "https://www.fssai.gov.in/",
                                },
                            ],
                            created_at: "2026-12-16T12:05:00Z",
                        },
                    ]),
                );
            }
            if (url.includes("/reviews")) {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.includes("/matching-requests")) {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({
                        id: "44444444-4444-4444-8444-444444444444",
                        email: "donor@example.com",
                        full_name: "Donor User",
                        roles: ["donor"],
                    }),
                );
            }
            if (url.includes("/api/v1/donations")) {
                return Promise.resolve(
                    jsonResponse({
                        items: [{ ...CREATED_DONATION, status: "submitted" }],
                        total: 1,
                        limit: 10,
                        offset: 0,
                    }),
                );
            }
            if (url.includes("/api/v1/food-categories")) {
                return Promise.resolve(jsonResponse(SAMPLE_CATEGORIES));
            }
            return Promise.resolve(jsonResponse({}));
        });

        renderWithProviders(<DonationsPage />);

        await user.click(await screen.findByRole("button", { name: "Details" }));

        expect(await screen.findByText(/FSSAI Allergen Declaration Check/i)).toBeInTheDocument();
        expect(
            screen.getByText(/Your current account does not hold the human_reviewer role/i),
        ).toBeInTheDocument();

        // Edit item safety metadata
        await user.click(screen.getByRole("button", { name: /edit safety details/i }));
        fireEvent.change(screen.getByLabelText(/Allergens/i), {
            target: { value: "wheat, gluten" },
        });
        fireEvent.change(screen.getByLabelText(/Packaging Condition/i), {
            target: { value: "Sealed food-grade crate" },
        });
        await user.click(screen.getByRole("button", { name: /save safety metadata/i }));

        await waitFor(() => {
            expect(patchedBody).toMatchObject({
                allergens: ["wheat", "gluten"],
                packaging_condition: "Sealed food-grade crate",
            });
        });

        // Record safety evidence
        fireEvent.change(screen.getByLabelText(/Evidence Summary/i), {
            target: { value: "Sealed bakery tray with allergen label." },
        });
        await user.click(screen.getByRole("button", { name: /add safety evidence/i }));

        await waitFor(() => {
            expect(evidenceBody).toMatchObject({
                evidence_type: "packaging_label",
                summary: "Sealed bakery tray with allergen label.",
            });
        });
    });

    it("supports NGO matching request creation and human match decision", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let matchReqCreated = false;
        let decisionPayload: Record<string, unknown> | null = null;

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            const method = init?.method ?? "GET";

            if (url.includes("/api/v1/matching/requests") && method === "POST" && url.endsWith("/decisions")) {
                decisionPayload = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
                return Promise.resolve(
                    jsonResponse(
                        {
                            id: "dec-1",
                            matching_request_id: "mr-1",
                            candidate_id: "cand-1",
                            decided_by_user_id: "rev-1",
                            outcome: "accepted",
                            reason: null,
                            created_at: "2026-12-16T12:15:00Z",
                        },
                        201,
                    ),
                );
            }
            if (url.includes("/api/v1/matching/requests") && method === "POST") {
                matchReqCreated = true;
                return Promise.resolve(
                    jsonResponse(
                        {
                            id: "mr-1",
                            donation_id: CREATED_DONATION.id,
                            requested_by_user_id: "rev-1",
                            status: "completed",
                            criteria: null,
                            candidates: [
                                {
                                    id: "cand-1",
                                    matching_request_id: "mr-1",
                                    ngo_profile_id: "9e7e3bde-76e0-4e27-9433-d1e77ceb5cc7",
                                    rank: 1,
                                    score: "95.00",
                                    distance_km: "2.40",
                                    score_breakdown: null,
                                    rationale: "Accepted bakery category and within 20 km radius.",
                                    created_at: "2026-12-16T12:12:00Z",
                                },
                            ],
                            created_at: "2026-12-16T12:12:00Z",
                            updated_at: "2026-12-16T12:12:00Z",
                        },
                        201,
                    ),
                );
            }
            if (url.includes("/matching-requests")) {
                return Promise.resolve(
                    jsonResponse(
                        matchReqCreated
                            ? [
                                  {
                                      id: "mr-1",
                                      donation_id: CREATED_DONATION.id,
                                      requested_by_user_id: "rev-1",
                                      status: "completed",
                                      criteria: null,
                                      candidates: [
                                          {
                                              id: "cand-1",
                                              matching_request_id: "mr-1",
                                              ngo_profile_id: "9e7e3bde-76e0-4e27-9433-d1e77ceb5cc7",
                                              rank: 1,
                                              score: "95.00",
                                              distance_km: "2.40",
                                              score_breakdown: null,
                                              rationale: "Accepted bakery category and within 20 km radius.",
                                              created_at: "2026-12-16T12:12:00Z",
                                          },
                                      ],
                                      created_at: "2026-12-16T12:12:00Z",
                                      updated_at: "2026-12-16T12:12:00Z",
                                  },
                              ]
                            : [],
                    ),
                );
            }
            if (url.includes("/decisions")) {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.includes("/safety-evidence") || url.includes("/safety-assessments")) {
                return Promise.resolve(jsonResponse([]));
            }
            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(jsonResponse({ id: "rev-1", roles: ["human_reviewer"] }));
            }
            if (url.includes("/api/v1/donations")) {
                return Promise.resolve(
                    jsonResponse({
                        items: [{ ...CREATED_DONATION, status: "approved" }],
                        total: 1,
                        limit: 10,
                        offset: 0,
                    }),
                );
            }
            if (url.includes("/api/v1/food-categories")) {
                return Promise.resolve(jsonResponse(SAMPLE_CATEGORIES));
            }
            return Promise.resolve(jsonResponse({}));
        });

        renderWithProviders(<DonationsPage />);
        await user.click(await screen.findByRole("button", { name: "Details" }));

        await user.click(await screen.findByRole("button", { name: /find matching ngos/i }));
        expect(await screen.findByText(/Accepted bakery category/i)).toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: /accept match/i }));
        await waitFor(() => {
            expect(decisionPayload).toMatchObject({
                candidate_id: "cand-1",
                outcome: "accepted",
            });
        });
    });
});
