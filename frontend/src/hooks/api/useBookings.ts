import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { GpsLocationRecord } from "@/hooks/api/useGps";
import { apiClient } from "@/services/api/client";
import type { PaginatedResult } from "@/types/logistics";

export interface TransportProviderItem {
    provider_id: string;
    name: string;
    provider_mode: "simulation" | "live";
    is_available: boolean;
    is_default: boolean;
    description: string;
}

export interface TransportProviderStatusRecord {
    active_provider_id: string;
    active_mode: "simulation" | "live";
    live_booking_enabled: boolean;
    sandbox_healthy: boolean;
    notice: string;
    providers: TransportProviderItem[];
}

export interface TransportBookingRecord {
    id: string;
    assignment_id: string;
    partner_id: string;
    vehicle_id: string | null;
    provider_id: string;
    provider_mode: string;
    internal_reference: string;
    provider_booking_reference: string | null;
    status: string;
    simulation_label: string;
    pickup_location_id: string | null;
    delivery_location_id: string | null;
    scheduled_pickup_at: string | null;
    estimated_delivery_at: string | null;
    actual_pickup_at: string | null;
    actual_completion_at: string | null;
    cancelled_at: string | null;
    cancellation_reason: string | null;
    failure_reason: string | null;
    created_at: string;
    updated_at: string;
}

export interface TransportBookingHistoryItem {
    id: string;
    booking_id: string;
    from_status: string | null;
    to_status: string;
    actor_type: string;
    actor_user_id: string | null;
    reason: string | null;
    simulation_label: string;
    created_at: string;
}

export interface TransportBookingDetailRecord extends TransportBookingRecord {
    partner_name: string | null;
    vehicle_type: string | null;
    donation_id: string | null;
    latest_gps_location: GpsLocationRecord | null;
    gps_source_badge: string | null;
    history: TransportBookingHistoryItem[];
}

export interface TransportBookingAdminStatsRecord {
    total_bookings: number;
    active_bookings: number;
    confirmed_bookings: number;
    cancelled_bookings: number;
    failed_bookings: number;
    recent_failed_bookings: TransportBookingRecord[];
}

export function useTransportProviderStatus(enabled = true) {
    return useQuery({
        queryKey: ["transport-providers", "status"] as const,
        queryFn: () =>
            apiClient.get<TransportProviderStatusRecord>("/api/v1/transport-providers/status"),
        enabled,
        retry: false,
    });
}

export function useTransportBookings(enabled = true) {
    return useQuery({
        queryKey: ["transport-bookings", "list"] as const,
        queryFn: () =>
            apiClient.get<PaginatedResult<TransportBookingRecord>>("/api/v1/transport-bookings"),
        enabled,
        retry: false,
    });
}

export function useTransportBookingDetail(bookingId: string | null, enabled = true) {
    return useQuery({
        queryKey: ["transport-bookings", "detail", bookingId] as const,
        queryFn: () =>
            apiClient.get<TransportBookingDetailRecord>(`/api/v1/transport-bookings/${bookingId}`),
        enabled: enabled && Boolean(bookingId),
        retry: false,
    });
}

export function useTransportBookingStats(enabled = true) {
    return useQuery({
        queryKey: ["transport-bookings", "stats"] as const,
        queryFn: () =>
            apiClient.get<TransportBookingAdminStatsRecord>("/api/v1/transport-bookings/stats"),
        enabled,
        retry: false,
    });
}

export function useRequestBooking() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (payload: { assignment_id: string; notes?: string }) =>
            apiClient.post<TransportBookingDetailRecord>("/api/v1/transport-bookings", payload),
        onSuccess: () => {
            void qc.invalidateQueries({ queryKey: ["transport-bookings"] });
        },
    });
}

export function useConfirmBooking() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ bookingId, reason }: { bookingId: string; reason?: string }) =>
            apiClient.post<TransportBookingDetailRecord>(
                `/api/v1/transport-bookings/${bookingId}/confirm`,
                { reason },
            ),
        onSuccess: (_d, vars) => {
            void qc.invalidateQueries({ queryKey: ["transport-bookings"] });
            void qc.invalidateQueries({ queryKey: ["transport-bookings", "detail", vars.bookingId] });
        },
    });
}

export function useCancelBooking() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ bookingId, reason }: { bookingId: string; reason: string }) =>
            apiClient.post<TransportBookingDetailRecord>(
                `/api/v1/transport-bookings/${bookingId}/cancel`,
                { reason },
            ),
        onSuccess: (_d, vars) => {
            void qc.invalidateQueries({ queryKey: ["transport-bookings"] });
            void qc.invalidateQueries({ queryKey: ["transport-bookings", "detail", vars.bookingId] });
        },
    });
}

export function useRetryBooking() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ bookingId, reason }: { bookingId: string; reason?: string }) =>
            apiClient.post<TransportBookingDetailRecord>(
                `/api/v1/transport-bookings/${bookingId}/retry`,
                { simulate_outcome: "ok", reason },
            ),
        onSuccess: (_d, vars) => {
            void qc.invalidateQueries({ queryKey: ["transport-bookings"] });
            void qc.invalidateQueries({ queryKey: ["transport-bookings", "detail", vars.bookingId] });
        },
    });
}
