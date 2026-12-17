import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { AUTH_TOKEN_STORAGE_KEY, apiClient } from "@/services/api/client";
import type { PaginatedResult } from "@/types/logistics";

export interface FoodCategoryItem {
    id: string;
    code: string;
    name: string;
    default_storage: string;
    default_shelf_life_hours: number;
    is_perishable: boolean;
}

export interface DonationItemRecord {
    id: string;
    food_category_id: string;
    name: string;
    quantity: string;
    unit: string;
    estimated_weight_kg: string;
    storage_requirement: string;
    prepared_at?: string | null;
    use_by_at?: string | null;
    temperature_celsius?: string | null;
    allergens?: string[] | null;
    packaging_condition?: string | null;
}

export interface DonationRecord {
    id: string;
    donor_organisation_id: string;
    created_by_user_id?: string;
    pickup_location_id: string;
    title: string;
    description: string | null;
    status: string;
    total_estimated_weight_kg: string;
    pickup_window_start: string;
    pickup_window_end: string;
    expires_at: string | null;
    is_demo: boolean;
    items: DonationItemRecord[];
    created_at: string;
}

export interface NgoProfileRecord {
    id: string;
    organisation_id: string;
    organisation_name?: string | null;
    is_demo?: boolean;
    ngo_type: string;
    primary_location_id: string | null;
    beneficiaries_served_daily: number;
    has_cold_storage: boolean;
    has_freezer_storage: boolean;
    accepts_prepared_food: boolean;
    is_verified: boolean;
}

export interface AgentMetadataRecord {
    agent_id: string;
    name: string;
    description: string;
    responsibilities: string[];
    supported_execution_modes: string[];
    requires_human_approval: boolean;
}

export interface AgentExecutionRecord {
    execution_id: string;
    agent_id: string;
    agent_name: string;
    status: string;
    execution_mode: string;
    llm_used: boolean;
    duration_ms: number;
    tools_invoked: string[];
    output: Record<string, unknown> | null;
    warnings: string[];
    error: string | null;
    completed_at: string;
}

export interface AuditEventRecord {
    id: string;
    entity_type: string;
    entity_id: string;
    action: string;
    actor_type: string;
    actor_user_id: string | null;
    reason: string | null;
    created_at: string;
}

export interface UserProfileRecord {
    id: string;
    email: string;
    full_name: string;
    phone: string | null;
    is_active: boolean;
    is_verified: boolean;
    email_verified?: boolean;
    email_verified_at?: string | null;
    is_demo?: boolean;
    roles: string[];
}

export interface RegisterResponseRecord extends UserProfileRecord {
    verification_required: boolean;
    verification_email_sent: boolean;
    message: string;
}

export interface VerifyEmailResponseRecord {
    verified: boolean;
    message: string;
    email_verified_at: string | null;
}

export interface ResendVerificationResponseRecord {
    email_sent: boolean;
    message: string;
}

export interface LlmRuntimeStatus {
    llm_provider: string;
    llm_enabled: boolean;
    llm_available: boolean;
    model: string | null;
    embedding_provider: string;
    embedding_dim: number;
    active_mode: string;
}

export function useDonations(statusFilter?: string, offset = 0, limit = 20) {
    return useQuery({
        queryKey: ["donations", "list", statusFilter ?? "", offset, limit] as const,
        queryFn: ({ signal }) =>
            apiClient.get<PaginatedResult<DonationRecord>>("/api/v1/donations", {
                query: { status: statusFilter || undefined, offset, limit },
                signal,
            }),
        retry: false,
    });
}

export function useFoodCategories() {
    return useQuery({
        queryKey: ["food-categories"] as const,
        queryFn: ({ signal }) => apiClient.get<FoodCategoryItem[]>("/api/v1/food-categories", { signal }),
        retry: false,
    });
}

export function useSubmitDonation() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (donationId: string) =>
            apiClient.post<DonationRecord>(`/api/v1/donations/${donationId}/submit`, {}),
        onSuccess: () => void qc.invalidateQueries({ queryKey: ["donations"] }),
    });
}

export function useCancelDonation() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (donationId: string) =>
            apiClient.post<DonationRecord>(`/api/v1/donations/${donationId}/cancel`, {}),
        onSuccess: () => void qc.invalidateQueries({ queryKey: ["donations"] }),
    });
}

export function useNgos(city?: string, verifiedOnly = true) {
    return useQuery({
        queryKey: ["ngos", "list", city ?? "", String(verifiedOnly)] as const,
        queryFn: ({ signal }) =>
            apiClient.get<PaginatedResult<NgoProfileRecord>>("/api/v1/ngos", {
                query: {
                    city: city || undefined,
                    is_verified: verifiedOnly ? true : undefined,
                    include_unverified: verifiedOnly ? undefined : true,
                },
                signal,
            }),
        retry: false,
    });
}

export function useRegisteredAgents() {
    return useQuery({
        queryKey: ["agents", "list"] as const,
        queryFn: ({ signal }) => apiClient.get<AgentMetadataRecord[]>("/api/v1/agents", { signal }),
        retry: false,
    });
}

export function useExecuteAgent() {
    return useMutation({
        mutationFn: ({
            agentId,
            input,
            executionMode,
        }: {
            agentId: string;
            input: Record<string, unknown>;
            executionMode: "deterministic" | "llm_assisted";
        }) =>
            apiClient.post<AgentExecutionRecord>(`/api/v1/agents/${agentId}/execute`, {
                input,
                execution_mode: executionMode,
            }),
    });
}

export function useAuditEvents(entityType?: string, offset = 0, limit = 20) {
    return useQuery({
        queryKey: ["audit-events", entityType ?? "", offset, limit] as const,
        queryFn: ({ signal }) =>
            apiClient.get<PaginatedResult<AuditEventRecord>>("/api/v1/audit-events", {
                query: { entity_type: entityType || undefined, offset, limit },
                signal,
            }),
        retry: false,
    });
}

export function useCurrentUser() {
    return useQuery({
        queryKey: ["auth", "me"] as const,
        queryFn: ({ signal }) => apiClient.get<UserProfileRecord>("/api/v1/auth/me", { signal }),
        retry: false,
    });
}

export function useLlmStatus() {
    return useQuery({
        queryKey: ["llm", "status"] as const,
        queryFn: ({ signal }) => apiClient.get<LlmRuntimeStatus>("/api/v1/llm/status", { signal }),
        retry: false,
    });
}

const USER_SCOPED_QUERY_PREFIXES = new Set([
    "users",
    "donations",
    "ngos",
    "matching",
    "logistics",
    "verifications",
    "exceptions",
    "audit-events",
    "impact",
    "agents",
    "organisations",
    "llm",
    "notifications",
    "admin",
]);

export function useRegister() {
    return useMutation({
        mutationFn: (payload: { email: string; full_name: string; password: string; phone?: string }) =>
            apiClient.post<RegisterResponseRecord>("/api/v1/auth/register", payload),
    });
}

export function useVerifyEmail() {
    return useMutation({
        mutationFn: (payload: { token: string }) =>
            apiClient.post<VerifyEmailResponseRecord>("/api/v1/auth/verify-email", payload),
    });
}

export function useResendVerification() {
    return useMutation({
        mutationFn: (payload: { email: string }) =>
            apiClient.post<ResendVerificationResponseRecord>("/api/v1/auth/resend-verification", payload),
    });
}

export function useLogin() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: async (payload: { email: string; password: string }) => {
            const res = await apiClient.post<{ access_token: string }>("/api/v1/auth/login", payload);
            if (typeof window !== "undefined") {
                window.sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, res.access_token);
            }
            return res;
        },
        onSuccess: async () => {
            await qc.invalidateQueries();
            await qc.refetchQueries({ queryKey: ["auth", "me"] });
        },
    });
}

export function useLogout() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: async () => {
            try {
                await apiClient.post("/api/v1/auth/logout", {});
            } finally {
                if (typeof window !== "undefined") {
                    window.sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
                }
            }
        },
        onSettled: () => {
            qc.setQueryData(["auth", "me"], null);
            qc.removeQueries({
                predicate: (query) => USER_SCOPED_QUERY_PREFIXES.has(String(query.queryKey[0])),
            });
        },
    });
}

export interface MembershipRecord {
    id: string;
    organisation_id: string;
    user_id: string;
    role: string;
    is_active: boolean;
    created_at: string;
    updated_at: string;
}

export interface OrganisationRecord {
    id: string;
    name: string;
    org_type: string;
    is_active: boolean;
    is_demo: boolean;
}

export interface LocationRecord {
    id: string;
    organisation_id: string;
    label: string;
    address_line_1: string;
    city: string;
    latitude: string;
    longitude: string;
    is_primary: boolean;
}

export interface CreateDonationItemPayload {
    food_category_id: string;
    name: string;
    quantity: number;
    unit: string;
    estimated_weight_kg: number;
    storage_requirement: "ambient" | "chilled" | "frozen" | "hot_held";
}

export interface CreateDonationPayload {
    donor_organisation_id: string;
    pickup_location_id: string;
    title: string;
    description?: string | null;
    pickup_window_start: string;
    pickup_window_end: string;
    expires_at?: string | null;
    items: CreateDonationItemPayload[];
}

export function useMyMemberships(enabled = true) {
    return useQuery({
        queryKey: ["users", "me", "memberships"],
        queryFn: () => apiClient.get<MembershipRecord[]>("/api/v1/users/me/memberships"),
        enabled,
        retry: false,
    });
}

export function useCreateOrganisation() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (payload: { name: string; org_type: string; contact_email?: string | null }) =>
            apiClient.post<OrganisationRecord>("/api/v1/organisations", payload),
        onSuccess: () => void qc.invalidateQueries({ queryKey: ["users", "me", "memberships"] }),
    });
}

export function useCreateLocation() {
    return useMutation({
        mutationFn: ({
            orgId,
            payload,
        }: {
            orgId: string;
            payload: {
                label: string;
                address_line_1: string;
                city: string;
                country_code?: string;
                latitude: number;
                longitude: number;
                is_primary?: boolean;
            };
        }) => apiClient.post<LocationRecord>(`/api/v1/organisations/${orgId}/locations`, payload),
    });
}

export function useCreateDonation() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (payload: CreateDonationPayload) =>
            apiClient.post<DonationRecord>("/api/v1/donations", payload),
        onSuccess: () => void qc.invalidateQueries({ queryKey: ["donations"] }),
    });
}

export interface UpdateDonationItemSafetyPayload {
    allergens?: string[] | null;
    packaging_condition?: string | null;
    prepared_at?: string | null;
    use_by_at?: string | null;
}

export interface SafetyEvidenceRecord {
    id: string;
    donation_id: string;
    assessment_id: string | null;
    uploaded_by_user_id: string | null;
    evidence_type: string;
    file_path: string | null;
    content_hash: string | null;
    summary: string | null;
    extra_metadata: Record<string, unknown> | null;
    created_at: string;
}

export interface SafetyAssessmentRuleDetail {
    safety_rule_id: string;
    rule_code: string | null;
    title: string | null;
    passed: boolean | null;
    notes: string | null;
    source_name: string | null;
    authority: string | null;
    jurisdiction: string | null;
    document_url: string | null;
}

export interface SafetyAssessmentRecord {
    id: string;
    donation_id: string;
    assessment_seq: number;
    verdict: string;
    risk_score: string | null;
    agent_name: string;
    model_version: string | null;
    rationale: string;
    findings: {
        missing_information?: string[];
        evidence_count?: number;
    } | null;
    rule_evaluations: SafetyAssessmentRuleDetail[];
    created_at: string;
}

export interface SafetyReviewRecord {
    id: string;
    assessment_id: string;
    reviewer_user_id: string;
    review_seq: number;
    decision: "approved" | "rejected" | "needs_info";
    rationale: string;
    conditions: Record<string, unknown> | null;
    created_at: string;
}

export function useUpdateDonationItemSafety() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            donationId,
            itemId,
            payload,
        }: {
            donationId: string;
            itemId: string;
            payload: UpdateDonationItemSafetyPayload;
        }) => apiClient.patch<DonationRecord>(`/api/v1/donations/${donationId}/items/${itemId}`, payload),
        onSuccess: () => void qc.invalidateQueries({ queryKey: ["donations"] }),
    });
}

export function useDonationSafetyEvidence(donationId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["donations", donationId, "safety-evidence"],
        queryFn: () =>
            apiClient.get<SafetyEvidenceRecord[]>(`/api/v1/donations/${donationId}/safety-evidence`),
        enabled: Boolean(donationId) && enabled,
        retry: false,
    });
}

export function useAddSafetyEvidence() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            donationId,
            payload,
        }: {
            donationId: string;
            payload: {
                evidence_type: string;
                summary?: string | null;
                file_path?: string | null;
                content_hash?: string | null;
                assessment_id?: string | null;
            };
        }) =>
            apiClient.post<SafetyEvidenceRecord>(
                `/api/v1/donations/${donationId}/safety-evidence`,
                payload,
            ),
        onSuccess: (_, vars) =>
            void qc.invalidateQueries({ queryKey: ["donations", vars.donationId, "safety-evidence"] }),
    });
}

export function useDonationSafetyAssessments(donationId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["donations", donationId, "safety-assessments"],
        queryFn: () =>
            apiClient.get<SafetyAssessmentRecord[]>(
                `/api/v1/donations/${donationId}/safety-assessments`,
            ),
        enabled: Boolean(donationId) && enabled,
        retry: false,
    });
}

export function useRunSafetyComplianceAgent() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            donationId,
            recordAssessment = true,
        }: {
            donationId: string;
            recordAssessment?: boolean;
        }) =>
            apiClient.post<{
                execution_id: string;
                status: string;
                output: {
                    recorded_assessment_id?: string | null;
                    permitted_verdict: string;
                    missing_information: string[];
                } | null;
            }>("/api/v1/agents/food_safety_compliance/execute", {
                input: { donation_id: donationId, record_assessment: recordAssessment },
                execution_mode: "deterministic",
            }),
        onSuccess: (_, vars) =>
            void qc.invalidateQueries({
                queryKey: ["donations", vars.donationId, "safety-assessments"],
            }),
    });
}

export function useSubmitForSafetyReview() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({ donationId, reason }: { donationId: string; reason?: string }) =>
            apiClient.post<DonationRecord>(`/api/v1/donations/${donationId}/safety-submit`, {
                reason: reason ?? "Submitted for human food safety review",
            }),
        onSuccess: () => void qc.invalidateQueries({ queryKey: ["donations"] }),
    });
}

export function useAssessmentReviews(assessmentId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["safety-assessments", assessmentId, "reviews"],
        queryFn: () =>
            apiClient.get<SafetyReviewRecord[]>(`/api/v1/safety-assessments/${assessmentId}/reviews`),
        enabled: Boolean(assessmentId) && enabled,
        retry: false,
    });
}

export function useCreateSafetyReview() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            assessmentId,
            payload,
        }: {
            assessmentId: string;
            payload: {
                decision: "approved" | "rejected" | "needs_info";
                rationale: string;
            };
        }) =>
            apiClient.post<SafetyReviewRecord>(
                `/api/v1/safety-assessments/${assessmentId}/reviews`,
                payload,
            ),
        onSuccess: (_, vars) => {
            void qc.invalidateQueries({ queryKey: ["donations"] });
            void qc.invalidateQueries({
                queryKey: ["safety-assessments", vars.assessmentId, "reviews"],
            });
        },
    });
}

// ------------------------------------------------------------------
// NGO Registration & Verification
// ------------------------------------------------------------------
export interface NgoVerificationRecord {
    id: string;
    ngo_profile_id: string;
    status: string;
    submitted_by_user_id: string | null;
    reviewed_by_user_id: string | null;
    document_reference: string | null;
    review_notes: string | null;
    verified_at: string | null;
    expires_at: string | null;
    created_at: string;
}

export function useRegisterNgo() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (payload: {
            organisation_id: string;
            ngo_type: string;
            primary_location_id?: string | null;
            beneficiaries_served_daily: number;
            has_cold_storage: boolean;
            has_freezer_storage: boolean;
            accepts_prepared_food: boolean;
        }) => apiClient.post<NgoProfileRecord>("/api/v1/ngos", payload),
        onSuccess: () => void qc.invalidateQueries({ queryKey: ["ngos"] }),
    });
}

export function useNgoVerifications(ngoId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["ngos", ngoId, "verifications"],
        queryFn: () =>
            apiClient.get<NgoVerificationRecord[]>(`/api/v1/ngos/${ngoId}/verifications`),
        enabled: Boolean(ngoId) && enabled,
        retry: false,
    });
}

export function useSubmitNgoVerification() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            ngoId,
            payload,
        }: {
            ngoId: string;
            payload: { document_reference?: string | null; review_notes?: string | null };
        }) => apiClient.post<NgoVerificationRecord>(`/api/v1/ngos/${ngoId}/verifications`, payload),
        onSuccess: (_, vars) => {
            void qc.invalidateQueries({ queryKey: ["ngos", vars.ngoId, "verifications"] });
            void qc.invalidateQueries({ queryKey: ["ngos"] });
        },
    });
}

export function useReviewNgoVerification() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            verificationId,
            payload,
        }: {
            verificationId: string;
            payload: {
                status: "under_review" | "verified" | "rejected" | "suspended" | "expired";
                review_notes?: string | null;
            };
        }) =>
            apiClient.patch<NgoVerificationRecord>(
                `/api/v1/ngo-verifications/${verificationId}`,
                payload,
            ),
        onSuccess: () => void qc.invalidateQueries({ queryKey: ["ngos"] }),
    });
}

// ------------------------------------------------------------------
// NGO Matching
// ------------------------------------------------------------------
export interface MatchingCandidateRecord {
    id: string;
    matching_request_id: string;
    ngo_profile_id: string;
    rank: number;
    score: string;
    distance_km: string | null;
    score_breakdown: Record<string, unknown> | null;
    rationale: string | null;
    created_at: string;
}

export interface MatchingRequestRecord {
    id: string;
    donation_id: string;
    requested_by_user_id: string | null;
    status: string;
    criteria: Record<string, unknown> | null;
    candidates: MatchingCandidateRecord[];
    created_at: string;
    updated_at: string;
}

export interface MatchDecisionRecord {
    id: string;
    matching_request_id: string;
    candidate_id: string;
    decided_by_user_id: string | null;
    outcome: "accepted" | "rejected" | "overridden" | "expired";
    reason: string | null;
    created_at: string;
}

export function useDonationMatchingRequests(donationId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["matching", "donation", donationId],
        queryFn: () =>
            apiClient.get<MatchingRequestRecord[]>(
                `/api/v1/donations/${donationId}/matching-requests`,
            ),
        enabled: Boolean(donationId) && enabled,
        retry: false,
    });
}

export function useCreateMatchingRequest() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (payload: { donation_id: string }) =>
            apiClient.post<MatchingRequestRecord>("/api/v1/matching/requests", payload),
        onSuccess: (_, vars) => {
            void qc.invalidateQueries({ queryKey: ["matching", "donation", vars.donation_id] });
            void qc.invalidateQueries({ queryKey: ["donations"] });
        },
    });
}

export function useMatchDecisions(requestId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["matching", "request", requestId, "decisions"],
        queryFn: () =>
            apiClient.get<MatchDecisionRecord[]>(
                `/api/v1/matching/requests/${requestId}/decisions`,
            ),
        enabled: Boolean(requestId) && enabled,
        retry: false,
    });
}

export function useRecordMatchDecision() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            requestId,
            payload,
        }: {
            requestId: string;
            payload: {
                candidate_id: string;
                outcome: "accepted" | "rejected" | "overridden" | "expired";
                reason?: string | null;
            };
        }) =>
            apiClient.post<MatchDecisionRecord>(
                `/api/v1/matching/requests/${requestId}/decisions`,
                payload,
            ),
        onSuccess: (_, vars) => {
            void qc.invalidateQueries({
                queryKey: ["matching", "request", vars.requestId, "decisions"],
            });
            void qc.invalidateQueries({ queryKey: ["matching"] });
            void qc.invalidateQueries({ queryKey: ["donations"] });
        },
    });
}

// ------------------------------------------------------------------
// NGO Profile Management (Service Areas, Categories, Capacity, Availability)
// ------------------------------------------------------------------
export interface NgoServiceAreaRecord {
    id: string;
    ngo_profile_id: string;
    city: string;
    region: string | null;
    center_latitude: string;
    center_longitude: string;
    max_radius_km: string;
    is_active: boolean;
}

export interface NgoAcceptedCategoryRecord {
    id: string;
    ngo_profile_id: string;
    food_category_id: string;
    notes: string | null;
}

export interface NgoCapacityRecord {
    id: string;
    ngo_profile_id: string;
    storage_type: string;
    effective_date: string;
    max_capacity_kg: string;
    available_capacity_kg: string;
}

export interface NgoAvailabilityRecord {
    id: string;
    ngo_profile_id: string;
    day_of_week: number;
    window_start: string;
    window_end: string;
    is_active: boolean;
}

export function useNgoServiceAreas(ngoId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["ngos", ngoId, "service-areas"],
        queryFn: () => apiClient.get<NgoServiceAreaRecord[]>(`/api/v1/ngos/${ngoId}/service-areas`),
        enabled: Boolean(ngoId) && enabled,
        retry: false,
    });
}

export function useAddNgoServiceArea() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            ngoId,
            payload,
        }: {
            ngoId: string;
            payload: {
                city: string;
                region?: string | null;
                center_latitude: number;
                center_longitude: number;
                max_radius_km: number;
            };
        }) => apiClient.post<NgoServiceAreaRecord>(`/api/v1/ngos/${ngoId}/service-areas`, payload),
        onSuccess: (_, vars) =>
            void qc.invalidateQueries({ queryKey: ["ngos", vars.ngoId, "service-areas"] }),
    });
}

export function useNgoAcceptedCategories(ngoId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["ngos", ngoId, "accepted-categories"],
        queryFn: () =>
            apiClient.get<NgoAcceptedCategoryRecord[]>(`/api/v1/ngos/${ngoId}/accepted-categories`),
        enabled: Boolean(ngoId) && enabled,
        retry: false,
    });
}

export function useAddNgoAcceptedCategory() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            ngoId,
            payload,
        }: {
            ngoId: string;
            payload: { food_category_id: string; notes?: string | null };
        }) =>
            apiClient.post<NgoAcceptedCategoryRecord>(
                `/api/v1/ngos/${ngoId}/accepted-categories`,
                payload,
            ),
        onSuccess: (_, vars) =>
            void qc.invalidateQueries({ queryKey: ["ngos", vars.ngoId, "accepted-categories"] }),
    });
}

export function useNgoCapacity(ngoId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["ngos", ngoId, "capacity"],
        queryFn: () => apiClient.get<NgoCapacityRecord[]>(`/api/v1/ngos/${ngoId}/capacity`),
        enabled: Boolean(ngoId) && enabled,
        retry: false,
    });
}

export function useUpsertNgoCapacity() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            ngoId,
            payload,
        }: {
            ngoId: string;
            payload: {
                storage_type: "ambient" | "chilled" | "frozen" | "hot_held";
                effective_date: string;
                max_capacity_kg: number;
                available_capacity_kg: number;
            };
        }) => apiClient.put<NgoCapacityRecord>(`/api/v1/ngos/${ngoId}/capacity`, payload),
        onSuccess: (_, vars) =>
            void qc.invalidateQueries({ queryKey: ["ngos", vars.ngoId, "capacity"] }),
    });
}

export function useNgoAvailability(ngoId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["ngos", ngoId, "availability"],
        queryFn: () => apiClient.get<NgoAvailabilityRecord[]>(`/api/v1/ngos/${ngoId}/availability`),
        enabled: Boolean(ngoId) && enabled,
        retry: false,
    });
}

export function useAddNgoAvailability() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: ({
            ngoId,
            payload,
        }: {
            ngoId: string;
            payload: {
                day_of_week: number;
                window_start: string;
                window_end: string;
            };
        }) => apiClient.post<NgoAvailabilityRecord>(`/api/v1/ngos/${ngoId}/availability`, payload),
        onSuccess: (_, vars) =>
            void qc.invalidateQueries({ queryKey: ["ngos", vars.ngoId, "availability"] }),
    });
}

export function useOrganisationDetail(orgId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["organisations", orgId],
        queryFn: () => apiClient.get<OrganisationRecord>(`/api/v1/organisations/${orgId}`),
        enabled: Boolean(orgId) && enabled,
        retry: false,
    });
}

export function useOrganisationMembers(orgId: string | undefined, enabled = true) {
    return useQuery({
        queryKey: ["organisations", orgId, "members"],
        queryFn: () => apiClient.get<MembershipRecord[]>(`/api/v1/organisations/${orgId}/members`),
        enabled: Boolean(orgId) && enabled,
        retry: false,
    });
}
