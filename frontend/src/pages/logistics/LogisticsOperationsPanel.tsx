import { ClipboardCheck, Route, Truck } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { AttachmentManager } from "@/components/shared/AttachmentManager";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
    useCreateDeliveryConfirmation,
    useCreateDistributionVerification,
    useCreatePickupPlan,
    useCreateTransportAssignment,
    useTransportPartners,
    useVehicles,
} from "@/hooks/api/useLogistics";
import { useCurrentUser, useDonations, useNgos } from "@/hooks/api/usePlatform";
import type { PickupPlanItem, TransportAssignmentItem } from "@/types/logistics";

function toLocalInput(iso: string): string {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function LogisticsOperationsPanel({
    pickupPlans,
    assignments,
}: {
    pickupPlans: PickupPlanItem[];
    assignments: TransportAssignmentItem[];
}) {
    const currentUser = useCurrentUser();
    const matchedDonations = useDonations("matched", 0, 20);
    const allDonations = useDonations(undefined, 0, 20);
    const verifiedNgos = useNgos(undefined, true);
    const partnersQuery = useTransportPartners();

    const [planDonationId, setPlanDonationId] = useState("");
    const [planNgoId, setPlanNgoId] = useState("");
    const [pickupLocId, setPickupLocId] = useState("");
    const [dropoffLocId, setDropoffLocId] = useState("");
    const [schedPickup, setSchedPickup] = useState("");
    const [schedDropoff, setSchedDropoff] = useState("");
    const [planMsg, setPlanMsg] = useState<string | null>(null);
    const [planErr, setPlanErr] = useState<string | null>(null);

    const [assignDonationId, setAssignDonationId] = useState("");
    const [assignPlanId, setAssignPlanId] = useState("");
    const [partnerId, setPartnerId] = useState("");
    const [vehicleId, setVehicleId] = useState("");
    const [assignMsg, setAssignMsg] = useState<string | null>(null);
    const [assignErr, setAssignErr] = useState<string | null>(null);

    const [podAssignId, setPodAssignId] = useState("");
    const [podNgoId, setPodNgoId] = useState("");
    const [podWeight, setPodWeight] = useState("");
    const [podRep, setPodRep] = useState("");
    const [podNotes, setPodNotes] = useState("");
    const [podMsg, setPodMsg] = useState<string | null>(null);
    const [podErr, setPodErr] = useState<string | null>(null);
    const [lastConfirmationId, setLastConfirmationId] = useState<string | null>(null);

    const vehiclesQuery = useVehicles(partnerId || undefined, Boolean(partnerId));
    const createPlan = useCreatePickupPlan();
    const createAssignment = useCreateTransportAssignment();
    const createConfirmation = useCreateDeliveryConfirmation();
    const createVerification = useCreateDistributionVerification();

    const canCoordinateLogistics = Boolean(
        currentUser.data?.roles?.some((r) =>
            ["admin", "operator", "logistics_coordinator"].includes(r),
        ),
    );

    useEffect(() => {
        const d = (matchedDonations.data?.items ?? []).find((x) => x.id === planDonationId);
        if (d) {
            setPickupLocId(d.pickup_location_id);
            setSchedPickup(toLocalInput(d.pickup_window_start));
            setSchedDropoff(toLocalInput(d.pickup_window_end));
        }
    }, [planDonationId, matchedDonations.data?.items]);

    useEffect(() => {
        const n = (verifiedNgos.data?.items ?? []).find((x) => x.id === planNgoId);
        if (n?.primary_location_id) {
            setDropoffLocId(n.primary_location_id);
        }
    }, [planNgoId, verifiedNgos.data?.items]);

    async function handleCreatePlan(e: FormEvent) {
        e.preventDefault();
        setPlanErr(null);
        setPlanMsg(null);
        if (!planDonationId || !planNgoId || !pickupLocId || !dropoffLocId || !schedPickup || !schedDropoff) {
            setPlanErr("All pickup plan fields are required.");
            return;
        }
        try {
            const created = await createPlan.mutateAsync({
                donation_id: planDonationId,
                ngo_profile_id: planNgoId,
                pickup_location_id: pickupLocId,
                dropoff_location_id: dropoffLocId,
                scheduled_pickup_at: new Date(schedPickup).toISOString(),
                scheduled_dropoff_at: new Date(schedDropoff).toISOString(),
            });
            setPlanMsg(`Created pickup plan ${created.id.slice(0, 8)} (${created.status}).`);
        } catch (err) {
            setPlanErr(err instanceof Error ? err.message : "Failed to create pickup plan.");
        }
    }

    async function handleCreateAssignment(e: FormEvent) {
        e.preventDefault();
        setAssignErr(null);
        setAssignMsg(null);
        if (!assignDonationId || !partnerId) {
            setAssignErr("Donation and transport partner are required.");
            return;
        }
        try {
            const created = await createAssignment.mutateAsync({
                donation_id: assignDonationId,
                pickup_plan_id: assignPlanId || null,
                partner_id: partnerId,
                vehicle_id: vehicleId || null,
                execution_mode: "simulation",
                notes: "SIMULATION: Coordinated via Logistics dashboard",
            });
            setAssignMsg(`Created SIMULATION assignment ${created.id.slice(0, 8)} (${created.status}).`);
        } catch (err) {
            setAssignErr(err instanceof Error ? err.message : "Failed to create assignment.");
        }
    }

    async function handleSubmitPod(e: FormEvent) {
        e.preventDefault();
        setPodErr(null);
        setPodMsg(null);
        const assignment = assignments.find((a) => a.id === podAssignId);
        if (!assignment) {
            setPodErr("Select a delivered assignment.");
            return;
        }
        const weight = Number(podWeight);
        if (!podNgoId || Number.isNaN(weight) || weight < 0) {
            setPodErr("Recipient NGO and valid received weight (kg) are required.");
            return;
        }
        try {
            const conf = await createConfirmation.mutateAsync({
                donation_id: assignment.donation_id,
                assignment_id: assignment.id,
                ngo_profile_id: podNgoId,
                confirmation_type: "delivery",
                received_weight_kg: weight,
                recipient_representative: podRep.trim() || null,
                evidence_description: podNotes.trim() || "Metadata-only confirmation",
                confirmed_at: new Date().toISOString(),
            });
            const verif = await createVerification.mutateAsync({
                donation_id: assignment.donation_id,
                assignment_id: assignment.id,
                delivery_confirmation_id: conf.id,
                verified_weight_kg: weight,
                verification_notes:
                    assignment.execution_mode === "simulation"
                        ? "SIMULATION delivery — excluded from verified impact metrics."
                        : podNotes.trim() || null,
            });
            setLastConfirmationId(conf.id);
            setPodMsg(`Submitted verification ${verif.id.slice(0, 8)} (${verif.status}) for human review.`);
        } catch (err) {
            setPodErr(err instanceof Error ? err.message : "Failed to submit delivery confirmation.");
        }
    }

    const deliveredAssignments = assignments.filter((a) => a.status === "delivered");

    return (
        <div className="grid gap-4 lg:grid-cols-3">
            {/* 1. Create Pickup Plan */}
            <Card>
                <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-base">
                        <Route className="size-4" aria-hidden="true" /> Schedule pickup plan
                    </CardTitle>
                    <CardDescription>For eligible donations in matched status</CardDescription>
                </CardHeader>
                <CardContent>
                    <form onSubmit={handleCreatePlan} className="space-y-2.5 text-xs">
                        {planErr ? <div role="alert" className="text-destructive">{planErr}</div> : null}
                        {planMsg ? <div className="text-emerald-700 dark:text-emerald-300">{planMsg}</div> : null}
                        <div className="space-y-1">
                            <Label htmlFor="plan-donation" className="text-xs">Matched Donation</Label>
                            <select
                                id="plan-donation"
                                value={planDonationId}
                                onChange={(e) => setPlanDonationId(e.target.value)}
                                className="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                            >
                                <option value="">Select matched donation…</option>
                                {(matchedDonations.data?.items ?? []).map((d) => (
                                    <option key={d.id} value={d.id}>{d.title}</option>
                                ))}
                            </select>
                        </div>
                        <div className="space-y-1">
                            <Label htmlFor="plan-ngo" className="text-xs">Verified NGO</Label>
                            <select
                                id="plan-ngo"
                                value={planNgoId}
                                onChange={(e) => setPlanNgoId(e.target.value)}
                                className="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                            >
                                <option value="">Select verified NGO…</option>
                                {(verifiedNgos.data?.items ?? []).map((n) => (
                                    <option key={n.id} value={n.id}>
                                        {n.organisation_name ?? n.ngo_type} {n.is_demo ? "(DEMO)" : ""}
                                    </option>
                                ))}
                            </select>
                        </div>
                        <div className="grid gap-2 sm:grid-cols-2">
                            <Input placeholder="Pickup location UUID" value={pickupLocId} onChange={(e) => setPickupLocId(e.target.value)} className="h-8 text-xs" />
                            <Input placeholder="Dropoff location UUID" value={dropoffLocId} onChange={(e) => setDropoffLocId(e.target.value)} className="h-8 text-xs" />
                        </div>
                        <div className="grid gap-2 sm:grid-cols-2">
                            <Input type="datetime-local" value={schedPickup} onChange={(e) => setSchedPickup(e.target.value)} className="h-8 text-xs" />
                            <Input type="datetime-local" value={schedDropoff} onChange={(e) => setSchedDropoff(e.target.value)} className="h-8 text-xs" />
                        </div>
                        <Button type="submit" size="sm" disabled={createPlan.isPending}>
                            {createPlan.isPending ? "Scheduling…" : "Create Pickup Plan"}
                        </Button>
                    </form>
                </CardContent>
            </Card>

            {/* 2. Create Simulated Transport Assignment */}
            <Card>
                <CardHeader>
                    <CardTitle className="flex items-center justify-between gap-2 text-base">
                        <span className="flex items-center gap-2"><Truck className="size-4" aria-hidden="true" /> Assign transport</span>
                        <Badge variant="outline">SIMULATION</Badge>
                    </CardTitle>
                    <CardDescription>Requires logistics_coordinator, operator, or admin</CardDescription>
                </CardHeader>
                <CardContent>
                    {!canCoordinateLogistics ? (
                        <div className="text-xs text-muted-foreground">
                            Permission notice: creating simulated transport assignments requires{" "}
                            <strong>logistics_coordinator</strong>, <strong>operator</strong>, or <strong>admin</strong> role.
                        </div>
                    ) : (
                        <form onSubmit={handleCreateAssignment} className="space-y-2.5 text-xs">
                            {assignErr ? <div role="alert" className="text-destructive">{assignErr}</div> : null}
                            {assignMsg ? <div className="text-emerald-700 dark:text-emerald-300">{assignMsg}</div> : null}
                            <div className="space-y-1">
                                <Label htmlFor="assign-donation" className="text-xs">Donation</Label>
                                <select
                                    id="assign-donation"
                                    value={assignDonationId}
                                    onChange={(e) => setAssignDonationId(e.target.value)}
                                    className="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                                >
                                    <option value="">Select donation…</option>
                                    {(allDonations.data?.items ?? []).map((d) => (
                                        <option key={d.id} value={d.id}>{d.title} ({d.status})</option>
                                    ))}
                                </select>
                            </div>
                            <div className="space-y-1">
                                <Label htmlFor="assign-plan" className="text-xs">Pickup Plan (optional)</Label>
                                <select
                                    id="assign-plan"
                                    value={assignPlanId}
                                    onChange={(e) => setAssignPlanId(e.target.value)}
                                    className="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                                >
                                    <option value="">None</option>
                                    {pickupPlans.map((p) => (
                                        <option key={p.id} value={p.id}>Plan {p.id.slice(0, 8)} ({p.status})</option>
                                    ))}
                                </select>
                            </div>
                            <div className="space-y-1">
                                <Label htmlFor="assign-partner" className="text-xs">Transport Partner</Label>
                                <select
                                    id="assign-partner"
                                    value={partnerId}
                                    onChange={(e) => { setPartnerId(e.target.value); setVehicleId(""); }}
                                    className="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                                >
                                    <option value="">Select partner…</option>
                                    {(partnersQuery.data ?? []).map((p) => (
                                        <option key={p.id} value={p.id}>{p.name} {p.is_demo ? "(DEMO)" : ""}</option>
                                    ))}
                                </select>
                            </div>
                            <div className="space-y-1">
                                <Label htmlFor="assign-vehicle" className="text-xs">Vehicle (optional)</Label>
                                <select
                                    id="assign-vehicle"
                                    value={vehicleId}
                                    onChange={(e) => setVehicleId(e.target.value)}
                                    className="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                                >
                                    <option value="">Select vehicle…</option>
                                    {(vehiclesQuery.data ?? []).map((v) => (
                                        <option key={v.id} value={v.id}>{v.vehicle_type} ({v.max_payload_kg} kg)</option>
                                    ))}
                                </select>
                            </div>
                            <Button type="submit" size="sm" disabled={createAssignment.isPending}>
                                {createAssignment.isPending ? "Creating…" : "Create Simulation Assignment"}
                            </Button>
                        </form>
                    )}
                </CardContent>
            </Card>

            {/* 3. Delivery Confirmation & Submit Verification */}
            <Card>
                <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-base">
                        <ClipboardCheck className="size-4" aria-hidden="true" /> Delivery confirmation
                    </CardTitle>
                    <CardDescription>Metadata-only proof of delivery &amp; verification request</CardDescription>
                </CardHeader>
                <CardContent>
                    <form onSubmit={handleSubmitPod} className="space-y-2.5 text-xs">
                        {podErr ? <div role="alert" className="text-destructive">{podErr}</div> : null}
                        {podMsg ? <div className="text-emerald-700 dark:text-emerald-300">{podMsg}</div> : null}
                        <div className="space-y-1">
                            <Label htmlFor="pod-assign" className="text-xs">Delivered Assignment</Label>
                            <select
                                id="pod-assign"
                                value={podAssignId}
                                onChange={(e) => setPodAssignId(e.target.value)}
                                className="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                            >
                                <option value="">Select delivered assignment…</option>
                                {deliveredAssignments.map((a) => (
                                    <option key={a.id} value={a.id}>
                                        {a.id.slice(0, 8)} ({a.execution_mode === "simulation" ? "SIMULATION" : "LIVE"})
                                    </option>
                                ))}
                            </select>
                        </div>
                        <div className="space-y-1">
                            <Label htmlFor="pod-ngo" className="text-xs">Recipient NGO</Label>
                            <select
                                id="pod-ngo"
                                value={podNgoId}
                                onChange={(e) => setPodNgoId(e.target.value)}
                                className="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                            >
                                <option value="">Select NGO…</option>
                                {(verifiedNgos.data?.items ?? []).map((n) => (
                                    <option key={n.id} value={n.id}>{n.organisation_name ?? n.ngo_type}</option>
                                ))}
                            </select>
                        </div>
                        <div className="grid gap-2 sm:grid-cols-2">
                            <Input type="number" step="any" min="0" placeholder="Received kg" value={podWeight} onChange={(e) => setPodWeight(e.target.value)} className="h-8 text-xs" />
                            <Input placeholder="Recipient rep (optional)" value={podRep} onChange={(e) => setPodRep(e.target.value)} className="h-8 text-xs" />
                        </div>
                        <Input placeholder="Evidence / condition notes" value={podNotes} onChange={(e) => setPodNotes(e.target.value)} className="h-8 text-xs" />
                        <Button type="submit" size="sm" disabled={createConfirmation.isPending || createVerification.isPending}>
                            {createConfirmation.isPending || createVerification.isPending ? "Submitting…" : "Record POD & Request Verification"}
                        </Button>
                    </form>
                    {lastConfirmationId ? (
                        <AttachmentManager
                            entityType="delivery_confirmation"
                            entityId={lastConfirmationId}
                            category="delivery_photo"
                            allowedCategories={[
                                { value: "delivery_photo", label: "Delivery photo" },
                                { value: "pickup_photo", label: "Pickup photo" },
                                { value: "supporting_document", label: "Supporting document" },
                            ]}
                            label="Proof-of-delivery files"
                        />
                    ) : null}
                </CardContent>
            </Card>
        </div>
    );
}
