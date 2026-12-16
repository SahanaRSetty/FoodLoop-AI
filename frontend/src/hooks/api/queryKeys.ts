/**
 * Central query keys for TanStack Query.
 *
 * Keys are arrays, from general to specific, so a whole group can be invalidated by its prefix:
 *   queryClient.invalidateQueries({ queryKey: queryKeys.health.all })
 */
export const queryKeys = {
    health: {
        all: ["health"] as const,
        liveness: () => ["health", "liveness"] as const,
        readiness: () => ["health", "readiness"] as const,
    },
    system: {
        all: ["system"] as const,
        info: () => ["system", "info"] as const,
    },
} as const;