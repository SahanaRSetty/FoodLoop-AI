import { primaryNav, type NavItem } from "@/config/navigation";

const EXPECTED_AGENT_COUNT = 7;

function loadAgents(): NavItem[] {
    const agents = primaryNav.find((item) => item.id === "agents")?.children ?? [];
    if (agents.length !== EXPECTED_AGENT_COUNT) {
        // Fail loudly: a silently shorter list would misrepresent the platform.
        throw new Error(
            `navigation.ts must define exactly ${EXPECTED_AGENT_COUNT} agents under id "agents" (found ${agents.length}).`,
        );
    }
    return agents;
}

/** The seven agents, taken from the navigation config so names, icons and paths never diverge. */
export const agentNavItems: NavItem[] = loadAgents();