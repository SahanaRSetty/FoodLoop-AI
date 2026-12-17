import {
    Activity,
    Bot,
    ClipboardCheck,
    Compass,
    Handshake,
    LayoutDashboard,
    Network,
    Package,
    Route,
    ScanSearch,
    Settings,
    ShieldCheck,
    Sparkles,
    TrendingUp,
    Truck,
    type LucideIcon,
} from "lucide-react";

export interface NavItem {
    id: string;
    label: string;
    /** Absolute path, for example "/agents/ngo-matching". */
    path: string;
    icon: LucideIcon;
    /** Honest description of what the section will do. No data is shown for unbuilt features. */
    description: string;
    /** Roadmap phase that delivers the feature. */
    phase: string;
    isImplemented?: boolean;
    children?: NavItem[];
}

export interface Crumb {
    label: string;
    path?: string;
}

const agents: NavItem[] = [
    {
        id: "agent-surplus-food-analysis",
        label: "Surplus Food Analysis",
        path: "/agents/surplus-food-analysis",
        icon: ScanSearch,
        description:
            "Will turn donation details into structured data and ask donors for anything missing. It never infers preparation time or storage conditions.",
        phase: "Phase 5",
    },
    {
        id: "agent-food-safety-compliance",
        label: "Food Safety Compliance",
        path: "/agents/food-safety-compliance",
        icon: ShieldCheck,
        description:
            "Will check donations against sourced, administrator-approved rules and route uncertain cases to a human reviewer. It never certifies food as safe, and no language model decides safety.",
        phase: "Phase 5",
    },
    {
        id: "agent-ngo-matching",
        label: "NGO Matching",
        path: "/agents/ngo-matching",
        icon: Handshake,
        description:
            "Will rank verified NGOs by distance, capacity, category need and deadline, with an explanation for each recommendation.",
        phase: "Phase 5",
    },
    {
        id: "agent-logistics-optimization",
        label: "Logistics Optimization",
        path: "/agents/logistics-optimization",
        icon: Compass,
        description:
            "Will compare pickup and delivery routes against deadlines and vehicle capacity, and label estimated routes clearly.",
        phase: "Phase 5",
    },
    {
        id: "agent-transportation-coordination",
        label: "Transportation Coordination",
        path: "/agents/transportation-coordination",
        icon: Truck,
        description:
            "Will coordinate pickup assignments with volunteers and transport partners. Simulated assignments are always marked SIMULATION and are never shown as real bookings.",
        phase: "Phase 5",
    },
    {
        id: "agent-distribution-verification",
        label: "Distribution Verification",
        path: "/agents/distribution-verification",
        icon: ClipboardCheck,
        description:
            "Will reconcile collected and delivered quantities from human confirmations and escalate discrepancies.",
        phase: "Phase 5",
    },
    {
        id: "agent-impact-analytics",
        label: "Impact Analytics Agent",
        path: "/agents/impact-analytics",
        icon: Sparkles,
        description:
            "Will compute verified distribution metrics and, separately, clearly labelled estimates built on documented assumptions.",
        phase: "Phase 5",
    },
];

export const primaryNav: NavItem[] = [
    {
        id: "overview",
        label: "Overview",
        path: "/",
        icon: LayoutDashboard,
        description: "Backend status and, later, a summary of donations, agent activity and verified impact.",
        phase: "Phase 2",
    },
    {
        id: "donations",
        label: "Donations",
        path: "/donations",
        icon: Package,
        description: "Will let donors create, track and review surplus food donations.",
        phase: "Phase 4",
        isImplemented: true,
    },
    {
        id: "ngo-network",
        label: "NGO Network",
        path: "/ngo-network",
        icon: Network,
        description: "Will list registered NGOs and food banks, their capacity and verification status.",
        phase: "Phase 3",
        isImplemented: true,
    },
    {
        id: "logistics",
        label: "Logistics",
        path: "/logistics",
        icon: Route,
        description: "Will show pickup plans, transport assignments and the live distribution map.",
        phase: "Phase 8",
        isImplemented: true,
    },
    {
        id: "agents",
        label: "AI Agents",
        path: "/agents",
        icon: Bot,
        description:
            "Will become the Agent Control Center: real execution history, workflow state and human approval requests for the seven agents.",
        phase: "Phases 5 to 9",
        isImplemented: true,
        children: agents,
    },
    {
        id: "impact",
        label: "Impact Analytics",
        path: "/impact",
        icon: TrendingUp,
        description:
            "Will report verified distribution results and, in a separate section, estimated environmental impact.",
        phase: "Phase 9",
        isImplemented: true,
    },
];

export const adminNavItem: NavItem = {
    id: "admin",
    label: "Platform Admin",
    path: "/admin",
    icon: ShieldCheck,
    description: "Platform-wide user, organisation, RBAC role, and audit administration.",
    phase: "Phase 20",
    isImplemented: true,
};

export const secondaryNav: NavItem[] = [
    {
        id: "activity",
        label: "Activity",
        path: "/activity",
        icon: Activity,
        description: "Will show the audit trail of actions taken in the platform.",
        phase: "Phase 9",
        isImplemented: true,
    },
    {
        id: "settings",
        label: "Settings",
        path: "/settings",
        icon: Settings,
        description: "Will hold profile and organisation settings.",
        phase: "Phase 3",
        isImplemented: true,
    },
];

function flatten(items: NavItem[]): NavItem[] {
    return items.flatMap((item) => [item, ...(item.children ? flatten(item.children) : [])]);
}

export const flatNavItems: NavItem[] = flatten([...primaryNav, ...secondaryNav]);

/** Every item except Overview and implemented pages. These get placeholder routes. */
export const placeholderNavItems: NavItem[] = flatNavItems.filter(
    (item) => item.path !== "/" && !item.path.startsWith("/agents/") && !item.isImplemented,
);

function normalisePath(pathname: string): string {
    return pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
}

export function findNavItem(pathname: string): NavItem | undefined {
    const path = normalisePath(pathname);
    if (path === adminNavItem.path) return adminNavItem;
    return flatNavItems.find((item) => item.path === path);
}

function findParent(item: NavItem): NavItem | undefined {
    return [...primaryNav, ...secondaryNav].find((candidate) =>
        candidate.children?.some((child) => child.id === item.id),
    );
}

/** Temporary developer pages that are routed but not part of the sidebar. */
const DEV_PAGES: Record<string, string> = {
    "/dev/components": "Component preview",
    "/dev/api-status": "API status",
};

export function getBreadcrumbs(pathname: string): Crumb[] {
    const path = normalisePath(pathname);
    const devLabel = DEV_PAGES[path];
    if (devLabel) {
        return [{ label: "Developer" }, { label: devLabel }];
    }
    const item = findNavItem(path);
    if (!item) return [{ label: "Page not found" }];
    const parent = findParent(item);
    return parent
        ? [{ label: parent.label, path: parent.path }, { label: item.label }]
        : [{ label: item.label }];
}