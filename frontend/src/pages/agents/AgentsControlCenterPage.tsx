import { Bot, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";

import { PageContainer } from "@/components/layout/PageContainer";
import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
    useExecuteAgent,
    useRegisteredAgents,
    type AgentExecutionRecord,
} from "@/hooks/api/usePlatform";
import { KnowledgeSearchPanel } from "@/pages/agents/KnowledgeSearchPanel";

const AGENT_TITLES: Record<string, string> = {
    surplus_food_analysis: "Surplus Food Analysis",
    food_safety_compliance: "Food Safety Compliance",
    ngo_matching: "NGO Matching",
    logistics_optimization: "Logistics Optimization",
    transportation_coordination: "Transportation Coordination",
    distribution_verification: "Distribution Verification",
    impact_analytics: "Impact Analytics Agent",
};

interface AgentsControlCenterPageProps {
    initialAgentId?: string;
}

export function AgentsControlCenterPage({ initialAgentId }: AgentsControlCenterPageProps) {
    const [selectedAgentId, setSelectedAgentId] = useState(initialAgentId ?? "surplus_food_analysis");
    const [donationId, setDonationId] = useState("");
    const [history, setHistory] = useState<AgentExecutionRecord[]>([]);

    useEffect(() => {
        if (initialAgentId) {
            setSelectedAgentId(initialAgentId);
        }
    }, [initialAgentId]);

    const agentsQuery = useRegisteredAgents();
    const executeMutation = useExecuteAgent();
    const pageTitle = initialAgentId ? (AGENT_TITLES[initialAgentId] ?? "AI Agents") : "AI Agents";

    const handleRun = () => {
        const input: Record<string, unknown> = {};
        if (donationId.trim()) {
            input.donation_id = donationId.trim();
        }
        executeMutation.mutate(
            { agentId: selectedAgentId, input, executionMode: "deterministic" },
            {
                onSuccess: (res) => {
                    setHistory((prev) => [res, ...prev]);
                },
            },
        );
    };

    return (
        <PageContainer
            title={pageTitle}
            description="Control center for the seven FoodLoop AI agents. Human review remains mandatory for safety and verification."
            className="space-y-6"
        >
            {agentsQuery.isLoading ? (
                <Skeleton className="h-32 w-full" />
            ) : agentsQuery.isError ? (
                <Card>
                    <CardContent className="pt-6">
                        <EmptyState
                            icon={Bot}
                            title="Agent registry unavailable"
                            description="Sign in with an authorised account to inspect and execute the seven AI agents."
                        />
                    </CardContent>
                </Card>
            ) : (
                <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                    {agentsQuery.data?.map((agent) => (
                        <Card
                            key={agent.agent_id}
                            className={selectedAgentId === agent.agent_id ? "border-primary" : undefined}
                        >
                            <CardHeader>
                                <div className="flex items-center justify-between gap-2">
                                    <CardTitle className="text-base">{agent.name}</CardTitle>
                                    {agent.requires_human_approval ? (
                                        <Badge variant="outline" className="gap-1">
                                            <ShieldCheck className="size-3" aria-hidden="true" />
                                            Human gate
                                        </Badge>
                                    ) : (
                                        <Badge variant="secondary">Deterministic</Badge>
                                    )}
                                </div>
                                <CardDescription>{agent.description}</CardDescription>
                            </CardHeader>
                            <CardContent className="space-y-3 text-xs">
                                <ul className="list-disc space-y-1 pl-4 text-muted-foreground">
                                    {agent.responsibilities.map((r) => (
                                        <li key={r}>{r}</li>
                                    ))}
                                </ul>
                                <Button
                                    size="sm"
                                    variant={selectedAgentId === agent.agent_id ? "default" : "outline"}
                                    onClick={() => setSelectedAgentId(agent.agent_id)}
                                >
                                    {selectedAgentId === agent.agent_id ? "Selected" : "Select agent"}
                                </Button>
                            </CardContent>
                        </Card>
                    ))}
                </div>
            )}

            {/* Execution Panel */}
            <Card>
                <CardHeader>
                    <CardTitle className="text-base">Execute agent: {selectedAgentId}</CardTitle>
                    <CardDescription>
                        Executes via POST /api/v1/agents/{selectedAgentId}/execute in deterministic mode.
                    </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                    <div className="flex flex-wrap gap-2">
                        <Input
                            placeholder="Donation UUID (optional for impact_analytics)"
                            value={donationId}
                            onChange={(e) => setDonationId(e.target.value)}
                            className="max-w-md"
                        />
                        <Button onClick={handleRun} disabled={executeMutation.isPending}>
                            {executeMutation.isPending ? "Running…" : "Execute agent"}
                        </Button>
                    </div>

                    {executeMutation.isError ? (
                        <p className="text-sm text-destructive">{executeMutation.error.message}</p>
                    ) : null}

                    {history.length === 0 ? (
                        <EmptyState
                            icon={Bot}
                            title="No executions yet"
                            description="Run an agent above to inspect structured output, tools invoked, and warnings."
                        />
                    ) : (
                        <ul className="space-y-3">
                            {history.map((exec) => (
                                <li key={exec.execution_id} className="rounded border p-3 text-xs">
                                    <div className="flex flex-wrap items-center justify-between gap-2">
                                        <span className="font-medium">
                                            {exec.agent_name} · {exec.status}
                                        </span>
                                        <div className="flex gap-1.5">
                                            <Badge variant="outline">{exec.execution_mode}</Badge>
                                            <Badge variant="secondary">{exec.duration_ms} ms</Badge>
                                        </div>
                                    </div>
                                    <pre className="mt-2 max-h-48 overflow-auto rounded bg-muted p-2 text-[11px]">
                                        {JSON.stringify(exec.output, null, 2)}
                                    </pre>
                                </li>
                            ))}
                        </ul>
                    )}
                </CardContent>
            </Card>

            <KnowledgeSearchPanel />
        </PageContainer>
    );
}
