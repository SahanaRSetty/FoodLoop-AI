import type { ReactNode } from "react";
import { AlertTriangle, CheckCircle2, RefreshCw, XCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { env } from "@/config/env";
import { useHealth } from "@/hooks/api/useHealth";
import { useReadiness } from "@/hooks/api/useReadiness";
import { useSystemInfo } from "@/hooks/api/useSystemInfo";
import { ApiError, NetworkError, ParseError, type ApiClientError } from "@/services/api/errors";
import type { ComponentHealth } from "@/types/health";

const COMPONENT_LABELS: Record<string, string> = {
    postgres: "PostgreSQL",
    redis: "Redis",
};

const LLM_MODE_LABELS = {
    llm: "LLM enabled",
    deterministic_only: "Deterministic only (no LLM)",
} as const;

function formatLatency(latencyMs: number | null): string | null {
    return latencyMs === null ? null : `${Math.round(latencyMs)} ms`;
}

function LoadingRows({ rows = 3 }: { rows?: number }) {
    return (
        <div className="space-y-3" role="status" aria-label="Loading">
            {Array.from({ length: rows }, (_, index) => (
                <Skeleton key={index} className="h-5 w-full" />
            ))}
        </div>
    );
}

function ErrorNotice({ error }: { error: ApiClientError }) {
    const requestId = error instanceof ApiError || error instanceof ParseError ? error.requestId : null;
    const hint =
        error instanceof NetworkError
            ? " The server may be unreachable, or the browser blocked the request (for example CORS). Check the browser's Network tab."
            : "";

    return (
        <div role="alert" className="flex gap-3 rounded-md border border-destructive/30 bg-destructive/5 p-3 text-sm">
            <XCircle className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden="true" />
            <div className="space-y-1">
                <p className="font-medium text-destructive">Request failed</p>
                <p className="text-muted-foreground">
                    {error.message}
                    {hint}
                </p>
                {error instanceof ApiError && (
                    <p className="font-mono text-xs text-muted-foreground">
                        HTTP {error.status} · {error.code}
                    </p>
                )}
                {requestId && <p className="font-mono text-xs text-muted-foreground">Request ID: {requestId}</p>}
            </div>
        </div>
    );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
    return (
        <div className="flex items-center justify-between gap-4 text-sm">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="flex items-center gap-2 text-right font-medium">{children}</dd>
        </div>
    );
}

function ComponentRow({ component }: { component: ComponentHealth }) {
    const label = COMPONENT_LABELS[component.name] ?? component.name;
    const latency = formatLatency(component.latency_ms);
    const version = component.detail.server_version ?? component.detail.redis_version;
    const ok = component.status === "ok";

    return (
        <Row label={label}>
            {latency && <span className="font-mono text-xs font-normal text-muted-foreground">{latency}</span>}
            {version && <span className="font-mono text-xs font-normal text-muted-foreground">v{version}</span>}
            {component.error && <span className="font-mono text-xs font-normal text-destructive">{component.error}</span>}
            <Badge variant={ok ? "success" : "destructive"}>{ok ? "OK" : "Error"}</Badge>
        </Row>
    );
}

/** TEMPORARY: verifies the API hooks against the real backend in the browser. Removed in Group E. */
export function ApiStatusPreview() {
    const health = useHealth();
    const readiness = useReadiness();
    const systemInfo = useSystemInfo();

    const isRefreshing = health.isFetching || readiness.isFetching || systemInfo.isFetching;
    const lastChecked = Math.max(health.dataUpdatedAt, readiness.dataUpdatedAt, systemInfo.dataUpdatedAt);

    const refreshAll = () => {
        void Promise.all([health.refetch(), readiness.refetch(), systemInfo.refetch()]);
    };

    const postgres = readiness.data?.components.find((component) => component.name === "postgres");
    const pgvectorVersion = postgres?.detail.pgvector;
    const failingComponents = readiness.data?.components.filter((component) => component.status === "error") ?? [];

    return (
        <section className="mx-auto max-w-3xl space-y-4 px-6 pt-6" aria-label="Backend connection status">
            <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                    <h2 className="text-xl">Backend connection</h2>
                    <p className="mt-1 text-sm text-muted-foreground">
                        Live results from <span className="font-mono">{env.apiBaseUrl}</span>
                        {lastChecked > 0 && <> · last checked {new Date(lastChecked).toLocaleTimeString()}</>}
                    </p>
                </div>
                <Button variant="outline" size="sm" onClick={refreshAll} disabled={isRefreshing}>
                    <RefreshCw className={isRefreshing ? "animate-spin" : undefined} aria-hidden="true" />
                    {isRefreshing ? "Refreshing" : "Refresh"}
                </Button>
            </div>

            {/* Liveness */}
            <Card>
                <CardHeader>
                    <CardTitle>Service</CardTitle>
                    <CardDescription>GET /api/v1/health</CardDescription>
                </CardHeader>
                <CardContent>
                    {health.isPending ? (
                        <LoadingRows rows={2} />
                    ) : health.isError ? (
                        <ErrorNotice error={health.error} />
                    ) : (
                        <dl className="space-y-3">
                            <Row label="Status">
                                <Badge variant={health.data.status === "ok" ? "success" : "destructive"}>
                                    {health.data.status === "ok" ? "Online" : health.data.status}
                                </Badge>
                            </Row>
                            <Row label="Application">{health.data.app}</Row>
                            <Row label="Version">
                                <span className="font-mono">{health.data.version}</span>
                            </Row>
                        </dl>
                    )}
                </CardContent>
            </Card>

            {/* Readiness */}
            <Card>
                <CardHeader>
                    <CardTitle>Dependencies</CardTitle>
                    <CardDescription>GET /api/v1/health/ready</CardDescription>
                </CardHeader>
                <CardContent>
                    {readiness.isPending ? (
                        <LoadingRows rows={4} />
                    ) : readiness.isError ? (
                        <ErrorNotice error={readiness.error} />
                    ) : (
                        <div className="space-y-4">
                            <dl className="space-y-3">
                                <Row label="Overall">
                                    {readiness.data.status === "ready" ? (
                                        <Badge variant="success">
                                            <CheckCircle2 aria-hidden="true" />
                                            Ready
                                        </Badge>
                                    ) : (
                                        <Badge variant="warning">
                                            <AlertTriangle aria-hidden="true" />
                                            Not ready
                                        </Badge>
                                    )}
                                </Row>
                                {readiness.data.components.map((component) => (
                                    <ComponentRow key={component.name} component={component} />
                                ))}
                                {postgres?.status === "ok" && pgvectorVersion && (
                                    <Row label="pgvector extension">
                                        <span className="font-mono text-xs font-normal text-muted-foreground">v{pgvectorVersion}</span>
                                        <Badge variant="success">Installed</Badge>
                                    </Row>
                                )}
                            </dl>
                            {readiness.data.status === "not_ready" && (
                                <p role="alert" className="rounded-md border border-warning/30 bg-warning-soft p-3 text-sm text-warning">
                                    The backend reports it is not ready
                                    {failingComponents.length > 0 && <>: {failingComponents.map((c) => COMPONENT_LABELS[c.name] ?? c.name).join(", ")}</>}
                                    . Some features will not work until this is resolved.
                                </p>
                            )}
                        </div>
                    )}
                </CardContent>
            </Card>

            {/* System info */}
            <Card>
                <CardHeader>
                    <CardTitle>Runtime mode</CardTitle>
                    <CardDescription>GET /api/v1/system/info</CardDescription>
                </CardHeader>
                <CardContent>
                    {systemInfo.isPending ? (
                        <LoadingRows rows={5} />
                    ) : systemInfo.isError ? (
                        <ErrorNotice error={systemInfo.error} />
                    ) : (
                        <dl className="space-y-3">
                            <Row label="Application">
                                {systemInfo.data.app_name}
                                <span className="font-mono text-xs font-normal text-muted-foreground">v{systemInfo.data.version}</span>
                            </Row>
                            <Row label="Environment">
                                <span className="capitalize">{systemInfo.data.environment}</span>
                            </Row>
                            <Row label="Transport mode">
                                {systemInfo.data.transport_mode === "simulation" ? (
                                    <Badge variant="simulation">SIMULATION</Badge>
                                ) : (
                                    <Badge variant="info">Live</Badge>
                                )}
                            </Row>
                            <Row label="LLM mode">{LLM_MODE_LABELS[systemInfo.data.llm_mode]}</Row>
                            <Row label="Demo data">{systemInfo.data.allow_demo_data ? "Enabled" : "Disabled"}</Row>
                            <Row label="Routing provider">
                                <span className="font-mono">{systemInfo.data.routing_provider}</span>
                            </Row>
                        </dl>
                    )}
                </CardContent>
            </Card>
        </section>
    );
}