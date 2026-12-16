import { Check, Handshake, X } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
    useCreateMatchingRequest,
    useCurrentUser,
    useDonationMatchingRequests,
    useMatchDecisions,
    useRecordMatchDecision,
    type DonationRecord,
} from "@/hooks/api/usePlatform";

export function DonationMatchingPanel({ donation }: { donation: DonationRecord }) {
    const currentUser = useCurrentUser();
    const requestsQuery = useDonationMatchingRequests(donation.id);
    const createRequest = useCreateMatchingRequest();
    const recordDecision = useRecordMatchDecision();

    const latestRequest = requestsQuery.data?.[0];
    const decisionsQuery = useMatchDecisions(latestRequest?.id, Boolean(latestRequest));

    const [reasonByCandidate, setReasonByCandidate] = useState<Record<string, string>>({});
    const [error, setError] = useState<string | null>(null);

    const canRequestMatch = ["approved", "matching"].includes(donation.status);
    const canDecideMatch = Boolean(
        currentUser.data?.roles?.some((r) =>
            ["admin", "operator", "human_reviewer", "ngo_user"].includes(r),
        ),
    );

    async function handleCreateRequest() {
        setError(null);
        try {
            await createRequest.mutateAsync({ donation_id: donation.id });
        } catch (err) {
            setError(err instanceof Error ? err.message : "Failed to create matching request.");
        }
    }

    async function handleDecision(candidateId: string, outcome: "accepted" | "rejected") {
        if (!latestRequest) return;
        setError(null);
        try {
            await recordDecision.mutateAsync({
                requestId: latestRequest.id,
                payload: {
                    candidate_id: candidateId,
                    outcome,
                    reason: reasonByCandidate[candidateId]?.trim() || null,
                },
            });
        } catch (err) {
            setError(err instanceof Error ? err.message : "Failed to record match decision.");
        }
    }

    return (
        <div className="space-y-2.5 border-t pt-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    <Handshake className="size-3.5" aria-hidden="true" />
                    NGO Matching ({requestsQuery.data?.length ?? 0})
                </div>
                {canRequestMatch ? (
                    <Button
                        size="sm"
                        variant="outline"
                        disabled={createRequest.isPending}
                        onClick={handleCreateRequest}
                    >
                        {createRequest.isPending ? "Matching…" : "Find Matching NGOs"}
                    </Button>
                ) : null}
            </div>

            {error ? (
                <div role="alert" className="text-xs text-destructive">
                    {error}
                </div>
            ) : null}

            {!canRequestMatch && (requestsQuery.data?.length ?? 0) === 0 ? (
                <div className="text-xs text-muted-foreground">
                    Donation must pass human safety review (<strong>approved</strong>) before NGO matching.
                </div>
            ) : requestsQuery.isLoading ? (
                <div className="text-xs text-muted-foreground">Loading matching requests…</div>
            ) : !latestRequest ? (
                <div className="text-xs text-muted-foreground">
                    No matching requests yet. Click &ldquo;Find Matching NGOs&rdquo; to evaluate verified NGOs.
                </div>
            ) : (
                <div className="space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                        <span className="font-medium">Request {latestRequest.id.slice(0, 8)}</span>
                        <Badge variant="secondary">{latestRequest.status}</Badge>
                    </div>

                    {latestRequest.candidates.length === 0 ? (
                        <div className="rounded border bg-muted/20 p-2 text-muted-foreground">
                            No eligible verified NGOs matched service area, category, and capacity.
                        </div>
                    ) : (
                        <ul className="space-y-2">
                            {latestRequest.candidates.map((c) => {
                                const decision = decisionsQuery.data?.find((d) => d.candidate_id === c.id);
                                return (
                                    <li key={c.id} className="rounded border p-2.5 space-y-1.5">
                                        <div className="flex flex-wrap items-center justify-between gap-2">
                                            <span className="font-medium">
                                                Rank #{c.rank} · NGO {c.ngo_profile_id.slice(0, 8)}
                                            </span>
                                            <div className="flex items-center gap-1.5">
                                                <Badge variant="outline">Score: {c.score}</Badge>
                                                {c.distance_km ? (
                                                    <Badge variant="outline">{c.distance_km} km</Badge>
                                                ) : null}
                                                {decision ? (
                                                    <Badge variant="default">{decision.outcome}</Badge>
                                                ) : null}
                                            </div>
                                        </div>
                                        {c.rationale ? (
                                            <div className="text-muted-foreground">{c.rationale}</div>
                                        ) : null}
                                        {decision?.reason ? (
                                            <div className="text-muted-foreground">
                                                Decision note: {decision.reason}
                                            </div>
                                        ) : null}
                                        {!decision && canDecideMatch ? (
                                            <div className="flex flex-wrap items-center gap-2 pt-1">
                                                <Input
                                                    placeholder="Decision reason (optional)"
                                                    value={reasonByCandidate[c.id] ?? ""}
                                                    onChange={(e) =>
                                                        setReasonByCandidate((prev) => ({
                                                            ...prev,
                                                            [c.id]: e.target.value,
                                                        }))
                                                    }
                                                    className="h-7 flex-1 min-w-36 text-xs"
                                                />
                                                <Button
                                                    size="sm"
                                                    disabled={recordDecision.isPending}
                                                    onClick={() => handleDecision(c.id, "accepted")}
                                                >
                                                    <Check className="size-3.5 mr-1" aria-hidden="true" />
                                                    Accept Match
                                                </Button>
                                                <Button
                                                    size="sm"
                                                    variant="outline"
                                                    disabled={recordDecision.isPending}
                                                    onClick={() => handleDecision(c.id, "rejected")}
                                                >
                                                    <X className="size-3.5 mr-1" aria-hidden="true" />
                                                    Reject
                                                </Button>
                                            </div>
                                        ) : !decision ? (
                                            <div className="text-[11px] text-muted-foreground">
                                                Authorised reviewer, operator, or NGO user required to decide.
                                            </div>
                                        ) : null}
                                    </li>
                                );
                            })}
                        </ul>
                    )}
                </div>
            )}
        </div>
    );
}
