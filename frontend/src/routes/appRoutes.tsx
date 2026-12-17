import { lazy } from "react";
import type { RouteObject } from "react-router";

import { placeholderNavItems } from "@/config/navigation";
import { AppLayout } from "@/layouts/AppLayout";
import { OverviewPage } from "@/pages/overview/OverviewPage";
const DonationsPage = lazy(() =>
    import("@/pages/donations/DonationsPage").then((m) => ({ default: m.DonationsPage })),
);
const NgoNetworkPage = lazy(() =>
    import("@/pages/ngos/NgoNetworkPage").then((m) => ({ default: m.NgoNetworkPage })),
);
const LogisticsDashboardPage = lazy(() =>
    import("@/pages/logistics/LogisticsDashboardPage").then((m) => ({
        default: m.LogisticsDashboardPage,
    })),
);
const AgentsControlCenterPage = lazy(() =>
    import("@/pages/agents/AgentsControlCenterPage").then((m) => ({
        default: m.AgentsControlCenterPage,
    })),
);
const ImpactAnalyticsPage = lazy(() =>
    import("@/pages/impact/ImpactAnalyticsPage").then((m) => ({
        default: m.ImpactAnalyticsPage,
    })),
);
const ActivityPage = lazy(() =>
    import("@/pages/activity/ActivityPage").then((m) => ({ default: m.ActivityPage })),
);
const SettingsPage = lazy(() =>
    import("@/pages/settings/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);
const AdminDashboardPage = lazy(() =>
    import("@/pages/admin/AdminDashboardPage").then((m) => ({ default: m.AdminDashboardPage })),
);
const VerifyEmailPage = lazy(() =>
    import("@/pages/auth/VerifyEmailPage").then((m) => ({ default: m.VerifyEmailPage })),
);
const PlaceholderPage = lazy(() =>
    import("@/pages/shared/PlaceholderPage").then((m) => ({ default: m.PlaceholderPage })),
);
const NotFoundPage = lazy(() =>
    import("@/pages/shared/NotFoundPage").then((m) => ({ default: m.NotFoundPage })),
);
const ComponentPreview = lazy(() =>
    import("@/pages/shared/ComponentPreview").then((m) => ({ default: m.ComponentPreview })),
);
const ApiStatusPreview = lazy(() =>
    import("@/pages/shared/ApiStatusPreview").then((m) => ({ default: m.ApiStatusPreview })),
);

const AGENT_ROUTE_IDS: Array<[string, string]> = [
    ["agents/surplus-food-analysis", "surplus_food_analysis"],
    ["agents/food-safety-compliance", "food_safety_compliance"],
    ["agents/ngo-matching", "ngo_matching"],
    ["agents/logistics-optimization", "logistics_optimization"],
    ["agents/transportation-coordination", "transportation_coordination"],
    ["agents/distribution-verification", "distribution_verification"],
    ["agents/impact-analytics", "impact_analytics"],
];

const placeholderRoutes: RouteObject[] = placeholderNavItems.map((item) => ({
    path: item.path.slice(1),
    element: <PlaceholderPage />,
}));

const devRoutes: RouteObject[] = import.meta.env.DEV
    ? [
          { path: "dev/components", element: <ComponentPreview /> },
          { path: "dev/api-status", element: <ApiStatusPreview /> },
      ]
    : [];

/** The route tree. Kept apart from the browser router so tests can mount it in a memory router. */
export const appRoutes: RouteObject[] = [
    {
        path: "/",
        element: <AppLayout />,
        children: [
            { index: true, element: <OverviewPage /> },
            { path: "donations", element: <DonationsPage /> },
            { path: "ngo-network", element: <NgoNetworkPage /> },
            { path: "logistics", element: <LogisticsDashboardPage /> },
            { path: "agents", element: <AgentsControlCenterPage /> },
            ...AGENT_ROUTE_IDS.map(([path, agentId]) => ({
                path,
                element: <AgentsControlCenterPage initialAgentId={agentId} />,
            })),
            { path: "impact", element: <ImpactAnalyticsPage /> },
            { path: "activity", element: <ActivityPage /> },
            { path: "settings", element: <SettingsPage /> },
            { path: "admin", element: <AdminDashboardPage /> },
            { path: "verify-email", element: <VerifyEmailPage /> },
            ...placeholderRoutes,
            ...devRoutes,
            { path: "*", element: <NotFoundPage /> },
        ],
    },
];
