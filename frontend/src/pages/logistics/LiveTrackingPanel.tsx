import { AlertTriangle, MapPin, Navigation, Radio, WifiOff } from "lucide-react";
import { Suspense, lazy, useState } from "react";

import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
    useAssignmentGpsProgress,
    useAssignmentGpsStream,
    useGpsStatus,
    useSubmitManualTestGps,
} from "@/hooks/api/useGps";
import { useCurrentUser } from "@/hooks/api/usePlatform";
import type { RouteStopItem, TransportAssignmentItem } from "@/types/logistics";

const RouteMap = lazy(() =>
    import("@/pages/logistics/RouteMap").then((m) => ({ default: m.RouteMap })),
);

interface LiveTrackingPanelProps {
    assignments: TransportAssignmentItem[];
    selectedAssignmentId: string | null;
    onSelectAssignment: (assignmentId: string | null) => void;
}

export function LiveTrackingPanel({
    assignments,
    selectedAssignmentId,
    onSelectAssignment,
}: LiveTrackingPanelProps) {
    const currentUser = useCurrentUser();
    const canSubmitManualTest = Boolean(
        currentUser.data?.roles?.some((r) =>
            ["platform_admin", "admin", "logistics_coordinator"].includes(r),
        ),
    );
    const gpsStatus = useGpsStatus(Boolean(currentUser.data));
    const progress = useAssignmentGpsProgress(selectedAssignmentId, Boolean(currentUser.data));
    useAssignmentGpsStream(selectedAssignmentId, Boolean(currentUser.data));
    const submitManual = useSubmitManualTestGps();

    const [testLat, setTestLat] = useState("");
    const [testLon, setTestLon] = useState("");

    const mapStops: RouteStopItem[] = (progress.data?.stops ?? []).map((s, idx) => ({
        stop_order: idx + 1,
        stop_type: s.stop_type,
        location_id: s.location_id,
        label: s.label,
        city: s.city,
        latitude: String(s.latitude),
        longitude: String(s.longitude),
    }));

    const vehiclePosition = progress.data?.latest_location
        ? {
              latitude: Number(progress.data.latest_location.latitude),
              longitude: Number(progress.data.latest_location.longitude),
              label: `Assignment ${progress.data.assignment_id.slice(0, 8)}`,
              sourceBadge: progress.data.tracking_source_badge,
              updatedAt: progress.data.last_gps_update_at,
          }
        : null;

    const handleManualTest = (e: React.FormEvent) => {
        e.preventDefault();
        if (!selectedAssignmentId) return;
        const lat = Number(testLat);
        const lon = Number(testLon);
        if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;
        submitManual.mutate({
            assignmentId: selectedAssignmentId,
            latitude: lat,
            longitude: lon,
        });
    };

    return (
        <Card>
            <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                        <CardTitle className="flex items-center gap-2 text-base">
                            <Navigation className="size-4" aria-hidden="true" />
                            Live GPS Tracking & Route Progress
                        </CardTitle>
                        <CardDescription>
                            Real-time SSE + polling position updates. Human delivery confirmation remains
                            mandatory.
                        </CardDescription>
                    </div>
                    {gpsStatus.data ? (
                        <Badge variant="outline">
                            Provider mode: {gpsStatus.data.configured_mode}
                        </Badge>
                    ) : null}
                </div>
            </CardHeader>
            <CardContent className="space-y-4">
                <div className="flex flex-wrap items-center gap-2">
                    <label htmlFor="live-tracking-assignment" className="text-xs font-medium">
                        Assignment
                    </label>
                    <select
                        id="live-tracking-assignment"
                        aria-label="Select assignment for live tracking"
                        className="h-9 min-w-[240px] rounded-md border bg-background px-2.5 text-sm"
                        value={selectedAssignmentId ?? ""}
                        onChange={(e) => onSelectAssignment(e.target.value || null)}
                    >
                        <option value="">Select an assignment…</option>
                        {assignments.map((a) => (
                            <option key={a.id} value={a.id}>
                                {a.id.slice(0, 8)} · {a.status} ({a.execution_mode})
                            </option>
                        ))}
                    </select>
                </div>

                {!selectedAssignmentId ? (
                    <EmptyState
                        icon={MapPin}
                        title="No assignment selected for live tracking"
                        description="Select an authorised transport assignment above to view GPS status, route progress, and live map position."
                    />
                ) : progress.isLoading ? (
                    <p className="text-sm text-muted-foreground">Loading live tracking…</p>
                ) : progress.isError ? (
                    <EmptyState
                        icon={WifiOff}
                        title="Live tracking unavailable"
                        description={progress.error.message}
                    />
                ) : progress.data ? (
                    <div className="space-y-4">
                        <div className="flex flex-wrap items-center gap-2 text-xs">
                            <Badge
                                variant={
                                    progress.data.tracking_source_badge === "LIVE GPS"
                                        ? "default"
                                        : "secondary"
                                }
                            >
                                {progress.data.tracking_source_badge}
                            </Badge>
                            <Badge variant="outline">
                                Status: {progress.data.assignment_status}
                            </Badge>
                            <Badge variant="outline">
                                Progress: {progress.data.completed_stops}/{progress.data.total_stops} stops (
                                {progress.data.progress_pct}%)
                            </Badge>
                            {progress.data.device_connected ? (
                                <Badge variant="outline" className="gap-1">
                                    <Radio className="size-3" aria-hidden="true" /> Device connected
                                </Badge>
                            ) : (
                                <Badge variant="secondary" className="gap-1">
                                    <WifiOff className="size-3" aria-hidden="true" /> Device disconnected
                                </Badge>
                            )}
                            {progress.data.last_gps_update_at ? (
                                <span className="text-muted-foreground">
                                    Last update: {new Date(progress.data.last_gps_update_at).toLocaleString()}
                                </span>
                            ) : null}
                        </div>

                        {progress.data.is_stale ? (
                            <div
                                role="alert"
                                className="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900"
                            >
                                <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                                <span>
                                    Stale GPS reading: no recent position update received within the
                                    configured freshness window.
                                </span>
                            </div>
                        ) : null}

                        {!progress.data.latest_location ? (
                            <EmptyState
                                icon={MapPin}
                                title="No GPS coordinates received yet"
                                description="Waiting for authenticated device coordinates or a manual test submission. No fake moving marker is shown."
                            />
                        ) : (
                            <div className="rounded-md border bg-muted/30 p-3 text-xs space-y-1">
                                <p>
                                    Current position:{" "}
                                    <strong>
                                        {progress.data.latest_location.latitude},{" "}
                                        {progress.data.latest_location.longitude}
                                    </strong>
                                    {progress.data.latest_location.speed_kmh != null
                                        ? ` · Speed ${progress.data.latest_location.speed_kmh} km/h`
                                        : ""}
                                </p>
                                {progress.data.remaining_distance_km != null ? (
                                    <p className="text-muted-foreground">
                                        Estimated remaining: {progress.data.remaining_distance_km} km ·{" "}
                                        {progress.data.estimated_duration_min} min
                                        {progress.data.estimated_arrival_at
                                            ? ` (ETA ${new Date(progress.data.estimated_arrival_at).toLocaleTimeString()})`
                                            : ""}
                                    </p>
                                ) : null}
                                {progress.data.estimate_note ? (
                                    <p className="text-muted-foreground">{progress.data.estimate_note}</p>
                                ) : null}
                            </div>
                        )}

                        {(progress.data.stops?.length ?? 0) > 0 ? (
                            <ul className="grid gap-2 sm:grid-cols-2 text-xs">
                                {(progress.data.stops ?? []).map((s) => (
                                    <li key={`${s.stop_type}-${s.location_id}`} className="rounded border p-2.5">
                                        <div className="flex items-center justify-between">
                                            <span className="font-medium uppercase">{s.stop_type}</span>
                                            <Badge variant={s.status === "completed" ? "default" : "outline"}>
                                                {s.status}
                                            </Badge>
                                        </div>
                                        <p className="text-muted-foreground mt-0.5">
                                            {s.label} ({s.city})
                                        </p>
                                    </li>
                                ))}
                            </ul>
                        ) : null}

                        <Suspense fallback={<p className="text-xs text-muted-foreground">Loading live map…</p>}>
                            <RouteMap stops={mapStops} vehiclePosition={vehiclePosition} />
                        </Suspense>

                        {canSubmitManualTest ? (
                            <form
                                onSubmit={handleManualTest}
                                className="flex flex-wrap items-center gap-2 border-t pt-3 text-xs"
                            >
                                <span className="font-medium">Submit MANUAL TEST location:</span>
                                <Input
                                    aria-label="Manual test latitude"
                                    placeholder="Latitude (e.g. 12.9716)"
                                    value={testLat}
                                    onChange={(e) => setTestLat(e.target.value)}
                                    className="w-40"
                                />
                                <Input
                                    aria-label="Manual test longitude"
                                    placeholder="Longitude (e.g. 77.5946)"
                                    value={testLon}
                                    onChange={(e) => setTestLon(e.target.value)}
                                    className="w-40"
                                />
                                <Button type="submit" size="sm" variant="outline" disabled={submitManual.isPending}>
                                    {submitManual.isPending ? "Submitting…" : "Send manual test point"}
                                </Button>
                                {submitManual.isError ? (
                                    <span className="text-destructive">{submitManual.error.message}</span>
                                ) : null}
                            </form>
                        ) : null}
                    </div>
                ) : null}
            </CardContent>
        </Card>
    );
}
