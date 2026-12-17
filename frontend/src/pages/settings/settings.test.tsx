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
        expect(screen.getByText("Email Unverified")).toBeInTheDocument();
        expect(screen.getByText(/cannot be self-granted or modified from the browser/i)).toBeInTheDocument();

        await user.click(await screen.findByRole("button", { name: "Inspect Org" }));
        expect(await screen.findByText(/Green Kitchen \(donor\)/i)).toBeInTheDocument();
    });

    it("supports registration pending-verification and login email_not_verified resend", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });

        fetchMock.mockImplementation((input: RequestInfo | URL) => {
            const url = typeof input === "string" ? input : input.toString();
            if (url.endsWith("/api/v1/system/info")) {
                return Promise.resolve(jsonResponse({ environment: "test", transport_mode: "simulation", llm_mode: "deterministic_only" }));
            }
            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({ error: { code: "unauthenticated", message: "Not authenticated", request_id: "r0" } }, 401),
                );
            }
            if (url.endsWith("/api/v1/auth/register")) {
                return Promise.resolve(
                    jsonResponse(
                        {
                            id: "u2",
                            email: "newuser@example.com",
                            full_name: "New User",
                            phone: null,
                            is_active: true,
                            is_verified: false,
                            email_verified: false,
                            roles: ["donor"],
                            verification_required: true,
                            verification_email_sent: true,
                            message: "Registration successful. Please check your email.",
                        },
                        201,
                    ),
                );
            }
            if (url.endsWith("/api/v1/auth/login")) {
                return Promise.resolve(
                    jsonResponse(
                        { error: { code: "email_not_verified", message: "Email verification is pending.", request_id: "r1" } },
                        403,
                    ),
                );
            }
            if (url.endsWith("/api/v1/auth/resend-verification")) {
                return Promise.resolve(
                    jsonResponse({ email_sent: true, message: "Verification link resent." }),
                );
            }
            return Promise.resolve(jsonResponse({}));
        });

        renderWithProviders(<SettingsPage />);

        // Switch to Create account and submit
        await user.click(await screen.findByRole("button", { name: "Create account" }));
        await user.type(screen.getByPlaceholderText("Full name"), "New User");
        await user.type(screen.getByPlaceholderText("Email"), "newuser@example.com");
        await user.type(screen.getByPlaceholderText("Password (min 8 characters)"), "StrongPassword123!");
        await user.click(screen.getByRole("button", { name: "Register" }));

        expect(await screen.findByText(/Verification required for newuser@example.com/i)).toBeInTheDocument();

        // Resend from registration pending view
        await user.click(screen.getByRole("button", { name: "Resend verification email" }));
        expect(await screen.findByText("Verification link resent.")).toBeInTheDocument();

        // Back to sign in and hit email_not_verified
        await user.click(screen.getByRole("button", { name: "Back to sign in" }));
        await user.type(screen.getByPlaceholderText("Password"), "StrongPassword123!");
        const signInButtons = screen.getAllByRole("button", { name: "Sign in" });
        await user.click(signInButtons[signInButtons.length - 1]);

        expect(await screen.findByText("Email verification is pending.")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Resend verification email" })).toBeInTheDocument();
    });

    it("displays Email Verified badge and updates notification preferences", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let savedEmailEnabled = false;

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            if (url.endsWith("/api/v1/system/info")) {
                return Promise.resolve(jsonResponse({ environment: "test", transport_mode: "simulation", llm_mode: "deterministic_only" }));
            }
            if (url.endsWith("/api/v1/auth/me")) {
                return Promise.resolve(
                    jsonResponse({
                        id: "u1",
                        email: "verified@example.com",
                        full_name: "Verified User",
                        is_active: true,
                        is_verified: true,
                        email_verified: true,
                        is_demo: false,
                        roles: ["donor"],
                    }),
                );
            }
            if (url.endsWith("/api/v1/notifications/preferences")) {
                if (init?.method === "PUT") {
                    savedEmailEnabled = true;
                }
                return Promise.resolve(
                    jsonResponse({
                        user_id: "u1",
                        in_app_enabled: true,
                        email_enabled: savedEmailEnabled,
                        donations_enabled: true,
                        food_safety_enabled: true,
                        ngo_matching_enabled: true,
                        logistics_enabled: true,
                        verification_enabled: true,
                        ai_agents_enabled: true,
                        account_security_enabled: true,
                        updated_at: "2026-12-17T00:00:00Z",
                    }),
                );
            }
            return Promise.resolve(jsonResponse([]));
        });

        renderWithProviders(<SettingsPage />);
        expect(await screen.findByText("Email Verified")).toBeInTheDocument();
        expect(await screen.findByText("Notification Preferences")).toBeInTheDocument();

        const emailToggle = await screen.findByLabelText("Email notifications (verified email required)");
        expect(emailToggle).not.toBeChecked();
        await user.click(emailToggle);
        await user.click(screen.getByRole("button", { name: "Save preferences" }));
        expect(await screen.findByText("Notification preferences saved.")).toBeInTheDocument();
    });
});
