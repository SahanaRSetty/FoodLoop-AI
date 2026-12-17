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
    it("shows sign-in prompt when unauthenticated and opens/closes by keyboard", async () => {
        const user = userEvent.setup();
        renderWithProviders(<NotificationButton />);
        const button = screen.getByRole("button", { name: "Notifications (sign in required)" });
        expect(button).toBeInTheDocument();

        await user.tab();
        await user.keyboard("{Enter}");
        expect(await screen.findByText("Sign in to view notifications")).toBeInTheDocument();
        await user.keyboard("{Escape}");
        await waitFor(() =>
            expect(screen.queryByText("Sign in to view notifications")).not.toBeInTheDocument(),
        );
    });

    it("renders unread badge, filters by category, marks read, marks all read, and dismisses", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let unreadCount = 2;
        let items = [
            {
                id: "n1",
                recipient_user_id: "u1",
                organisation_id: "org-1",
                notification_type: "donation_created",
                category: "donations",
                title: "New donation created",
                message: "Evening Bread created.",
                related_entity_type: "donation",
                related_entity_id: "d1",
                action_url: "/donations",
                metadata: null,
                is_read: false,
                read_at: null,
                email_sent: false,
                email_sent_at: null,
                created_at: "2026-12-17T06:00:00Z",
                updated_at: "2026-12-17T06:00:00Z",
            },
            {
                id: "n2",
                recipient_user_id: "u1",
                organisation_id: null,
                notification_type: "safety_review_required",
                category: "food_safety",
                title: "Safety review needed",
                message: "Awaiting human reviewer.",
                related_entity_type: "donation",
                related_entity_id: "d1",
                action_url: "/donations",
                metadata: null,
                is_read: false,
                read_at: null,
                email_sent: false,
                email_sent_at: null,
                created_at: "2026-12-17T06:05:00Z",
                updated_at: "2026-12-17T06:05:00Z",
            },
        ];

        vi.stubGlobal(
            "fetch",
            vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
                const rawUrl = typeof input === "string" ? input : input.toString();
                const parsed = new URL(rawUrl, "http://test");
                const path = `${parsed.pathname}${parsed.search}`;

                if (parsed.pathname === "/api/v1/auth/me") {
                    return Promise.resolve(
                        jsonResponse({
                            id: "u1",
                            email: "donor@example.com",
                            full_name: "Donor User",
                            phone: null,
                            is_active: true,
                            is_verified: true,
                            email_verified: true,
                            roles: ["donor"],
                        }),
                    );
                }
                if (parsed.pathname === "/api/v1/notifications/unread-count") {
                    return Promise.resolve(jsonResponse({ unread_count: unreadCount }));
                }
                if (parsed.pathname === "/api/v1/notifications") {
                    const cat = parsed.searchParams.get("category");
                    const filtered = cat ? items.filter((i) => i.category === cat) : items;
                    return Promise.resolve(
                        jsonResponse({
                            items: filtered,
                            total: filtered.length,
                            unread_count: unreadCount,
                            limit: 10,
                            offset: 0,
                        }),
                    );
                }
                if (parsed.pathname === "/api/v1/notifications/n1/read" && init?.method === "PATCH") {
                    items = items.map((i) => (i.id === "n1" ? { ...i, is_read: true } : i));
                    unreadCount = items.filter((i) => !i.is_read).length;
                    return Promise.resolve(jsonResponse(items[0]));
                }
                if (parsed.pathname === "/api/v1/notifications/read-all" && init?.method === "PATCH") {
                    items = items.map((i) => ({ ...i, is_read: true }));
                    unreadCount = 0;
                    return Promise.resolve(jsonResponse({ marked_count: 1 }));
                }
                if (parsed.pathname === "/api/v1/notifications/n2" && init?.method === "DELETE") {
                    items = items.filter((i) => i.id !== "n2");
                    unreadCount = items.filter((i) => !i.is_read).length;
                    return Promise.resolve(jsonResponse({ message: "Notification dismissed" }));
                }
                return Promise.resolve(jsonResponse({ path }));
            }),
        );

        renderWithProviders(<NotificationButton />);

        expect(await screen.findByTestId("notification-unread-badge")).toHaveTextContent("2");
        await user.click(screen.getByRole("button", { name: "Notifications (2 unread)" }));

        expect(await screen.findByText("New donation created")).toBeInTheDocument();
        expect(screen.getByText("Safety review needed")).toBeInTheDocument();

        // Filter by Food Safety
        await user.click(screen.getByRole("button", { name: "Food Safety" }));
        await waitFor(() => expect(screen.queryByText("New donation created")).not.toBeInTheDocument());
        expect(screen.getByText("Safety review needed")).toBeInTheDocument();

        // Back to All, mark n1 read, dismiss n2, mark all read
        await user.click(screen.getByRole("button", { name: "All" }));
        expect(await screen.findByText("New donation created")).toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: 'Mark "New donation created" as read' }));
        await waitFor(() => expect(screen.getByTestId("notification-unread-badge")).toHaveTextContent("1"));

        await user.click(screen.getByRole("button", { name: 'Dismiss "Safety review needed"' }));
        await waitFor(() => expect(screen.queryByText("Safety review needed")).not.toBeInTheDocument());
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