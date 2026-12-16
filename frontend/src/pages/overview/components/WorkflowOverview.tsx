import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { agentNavItems } from "@/pages/overview/agents";
import { Section } from "@/pages/overview/components/Section";

interface WorkflowStep {
    title: string;
    text: string;
}

// One step per agent, in agent order. Descriptions are the planned design, not live behaviour.
const STEPS: WorkflowStep[] = [
    {
        title: "Surplus food identification",
        text: "A donor submits a donation. The analysis agent structures it and asks for anything missing.",
    },
    {
        title: "Food safety review",
        text: "Rule-based checks against sourced, approved rules, then a human reviewer decides. No language model certifies food as safe.",
    },
    {
        title: "NGO matching",
        text: "Verified NGOs are ranked by distance, capacity, category need and deadline.",
    },
    {
        title: "Logistics optimization",
        text: "Pickup and delivery options are compared against deadlines and vehicle capacity. Estimated routes are labelled.",
    },
    {
        title: "Transportation coordination",
        text: "Pickup is offered to volunteers or partners. Simulated assignments are marked SIMULATION and never shown as real bookings.",
    },
    {
        title: "Distribution verification",
        text: "Collected and delivered quantities are reconciled from human confirmations.",
    },
    {
        title: "Impact reporting",
        text: "Verified results are reported separately from clearly labelled estimates.",
    },
];

export function WorkflowOverview() {
    return (
        <Section
            id="workflow"
            title="How FoodLoop AI will work"
            description="A platform process overview. These are planned capabilities, not completed operations or transactions."
            actions={<Badge variant="outline">Planned, not live</Badge>}
        >
            <Card>
                <CardContent>
                    <ol>
                        {STEPS.map((step, index) => {
                            const agent = agentNavItems[index];
                            return (
                                <li
                                    key={step.title}
                                    className="relative pb-6 pl-12 before:absolute before:top-9 before:bottom-1 before:left-4 before:w-px before:bg-border last:pb-0 last:before:hidden"
                                >
                                    <span
                                        className="absolute top-0 left-0 flex size-8 items-center justify-center rounded-full border bg-accent text-sm font-semibold text-accent-foreground"
                                        aria-hidden="true"
                                    >
                                        {index + 1}
                                    </span>
                                    <h3 className="text-sm">
                                        <span className="sr-only">Step {index + 1}: </span>
                                        {step.title}
                                    </h3>
                                    <p className="mt-1 max-w-3xl text-sm text-muted-foreground">{step.text}</p>
                                    {agent && <p className="mt-1 text-xs text-muted-foreground">Agent: {agent.label}</p>}
                                </li>
                            );
                        })}
                    </ol>
                </CardContent>
            </Card>
        </Section>
    );
}