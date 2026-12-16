import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { SettingsPage } from "@/pages/settings/SettingsPage";
import { jsonResponse } from "@/test/mockFetch";
import { renderWithProviders } from "@/test/render";

describe("SettingsPage", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
    });

    it("displays account status, roles, organisation memberships, and governance boundary", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });

        fetchMock.mockImplementation((input: RequestInfo | URL) => {
            const url = typeof input === "string" ? input : input.toString();

            if (url.endsWith("/api/v1/system/info")) {
                return Promise.resolve(
                    jsonResponse({ environment: "test", transport_mode: "simulation", llm_mode: "deterministic_only" }),
                );
            }
            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({
                        id: "u1",
                        email: "donor@example.com",
                        full_name: "Donor User",
                        is_active: true,
                        is_verified: false,
                        is_demo: false,
                        roles: ["donor"],
                    }),
                );
            }
            if (url.includes("/api/v1/users/me/memberships")) {
                return Promise.resolve(
                    jsonResponse([
                        {
                            id: "mem-1",
                            organisation_id: "org-1",
                            user_id: "u1",
                            role: "owner",
                            is_active: true,
                            created_at: "2026-12-16T00:00:00Z",
                            updated_at: "2026-12-16T00:00:00Z",
                        },
                    ]),
                );
            }
            if (url.endsWith("/api/v1/organisations/org-1")) {
                return Promise.resolve(
                    jsonResponse({ id: "org-1", name: "Green Kitchen", org_type: "donor", is_active: true, is_demo: false }),
                );
            }
            if (url.endsWith("/api/v1/organisations/org-1/members")) {
                return Promise.resolve(
                    jsonResponse([
                        {
                            id: "mem-1",
                            organisation_id: "org-1",
                            user_id: "u1",
                            role: "owner",
                            is_active: true,
                            created_at: "2026-12-16T00:00:00Z",
                            updated_at: "2026-12-16T00:00:00Z",
                        },
                    ]),
                );
            }
            return Promise.resolve(jsonResponse({}));
        });

        renderWithProviders(<SettingsPage />);

        expect(await screen.findByText("Active")).toBeInTheDocument();
        expect(screen.getByText("Unverified")).toBeInTheDocument();
        expect(screen.getByText(/cannot be self-granted or modified from the browser/i)).toBeInTheDocument();

        await user.click(await screen.findByRole("button", { name: "Inspect Org" }));
        expect(await screen.findByText(/Green Kitchen \(donor\)/i)).toBeInTheDocument();
    });
});
