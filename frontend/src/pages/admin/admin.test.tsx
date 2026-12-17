import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { AdminDashboardPage } from "@/pages/admin/AdminDashboardPage";
import { AUTH_TOKEN_STORAGE_KEY } from "@/services/api/client";
import { jsonResponse } from "@/test/mockFetch";

function renderAdmin() {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={qc}>
            <MemoryRouter>
                <AdminDashboardPage />
            </MemoryRouter>
        </QueryClientProvider>,
    );
}

describe("AdminDashboardPage", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
        sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "test-token");
    });

    it("denies access to users without the platform_admin role", async () => {
        fetchMock.mockImplementation((input: RequestInfo | URL) => {
            const url = typeof input === "string" ? input : input.toString();
            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({
                        id: "user-1",
                        email: "donor@example.test",
                        full_name: "Donor User",
                        roles: ["donor"],
                    }),
                );
            }
            return Promise.resolve(jsonResponse({}));
        });

        renderAdmin();
        expect(await screen.findByText("Platform administrator access required")).toBeInTheDocument();
    });

    it("renders overview, users, suspension confirmation, roles, and audit for platform_admin", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let suspended = false;

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            const method = init?.method ?? "GET";

            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({
                        id: "admin-1",
                        email: "padmin@example.test",
                        full_name: "Platform Admin",
                        roles: ["platform_admin"],
                    }),
                );
            }
            if (url.endsWith("/api/v1/admin/overview")) {
                return Promise.resolve(
                    jsonResponse({
                        total_users: 5,
                        active_users: 4,
                        suspended_users: 1,
                        email_verified_users: 4,
                        unverified_users: 1,
                        total_organisations: 2,
                        active_organisations: 2,
                        suspended_organisations: 0,
                        ngo_verification_summary: { verified: 1 },
                        recent_admin_activity: [],
                    }),
                );
            }
            if (url.includes("/api/v1/admin/users?")) {
                return Promise.resolve(
                    jsonResponse({
                        items: [
                            {
                                id: "u-2",
                                email: "member@example.test",
                                full_name: "Member User",
                                is_active: !suspended,
                                is_verified: true,
                                email_verified: true,
                                is_demo: true,
                                roles: ["donor"],
                                last_login_at: null,
                                suspended_at: null,
                                suspended_reason: null,
                                created_at: "2026-12-17T10:00:00Z",
                            },
                        ],
                        total: 1,
                        limit: 25,
                        offset: 0,
                    }),
                );
            }
            if (url.endsWith("/api/v1/admin/users/u-2/suspend") && method === "PATCH") {
                suspended = true;
                return Promise.resolve(
                    jsonResponse({
                        id: "u-2",
                        email: "member@example.test",
                        full_name: "Member User",
                        is_active: false,
                        is_verified: true,
                        email_verified: true,
                        is_demo: true,
                        roles: ["donor"],
                        last_login_at: null,
                        suspended_at: "2026-12-17T11:00:00Z",
                        suspended_reason: "Policy hold",
                        suspended_by_user_id: "admin-1",
                        created_at: "2026-12-17T10:00:00Z",
                        updated_at: "2026-12-17T11:00:00Z",
                        email_verified_at: null,
                        memberships: [],
                        role_assignments: [],
                    }),
                );
            }
            if (url.includes("/api/v1/admin/organisations?")) {
                return Promise.resolve(jsonResponse({ items: [], total: 0, limit: 25, offset: 0 }));
            }
            if (url.endsWith("/api/v1/admin/roles")) {
                return Promise.resolve(
                    jsonResponse([
                        {
                            id: "r-1",
                            name: "platform_admin",
                            description: "Platform governance",
                            is_system: true,
                            permissions: [
                                { permission_key: "platform_admin:users:read", description: "Read users" },
                            ],
                        },
                    ]),
                );
            }
            if (url.includes("/api/v1/admin/audit?")) {
                return Promise.resolve(
                    jsonResponse({
                        items: [
                            {
                                id: "a-1",
                                entity_type: "user",
                                entity_id: "u-2",
                                action: "user_suspended",
                                actor_type: "user",
                                actor_user_id: "admin-1",
                                reason: "Policy hold",
                                before_state: null,
                                after_state: null,
                                created_at: "2026-12-17T11:00:00Z",
                            },
                        ],
                        total: 1,
                        limit: 25,
                        offset: 0,
                    }),
                );
            }
            return Promise.resolve(jsonResponse({}));
        });

        renderAdmin();
        expect(await screen.findByText("Total Users")).toBeInTheDocument();
        expect(screen.getByText("5")).toBeInTheDocument();

        await user.click(screen.getByRole("tab", { name: /users/i }));
        expect(await screen.findByText("member@example.test")).toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: /^suspend$/i }));
        fireEvent.change(screen.getByLabelText("Administrative action reason"), {
            target: { value: "Policy hold" },
        });
        await user.click(screen.getByRole("button", { name: /confirm action/i }));

        await waitFor(() => {
            expect(screen.getByText(/Suspended user member@example.test/i)).toBeInTheDocument();
        });

        await user.click(screen.getByRole("tab", { name: /audit log/i }));
        expect(await screen.findByText(/user_suspended/i)).toBeInTheDocument();
    });
});
