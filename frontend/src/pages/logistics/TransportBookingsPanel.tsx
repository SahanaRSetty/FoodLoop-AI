import { AlertTriangle, CheckCircle2, RefreshCw, ShieldAlert, Truck } from "lucide-react";
import { useState } from "react";

import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
    useCancelBooking,
    useConfirmBooking,
    useRequestBooking,
    useRetryBooking,
    useTransportBookingDetail,
    useTransportBookings,
    useTransportProviderStatus,
} from "@/hooks/api/useBookings";
import { useCurrentUser } from "@/hooks/api/usePlatform";
import type { TransportAssignmentItem } from "@/types/logistics";

interface TransportBookingsPanelProps {
    assignments: TransportAssignmentItem[];
}

export function TransportBookingsPanel({ assignments }: TransportBookingsPanelProps) {
    const currentUser = useCurrentUser();
    const isAuthenticated = Boolean(currentUser.data);
    const canOperate = Boolean(
        currentUser.data?.roles?.some((r) =>
            ["platform_admin", "admin", "operator", "logistics_coordinator"].includes(r),
        ),
    );

    const providerStatus = useTransportProviderStatus(isAuthenticated);
    const bookingsQuery = useTransportBookings(isAuthenticated);

    const [selectedAssignmentId, setSelectedAssignmentId] = useState("");
    const [notes, setNotes] = useState("");
    const [selectedBookingId, setSelectedBookingId] = useState<string | null>(null);
    const [cancelTargetId, setCancelTargetId] = useState<string | null>(null);
    const [cancelReason, setCancelReason] = useState("");
    const [actionError, setActionError] = useState<string | null>(null);

    const bookingDetail = useTransportBookingDetail(selectedBookingId, isAuthenticated);
    const requestBooking = useRequestBooking();
    const confirmBooking = useConfirmBooking();
    const cancelBooking = useCancelBooking();
    const retryBooking = useRetryBooking();

    const handleRequest = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!selectedAssignmentId) return;
        setActionError(null);
        try {
            const res = await requestBooking.mutateAsync({
                assignment_id: selectedAssignmentId,
                notes: notes.trim() || undefined,
            });
            setSelectedBookingId(res.id);
            setNotes("");
        } catch (err) {
            setActionError(err instanceof Error ? err.message : "Booking request failed.");
        }
    };

    const handleConfirmCancel = async () => {
        if (!cancelTargetId || cancelReason.trim().length < 5) return;
        setActionError(null);
        try {
            await cancelBooking.mutateAsync({
                bookingId: cancelTargetId,
                reason: cancelReason.trim(),
            });
            setCancelTargetId(null);
            setCancelReason("");
        } catch (err) {
            setActionError(err instanceof Error ? err.message : "Cancellation failed.");
        }
    };

    return (
        <Card>
            <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                        <CardTitle className="flex items-center gap-2 text-base">
                            <Truck className="size-4" aria-hidden="true" />
                            Transport Provider & Sandbox Bookings
                        </CardTitle>
                        <CardDescription>
                            Local sandbox booking lifecycle integrated with assignments and GPS tracking.
                        </CardDescription>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                        <Badge variant="secondary">SIMULATION — NO REAL TRANSPORT BOOKED</Badge>
                        {providerStatus.data ? (
                            <Badge variant="outline">
                                Provider: {providerStatus.data.active_provider_id} ({providerStatus.data.active_mode})
                            </Badge>
                        ) : null}
                    </div>
                </div>
            </CardHeader>
            <CardContent className="space-y-4">
                <div
                    role="note"
                    className="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950"
                >
                    <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                    <span className="font-medium">
                        DEMO MODE — NO REAL VEHICLES ARE BOOKED OR DISPATCHED.
                    </span>
                </div>

                {!isAuthenticated ? (
                    <EmptyState
                        icon={Truck}
                        title="Sign in to view transport bookings"
                        description="Authenticated logistics users can inspect and manage simulated transport bookings."
                    />
                ) : (
                    <>
                        {canOperate ? (
                            <form onSubmit={(e) => void handleRequest(e)} className="flex flex-wrap gap-2">
                                <select
                                    aria-label="Select assignment for simulated booking"
                                    className="h-9 min-w-[240px] rounded-md border bg-background px-2.5 text-sm"
                                    value={selectedAssignmentId}
                                    onChange={(e) => setSelectedAssignmentId(e.target.value)}
                                >
                                    <option value="">Select transport assignment…</option>
                                    {assignments.map((a) => (
                                        <option key={a.id} value={a.id}>
                                            {a.id.slice(0, 8)} · {a.status} ({a.execution_mode})
                                        </option>
                                    ))}
                                </select>
                                <Input
                                    aria-label="Booking notes"
                                    placeholder="Optional sandbox booking notes"
                                    value={notes}
                                    onChange={(e) => setNotes(e.target.value)}
                                    className="max-w-xs"
                                />
                                <Button
                                    type="submit"
                                    disabled={!selectedAssignmentId || requestBooking.isPending}
                                >
                                    {requestBooking.isPending ? "Requesting…" : "Request simulated booking"}
                                </Button>
                            </form>
                        ) : null}

                        {actionError ? (
                            <p className="text-sm text-destructive" role="alert">
                                {actionError}
                            </p>
                        ) : null}

                        {bookingsQuery.isLoading ? (
                            <p className="text-sm text-muted-foreground">Loading simulated bookings…</p>
                        ) : bookingsQuery.isError ? (
                            <p className="text-sm text-destructive">{bookingsQuery.error.message}</p>
                        ) : (bookingsQuery.data?.items?.length ?? 0) === 0 ? (
                            <EmptyState
                                icon={Truck}
                                title="No simulated bookings yet"
                                description="Request a sandbox booking above for an existing transport assignment."
                            />
                        ) : (
                            <div className="grid gap-4 lg:grid-cols-2">
                                <ul className="space-y-2 text-xs">
                                    {(bookingsQuery.data?.items ?? []).map((b) => (
                                        <li key={b.id} className="rounded border p-3 space-y-2">
                                            <div className="flex flex-wrap items-center justify-between gap-2">
                                                <div className="flex flex-wrap items-center gap-1.5">
                                                    <span className="font-medium text-sm">
                                                        {b.internal_reference}
                                                    </span>
                                                    <Badge variant="outline">{b.simulation_label}</Badge>
                                                    <Badge
                                                        variant={
                                                            b.status === "failed"
                                                                ? "destructive"
                                                                : b.status === "confirmed"
                                                                  ? "default"
                                                                  : "secondary"
                                                        }
                                                    >
                                                        {b.status}
                                                    </Badge>
                                                </div>
                                                {b.provider_booking_reference ? (
                                                    <code className="text-[11px] text-muted-foreground">
                                                        {b.provider_booking_reference}
                                                    </code>
                                                ) : null}
                                            </div>

                                            {b.failure_reason ? (
                                                <p className="text-destructive flex items-center gap-1">
                                                    <AlertTriangle className="size-3.5" aria-hidden="true" />
                                                    {b.failure_reason}
                                                </p>
                                            ) : null}

                                            <div className="flex flex-wrap gap-1.5">
                                                <Button
                                                    size="sm"
                                                    variant="outline"
                                                    onClick={() => setSelectedBookingId(b.id)}
                                                >
                                                    Details & history
                                                </Button>
                                                {canOperate && b.status === "requested" ? (
                                                    <Button
                                                        size="sm"
                                                        onClick={() =>
                                                            confirmBooking.mutate({ bookingId: b.id })
                                                        }
                                                    >
                                                        <CheckCircle2 className="mr-1 size-3.5" aria-hidden="true" />
                                                        Confirm
                                                    </Button>
                                                ) : null}
                                                {canOperate && b.status === "failed" ? (
                                                    <Button
                                                        size="sm"
                                                        variant="outline"
                                                        onClick={() => retryBooking.mutate({ bookingId: b.id })}
                                                    >
                                                        <RefreshCw className="mr-1 size-3.5" aria-hidden="true" />
                                                        Retry
                                                    </Button>
                                                ) : null}
                                                {canOperate &&
                                                !["cancelled", "completed"].includes(b.status) ? (
                                                    <Button
                                                        size="sm"
                                                        variant="destructive"
                                                        onClick={() => {
                                                            setCancelReason("");
                                                            setCancelTargetId(b.id);
                                                        }}
                                                    >
                                                        Cancel
                                                    </Button>
                                                ) : null}
                                            </div>
                                        </li>
                                    ))}
                                </ul>

                                <div className="rounded border p-3 text-xs space-y-2">
                                    <p className="font-medium text-sm">Booking Details & History</p>
                                    {!selectedBookingId ? (
                                        <p className="text-muted-foreground">
                                            Select a booking to inspect its partner, GPS status, and transition history.
                                        </p>
                                    ) : bookingDetail.isLoading ? (
                                        <p className="text-muted-foreground">Loading booking details…</p>
                                    ) : bookingDetail.data ? (
                                        <div className="space-y-2">
                                            <p>
                                                Reference: <strong>{bookingDetail.data.internal_reference}</strong>{" "}
                                                ({bookingDetail.data.provider_booking_reference ?? "No ref"})
                                            </p>
                                            <p className="text-muted-foreground">
                                                Partner: {bookingDetail.data.partner_name ?? bookingDetail.data.partner_id}
                                                {bookingDetail.data.vehicle_type
                                                    ? ` · Vehicle: ${bookingDetail.data.vehicle_type}`
                                                    : ""}
                                            </p>
                                            <p className="text-muted-foreground">
                                                GPS Status:{" "}
                                                {bookingDetail.data.latest_gps_location
                                                    ? `${bookingDetail.data.gps_source_badge} (${bookingDetail.data.latest_gps_location.latitude}, ${bookingDetail.data.latest_gps_location.longitude})`
                                                    : "No GPS coordinates recorded"}
                                            </p>
                                            <div className="space-y-1 border-t pt-2">
                                                <p className="font-medium">Status History</p>
                                                {(bookingDetail.data.history ?? []).map((h) => (
                                                    <div key={h.id} className="rounded bg-muted/40 p-1.5">
                                                        {h.from_status ?? "init"} → <strong>{h.to_status}</strong>
                                                        {h.reason ? ` · ${h.reason}` : ""}
                                                    </div>
                                                ))}
                                            </div>
                                        </div>
                                    ) : null}
                                </div>
                            </div>
                        )}
                    </>
                )}
            </CardContent>

            <Dialog
                open={Boolean(cancelTargetId)}
                onOpenChange={(open) => {
                    if (!open) {
                        setCancelTargetId(null);
                        setCancelReason("");
                    }
                }}
            >
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Cancel simulated transport booking</DialogTitle>
                        <DialogDescription>
                            Provide a cancellation reason (minimum 5 characters). This is recorded in the
                            booking history and audit log.
                        </DialogDescription>
                    </DialogHeader>
                    <Input
                        aria-label="Cancellation reason"
                        placeholder="Reason for cancelling simulated booking"
                        value={cancelReason}
                        onChange={(e) => setCancelReason(e.target.value)}
                    />
                    <DialogFooter>
                        <Button
                            variant="outline"
                            onClick={() => {
                                setCancelTargetId(null);
                                setCancelReason("");
                            }}
                        >
                            Keep booking
                        </Button>
                        <Button
                            variant="destructive"
                            disabled={cancelBooking.isPending || cancelReason.trim().length < 5}
                            onClick={() => void handleConfirmCancel()}
                        >
                            Confirm cancellation
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </Card>
    );
}
