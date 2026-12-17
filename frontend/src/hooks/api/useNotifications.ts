import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/services/api/client";

export type NotificationCategory =
    | "donations"
    | "food_safety"
    | "ngo_matching"
    | "logistics"
    | "verification"
    | "ai_agents"
    | "account";

export const NOTIFICATION_CATEGORY_LABELS: Record<NotificationCategory, string> = {
    donations: "Donations",
    food_safety: "Food Safety",
    ngo_matching: "NGO Matching",
    logistics: "Logistics",
    verification: "Verification",
    ai_agents: "AI Agents",
    account: "Account",
};

export interface NotificationItemRecord {
    id: string;
    recipient_user_id: string;
    organisation_id: string | null;
    notification_type: string;
    category: NotificationCategory;
    title: string;
    message: string;
    related_entity_type: string | null;
    related_entity_id: string | null;
    action_url: string | null;
    metadata: Record<string, unknown> | null;
    is_read: boolean;
    read_at: string | null;
    email_sent: boolean;
    email_sent_at: string | null;
    created_at: string;
    updated_at: string;
}

export interface NotificationListResponse {
    items: NotificationItemRecord[];
    total: number;
    unread_count: number;
    limit: intOrNumber;
    offset: number;
}

type intOrNumber = number;

export interface NotificationPreferenceRecord {
    user_id: string;
    in_app_enabled: boolean;
    email_enabled: boolean;
    donations_enabled: boolean;
    food_safety_enabled: boolean;
    ngo_matching_enabled: boolean;
    logistics_enabled: boolean;
    verification_enabled: boolean;
    ai_agents_enabled: boolean;
    account_security_enabled: boolean;
    updated_at: string | null;
}

export type NotificationPreferenceUpdateInput = Omit<
    NotificationPreferenceRecord,
    "user_id" | "updated_at"
>;

export const DEFAULT_UNREAD_POLL_MS = 30_000;

export function useUnreadNotificationCount(
    enabled = true,
    pollIntervalMs: number = DEFAULT_UNREAD_POLL_MS,
) {
    return useQuery({
        queryKey: ["notifications", "unread-count"] as const,
        queryFn: ({ signal }) =>
            apiClient.get<{ unread_count: number }>("/api/v1/notifications/unread-count", { signal }),
        enabled,
        refetchInterval: enabled ? pollIntervalMs : false,
        refetchOnWindowFocus: true,
        retry: false,
    });
}

export function useNotifications(params: {
    category?: NotificationCategory | null;
    unreadOnly?: boolean;
    limit?: number;
    offset?: number;
    enabled?: boolean;
}) {
    const { category = null, unreadOnly = false, limit = 20, offset = 0, enabled = true } = params;
    return useQuery({
        queryKey: ["notifications", "list", category ?? "all", unreadOnly, limit, offset] as const,
        queryFn: ({ signal }) =>
            apiClient.get<NotificationListResponse>("/api/v1/notifications", {
                signal,
                query: {
                    category: category ?? undefined,
                    unread_only: unreadOnly ? true : undefined,
                    limit,
                    offset,
                },
            }),
        enabled,
        retry: false,
    });
}

export function useMarkNotificationRead() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (notificationId: string) =>
            apiClient.patch<NotificationItemRecord>(`/api/v1/notifications/${notificationId}/read`, {}),
        onSuccess: () => {
            void qc.invalidateQueries({ queryKey: ["notifications"] });
        },
    });
}

export function useMarkAllNotificationsRead() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: () =>
            apiClient.patch<{ marked_count: number }>("/api/v1/notifications/read-all", {}),
        onSuccess: () => {
            void qc.invalidateQueries({ queryKey: ["notifications"] });
        },
    });
}

export function useDeleteNotification() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (notificationId: string) =>
            apiClient.delete<{ message: string }>(`/api/v1/notifications/${notificationId}`),
        onSuccess: () => {
            void qc.invalidateQueries({ queryKey: ["notifications"] });
        },
    });
}

export function useNotificationPreferences(enabled = true) {
    return useQuery({
        queryKey: ["notifications", "preferences"] as const,
        queryFn: ({ signal }) =>
            apiClient.get<NotificationPreferenceRecord>("/api/v1/notifications/preferences", { signal }),
        enabled,
        retry: false,
    });
}

export function useUpdateNotificationPreferences() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (payload: NotificationPreferenceUpdateInput) =>
            apiClient.put<NotificationPreferenceRecord>("/api/v1/notifications/preferences", payload),
        onSuccess: (updated) => {
            qc.setQueryData(["notifications", "preferences"], updated);
        },
    });
}
