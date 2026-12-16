import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { Section } from "@/pages/overview/components/Section";

interface Metric {
    label: string;
    placeholder: string;
}

const VERIFIED: Metric[] = [
    { label: "Food rescued", placeholder: "Awaiting verified deliveries" },
    { label: "Meals supported", placeholder: "Awaiting verified deliveries" },
    { label: "NGOs served", placeholder: "Awaiting verified deliveries" },
    { label: "Deliveries completed", placeholder: "Awaiting verified deliveries" },
];

const ESTIMATED: Metric[] = [{ label: "Environmental impact (CO₂e avoided)", placeholder: "Not calculated" }];

function MetricList({ metrics }: { metrics: Metric[] }) {
    return (
        <dl className="grid gap-4 sm:grid-cols-2">
            {metrics.map((metric) => (
                <div key={metric.label}>
                    <dt className="text-sm text-muted-foreground">{metric.label}</dt>
                    <dd className="mt-0.5 text-sm font-medium text-muted-foreground">{metric.placeholder}</dd>
                </div>
            ))}
        </dl>
    );
}

interface ImpactPanelProps {
    title: string;
    description: string;
    badge: string;
    dashed?: boolean;
    children: ReactNode;
}

function ImpactPanel({ title, description, badge, dashed = false, children }: ImpactPanelProps) {
    return (
        <Card className={cn(dashed && "border-dashed bg-transparent shadow-none")}>
            <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle>{title}</CardTitle>
                    <Badge variant={dashed ? "warning" : "outline"}>{badge}</Badge>
                </div>
                <CardDescription>{description}</CardDescription>
            </CardHeader>
            <CardContent>{children}</CardContent>
        </Card>
    );
}

export function ImpactOverview() {
    return (
        <Section
            id="impact"
            title="Impact"
            description="No deliveries have been verified, so no figures are shown. Verified results and estimates are always kept apart."
        >
            <div className="grid gap-4 lg:grid-cols-2">
                <ImpactPanel
                    title="Verified distribution"
                    badge="Awaiting data"
                    description="Counted only from human-confirmed pickups and deliveries. Simulated or demo runs are excluded."
                >
                    <MetricList metrics={VERIFIED} />
                </ImpactPanel>
                <ImpactPanel
                    dashed
                    title="Estimated impact"
                    badge="Estimate"
                    description="Derived from verified quantities and an approved assumption set. Never added to verified totals."
                >
                    <MetricList metrics={ESTIMATED} />
                </ImpactPanel>
            </div>
        </Section>
    );
}