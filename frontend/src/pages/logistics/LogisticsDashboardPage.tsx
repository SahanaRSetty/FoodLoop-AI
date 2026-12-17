import { AlertTriangle, CheckCircle2, MapPin, Route, ShieldAlert, Truck } from "lucide-react";
import { Suspense, lazy, useState } from "react";

import { PageContainer } from "@/components/layout/PageContainer";
import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
    useAssignmentTracking,
    useDistributionVerifications,
    useOperationalExceptions,
    useOptimizeRoute,
    usePickupPlans,
    useRecordTrackingEvent,
    useResolveException,
    useReviewDistributionVerification,
    useTransportAssignments,
    useUpdateAssignmentStatus,
} from "@/hooks/api/useLogistics";
import { useCurrentUser } from "@/hooks/api/usePlatform";
import { GpsDeviceManager } from "@/pages/logistics/GpsDeviceManager";
import { LiveTrackingPanel } from "@/pages/logistics/LiveTrackingPanel";
import { LogisticsOperationsPanel } from "@/pages/logistics/LogisticsOperationsPanel";
import { TransportBookingsPanel } from "@/pages/logistics/TransportBookingsPanel";

const RouteMap = lazy(() =>
    import("@/pages/logistics/RouteMap").then((m) => ({ default: m.RouteMap })),
);

export function LogisticsDashboardPage() {
    const [selectedAssignmentId, setSelectedAssignmentId] = useState<string | null>(null);
    const [donationIdInput, setDonationIdInput] = useState("");
    const [ngoIdInput, setNgoIdInput] = useState("");
    const [resolutionNotes, setResolutionNotes] = useState<Record<string, string>>({});
    const [verifReviewNotes, setVerifReviewNotes] = useState<Record<string, string>>({});
    const [verifBeneficiaries, setVerifBeneficiaries] = useState<Record<string, string>>({});
    const [trackingActionErr, setTrackingActionErr] = useState<string | null>(null);
    const [verifActionErr, setVerifActionErr] = useState<string | null>(null);

    const currentUser = useCurrentUser();
    const pickupPlans = usePickupPlans();
    const assignments = useTransportAssignments();
    const tracking = useAssignmentTracking(selectedAssignmentId);
    const optimizeRoute = useOptimizeRoute();
    const verifications = useDistributionVerifications();
    const exceptions = useOperationalExceptions();
    const resolveException = useResolveException();
    const updateAssignmentStatus = useUpdateAssignmentStatus();
    const recordTracking = useRecordTrackingEvent();
    const reviewVerification = useReviewDistributionVerification();

    const canReviewDistribution = Boolean(
        currentUser.data?.roles?.some((r) => ["admin", "verifier", "human_reviewer"].includes(r)),
    );
    const canUpdateTracking = Boolean(
        currentUser.data?.roles?.some((r) =>
            ["admin", "operator", "logistics_coordinator", "volunteer"].includes(r),
        ),
    );

    const handleOptimize = () => {
        if (!donationIdInput.trim()) return;
        optimizeRoute.mutate({
            donation_ids: [donationIdInput.trim()],
            ngo_profile_ids: ngoIdInput.trim() ? [ngoIdInput.trim()] : [],
        });
    };

    return (
        <PageContainer
            title="Logistics"
            description="Pickup plans, simulated transport assignments, event-based tracking, distribution verification, and operational exceptions."
            actions={<Badge variant="outline">SIMULATION MODE</Badge>}
            className="space-y-6"
        >

            {/* Operational Workflows */}
            <LogisticsOperationsPanel
                pickupPlans={pickupPlans.data?.items ?? []}
                assignments={assignments.data?.items ?? []}
            />

            {/* Live GPS Tracking & Route Progress */}
            <LiveTrackingPanel
                assignments={assignments.data?.items ?? []}
                selectedAssignmentId={selectedAssignmentId}
                onSelectAssignment={setSelectedAssignmentId}
            />

            {/* Transport Provider & Sandbox Bookings */}
            <TransportBookingsPanel assignments={assignments.data?.items ?? []} />

            <GpsDeviceManager />

            {/* Active Pickup Plans & Transport Assignments */}
            <div className="grid gap-4 lg:grid-cols-2">
                <Card>
                    <CardHeader>
                        <CardTitle className="flex items-center gap-2 text-base">
                            <Route className="size-4" aria-hidden="true" /> Active pickup plans
                        </CardTitle>
                        <CardDescription>Scheduled and active donation pickup plans</CardDescription>
                    </CardHeader>
                    <CardContent>
                        {pickupPlans.isLoading ? (
                            <p className="text-sm text-muted-foreground">Loading pickup plans…</p>
                        ) : pickupPlans.isError ? (
                            <EmptyState
                                icon={Route}
                                title="Pickup plans unavailable"
                                description="Sign in with an authorised account to view pickup plans."
                            />
                        ) : (pickupPlans.data?.items.length ?? 0) === 0 ? (
                            <EmptyState icon={Route} title="No pickup plans yet" description="Scheduled pickup plans will appear here." />
                        ) : (
                            <ul className="space-y-2 text-sm">
                                {pickupPlans.data?.items.map((plan) => (
                                    <li key={plan.id} className="flex items-center justify-between rounded-md border p-2.5">
                                        <div>
                                            <div className="font-medium">Plan {plan.id.slice(0, 8)}</div>
                                            <div className="text-xs text-muted-foreground">
                                                Distance: {plan.estimated_distance_km ?? "N/A"} km · Duration:{" "}
                                                {plan.estimated_duration_min ?? "N/A"} min
                                            </div>
                                        </div>
                                        <Badge variant="secondary">{plan.status}</Badge>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </CardContent>
                </Card>

                <Card>
                    <CardHeader>
                        <CardTitle className="flex items-center gap-2 text-base">
                            <Truck className="size-4" aria-hidden="true" /> Transport assignments
                        </CardTitle>
                        <CardDescription>Select an assignment to inspect event-based tracking</CardDescription>
                    </CardHeader>
                    <CardContent>
                        {assignments.isLoading ? (
                            <p className="text-sm text-muted-foreground">Loading assignments…</p>
                        ) : assignments.isError ? (
                            <EmptyState
                                icon={Truck}
                                title="Assignments unavailable"
                                description="Sign in with an authorised account to view transport assignments."
                            />
                        ) : (assignments.data?.items.length ?? 0) === 0 ? (
                            <EmptyState
                                icon={Truck}
                                title="No transport assignments yet"
                                description="Simulated or live assignments will appear here."
                            />
                        ) : (
                            <ul className="space-y-2 text-sm">
                                {assignments.data?.items.map((a) => (
                                    <li key={a.id} className="flex items-center justify-between rounded-md border p-2.5">
                                        <div>
                                            <div className="font-medium">Assignment {a.id.slice(0, 8)}</div>
                                            <div className="text-xs text-muted-foreground">
                                                Mode: {a.execution_mode === "simulation" ? "SIMULATION" : "LIVE"}
                                            </div>
                                        </div>
                                        <div className="flex items-center gap-2">
                                            <Badge variant="outline">{a.status}</Badge>
                                            <Button
                                                size="sm"
                                                variant="outline"
                                                onClick={() => setSelectedAssignmentId(a.id)}
                                            >
                                                Track
                                            </Button>
                                        </div>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </CardContent>
                </Card>
            </div>

            {/* Route Planning & Map */}
            <Card>
                <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-base">
                        <MapPin className="size-4" aria-hidden="true" /> Route planning &amp; stop map
                    </CardTitle>
                    <CardDescription>
                        Generates ordered pickup/dropoff stops without automatically creating transport assignments.
                    </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                    <div className="flex flex-wrap gap-2">
                        <Input
                            placeholder="Donation UUID"
                            value={donationIdInput}
                            onChange={(e) => setDonationIdInput(e.target.value)}
                            className="max-w-xs"
                        />
                        <Input
                            placeholder="NGO Profile UUID (optional)"
                            value={ngoIdInput}
                            onChange={(e) => setNgoIdInput(e.target.value)}
                            className="max-w-xs"
                        />
                        <Button onClick={handleOptimize} disabled={optimizeRoute.isPending || !donationIdInput.trim()}>
                            {optimizeRoute.isPending ? "Optimizing…" : "Optimize route"}
                        </Button>
                    </div>

                    {optimizeRoute.isError ? (
                        <p className="text-sm text-destructive">{optimizeRoute.error.message}</p>
                    ) : null}

                    {optimizeRoute.data ? (
                        <div className="space-y-3">
                            <div className="flex flex-wrap items-center gap-2 text-sm">
                                <Badge>{optimizeRoute.data.simulation_label}</Badge>
                                <Badge variant="secondary">{optimizeRoute.data.route_status}</Badge>
                                <span>
                                    {optimizeRoute.data.estimated_distance_km} km ·{" "}
                                    {optimizeRoute.data.estimated_duration_min} min (
                                    {optimizeRoute.data.is_road_distance ? "Provider road route" : "Estimated Haversine"})
                                </span>
                            </div>
                            <Suspense fallback={<p className="text-xs text-muted-foreground">Loading route map…</p>}>
                                <RouteMap stops={optimizeRoute.data.ordered_stops} />
                            </Suspense>
                        </div>
                    ) : (
                        <Suspense fallback={<p className="text-xs text-muted-foreground">Loading route map…</p>}>
                            <RouteMap stops={[]} />
                        </Suspense>
                    )}
                </CardContent>
            </Card>

            {/* Event-Based Tracking */}
            <Card>
                <CardHeader>
                    <CardTitle className="text-base">Assignment tracking timeline</CardTitle>
                    <CardDescription>
                        Event-based tracking only (no live GPS coordinates). Simulated runs are labelled SIMULATION.
                    </CardDescription>
                </CardHeader>
                <CardContent>
                    {!selectedAssignmentId ? (
                        <EmptyState
                            icon={Truck}
                            title="No assignment selected"
                            description="Choose Track on an assignment above to view its event timeline."
                        />
                    ) : tracking.isLoading ? (
                        <p className="text-sm text-muted-foreground">Loading tracking timeline…</p>
                    ) : tracking.isError ? (
                        <EmptyState
                            icon={Truck}
                            title="Tracking timeline unavailable"
                            description="You do not have permission to view tracking for this assignment, or the session expired."
                        />
                    ) : tracking.data ? (
                        <div className="space-y-3 text-sm">
                            <div className="flex flex-wrap items-center gap-2">
                                <Badge>{tracking.data.simulation_label}</Badge>
                                <Badge variant="outline">{tracking.data.tracking_mode}</Badge>
                                <span className="text-muted-foreground">{tracking.data.gps_notice}</span>
                            </div>
                            {trackingActionErr ? (
                                <div role="alert" className="text-xs text-destructive">{trackingActionErr}</div>
                            ) : null}
                            {canUpdateTracking ? (
                                <div className="flex flex-wrap gap-2">
                                    {tracking.data.current_status === "offered" ? (
                                        <Button
                                            size="sm"
                                            variant="outline"
                                            disabled={updateAssignmentStatus.isPending}
                                            onClick={() => {
                                                setTrackingActionErr(null);
                                                updateAssignmentStatus.mutate(
                                                    {
                                                        assignmentId: tracking.data.assignment_id,
                                                        status: "accepted",
                                                        reason: "SIMULATION: Assignment accepted",
                                                    },
                                                    { onError: (e) => setTrackingActionErr(e.message) },
                                                );
                                            }}
                                        >
                                            Accept Assignment
                                        </Button>
                                    ) : null}
                                    {tracking.data.current_status === "accepted" ? (
                                        <Button
                                            size="sm"
                                            variant="outline"
                                            disabled={updateAssignmentStatus.isPending}
                                            onClick={() => {
                                                setTrackingActionErr(null);
                                                updateAssignmentStatus.mutate(
                                                    {
                                                        assignmentId: tracking.data.assignment_id,
                                                        status: "en_route_pickup",
                                                        reason: "SIMULATION: En route to pickup",
                                                    },
                                                    { onError: (e) => setTrackingActionErr(e.message) },
                                                );
                                            }}
                                        >
                                            Start Pickup
                                        </Button>
                                    ) : null}
                                    {tracking.data.current_status === "en_route_pickup" ? (
                                        <Button
                                            size="sm"
                                            variant="outline"
                                            disabled={recordTracking.isPending}
                                            onClick={() => {
                                                setTrackingActionErr(null);
                                                recordTracking.mutate(
                                                    {
                                                        assignmentId: tracking.data.assignment_id,
                                                        event_type: "picked_up",
                                                        reason: "SIMULATION: Surplus food picked up",
                                                    },
                                                    { onError: (e) => setTrackingActionErr(e.message) },
                                                );
                                            }}
                                        >
                                            Mark Picked Up
                                        </Button>
                                    ) : null}
                                    {tracking.data.current_status === "picked_up" ? (
                                        <Button
                                            size="sm"
                                            variant="outline"
                                            disabled={recordTracking.isPending}
                                            onClick={() => {
                                                setTrackingActionErr(null);
                                                recordTracking.mutate(
                                                    {
                                                        assignmentId: tracking.data.assignment_id,
                                                        event_type: "in_transit",
                                                        reason: "SIMULATION: In transit to NGO",
                                                    },
                                                    { onError: (e) => setTrackingActionErr(e.message) },
                                                );
                                            }}
                                        >
                                            Mark In Transit
                                        </Button>
                                    ) : null}
                                    {tracking.data.current_status === "in_transit" ? (
                                        <Button
                                            size="sm"
                                            disabled={recordTracking.isPending}
                                            onClick={() => {
                                                setTrackingActionErr(null);
                                                recordTracking.mutate(
                                                    {
                                                        assignmentId: tracking.data.assignment_id,
                                                        event_type: "delivered",
                                                        reason: "SIMULATION: Delivered to NGO hub",
                                                    },
                                                    { onError: (e) => setTrackingActionErr(e.message) },
                                                );
                                            }}
                                        >
                                            Mark Delivered
                                        </Button>
                                    ) : null}
                                </div>
                            ) : null}
                            <ul className="space-y-1.5">
                                {tracking.data.timeline.map((ev) => (
                                    <li key={ev.event_id} className="flex items-center justify-between rounded border px-3 py-1.5">
                                        <span>
                                            <strong>{ev.event_type}</strong> {ev.reason ? `— ${ev.reason}` : ""}
                                        </span>
                                        <span className="text-xs text-muted-foreground">
                                            {new Date(ev.occurred_at).toLocaleString()}
                                        </span>
                                    </li>
                                ))}
                            </ul>
                        </div>
                    ) : null}
                </CardContent>
            </Card>

            {/* Verification & Exceptions */}
            <div className="grid gap-4 lg:grid-cols-2">
                <Card>
                    <CardHeader>
                        <CardTitle className="flex items-center gap-2 text-base">
                            <CheckCircle2 className="size-4" aria-hidden="true" /> Distribution verifications
                        </CardTitle>
                        <CardDescription>Human-gated verification status (simulated excluded from verified metrics)</CardDescription>
                    </CardHeader>
                    <CardContent>
                        {verifications.isError ? (
                            <EmptyState
                                icon={CheckCircle2}
                                title="Verifications unavailable"
                                description="Sign in with an authorised account to view verification records."
                            />
                        ) : (verifications.data?.items.length ?? 0) === 0 ? (
                            <EmptyState icon={CheckCircle2} title="No verification records" description="Pending verifications will appear here." />
                        ) : (
                            <div className="space-y-2">
                                {verifActionErr ? (
                                    <div role="alert" className="text-xs text-destructive">{verifActionErr}</div>
                                ) : null}
                                <ul className="space-y-2 text-sm">
                                    {verifications.data?.items.map((v) => (
                                        <li key={v.id} className="space-y-2 rounded border p-2.5">
                                            <div className="flex items-center justify-between">
                                                <div>
                                                    <div className="font-medium">{v.verified_weight_kg} kg</div>
                                                    <div className="text-xs text-muted-foreground">
                                                        {v.counts_toward_verified_metrics
                                                            ? "Verified real impact"
                                                            : "Excluded / Simulated (never counted as verified real-world impact)"}
                                                    </div>
                                                </div>
                                                <Badge variant="outline">{v.status}</Badge>
                                            </div>
                                            {v.status === "pending" || v.status === "under_review" ? (
                                                canReviewDistribution ? (
                                                    <div className="flex flex-wrap items-center gap-2 pt-1">
                                                        <Input
                                                            type="number"
                                                            min="0"
                                                            placeholder="Beneficiaries"
                                                            value={verifBeneficiaries[v.id] ?? "0"}
                                                            onChange={(e) =>
                                                                setVerifBeneficiaries((prev) => ({
                                                                    ...prev,
                                                                    [v.id]: e.target.value,
                                                                }))
                                                            }
                                                            className="h-7 w-28 text-xs"
                                                        />
                                                        <Input
                                                            placeholder="Review notes"
                                                            value={verifReviewNotes[v.id] ?? ""}
                                                            onChange={(e) =>
                                                                setVerifReviewNotes((prev) => ({
                                                                    ...prev,
                                                                    [v.id]: e.target.value,
                                                                }))
                                                            }
                                                            className="h-7 flex-1 min-w-32 text-xs"
                                                        />
                                                        <Button
                                                            size="sm"
                                                            disabled={reviewVerification.isPending}
                                                            onClick={() => {
                                                                setVerifActionErr(null);
                                                                reviewVerification.mutate(
                                                                    {
                                                                        verificationId: v.id,
                                                                        payload: {
                                                                            status: "verified",
                                                                            verified_weight_kg: Number(v.verified_weight_kg),
                                                                            beneficiaries_reached: Number(verifBeneficiaries[v.id] ?? 0) || 0,
                                                                            verification_notes: verifReviewNotes[v.id]?.trim() || null,
                                                                        },
                                                                    },
                                                                    { onError: (e) => setVerifActionErr(e.message) },
                                                                );
                                                            }}
                                                        >
                                                            Approve Verification
                                                        </Button>
                                                        <Button
                                                            size="sm"
                                                            variant="outline"
                                                            disabled={reviewVerification.isPending}
                                                            onClick={() => {
                                                                setVerifActionErr(null);
                                                                reviewVerification.mutate(
                                                                    {
                                                                        verificationId: v.id,
                                                                        payload: {
                                                                            status: "rejected",
                                                                            verified_weight_kg: Number(v.verified_weight_kg),
                                                                            beneficiaries_reached: 0,
                                                                            verification_notes: verifReviewNotes[v.id]?.trim() || null,
                                                                        },
                                                                    },
                                                                    { onError: (e) => setVerifActionErr(e.message) },
                                                                );
                                                            }}
                                                        >
                                                            Reject
                                                        </Button>
                                                    </div>
                                                ) : (
                                                    <div className="text-xs text-muted-foreground">
                                                        Authorised verifier, human_reviewer, or admin role required to review.
                                                    </div>
                                                )
                                            ) : null}
                                        </li>
                                    ))}
                                </ul>
                            </div>
                        )}
                    </CardContent>
                </Card>

                <Card>
                    <CardHeader>
                        <CardTitle className="flex items-center gap-2 text-base">
                            <ShieldAlert className="size-4" aria-hidden="true" /> Operational exceptions
                        </CardTitle>
                        <CardDescription>Detected logistics, routing, and verification exceptions</CardDescription>
                    </CardHeader>
                    <CardContent>
                        {exceptions.isError ? (
                            <EmptyState
                                icon={ShieldAlert}
                                title="Exceptions unavailable"
                                description="Requires operations, logistics, verifier, or admin role."
                            />
                        ) : (exceptions.data?.items.length ?? 0) === 0 ? (
                            <EmptyState icon={ShieldAlert} title="No open exceptions" description="Operational exceptions will appear here." />
                        ) : (
                            <ul className="space-y-2 text-sm">
                                {exceptions.data?.items.map((ex) => (
                                    <li key={ex.id} className="space-y-2 rounded border p-2.5">
                                        <div className="flex items-center justify-between">
                                            <span className="flex items-center gap-1.5 font-medium">
                                                <AlertTriangle className="size-3.5" aria-hidden="true" />
                                                {ex.exception_type}
                                            </span>
                                            <div className="flex gap-1.5">
                                                <Badge variant="outline">{ex.severity}</Badge>
                                                <Badge variant="secondary">{ex.current_status}</Badge>
                                            </div>
                                        </div>
                                        <p className="text-xs text-muted-foreground">{ex.description}</p>
                                        {ex.current_status !== "resolved" ? (
                                            <div className="flex gap-2">
                                                <Input
                                                    placeholder="Resolution notes"
                                                    value={resolutionNotes[ex.id] ?? ""}
                                                    onChange={(e) =>
                                                        setResolutionNotes((prev) => ({ ...prev, [ex.id]: e.target.value }))
                                                    }
                                                />
                                                <Button
                                                    size="sm"
                                                    disabled={!resolutionNotes[ex.id]?.trim() || resolveException.isPending}
                                                    onClick={() =>
                                                        resolveException.mutate({
                                                            id: ex.id,
                                                            status: "resolved",
                                                            resolution_notes: resolutionNotes[ex.id].trim(),
                                                        })
                                                    }
                                                >
                                                    Resolve
                                                </Button>
                                            </div>
                                        ) : null}
                                    </li>
                                ))}
                            </ul>
                        )}
                    </CardContent>
                </Card>
            </div>
        </PageContainer>
    );
}
