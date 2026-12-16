import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/services/api/client";
import type {
    AssignmentTrackingItem,
    DistributionVerificationItem,
    OperationalExceptionItem,
    PaginatedResult,
    PickupPlanItem,
    RouteRecommendationItem,
    TransportAssignmentItem,
} from "@/types/logistics";

export const logisticsKeys = {
    all: ["logistics"] as const,
    pickupPlans: () => ["logistics", "pickup-plans"] as const,
    assignments: () => ["logistics", "assignments"] as const,
    tracking: (id: string) => ["logistics", "tracking", id] as const,
    verifications: () => ["verifications", "list"] as const,
    exceptions: () => ["exceptions", "list"] as const,
};

export function usePickupPlans() {
    return useQuery({
        queryKey: logisticsKeys.pickupPlans(),
        queryFn: ({ signal }) =>
            apiClient.get<PaginatedResult<PickupPlanItem>>("/api/v1/logistics/pickup-plans", { signal }),
        retry: false,
    });
}

export function useTransportAssignments() {
    return useQuery({
        queryKey: logisticsKeys.assignments(),
        queryFn: ({ signal }) =>
            apiClient.get<PaginatedResult<TransportAssignmentItem>>("/api/v1/logistics/assignments", { signal }),
        retry: false,
    });
}

export function useAssignmentTracking(assignmentId: string | null) {
    return useQuery({
        queryKey: logisticsKeys.tracking(assignmentId ?? "none"),
        enabled: Boolean(assignmentId),
        queryFn: ({ signal }) =>
            apiClient.get<AssignmentTrackingItem>(`/api/v1/logistics/assignments/${assignmentId}/tracking`, {
                signal,
            }),
        retry: false,
    });
}

export function useOptimizeRoute() {
    return useMutation({
        mutationFn: (payload: { donation_ids: string[]; ngo_profile_ids?: string[] }) =>
            apiClient.post<RouteRecommendationItem>("/api/v1/logistics/routes/optimize", payload),
    });
}

export function useDistributionVerifications() {
    return useQuery({
        queryKey: logisticsKeys.verifications(),
        queryFn: ({ signal }) =>
            apiClient.get<PaginatedResult<DistributionVerificationItem>>("/api/v1/verifications", { signal }),
        retry: false,
    });
}

export function useOperationalExceptions() {
    return useQuery({
        queryKey: logisticsKeys.exceptions(),
        queryFn: ({ signal }) =>
            apiClient.get<PaginatedResult<OperationalExceptionItem>>("/api/v1/exceptions", { signal }),
        retry: false,
    });
}

export function useResolveException() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({ id, status, resolution_notes }: { id: string; status: string; resolution_notes: string }) =>
            apiClient.post<OperationalExceptionItem>(`/api/v1/exceptions/${id}/resolve`, {
                status,
                resolution_notes,
            }),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: logisticsKeys.exceptions() });
        },
    });
}

export interface TransportPartnerItem {
    id: string;
    organisation_id: string | null;
    name: string;
    partner_type: string;
    contact_phone: string | null;
    contact_email: string | null;
    is_active: boolean;
    is_demo: boolean;
}

export interface VehicleItem {
    id: string;
    partner_id: string;
    vehicle_type: string;
    registration_plate: string | null;
    max_payload_kg: string;
    is_refrigerated: boolean;
    is_active: boolean;
}

export function useTransportPartners(enabled = true) {
    return useQuery({
        queryKey: ["logistics", "partners"] as const,
        queryFn: ({ signal }) =>
            apiClient.get<TransportPartnerItem[]>("/api/v1/logistics/partners", { signal }),
        enabled,
        retry: false,
    });
}

export function useVehicles(partnerId?: string, enabled = true) {
    return useQuery({
        queryKey: ["logistics", "vehicles", partnerId ?? "all"] as const,
        queryFn: ({ signal }) =>
            apiClient.get<VehicleItem[]>("/api/v1/logistics/vehicles", {
                query: { partner_id: partnerId || undefined },
                signal,
            }),
        enabled,
        retry: false,
    });
}

export function useCreatePickupPlan() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (payload: {
            donation_id: string;
            ngo_profile_id: string;
            pickup_location_id: string;
            dropoff_location_id: string;
            scheduled_pickup_at: string;
            scheduled_dropoff_at: string;
        }) => apiClient.post<PickupPlanItem>("/api/v1/logistics/pickup-plans", payload),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: logisticsKeys.pickupPlans() });
            void queryClient.invalidateQueries({ queryKey: ["donations"] });
        },
    });
}

export function useCreateTransportAssignment() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (payload: {
            donation_id: string;
            pickup_plan_id?: string | null;
            partner_id: string;
            vehicle_id?: string | null;
            execution_mode: "simulation" | "live";
            notes?: string | null;
        }) => apiClient.post<TransportAssignmentItem>("/api/v1/logistics/assignments", payload),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: logisticsKeys.assignments() });
            void queryClient.invalidateQueries({ queryKey: ["donations"] });
        },
    });
}

export function useUpdateAssignmentStatus() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({
            assignmentId,
            status,
            reason,
        }: {
            assignmentId: string;
            status: string;
            reason?: string;
        }) =>
            apiClient.patch<TransportAssignmentItem>(
                `/api/v1/logistics/assignments/${assignmentId}/status`,
                { status, reason },
            ),
        onSuccess: (_, vars) => {
            void queryClient.invalidateQueries({ queryKey: logisticsKeys.assignments() });
            void queryClient.invalidateQueries({
                queryKey: logisticsKeys.tracking(vars.assignmentId),
            });
            void queryClient.invalidateQueries({ queryKey: ["donations"] });
        },
    });
}

export function useRecordTrackingEvent() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({
            assignmentId,
            event_type,
            reason,
        }: {
            assignmentId: string;
            event_type: string;
            reason?: string;
        }) =>
            apiClient.post<AssignmentTrackingItem>(
                `/api/v1/logistics/assignments/${assignmentId}/tracking`,
                { event_type, reason },
            ),
        onSuccess: (_, vars) => {
            void queryClient.invalidateQueries({ queryKey: logisticsKeys.assignments() });
            void queryClient.invalidateQueries({
                queryKey: logisticsKeys.tracking(vars.assignmentId),
            });
            void queryClient.invalidateQueries({ queryKey: ["donations"] });
        },
    });
}

export function useCreateDeliveryConfirmation() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (payload: {
            donation_id: string;
            assignment_id?: string | null;
            ngo_profile_id: string;
            confirmation_type: "pickup" | "delivery";
            received_weight_kg: number;
            recipient_representative?: string | null;
            evidence_description?: string | null;
            condition_notes?: string | null;
            confirmed_at: string;
        }) => apiClient.post<{ id: string }>("/api/v1/verifications/delivery-confirmations", payload),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: logisticsKeys.verifications() });
        },
    });
}

export function useCreateDistributionVerification() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (payload: {
            donation_id: string;
            assignment_id?: string | null;
            delivery_confirmation_id?: string | null;
            verified_weight_kg: number;
            verification_notes?: string | null;
        }) => apiClient.post<DistributionVerificationItem>("/api/v1/verifications", payload),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: logisticsKeys.verifications() });
        },
    });
}

export function useReviewDistributionVerification() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({
            verificationId,
            payload,
        }: {
            verificationId: string;
            payload: {
                status: "under_review" | "verified" | "disputed" | "rejected";
                verified_weight_kg: number;
                beneficiaries_reached: number;
                ngo_profile_id?: string | null;
                verification_notes?: string | null;
            };
        }) =>
            apiClient.post<DistributionVerificationItem>(
                `/api/v1/verifications/${verificationId}/review`,
                payload,
            ),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: logisticsKeys.verifications() });
            void queryClient.invalidateQueries({ queryKey: ["donations"] });
            void queryClient.invalidateQueries({ queryKey: ["impact"] });
        },
    });
}
