import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/services/api/client";

export interface AdminAuditEventRecord {
    id: string;
    entity_type: string;
    entity_id: string;
    action: string;
    actor_type: string;
    actor_user_id: string | null;
    reason: string | null;
    before_state: Record<string, unknown> | null;
    after_state: Record<string, unknown> | null;
    created_at: string;
}

export interface AdminOverviewRecord {
    total_users: number;
    active_users: number;
    suspended_users: number;
    email_verified_users: number;
    unverified_users: number;
    total_organisations: number;
    active_organisations: number;
    suspended_organisations: number;
    ngo_verification_summary: Record<string, number>;
    recent_admin_activity: AdminAuditEventRecord[];
}

export interface AdminUserSummaryRecord {
    id: string;
    email: string;
    full_name: string;
    is_active: boolean;
    is_verified: boolean;
    email_verified: boolean;
    is_demo: boolean;
    roles: string[];
    last_login_at: string | null;
    suspended_at: string | null;
    suspended_reason: string | null;
    created_at: string;
}

export interface AdminUserMembershipRecord {
    id: string;
    organisation_id: string;
    organisation_name: string;
    org_type: string;
    role: string;
    is_active: boolean;
    created_at: string;
}

export interface AdminRoleAssignmentRecord {
    id: string;
    role_id: string;
    role_name: string;
    is_active: boolean;
    granted_by_user_id: string | null;
    created_at: string;
    expires_at: string | null;
}

export interface AdminUserDetailRecord extends AdminUserSummaryRecord {
    email_verified_at: string | null;
    suspended_by_user_id: string | null;
    updated_at: string;
    memberships: AdminUserMembershipRecord[];
    role_assignments: AdminRoleAssignmentRecord[];
}

export interface AdminOrganisationSummaryRecord {
    id: string;
    name: string;
    org_type: string;
    registration_number: string | null;
    contact_email: string | null;
    is_active: boolean;
    is_demo: boolean;
    ngo_verification_status: string | null;
    has_donor_profile: boolean;
    member_count: number;
    suspended_at: string | null;
    suspended_reason: string | null;
    created_at: string;
}

export interface AdminOrganisationMemberRecord {
    id: string;
    user_id: string;
    user_email: string;
    user_full_name: string;
    role: string;
    is_active: boolean;
    created_at: string;
}

export interface AdminOrganisationDetailRecord extends AdminOrganisationSummaryRecord {
    contact_phone: string | null;
    website: string | null;
    suspended_by_user_id: string | null;
    updated_at: string;
    memberships: AdminOrganisationMemberRecord[];
    recent_audit_events: AdminAuditEventRecord[];
}

export interface AdminRoleInfoRecord {
    id: string;
    name: string;
    description: string | null;
    is_system: boolean;
    permissions: Array<{ permission_key: string; description: string | null }>;
}

export interface PaginatedAdminResponse<T> {
    items: T[];
    total: number;
    limit: number;
    offset: number;
}

export function useAdminOverview(enabled = true) {
    return useQuery({
        queryKey: ["admin", "overview"] as const,
        queryFn: () => apiClient.get<AdminOverviewRecord>("/api/v1/admin/overview"),
        enabled,
        retry: false,
    });
}

export function useAdminUsers(
    params: {
        q?: string;
        is_active?: boolean;
        email_verified?: boolean;
        role?: string;
        limit?: number;
        offset?: number;
    },
    enabled = true,
) {
    const qs = new URLSearchParams();
    if (params.q) qs.set("q", params.q);
    if (params.is_active !== undefined) qs.set("is_active", String(params.is_active));
    if (params.email_verified !== undefined) qs.set("email_verified", String(params.email_verified));
    if (params.role) qs.set("role", params.role);
    qs.set("limit", String(params.limit ?? 20));
    qs.set("offset", String(params.offset ?? 0));

    return useQuery({
        queryKey: ["admin", "users", params] as const,
        queryFn: () =>
            apiClient.get<PaginatedAdminResponse<AdminUserSummaryRecord>>(
                `/api/v1/admin/users?${qs.toString()}`,
            ),
        enabled,
        retry: false,
    });
}

export function useAdminUserDetail(userId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["admin", "user", userId] as const,
        queryFn: () => apiClient.get<AdminUserDetailRecord>(`/api/v1/admin/users/${userId}`),
        enabled: enabled && Boolean(userId),
        retry: false,
    });
}

export function useSuspendUser() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ userId, reason }: { userId: string; reason: string }) =>
            apiClient.patch<AdminUserDetailRecord>(`/api/v1/admin/users/${userId}/suspend`, {
                reason,
            }),
        onSuccess: (_data, vars) => {
            void qc.invalidateQueries({ queryKey: ["admin", "users"] });
            void qc.invalidateQueries({ queryKey: ["admin", "user", vars.userId] });
            void qc.invalidateQueries({ queryKey: ["admin", "overview"] });
            void qc.invalidateQueries({ queryKey: ["admin", "audit"] });
        },
    });
}

export function useReactivateUser() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ userId, reason }: { userId: string; reason: string }) =>
            apiClient.patch<AdminUserDetailRecord>(`/api/v1/admin/users/${userId}/reactivate`, {
                reason,
            }),
        onSuccess: (_data, vars) => {
            void qc.invalidateQueries({ queryKey: ["admin", "users"] });
            void qc.invalidateQueries({ queryKey: ["admin", "user", vars.userId] });
            void qc.invalidateQueries({ queryKey: ["admin", "overview"] });
            void qc.invalidateQueries({ queryKey: ["admin", "audit"] });
        },
    });
}

export function useAdminOrganisations(
    params: { q?: string; org_type?: string; is_active?: boolean; limit?: number; offset?: number },
    enabled = true,
) {
    const qs = new URLSearchParams();
    if (params.q) qs.set("q", params.q);
    if (params.org_type) qs.set("org_type", params.org_type);
    if (params.is_active !== undefined) qs.set("is_active", String(params.is_active));
    qs.set("limit", String(params.limit ?? 20));
    qs.set("offset", String(params.offset ?? 0));

    return useQuery({
        queryKey: ["admin", "organisations", params] as const,
        queryFn: () =>
            apiClient.get<PaginatedAdminResponse<AdminOrganisationSummaryRecord>>(
                `/api/v1/admin/organisations?${qs.toString()}`,
            ),
        enabled,
        retry: false,
    });
}

export function useAdminOrganisationDetail(orgId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["admin", "organisation", orgId] as const,
        queryFn: () =>
            apiClient.get<AdminOrganisationDetailRecord>(`/api/v1/admin/organisations/${orgId}`),
        enabled: enabled && Boolean(orgId),
        retry: false,
    });
}

export function useSuspendOrganisation() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ organisationId, reason }: { organisationId: string; reason: string }) =>
            apiClient.patch<AdminOrganisationDetailRecord>(
                `/api/v1/admin/organisations/${organisationId}/suspend`,
                { reason },
            ),
        onSuccess: (_data, vars) => {
            void qc.invalidateQueries({ queryKey: ["admin", "organisations"] });
            void qc.invalidateQueries({ queryKey: ["admin", "organisation", vars.organisationId] });
            void qc.invalidateQueries({ queryKey: ["admin", "overview"] });
            void qc.invalidateQueries({ queryKey: ["admin", "audit"] });
        },
    });
}

export function useReactivateOrganisation() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ organisationId, reason }: { organisationId: string; reason: string }) =>
            apiClient.patch<AdminOrganisationDetailRecord>(
                `/api/v1/admin/organisations/${organisationId}/reactivate`,
                { reason },
            ),
        onSuccess: (_data, vars) => {
            void qc.invalidateQueries({ queryKey: ["admin", "organisations"] });
            void qc.invalidateQueries({ queryKey: ["admin", "organisation", vars.organisationId] });
            void qc.invalidateQueries({ queryKey: ["admin", "overview"] });
            void qc.invalidateQueries({ queryKey: ["admin", "audit"] });
        },
    });
}

export function useAdminRoles(enabled = true) {
    return useQuery({
        queryKey: ["admin", "roles"] as const,
        queryFn: () => apiClient.get<AdminRoleInfoRecord[]>("/api/v1/admin/roles"),
        enabled,
        retry: false,
    });
}

export function useAssignUserRole() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            userId,
            roleName,
            reason,
            confirm = true,
        }: {
            userId: string;
            roleName: string;
            reason: string;
            confirm?: boolean;
        }) =>
            apiClient.post<AdminRoleAssignmentRecord>(`/api/v1/admin/users/${userId}/roles`, {
                role_name: roleName,
                reason,
                confirm,
            }),
        onSuccess: (_data, vars) => {
            void qc.invalidateQueries({ queryKey: ["admin", "users"] });
            void qc.invalidateQueries({ queryKey: ["admin", "user", vars.userId] });
            void qc.invalidateQueries({ queryKey: ["admin", "audit"] });
        },
    });
}

export function useRevokeUserRole() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            userId,
            roleId,
            reason,
        }: {
            userId: string;
            roleId: string;
            reason: string;
        }) =>
            apiClient.delete<AdminRoleAssignmentRecord>(
                `/api/v1/admin/users/${userId}/roles/${roleId}?reason=${encodeURIComponent(reason)}`,
            ),
        onSuccess: (_data, vars) => {
            void qc.invalidateQueries({ queryKey: ["admin", "users"] });
            void qc.invalidateQueries({ queryKey: ["admin", "user", vars.userId] });
            void qc.invalidateQueries({ queryKey: ["admin", "audit"] });
        },
    });
}

export function useAdminAudit(
    params: { entity_type?: string; action?: string; limit?: number; offset?: number },
    enabled = true,
) {
    const qs = new URLSearchParams();
    if (params.entity_type) qs.set("entity_type", params.entity_type);
    if (params.action) qs.set("action", params.action);
    qs.set("limit", String(params.limit ?? 25));
    qs.set("offset", String(params.offset ?? 0));

    return useQuery({
        queryKey: ["admin", "audit", params] as const,
        queryFn: () =>
            apiClient.get<PaginatedAdminResponse<AdminAuditEventRecord>>(
                `/api/v1/admin/audit?${qs.toString()}`,
            ),
        enabled,
        retry: false,
    });
}
