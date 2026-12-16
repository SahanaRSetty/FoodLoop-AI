import { Link } from "react-router";

import { primaryNav } from "@/config/navigation";
import { Section } from "@/pages/overview/components/Section";

const QUICK_IDS = ["donations", "ngo-network", "logistics", "agents", "impact"];
const quickItems = primaryNav.filter((item) => QUICK_IDS.includes(item.id));

export function QuickNavigation() {
    return (
        <Section id="quick-nav" title="Quick navigation">
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
                {quickItems.map((item) => {
                    const Icon = item.icon;
                    return (
                        <li key={item.id}>
                            <Link
                                to={item.path}
                                className="flex h-full items-center gap-3 rounded-xl border bg-card p-4 text-sm font-medium shadow-xs transition-colors hover:border-primary/40 hover:bg-accent/30"
                            >
                                <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-accent text-accent-foreground">
                                    <Icon className="size-4" aria-hidden="true" />
                                </span>
                                <span className="min-w-0 truncate">{item.label}</span>
                            </Link>
                        </li>
                    );
                })}
            </ul>
        </Section>
    );
}