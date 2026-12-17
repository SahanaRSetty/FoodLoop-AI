import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

import { env } from "@/config/env";
import { AUTH_TOKEN_STORAGE_KEY, apiClient } from "@/services/api/client";

export interface GpsDeviceRecord {
    id: string;
    device_identifier: string;
    label: string;
    partner_id: string;
    vehicle_id: string;
    credential_prefix: string;
    is_active: boolean;
    is_revoked: boolean;
    revoked_at: string | null;
    revoked_reason: string | null;
    last_seen_at: string | null;
    device_metadata: Record<string, unknown> | null;
    created_at: string;
    updated_at: string;
}

export interface GpsDeviceWithSecretRecord extends GpsDeviceRecord {
    device_secret: string;
}

export interface GpsLocationRecord {
    id: string;
    device_id: string | null;
    assignment_id: string;
    vehicle_id: string | null;
    latitude: string | number;
    longitude: string | number;
    recorded_at: string;
    received_at: string;
    speed_kmh: string | number | null;
    heading_deg: string | number | null;
    accuracy_m: string | number | null;
    provider_source: "simulation" | "device" | "manual_test";
    validation_status: string;
    created_at: string;
}

export interface GpsRouteStopProgressRecord {
    stop_type: "pickup" | "dropoff";
    location_id: string;
    label: string;
    city: string;
    latitude: string | number;
    longitude: string | number;
    status: "completed" | "pending";
}

export interface GpsAssignmentProgressRecord {
    assignment_id: string;
    assignment_status: string;
    execution_mode: string;
    tracking_source_badge: "LIVE GPS" | "SIMULATION" | "MANUAL TEST";
    device_id: string | null;
    device_connected: boolean;
    is_stale: boolean;
    last_gps_update_at: string | null;
    latest_location: GpsLocationRecord | null;
    stops: GpsRouteStopProgressRecord[];
    completed_stops: number;
    total_stops: number;
    progress_pct: number;
    remaining_distance_km: number | null;
    estimated_duration_min: number | null;
    estimated_arrival_at: string | null;
    is_road_distance: boolean;
    estimate_note: string | null;
    delivery_confirmed: boolean;
}

export interface GpsTrackingStatusRecord {
    configured_mode: "simulation" | "device" | "manual_test";
    provider_name: string;
    stale_after_seconds: number;
    max_speed_kmh: number;
    active_devices: number;
    revoked_devices: number;
}

export function useGpsStatus(enabled = true) {
    return useQuery({
        queryKey: ["gps", "status"] as const,
        queryFn: () => apiClient.get<GpsTrackingStatusRecord>("/api/v1/gps/status"),
        enabled,
        retry: false,
    });
}

export function useAssignmentGpsProgress(assignmentId: string | null, enabled = true) {
    return useQuery({
        queryKey: ["gps", "progress", assignmentId] as const,
        queryFn: () =>
            apiClient.get<GpsAssignmentProgressRecord>(
                `/api/v1/gps/assignments/${assignmentId}/progress`,
            ),
        enabled: enabled && Boolean(assignmentId),
        refetchInterval: 15_000,
        retry: false,
    });
}

export function useAssignmentGpsStream(assignmentId: string | null, enabled = true) {
    const qc = useQueryClient();

    useEffect(() => {
        if (!enabled || !assignmentId || typeof EventSource === "undefined") return;
        const token =
            typeof window !== "undefined" ? window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY) : null;
        if (!token) return;

        const streamUrl = `${env.apiBaseUrl}/api/v1/gps/assignments/${assignmentId}/stream?token=${encodeURIComponent(token)}`;
        const source = new EventSource(streamUrl);

        const handleUpdate = () => {
            void qc.invalidateQueries({ queryKey: ["gps", "progress", assignmentId] });
        };

        source.addEventListener("location", handleUpdate);
        source.addEventListener("snapshot", handleUpdate);
        return () => {
            source.removeEventListener("location", handleUpdate);
            source.removeEventListener("snapshot", handleUpdate);
            source.close();
        };
    }, [assignmentId, enabled, qc]);
}

export function useSubmitManualTestGps() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            assignmentId,
            latitude,
            longitude,
            speed_kmh,
        }: {
            assignmentId: string;
            latitude: number;
            longitude: number;
            speed_kmh?: number;
        }) =>
            apiClient.post<GpsLocationRecord>(
                `/api/v1/gps/assignments/${assignmentId}/manual-test`,
                {
                    assignment_id: assignmentId,
                    latitude,
                    longitude,
                    recorded_at: new Date().toISOString(),
                    speed_kmh,
                },
            ),
        onSuccess: (_data, vars) => {
            void qc.invalidateQueries({ queryKey: ["gps", "progress", vars.assignmentId] });
        },
    });
}

export function useGpsDevices(enabled = true) {
    return useQuery({
        queryKey: ["gps", "devices"] as const,
        queryFn: () => apiClient.get<GpsDeviceRecord[]>("/api/v1/gps/devices"),
        enabled,
        retry: false,
    });
}

export function useRegisterGpsDevice() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (payload: {
            device_identifier: string;
            label: string;
            partner_id: string;
            vehicle_id: string;
        }) => apiClient.post<GpsDeviceWithSecretRecord>("/api/v1/gps/devices", payload),
        onSuccess: () => {
            void qc.invalidateQueries({ queryKey: ["gps", "devices"] });
            void qc.invalidateQueries({ queryKey: ["gps", "status"] });
        },
    });
}

export function useToggleGpsDeviceStatus() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            deviceId,
            isActive,
            reason,
        }: {
            deviceId: string;
            isActive: boolean;
            reason: string;
        }) =>
            apiClient.patch<GpsDeviceRecord>(`/api/v1/gps/devices/${deviceId}/status`, {
                is_active: isActive,
                reason,
            }),
        onSuccess: () => {
            void qc.invalidateQueries({ queryKey: ["gps", "devices"] });
            void qc.invalidateQueries({ queryKey: ["gps", "status"] });
        },
    });
}

export function useRotateGpsDeviceCredential() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (deviceId: string) =>
            apiClient.post<GpsDeviceWithSecretRecord>(
                `/api/v1/gps/devices/${deviceId}/rotate-credential`,
                {},
            ),
        onSuccess: () => {
            void qc.invalidateQueries({ queryKey: ["gps", "devices"] });
        },
    });
}

export function useRevokeGpsDevice() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ deviceId, reason }: { deviceId: string; reason: string }) =>
            apiClient.post<GpsDeviceRecord>(`/api/v1/gps/devices/${deviceId}/revoke`, { reason }),
        onSuccess: () => {
            void qc.invalidateQueries({ queryKey: ["gps", "devices"] });
            void qc.invalidateQueries({ queryKey: ["gps", "status"] });
        },
    });
}
