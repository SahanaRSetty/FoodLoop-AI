import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { flatNavItems, placeholderNavItems } from "@/config/navigation";
import { appRoutes } from "@/routes/appRoutes";
import { installBackendMock } from "@/test/mockFetch";
import { renderApp } from "@/test/render";

const AGENT_SLUGS = [
    "surplus-food-analysis",
    "food-safety-compliance",
    "ngo-matching",
    "logistics-optimization",
    "transportation-coordination",
    "distribution-verification",
    "impact-analytics",
];

const sidebar = () => screen.getByRole("navigation", { name: "Main navigation" });

beforeEach(() => {
    installBackendMock();
});

describe("route registration", () => {
    const children = appRoutes[0]?.children ?? [];
    const paths = children.map((route) => route.path);

    it("registers Overview as the index route", () => {
        expect(children.some((route) => route.index === true)).toBe(true);
    });

    it("registers all seven agent routes", () => {
        for (const slug of AGENT_SLUGS) expect(paths).toContain(`agents/${slug}`);
    });

    it("registers every placeholder route from the navigation config", () => {
        expect(placeholderNavItems).toHaveLength(0);
        for (const item of placeholderNavItems) expect(paths).toContain(item.path.slice(1));
    });

    it("keeps the developer routes and a catch-all", () => {
        expect(paths).toContain("dev/components");
        expect(paths).toContain("dev/api-status");
        expect(paths).toContain("*");
    });
});

describe("pages", () => {
    it("renders the Overview at /", async () => {
        renderApp("/");
        expect(await screen.findByRole("heading", { level: 1, name: "Welcome to FoodLoop AI" })).toBeInTheDocument();
    });

    it("renders the Logistics dashboard at /logistics", async () => {
        renderApp("/logistics");
        expect(
            await screen.findByRole("heading", { level: 1, name: "Logistics" }, { timeout: 5000 }),
        ).toBeInTheDocument();
        expect(screen.getByText("SIMULATION MODE")).toBeInTheDocument();
    });

    it("renders the Impact Analytics dashboard at /impact", async () => {
        renderApp("/impact");
        expect(
            await screen.findByRole("heading", { level: 1, name: "Impact Analytics" }, { timeout: 8000 }),
        ).toBeInTheDocument();
    }, 10000);

    it.each([
        ["/donations", "Donations"],
        ["/ngo-network", "NGO Network"],
        ["/agents", "AI Agents"],
        ["/activity", "Activity"],
        ["/settings", "Settings"],
    ])("renders the implemented page at %s", async (path, heading) => {
        renderApp(path);
        expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
    });

    const placeholders = placeholderNavItems.map((item): [string, string, string] => [
        item.path,
        item.label,
        item.phase,
    ]);

    it.each(placeholders)("renders an honest placeholder at %s", async (path, label, phase) => {
        renderApp(path);
        expect(await screen.findByRole("heading", { level: 1, name: label })).toBeInTheDocument();
        expect(screen.getByText("Not available yet")).toBeInTheDocument();
        expect(screen.getByText(`Planned: ${phase}`)).toBeInTheDocument();
    });

    it.each(["/nonsense", "/agents/not-an-agent", "/donations/extra"])("shows the 404 at %s", async (path) => {
        renderApp(path);
        expect(await screen.findByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
        expect(screen.getByText("This page does not exist")).toBeInTheDocument();
        expect(screen.getByText(new RegExp(`Nothing is available at ${path}`))).toBeInTheDocument();
        // The shell stays around the 404.
        expect(sidebar()).toBeInTheDocument();
    });

    it("returns to the Overview from the 404", async () => {
        const { router } = renderApp("/nonsense");
        await userEvent.setup().click(await screen.findByRole("link", { name: "Back to overview" }));
        expect(router.state.location.pathname).toBe("/");
        expect(await screen.findByRole("heading", { level: 1, name: "Welcome to FoodLoop AI" })).toBeInTheDocument();
    });

    it("serves the component preview inside the shell with a single main landmark", async () => {
        renderApp("/dev/components");
        expect(await screen.findByRole("heading", { level: 1, name: "Design system preview" })).toBeInTheDocument();
        expect(screen.getByText("Component preview")).toBeInTheDocument();
        expect(screen.getAllByRole("main")).toHaveLength(1);
    });

    it("serves the API status preview at /dev/api-status", async () => {
        renderApp("/dev/api-status");
        expect(await screen.findByRole("heading", { name: "Backend connection" })).toBeInTheDocument();
        expect(await screen.findByText("Online")).toBeInTheDocument();
    });

    it("labels /dev/api-status as a developer page, not as page not found", async () => {
        renderApp("/dev/api-status");
        const crumbs = screen.getByRole("navigation", { name: "Breadcrumb" });
        expect(within(crumbs).getByText("Developer")).toBeInTheDocument();
        expect(within(crumbs).getByText("API status")).toHaveAttribute("aria-current", "page");
        expect(within(crumbs).queryByText("Page not found")).not.toBeInTheDocument();
        expect(await screen.findByRole("heading", { name: "Backend connection" })).toBeInTheDocument();
    });
});

describe("navigation", () => {
    it("navigates by clicking sidebar links and updates the active state", async () => {
        const user = userEvent.setup();
        const { router } = renderApp("/");
        await user.click(within(sidebar()).getByRole("link", { name: "Donations" }));
        expect(router.state.location.pathname).toBe("/donations");
        expect(await screen.findByRole("heading", { level: 1, name: "Donations" })).toBeInTheDocument();
        expect(within(sidebar()).getByRole("link", { name: "Donations" })).toHaveAttribute("aria-current", "page");
        expect(within(sidebar()).getByRole("link", { name: "Overview" })).not.toHaveAttribute("aria-current");
    });

    it("reaches an agent page through the submenu and shows a linked breadcrumb", async () => {
        const user = userEvent.setup();
        const { router } = renderApp("/");
        await user.click(screen.getByRole("button", { name: "Expand AI Agents menu" }));
        await user.click(within(sidebar()).getByRole("link", { name: "NGO Matching" }));
        expect(router.state.location.pathname).toBe("/agents/ngo-matching");
        expect(await screen.findByRole("heading", { level: 1, name: "NGO Matching" })).toBeInTheDocument();
        const crumbs = screen.getByRole("navigation", { name: "Breadcrumb" });
        expect(within(crumbs).getByRole("link", { name: "AI Agents" })).toHaveAttribute("href", "/agents");
    });

    it("opens the agent submenu automatically on a deep link", () => {
        renderApp("/agents/surplus-food-analysis");
        expect(within(sidebar()).getByRole("link", { name: "Surplus Food Analysis" })).toHaveAttribute(
            "aria-current",
            "page",
        );
    });
});

describe("sidebar collapse", () => {
    it("collapses, persists the choice, and restores it on the next load", async () => {
        const user = userEvent.setup();
        const first = renderApp("/");
        expect(document.querySelector("aside")).toHaveClass("w-64");

        await user.click(screen.getByRole("button", { name: "Collapse sidebar" }));
        expect(document.querySelector("aside")).toHaveClass("w-16");
        await waitFor(() => expect(window.localStorage.getItem("foodloop.sidebar.collapsed")).toBe("true"));
        first.unmount();

        renderApp("/");
        expect(screen.getByRole("button", { name: "Expand sidebar" })).toBeInTheDocument();
        expect(document.querySelector("aside")).toHaveClass("w-16");
    });

    it("expands when the collapsed AI Agents icon is pressed", async () => {
        window.localStorage.setItem("foodloop.sidebar.collapsed", "true");
        renderApp("/");
        await userEvent.setup().click(screen.getByRole("button", { name: /AI Agents/ }));
        expect(screen.getByRole("button", { name: "Collapse sidebar" })).toBeInTheDocument();
        expect(within(sidebar()).getByRole("link", { name: "NGO Matching" })).toBeInTheDocument();
    });
});

describe("mobile navigation", () => {
    it("opens the slide-over, navigates, and closes it", async () => {
        const user = userEvent.setup();
        const { router } = renderApp("/");
        await user.click(screen.getByRole("button", { name: "Open navigation menu" }));
        const dialog = await screen.findByRole("dialog", { name: "Navigation" });
        await user.click(within(dialog).getByRole("link", { name: "Donations" }));
        expect(router.state.location.pathname).toBe("/donations");
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    });

    it("closes the slide-over with Escape", async () => {
        const user = userEvent.setup();
        renderApp("/");
        await user.click(screen.getByRole("button", { name: "Open navigation menu" }));
        await screen.findByRole("dialog", { name: "Navigation" });
        await user.keyboard("{Escape}");
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    });
});

describe("shell accessibility and honesty", () => {
    it("provides a skip link that targets the main landmark", () => {
        renderApp("/");
        expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute("href", "#main-content");
        expect(screen.getByRole("main")).toHaveAttribute("id", "main-content");
    });

    it.each(flatNavItems.map((item) => item.path))(
        "%s has one h1, one main landmark and only named buttons",
        async (path) => {
            renderApp(path);
            await screen.findByRole("heading", { level: 1 });
            expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
            expect(screen.getAllByRole("main")).toHaveLength(1);
            for (const button of screen.getAllByRole("button")) expect(button).toHaveAccessibleName();
        },
    );

    it("shows SIMULATION from the backend, a disabled search, no notification count and no user name", async () => {
        renderApp("/donations");
        expect(await screen.findByText("SIMULATION")).toBeInTheDocument();
        expect(screen.getByRole("textbox", { name: "Search" })).toBeDisabled();
        expect(screen.getByRole("button", { name: "Notifications (not yet available)" }).textContent).toBe("");
        expect(screen.getByRole("button", { name: "Account menu (not signed in)" })).toBeInTheDocument();
    });

    it("shows no fabricated operational data on /donations when unauthenticated", async () => {
        renderApp("/donations");
        expect(await screen.findByText("Donations unavailable")).toBeInTheDocument();
    });
});