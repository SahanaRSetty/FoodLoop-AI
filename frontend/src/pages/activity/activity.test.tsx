import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { ActivityPage } from "@/pages/activity/ActivityPage";
import { jsonResponse } from "@/test/mockFetch";
import { renderWithProviders } from "@/test/render";

describe("ActivityPage", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
    });

    it("shows clear RBAC permission message for signed-in donor accounts", async () => {
        fetchMock.mockImplementation((input: RequestInfo | URL) => {
            const url = String(input);
            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({
                        id: "u1",
                        email: "donor@example.com",
                        full_name: "Donor User",
                        roles: ["donor"],
                    }),
                );
            }
            if (url.includes("/api/v1/audit-events")) {
                return Promise.resolve(jsonResponse({ detail: "Forbidden" }, 403));
            }
            return Promise.resolve(jsonResponse({}));
        });

        renderWithProviders(<ActivityPage />);
        expect(await screen.findByText("Audit log unavailable")).toBeInTheDocument();
        expect(screen.getByText(/Permission denied for your current role \(donor\)/i)).toBeInTheDocument();
    });

    it("loads and displays audit events for authorised roles", async () => {
        fetchMock.mockImplementation((input: RequestInfo | URL) => {
            const url = String(input);
            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({
                        id: "r1",
                        email: "reviewer@example.com",
                        full_name: "Reviewer",
                        roles: ["human_reviewer"],
                    }),
                );
            }
            if (url.includes("/api/v1/audit-events")) {
                return Promise.resolve(
                    jsonResponse({
                        items: [
                            {
                                id: "ae-1",
                                entity_type: "safety_review",
                                entity_id: "sr-1",
                                action: "review_approved",
                                actor_type: "user",
                                actor_user_id: "r1",
                                reason: "Packaging verified",
                                created_at: "2026-12-16T12:00:00Z",
                            },
                        ],
                        total: 1,
                        limit: 20,
                        offset: 0,
                    }),
                );
            }
            return Promise.resolve(jsonResponse({}));
        });

        renderWithProviders(<ActivityPage />);
        expect(await screen.findByText(/safety_review · review_approved/i)).toBeInTheDocument();
        expect(screen.getByText("Total recorded events: 1")).toBeInTheDocument();
    });
});
