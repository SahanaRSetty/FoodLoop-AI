import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AppHeader } from "@/components/layout/AppHeader";
import { Breadcrumbs } from "@/components/layout/Breadcrumbs";
import { NotificationButton } from "@/components/layout/NotificationButton";
import { SidebarNavigation } from "@/components/layout/SidebarNavigation";
import { SimulationBadge } from "@/components/layout/SimulationBadge";
import { UserMenu } from "@/components/layout/UserMenu";
import { primaryNav, secondaryNav } from "@/config/navigation";
import { installBackendMock, jsonResponse, systemInfoFixture } from "@/test/mockFetch";
import { renderWithProviders } from "@/test/render";

beforeEach(() => {
    installBackendMock();
});

const AGENT_LABELS = [
    "Surplus Food Analysis",
    "Food Safety Compliance",
    "NGO Matching",
    "Logistics Optimization",
    "Transportation Coordination",
    "Distribution Verification",
    "Impact Analytics Agent",
];

describe("SidebarNavigation", () => {
    it("lists every primary and secondary link with the right href", () => {
        renderWithProviders(<SidebarNavigation collapsed={false} />);
        const nav = screen.getByRole("navigation", { name: "Main navigation" });
        for (const item of [...primaryNav, ...secondaryNav]) {
            expect(within(nav).getByRole("link", { name: item.label })).toHaveAttribute("href", item.path);
        }
    });

    it("marks only the current page as active", () => {
        renderWithProviders(<SidebarNavigation collapsed={false} />, { route: "/donations" });
        const nav = screen.getByRole("navigation", { name: "Main navigation" });
        expect(within(nav).getByRole("link", { name: "Donations" })).toHaveAttribute("aria-current", "page");
        expect(within(nav).getByRole("link", { name: "Overview" })).not.toHaveAttribute("aria-current");
    });

    it("keeps the agent submenu closed until opened, then lists all seven agents", async () => {
        const user = userEvent.setup();
        renderWithProviders(<SidebarNavigation collapsed={false} />);
        const nav = screen.getByRole("navigation", { name: "Main navigation" });
        const toggle = screen.getByRole("button", { name: "Expand AI Agents menu" });
        expect(toggle).toHaveAttribute("aria-expanded", "false");
        expect(within(nav).queryByRole("link", { name: "NGO Matching" })).not.toBeInTheDocument();

        await user.click(toggle);
        expect(screen.getByRole("button", { name: "Collapse AI Agents menu" })).toHaveAttribute("aria-expanded", "true");
        for (const label of AGENT_LABELS) {
            expect(within(nav).getByRole("link", { name: label })).toBeInTheDocument();
        }
    });

    it("opens the submenu automatically on an agent route and highlights the agent", () => {
        renderWithProviders(<SidebarNavigation collapsed={false} />, { route: "/agents/ngo-matching" });
        const nav = screen.getByRole("navigation", { name: "Main navigation" });
        expect(within(nav).getByRole("link", { name: "NGO Matching" })).toHaveAttribute("aria-current", "page");
        expect(screen.getByRole("button", { name: "Collapse AI Agents menu" })).toBeInTheDocument();
    });

    it("calls onNavigate when a link is chosen", async () => {
        const onNavigate = vi.fn();
        renderWithProviders(<SidebarNavigation collapsed={false} onNavigate={onNavigate} />);
        await userEvent.setup().click(screen.getByRole("link", { name: "Logistics" }));
        expect(onNavigate).toHaveBeenCalledOnce();
    });

    it("collapses to icon-only links that keep their accessible names", () => {
        renderWithProviders(<SidebarNavigation collapsed />);
        const nav = screen.getByRole("navigation", { name: "Main navigation" });
        expect(within(nav).getByRole("link", { name: "Donations" })).toBeInTheDocument();
        expect(within(nav).queryByText("Donations")).not.toBeInTheDocument();
    });

    it("asks to expand when the collapsed AI Agents icon is pressed", async () => {
        const onRequestExpand = vi.fn();
        renderWithProviders(<SidebarNavigation collapsed onRequestExpand={onRequestExpand} />);
        await userEvent.setup().click(screen.getByRole("button", { name: /AI Agents/ }));
        expect(onRequestExpand).toHaveBeenCalledOnce();
    });
});

describe("Breadcrumbs", () => {
    it("shows only the current page on top-level routes", () => {
        renderWithProviders(<Breadcrumbs />, { route: "/" });
        const nav = screen.getByRole("navigation", { name: "Breadcrumb" });
        expect(within(nav).getByText("Overview")).toHaveAttribute("aria-current", "page");
    });

    it("links to the parent on agent routes", () => {
        renderWithProviders(<Breadcrumbs />, { route: "/agents/ngo-matching" });
        const nav = screen.getByRole("navigation", { name: "Breadcrumb" });
        expect(within(nav).getByRole("link", { name: "AI Agents" })).toHaveAttribute("href", "/agents");
        expect(within(nav).getByText("NGO Matching")).toHaveAttribute("aria-current", "page");
    });

    it("labels the developer route", () => {
        renderWithProviders(<Breadcrumbs />, { route: "/dev/components" });
        expect(screen.getByText("Component preview")).toBeInTheDocument();
    });

    it("labels an unknown route as not found", () => {
        renderWithProviders(<Breadcrumbs />, { route: "/nope" });
        expect(screen.getByText("Page not found")).toBeInTheDocument();
    });
});

describe("SimulationBadge", () => {
    it("shows nothing definite while loading", () => {
        renderWithProviders(<SimulationBadge />);
        expect(screen.queryByText("SIMULATION")).not.toBeInTheDocument();
        expect(screen.queryByText("LIVE TRANSPORT")).not.toBeInTheDocument();
    });

    it("shows SIMULATION when the backend reports simulation mode", async () => {
        renderWithProviders(<SimulationBadge />);
        const badge = await screen.findByText("SIMULATION");
        expect(badge).toHaveClass("bg-simulation-soft");
        expect(badge).toHaveAttribute("title", expect.stringMatching(/simulated/i));
    });

    it("shows live transport only when the backend says live", async () => {
        installBackendMock({ info: () => jsonResponse({ ...systemInfoFixture, transport_mode: "live" }) });
        renderWithProviders(<SimulationBadge />);
        expect(await screen.findByText("LIVE TRANSPORT")).toBeInTheDocument();
        expect(screen.queryByText("SIMULATION")).not.toBeInTheDocument();
    });

    it("shows an unknown mode, not a guess, when the request fails", async () => {
        installBackendMock({ info: () => jsonResponse({ error: { code: "x", message: "x", request_id: "r" } }, 500) });
        renderWithProviders(<SimulationBadge />);
        expect(await screen.findByText("Mode unknown")).toBeInTheDocument();
        expect(screen.queryByText("SIMULATION")).not.toBeInTheDocument();
    });
});

describe("NotificationButton", () => {
    it("has an accessible name and no count", () => {
        renderWithProviders(<NotificationButton />);
        const button = screen.getByRole("button", { name: "Notifications (not yet available)" });
        expect(button.textContent).toBe("");
    });

    it("opens by keyboard to an honest empty state and closes with Escape", async () => {
        const user = userEvent.setup();
        renderWithProviders(<NotificationButton />);
        await user.tab();
        await user.keyboard("{Enter}");
        expect(await screen.findByText("Notifications not yet available")).toBeInTheDocument();
        await user.keyboard("{Escape}");
        await waitFor(() => expect(screen.queryByText("Notifications not yet available")).not.toBeInTheDocument());
    });
});

describe("UserMenu", () => {
    it("says the user is not signed in and links Sign in to settings", async () => {
        const user = userEvent.setup();
        renderWithProviders(<UserMenu />);
        await user.tab();
        await user.keyboard("{Enter}");
        expect(await screen.findByText("Not signed in")).toBeInTheDocument();
        expect(screen.getByRole("menuitem", { name: "Sign in" })).toHaveAttribute("href", "/settings");
        expect(screen.getByRole("menuitem", { name: "Settings" })).toHaveAttribute("href", "/settings");
    });

    it("displays authenticated user name, email, roles and signs out cleanly", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        window.sessionStorage.setItem("foodloop.access_token", "test-jwt-token");
        let signedIn = true;
        let logoutAuthHeader: string | null = null;

        vi.stubGlobal(
            "fetch",
            vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
                const url = typeof input === "string" ? input : input.toString();
                const headers = new Headers(init?.headers);
                if (url.endsWith("/api/v1/auth/logout")) {
                    logoutAuthHeader = headers.get("Authorization");
                    signedIn = false;
                    return Promise.resolve(jsonResponse({ message: "Logged out successfully" }));
                }
                if (url.endsWith("/api/v1/auth/me")) {
                    if (!signedIn) {
                        return Promise.resolve(jsonResponse({ detail: "Not authenticated" }, 401));
                    }
                    return Promise.resolve(
                        jsonResponse({
                            id: "u-donor",
                            email: "donor@example.com",
                            full_name: "Sahana Donor",
                            is_active: true,
                            is_verified: false,
                            roles: ["donor"],
                        }),
                    );
                }
                return Promise.resolve(jsonResponse({}));
            }),
        );

        renderWithProviders(<UserMenu />);
        const trigger = await screen.findByRole("button", { name: "Account menu (Sahana Donor)" });
        await user.click(trigger);

        expect(await screen.findByText("Sahana Donor")).toBeInTheDocument();
        expect(screen.getByText("donor@example.com")).toBeInTheDocument();
        expect(screen.getByText("donor")).toBeInTheDocument();

        await user.click(screen.getByRole("menuitem", { name: /Sign out/i }));

        await waitFor(() => {
            expect(logoutAuthHeader).toBe("Bearer test-jwt-token");
            expect(window.sessionStorage.getItem("foodloop.access_token")).toBeNull();
        });
        expect(await screen.findByRole("button", { name: "Account menu (not signed in)" })).toBeInTheDocument();
    });

    it("clears token and cache even if logout API fails", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        window.sessionStorage.setItem("foodloop.access_token", "stale-jwt-token");

        vi.stubGlobal(
            "fetch",
            vi.fn((input: RequestInfo | URL) => {
                const url = typeof input === "string" ? input : input.toString();
                if (url.endsWith("/api/v1/auth/logout")) {
                    return Promise.resolve(jsonResponse({ detail: "Server error" }, 500));
                }
                if (url.endsWith("/api/v1/auth/me")) {
                    return Promise.resolve(
                        jsonResponse({
                            id: "u-donor",
                            email: "donor@example.com",
                            full_name: "Sahana Donor",
                            is_active: true,
                            is_verified: false,
                            roles: ["donor"],
                        }),
                    );
                }
                return Promise.resolve(jsonResponse({}));
            }),
        );

        renderWithProviders(<UserMenu />);
        await user.click(await screen.findByRole("button", { name: "Account menu (Sahana Donor)" }));
        await user.click(screen.getByRole("menuitem", { name: /Sign out/i }));

        await waitFor(() => {
            expect(window.sessionStorage.getItem("foodloop.access_token")).toBeNull();
        });
        expect(await screen.findByRole("button", { name: "Account menu (not signed in)" })).toBeInTheDocument();
    });
});

describe("AppHeader", () => {
    function renderHeader(collapsed = false) {
        const onToggleSidebar = vi.fn();
        const onOpenMobileNav = vi.fn();
        renderWithProviders(
            <AppHeader collapsed={collapsed} onToggleSidebar={onToggleSidebar} onOpenMobileNav={onOpenMobileNav} />,
        );
        return { onToggleSidebar, onOpenMobileNav };
    }

    it("is a banner landmark whose buttons all have accessible names", () => {
        renderHeader();
        const banner = screen.getByRole("banner");
        for (const button of within(banner).getAllByRole("button")) expect(button).toHaveAccessibleName();
    });

    it("toggles the sidebar and opens the mobile menu", async () => {
        const user = userEvent.setup();
        const { onToggleSidebar, onOpenMobileNav } = renderHeader();
        await user.click(screen.getByRole("button", { name: "Collapse sidebar" }));
        await user.click(screen.getByRole("button", { name: "Open navigation menu" }));
        expect(onToggleSidebar).toHaveBeenCalledOnce();
        expect(onOpenMobileNav).toHaveBeenCalledOnce();
    });

    it("offers to expand when collapsed", () => {
        renderHeader(true);
        expect(screen.getByRole("button", { name: "Expand sidebar" })).toBeInTheDocument();
    });

    it("shows a disabled search with a coming-soon tooltip on keyboard focus", async () => {
        renderHeader();
        expect(screen.getByRole("textbox", { name: "Search" })).toBeDisabled();
        act(() => screen.getByRole("group", { name: "Search (coming soon)" }).focus());
        expect(await screen.findByRole("tooltip")).toHaveTextContent("Search is coming soon");
    });

    it("shows the backend-reported SIMULATION badge", async () => {
        renderHeader();
        expect(await within(screen.getByRole("banner")).findByText("SIMULATION")).toBeInTheDocument();
    });
});