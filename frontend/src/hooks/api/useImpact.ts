import { useQuery } from "@tanstack/react-query";

import { apiClient, buildUrl } from "@/services/api/client";
import type {
    ImpactAnalyticsSummary,
    ImpactAssumptionSetItem,
    NgoImpactItem,
} from "@/types/impact";

export const impactKeys = {
    all: ["impact"] as const,
    summary: (startDate?: string, endDate?: string) =>
        ["impact", "summary", startDate ?? "", endDate ?? ""] as const,
    ngos: () => ["impact", "ngos"] as const,
    assumptions: () => ["impact", "assumption-sets"] as const,
};

export function useImpactSummary(startDate?: string, endDate?: string) {
    return useQuery({
        queryKey: impactKeys.summary(startDate, endDate),
        queryFn: ({ signal }) =>
            apiClient.get<ImpactAnalyticsSummary>("/api/v1/impact/summary", {
                query: {
                    start_date: startDate || undefined,
                    end_date: endDate || undefined,
                },
                signal,
            }),
        retry: false,
    });
}

export function useNgoImpact() {
    return useQuery({
        queryKey: impactKeys.ngos(),
        queryFn: ({ signal }) => apiClient.get<NgoImpactItem[]>("/api/v1/impact/ngos", { signal }),
        retry: false,
    });
}

export function useImpactAssumptions() {
    return useQuery({
        queryKey: impactKeys.assumptions(),
        queryFn: ({ signal }) =>
            apiClient.get<ImpactAssumptionSetItem[]>("/api/v1/impact/assumption-sets", { signal }),
        retry: false,
    });
}

export function getImpactCsvDownloadUrl(startDate?: string, endDate?: string): string {
    return buildUrl("/api/v1/impact/report.csv", {
        start_date: startDate || undefined,
        end_date: endDate || undefined,
    });
}
