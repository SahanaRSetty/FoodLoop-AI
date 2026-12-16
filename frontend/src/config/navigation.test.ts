import { describe, expect, it } from "vitest";

import {
    findNavItem,
    flatNavItems,
    getBreadcrumbs,
    placeholderNavItems,
    primaryNav,
} from "@/config/navigation";

const AGENTS: Array<[string, string]> = [
    ["Surplus Food Analysis", "/agents/surplus-food-analysis"],
    ["Food Safety Compliance", "/agents/food-safety-compliance"],
    ["NGO Matching", "/agents/ngo-matching"],
    ["Logistics Optimization", "/agents/logistics-optimization"],
    ["Transportation Coordination", "/agents/transportation-coordination"],
    ["Distribution Verification", "/agents/distribution-verification"],
    ["Impact Analytics Agent", "/agents/impact-analytics"],
];

describe("navigation config", () => {
    it("defines exactly seven agents, in order, under AI Agents", () => {
        const parent = primaryNav.find((item) => item.id === "agents");
        expect(parent?.label).toBe("AI Agents");
        expect(parent?.children?.map((agent): [string, string] => [agent.label, agent.path])).toEqual(AGENTS);
    });

    it("keeps the top-level and agent Impact Analytics entries distinct", () => {
        expect(findNavItem("/impact")?.label).toBe("Impact Analytics");
        expect(findNavItem("/agents/impact-analytics")?.label).toBe("Impact Analytics Agent");
    });

    it("has unique ids and unique absolute paths", () => {
        const ids = flatNavItems.map((item) => item.id);
        const paths = flatNavItems.map((item) => item.path);
        expect(new Set(ids).size).toBe(ids.length);
        expect(new Set(paths).size).toBe(paths.length);
        for (const path of paths) expect(path.startsWith("/")).toBe(true);
    });

    it("flattens to 15 items with all primary, secondary, and agent pages implemented", () => {
        expect(flatNavItems).toHaveLength(15);
        expect(placeholderNavItems).toHaveLength(0);
        expect(placeholderNavItems.some((item) => item.path === "/")).toBe(false);
    });

    it("gives every item an honest description and a planned phase", () => {
        for (const item of flatNavItems) {
            expect(item.description.length).toBeGreaterThan(10);
            expect(item.phase).toMatch(/^Phase/);
        }
    });

    it("never claims that a language model certifies food safety", () => {
        expect(findNavItem("/agents/food-safety-compliance")?.description).toMatch(/never certifies food as safe/i);
    });
});

describe("findNavItem", () => {
    it("finds items, ignoring trailing slashes", () => {
        expect(findNavItem("/")?.label).toBe("Overview");
        expect(findNavItem("/donations/")?.label).toBe("Donations");
    });

    it("returns undefined for unknown paths", () => {
        expect(findNavItem("/nope")).toBeUndefined();
        expect(findNavItem("/agents/not-an-agent")).toBeUndefined();
    });
});

describe("getBreadcrumbs", () => {
    it("returns a single crumb for top-level pages", () => {
        expect(getBreadcrumbs("/donations")).toEqual([{ label: "Donations" }]);
    });

    it("returns parent and child for agent pages", () => {
        expect(getBreadcrumbs("/agents/ngo-matching")).toEqual([
            { label: "AI Agents", path: "/agents" },
            { label: "NGO Matching" },
        ]);
    });

    it("handles the developer route and unknown paths", () => {
        expect(getBreadcrumbs("/dev/components")).toEqual([{ label: "Developer" }, { label: "Component preview" }]);
        expect(getBreadcrumbs("/nope")).toEqual([{ label: "Page not found" }]);
    });

    it("labels every developer page instead of reporting it as not found", () => {
        expect(getBreadcrumbs("/dev/api-status")).toEqual([{ label: "Developer" }, { label: "API status" }]);
        expect(getBreadcrumbs("/dev/api-status/")).toEqual([{ label: "Developer" }, { label: "API status" }]);
    });
});