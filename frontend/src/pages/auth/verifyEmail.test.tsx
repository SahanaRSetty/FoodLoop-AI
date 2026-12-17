import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { VerifyEmailPage } from "@/pages/auth/VerifyEmailPage";
import { jsonResponse } from "@/test/mockFetch";

function renderVerifyRoute(initialEntry: string) {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    return {
        ...screen,
        rendered: (
            <QueryClientProvider client={qc}>
                <MemoryRouter initialEntries={[initialEntry]}>
                    <Routes>
                        <Route path="/verify-email" element={<VerifyEmailPage />} />
                    </Routes>
                </MemoryRouter>
            </QueryClientProvider>
        ),
    };
}

import { render } from "@testing-library/react";

describe("VerifyEmailPage", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
    });

    it("submits token from URL and renders verified success state", async () => {
        fetchMock.mockResolvedValueOnce(
            jsonResponse({
                verified: true,
                message: "Email verified successfully. You can now sign in to FoodLoop AI.",
                email_verified_at: "2026-12-17T00:00:00Z",
            }),
        );

        const { rendered } = renderVerifyRoute("/verify-email?token=valid_token_12345678");
        render(rendered);

        expect(await screen.findByText("Email verified")).toBeInTheDocument();
        expect(screen.getByText(/you can now sign in/i)).toBeInTheDocument();
        expect(screen.getByRole("link", { name: /sign in on settings/i })).toHaveAttribute("href", "/settings");
    });

    it("shows failure message for invalid/expired token and supports resending", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        fetchMock.mockImplementation((input: RequestInfo | URL) => {
            const url = typeof input === "string" ? input : input.toString();
            if (url.endsWith("/api/v1/auth/verify-email")) {
                return Promise.resolve(
                    jsonResponse(
                        { error: { code: "token_expired", message: "This verification link has expired.", request_id: "r1" } },
                        400,
                    ),
                );
            }
            if (url.endsWith("/api/v1/auth/resend-verification")) {
                return Promise.resolve(
                    jsonResponse({
                        email_sent: true,
                        message: "If an unverified account exists for this email address, a new verification link has been sent.",
                    }),
                );
            }
            return Promise.resolve(jsonResponse({}));
        });

        const { rendered } = renderVerifyRoute("/verify-email?token=expired_token_12345678");
        render(rendered);

        expect(await screen.findByText("Verification failed")).toBeInTheDocument();
        expect(screen.getByText("This verification link has expired.")).toBeInTheDocument();

        await user.type(screen.getByLabelText("Email address for resend"), "donor@example.com");
        await user.click(screen.getByRole("button", { name: /resend link/i }));

        expect(await screen.findByText(/new verification link has been sent/i)).toBeInTheDocument();
    });
});
