import { Network, Plus, ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";

import { PageContainer } from "@/components/layout/PageContainer";
import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
    useCurrentUser,
    useNgoVerifications,
    useNgos,
    useReviewNgoVerification,
    useSubmitNgoVerification,
    type NgoProfileRecord,
} from "@/hooks/api/usePlatform";
import { NgoProfileOperationsPanel } from "@/pages/ngos/NgoProfileOperationsPanel";
import { RegisterNgoDialog } from "@/pages/ngos/RegisterNgoDialog";

export function NgoNetworkPage() {
    const [city, setCity] = useState("");
    const [verifiedOnly, setVerifiedOnly] = useState(false);
    const [selected, setSelected] = useState<NgoProfileRecord | null>(null);
    const [registerOpen, setRegisterOpen] = useState(false);

    const [docRef, setDocRef] = useState("");
    const [submitNotes, setSubmitNotes] = useState("");
    const [reviewStatus, setReviewStatus] = useState<"under_review" | "verified" | "rejected" | "suspended" | "expired">("verified");
    const [reviewNotes, setReviewNotes] = useState("");
    const [actionError, setActionError] = useState<string | null>(null);

    const ngosQuery = useNgos(city || undefined, verifiedOnly);
    const currentUser = useCurrentUser();
    const verificationsQuery = useNgoVerifications(selected?.id, Boolean(selected));
    const submitVerif = useSubmitNgoVerification();
    const reviewVerif = useReviewNgoVerification();

    const canReviewVerification = Boolean(
        currentUser.data?.roles?.some((r) => ["admin", "operator", "verifier"].includes(r)),
    );
    const latestVerification = verificationsQuery.data?.[0];

    async function handleSubmitVerification(e: FormEvent) {
        e.preventDefault();
        if (!selected) return;
        setActionError(null);
        try {
            await submitVerif.mutateAsync({
                ngoId: selected.id,
                payload: {
                    document_reference: docRef.trim() || null,
                    review_notes: submitNotes.trim() || null,
                },
            });
            setDocRef("");
            setSubmitNotes("");
        } catch (err) {
            setActionError(err instanceof Error ? err.message : "Failed to submit verification.");
        }
    }

    async function handleReviewVerification(e: FormEvent) {
        e.preventDefault();
        if (!latestVerification) return;
        setActionError(null);
        try {
            const updated = await reviewVerif.mutateAsync({
                verificationId: latestVerification.id,
                payload: {
                    status: reviewStatus,
                    review_notes: reviewNotes.trim() || null,
                },
            });
            if (selected) {
                setSelected({
                    ...selected,
                    is_verified: updated.status === "verified",
                });
            }
            setReviewNotes("");
        } catch (err) {
            setActionError(err instanceof Error ? err.message : "Failed to update verification.");
        }
    }

    return (
        <PageContainer
            title="NGO Network"
            description="Registered NGOs and food banks, storage capabilities, and verification status."
            className="space-y-6"
            actions={
                !ngosQuery.isError ? (
                    <Button onClick={() => setRegisterOpen(true)}>
                        <Plus className="size-4 mr-1.5" aria-hidden="true" />
                        Register NGO
                    </Button>
                ) : undefined
            }
        >
            <Card>
                <CardContent className="flex flex-wrap items-center gap-3 pt-6">
                    <Input
                        placeholder="Filter by service area city…"
                        value={city}
                        onChange={(e) => setCity(e.target.value)}
                        className="max-w-xs"
                    />
                    <Button
                        variant={verifiedOnly ? "default" : "outline"}
                        size="sm"
                        onClick={() => setVerifiedOnly((v) => !v)}
                    >
                        {verifiedOnly ? "Showing verified NGOs" : "Showing all NGOs"}
                    </Button>
                </CardContent>
            </Card>

            <div className="grid gap-4 lg:grid-cols-3">
                <Card className="lg:col-span-2">
                    <CardHeader>
                        <CardTitle className="text-base">NGO directory</CardTitle>
                        <CardDescription>Total: {ngosQuery.data?.total ?? 0}</CardDescription>
                    </CardHeader>
                    <CardContent>
                        {ngosQuery.isLoading ? (
                            <Skeleton className="h-24 w-full" />
                        ) : ngosQuery.isError ? (
                            <EmptyState
                                icon={Network}
                                title="NGO directory unavailable"
                                description="Sign in with an authorised account to view registered NGOs."
                            />
                        ) : (ngosQuery.data?.items.length ?? 0) === 0 ? (
                            <EmptyState
                                icon={Network}
                                title="No NGOs found"
                                description="No NGO profiles match the selected filters."
                            />
                        ) : (
                            <ul className="space-y-2 text-sm">
                                {ngosQuery.data?.items.map((ngo) => (
                                    <li
                                        key={ngo.id}
                                        className="flex flex-wrap items-center justify-between gap-2 rounded border p-3"
                                    >
                                        <div>
                                            <div className="flex flex-wrap items-center gap-2 font-medium">
                                                <span>{ngo.organisation_name ?? ngo.ngo_type}</span>
                                                {ngo.is_demo ? <Badge variant="outline">DEMO</Badge> : null}
                                            </div>
                                            <div className="text-xs text-muted-foreground">
                                                Type: {ngo.ngo_type} · Daily beneficiaries:{" "}
                                                {ngo.beneficiaries_served_daily} · Cold storage:{" "}
                                                {ngo.has_cold_storage ? "Yes" : "No"}
                                            </div>
                                        </div>
                                        <div className="flex items-center gap-2">
                                            <Badge variant={ngo.is_verified ? "default" : "outline"}>
                                                {ngo.is_verified ? "Verified" : "Pending"}
                                            </Badge>
                                            <Button size="sm" variant="outline" onClick={() => setSelected(ngo)}>
                                                Inspect
                                            </Button>
                                        </div>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </CardContent>
                </Card>

                <Card>
                    <CardHeader>
                        <CardTitle className="text-base">NGO detail</CardTitle>
                        <CardDescription>Storage &amp; verification attributes</CardDescription>
                    </CardHeader>
                    <CardContent>
                        {!selected ? (
                            <EmptyState
                                icon={Network}
                                title="No NGO selected"
                                description="Choose Inspect on an NGO to view its capabilities."
                            />
                        ) : (
                            <dl className="space-y-2 text-sm">
                                <div>
                                    <dt className="text-xs text-muted-foreground">NGO Type</dt>
                                    <dd className="font-medium">{selected.ngo_type}</dd>
                                </div>
                                <div>
                                    <dt className="text-xs text-muted-foreground">Verification Status</dt>
                                    <dd className="font-medium">{selected.is_verified ? "Verified" : "Unverified"}</dd>
                                </div>
                                <div>
                                    <dt className="text-xs text-muted-foreground">Cold / Freezer Storage</dt>
                                    <dd>
                                        Cold: {selected.has_cold_storage ? "Yes" : "No"} · Freezer:{" "}
                                        {selected.has_freezer_storage ? "Yes" : "No"}
                                    </dd>
                                </div>
                                <div>
                                    <dt className="text-xs text-muted-foreground">Prepared Food</dt>
                                    <dd>{selected.accepts_prepared_food ? "Accepted" : "Not accepted"}</dd>
                                </div>
                                <div>
                                    <dt className="text-xs text-muted-foreground">Daily Beneficiaries</dt>
                                    <dd>{selected.beneficiaries_served_daily}</dd>
                                </div>

                                <div className="space-y-2 border-t pt-3">
                                    <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                                        <ShieldCheck className="size-3.5" aria-hidden="true" />
                                        Verification Workflow
                                    </div>
                                    {actionError ? (
                                        <div role="alert" className="text-xs text-destructive">
                                            {actionError}
                                        </div>
                                    ) : null}
                                    {verificationsQuery.isError ? (
                                        <div className="text-xs text-muted-foreground">
                                            Verification records are restricted to the NGO organisation or
                                            authorised verifiers.
                                        </div>
                                    ) : verificationsQuery.data && verificationsQuery.data.length > 0 ? (
                                        <ul className="space-y-1.5">
                                            {verificationsQuery.data.map((v) => (
                                                <li key={v.id} className="rounded border p-2 text-xs space-y-0.5">
                                                    <div className="flex items-center justify-between">
                                                        <Badge variant="outline">{v.status}</Badge>
                                                        <span className="text-muted-foreground">
                                                            {new Date(v.created_at).toLocaleDateString()}
                                                        </span>
                                                    </div>
                                                    {v.document_reference ? (
                                                        <div className="text-muted-foreground">Doc: {v.document_reference}</div>
                                                    ) : null}
                                                    {v.review_notes ? <div>{v.review_notes}</div> : null}
                                                </li>
                                            ))}
                                        </ul>
                                    ) : (
                                        <div className="text-xs text-muted-foreground">
                                            No verification requests submitted yet.
                                        </div>
                                    )}

                                    <form onSubmit={handleSubmitVerification} className="space-y-2 rounded border bg-muted/20 p-2.5">
                                        <div className="text-xs font-medium">Submit verification request</div>
                                        <Input
                                            placeholder="Document reference (e.g. NGO-REG-001)"
                                            value={docRef}
                                            onChange={(e) => setDocRef(e.target.value)}
                                            className="h-8 text-xs"
                                        />
                                        <Input
                                            placeholder="Notes (optional)"
                                            value={submitNotes}
                                            onChange={(e) => setSubmitNotes(e.target.value)}
                                            className="h-8 text-xs"
                                        />
                                        <Button type="submit" size="sm" variant="secondary" disabled={submitVerif.isPending}>
                                            {submitVerif.isPending ? "Submitting…" : "Submit Verification"}
                                        </Button>
                                    </form>

                                    {canReviewVerification && latestVerification ? (
                                        <form onSubmit={handleReviewVerification} className="space-y-2 rounded border p-2.5">
                                            <div className="text-xs font-medium">Review NGO verification</div>
                                            <div className="space-y-1">
                                                <Label htmlFor="ngo-verif-status" className="text-xs">
                                                    Decision
                                                </Label>
                                                <select
                                                    id="ngo-verif-status"
                                                    value={reviewStatus}
                                                    onChange={(e) =>
                                                        setReviewStatus(
                                                            e.target.value as
                                                                | "under_review"
                                                                | "verified"
                                                                | "rejected"
                                                                | "suspended"
                                                                | "expired",
                                                        )
                                                    }
                                                    className="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                                                >
                                                    <option value="under_review">under_review</option>
                                                    <option value="verified">verified</option>
                                                    <option value="rejected">rejected</option>
                                                    <option value="suspended">suspended</option>
                                                    <option value="expired">expired</option>
                                                </select>
                                            </div>
                                            <Input
                                                placeholder="Review notes"
                                                value={reviewNotes}
                                                onChange={(e) => setReviewNotes(e.target.value)}
                                                className="h-8 text-xs"
                                            />
                                            <Button type="submit" size="sm" disabled={reviewVerif.isPending}>
                                                {reviewVerif.isPending ? "Saving…" : "Update Verification"}
                                            </Button>
                                        </form>
                                    ) : (
                                        <div className="text-xs text-muted-foreground">
                                            {!canReviewVerification
                                                ? "Authorised verifier, operator, or admin role required to approve NGO verification."
                                                : "Submit a verification request before reviewing."}
                                        </div>
                                    )}
                                </div>

                                <NgoProfileOperationsPanel ngo={selected} />
                            </dl>
                        )}
                    </CardContent>
                </Card>
            </div>

            <RegisterNgoDialog
                open={registerOpen}
                onOpenChange={setRegisterOpen}
                onCreated={(ngo) => setSelected(ngo)}
            />
        </PageContainer>
    );
}
