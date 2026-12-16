import { Activity } from "lucide-react";
import { useState } from "react";

import { PageContainer } from "@/components/layout/PageContainer";
import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuditEvents, useCurrentUser } from "@/hooks/api/usePlatform";

export function ActivityPage() {
    const [entityType, setEntityType] = useState("");
    const [offset, setOffset] = useState(0);
    const limit = 20;

    const currentUser = useCurrentUser();
    const auditQuery = useAuditEvents(entityType || undefined, offset, limit);
    const total = auditQuery.data?.total ?? 0;
    const isSignedIn = Boolean(currentUser.data);

    return (
        <PageContainer
            title="Activity"
            description="Append-only platform audit trail of human reviews, match decisions, orchestrations, and system events."
            className="space-y-6"
        >
            <Card>
                <CardContent className="flex flex-wrap items-center gap-3 pt-6">
                    <Input
                        placeholder="Filter entity type (e.g. safety_review, orchestration, mcp_tool)"
                        value={entityType}
                        onChange={(e) => {
                            setEntityType(e.target.value);
                            setOffset(0);
                        }}
                        className="max-w-md"
                    />
                </CardContent>
            </Card>

            <Card>
                <CardHeader>
                    <CardTitle className="text-base">Audit events</CardTitle>
                    <CardDescription>Total recorded events: {total}</CardDescription>
                </CardHeader>
                <CardContent>
                    {auditQuery.isLoading ? (
                        <Skeleton className="h-28 w-full" />
                    ) : auditQuery.isError ? (
                        <EmptyState
                            icon={Activity}
                            title="Audit log unavailable"
                            description={
                                isSignedIn
                                    ? `Permission denied for your current role (${currentUser.data?.roles?.join(", ") || "none"}). Viewing audit events requires admin, operator, human_reviewer, or verifier role.`
                                    : "Sign in with an authorised account (admin, operator, human_reviewer, or verifier) to view audit events."
                            }
                        />
                    ) : (auditQuery.data?.items.length ?? 0) === 0 ? (
                        <EmptyState
                            icon={Activity}
                            title="No audit events found"
                            description="Audit events will appear here as actions occur."
                        />
                    ) : (
                        <div className="space-y-2 text-sm">
                            {auditQuery.data?.items.map((ev) => (
                                <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-2.5">
                                    <div>
                                        <div className="font-medium">
                                            {ev.entity_type} · {ev.action}
                                        </div>
                                        <div className="text-xs text-muted-foreground">
                                            Actor: {ev.actor_type} {ev.reason ? `— ${ev.reason}` : ""}
                                        </div>
                                    </div>
                                    <div className="flex items-center gap-2">
                                        <Badge variant={ev.actor_type === "user" ? "default" : "outline"}>
                                            {ev.actor_type === "user" ? "Human" : ev.actor_type}
                                        </Badge>
                                        <span className="text-xs text-muted-foreground">
                                            {new Date(ev.created_at).toLocaleString()}
                                        </span>
                                    </div>
                                </div>
                            ))}
                            <div className="flex items-center justify-between pt-2 text-xs text-muted-foreground">
                                <Button
                                    size="sm"
                                    variant="outline"
                                    disabled={offset === 0}
                                    onClick={() => setOffset((o) => Math.max(0, o - limit))}
                                >
                                    Previous
                                </Button>
                                <span>Page {Math.floor(offset / limit) + 1}</span>
                                <Button
                                    size="sm"
                                    variant="outline"
                                    disabled={offset + limit >= total}
                                    onClick={() => setOffset((o) => o + limit)}
                                >
                                    Next
                                </Button>
                            </div>
                        </div>
                    )}
                </CardContent>
            </Card>
        </PageContainer>
    );
}
