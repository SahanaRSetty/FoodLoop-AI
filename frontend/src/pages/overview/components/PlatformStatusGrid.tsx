import { Bot, Database, RefreshCw, Server, Zap } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useHealth } from "@/hooks/api/useHealth";
import { useReadiness } from "@/hooks/api/useReadiness";
import { useSystemInfo } from "@/hooks/api/useSystemInfo";
import {
    PlatformStatusCard,
    type StatusLine,
    type StatusTone,
} from "@/pages/overview/components/PlatformStatusCard";
import { Section } from "@/pages/overview/components/Section";
import type { ComponentHealth } from "@/types/health";

interface Described {
    tone: StatusTone;
    statusLabel: string;
    lines: StatusLine[];
}

interface DescribeOptions {
    versionKey: string;
    versionLabel: string;
    /** Extra detail keys shown as lines, e.g. pgvector on the database card. */
    extras?: Array<{ key: string; label: string; prefix?: string }>;
}

function describeDependency(component: ComponentHealth | undefined, options: DescribeOptions): Described {
    if (!component) return { tone: "warning", statusLabel: "Not reported", lines: [] };

    const lines: StatusLine[] = [];
    if (component.latency_ms !== null) lines.push({ label: "Latency", value: `${Math.round(component.latency_ms)} ms` });

    const version = component.detail[options.versionKey];
    if (version) lines.push({ label: options.versionLabel, value: version });

    for (const extra of options.extras ?? []) {
        const value = component.detail[extra.key];
        if (value) lines.push({ label: extra.label, value: `${extra.prefix ?? ""}${value}` });
    }

    if (component.error) lines.push({ label: "Error", value: component.error });

    return component.status === "ok"
        ? { tone: "success", statusLabel: "Healthy", lines }
        : { tone: "error", statusLabel: "Error", lines };
}

export function PlatformStatusGrid() {
    const health = useHealth();
    const readiness = useReadiness();
    const info = useSystemInfo();

    const refreshing = health.isFetching || readiness.isFetching || info.isFetching;
    const refresh = () => {
        void Promise.all([health.refetch(), readiness.refetch(), info.refetch()]);
    };

    const postgres = readiness.data?.components.find((component) => component.name === "postgres");
    const redis = readiness.data?.components.find((component) => component.name === "redis");

    const database = describeDependency(postgres, {
        versionKey: "server_version",
        versionLabel: "Server",
        extras: [{ key: "pgvector", label: "pgvector", prefix: "v" }],
    });
    const redisStatus = describeDependency(redis, { versionKey: "redis_version", versionLabel: "Version" });

    const runtimeLines: StatusLine[] = info.data
        ? [
            {
                label: "Transport",
                value:
                    info.data.transport_mode === "simulation" ? (
                        <Badge variant="simulation">SIMULATION</Badge>
                    ) : (
                        <Badge variant="info">Live</Badge>
                    ),
            },
            { label: "Environment", value: <span className="capitalize">{info.data.environment}</span> },
            { label: "Routing", value: info.data.routing_provider },
            { label: "Demo data", value: info.data.allow_demo_data ? "Enabled" : "Disabled" },
        ]
        : [];

    return (
        <Section
            id="platform-status"
            title="Platform status"
            description="Live results from the FoodLoop AI backend."
            actions={
                <Button variant="outline" size="sm" onClick={refresh} disabled={refreshing}>
                    <RefreshCw className={refreshing ? "animate-spin" : undefined} aria-hidden="true" />
                    {refreshing ? "Refreshing" : "Refresh"}
                </Button>
            }
        >
            {readiness.data?.status === "not_ready" && (
                <p role="alert" className="rounded-md border border-warning/30 bg-warning-soft p-3 text-sm text-warning">
                    The backend reports it is not ready. Some features will not work until the failing dependency is restored.
                </p>
            )}
            <div className="grid gap-4 sm:grid-cols-2 min-[1400px]:grid-cols-4">
                <PlatformStatusCard
                    title="Backend"
                    icon={Server}
                    loading={health.isPending}
                    error={health.error}
                    tone={health.data?.status === "ok" ? "success" : "error"}
                    statusLabel={health.data?.status === "ok" ? "Online" : "Unexpected response"}
                    lines={
                        health.data
                            ? [
                                { label: "Application", value: health.data.app },
                                { label: "Version", value: health.data.version },
                            ]
                            : []
                    }
                />
                <PlatformStatusCard
                    title="Database"
                    icon={Database}
                    loading={readiness.isPending}
                    error={readiness.error}
                    tone={database.tone}
                    statusLabel={database.statusLabel}
                    lines={database.lines}
                />
                <PlatformStatusCard
                    title="Redis"
                    icon={Zap}
                    loading={readiness.isPending}
                    error={readiness.error}
                    tone={redisStatus.tone}
                    statusLabel={redisStatus.statusLabel}
                    lines={redisStatus.lines}
                />
                <PlatformStatusCard
                    title="AI runtime"
                    icon={Bot}
                    loading={info.isPending}
                    error={info.error}
                    tone="neutral"
                    statusLabel={info.data?.llm_mode === "llm" ? "Language model enabled" : "Deterministic only (no LLM)"}
                    lines={runtimeLines}
                />
            </div>
        </Section>
    );
}