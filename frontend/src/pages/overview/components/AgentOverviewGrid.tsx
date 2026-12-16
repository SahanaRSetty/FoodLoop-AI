import { ArrowRight } from "lucide-react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import type { NavItem } from "@/config/navigation";
import { agentNavItems } from "@/pages/overview/agents";
import { Section } from "@/pages/overview/components/Section";

function AgentOverviewCard({ item }: { item: NavItem }) {
    const Icon = item.icon;
    return (
        <Link to={item.path} className="group block rounded-xl">
            <Card className="h-full gap-3 transition-colors group-hover:border-primary/40 group-hover:bg-accent/30">
                <CardHeader className="flex-row items-start justify-between gap-3">
                    <div className="flex size-9 items-center justify-center rounded-lg bg-accent text-accent-foreground">
                        <Icon className="size-5" aria-hidden="true" />
                    </div>
                    <Badge variant="outline">Not operational</Badge>
                </CardHeader>
                <CardContent className="space-y-2">
                    <CardTitle>{item.label}</CardTitle>
                    <p className="text-sm text-muted-foreground">{item.description}</p>
                </CardContent>
                <CardFooter className="justify-between gap-2 text-xs text-muted-foreground">
                    <span>Planned: {item.phase}</span>
                    <span className="inline-flex items-center gap-1 font-medium text-primary">
                        View page <ArrowRight className="size-3.5" aria-hidden="true" />
                    </span>
                </CardFooter>
            </Card>
        </Link>
    );
}

export function AgentOverviewGrid() {
    return (
        <Section
            id="agents"
            title="AI agents"
            description="Seven specialised agents are planned. None is running yet: these pages are placeholders, and no executions are shown."
        >
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {agentNavItems.map((item) => (
                    <AgentOverviewCard key={item.id} item={item} />
                ))}
            </div>
        </Section>
    );
}