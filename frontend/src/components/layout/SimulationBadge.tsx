import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useSystemInfo } from "@/hooks/api/useSystemInfo";

/**
 * Shows the transport mode reported by the backend. SIMULATION is always visible when the
 * backend says transport_mode is "simulation". While loading or on error, a quiet neutral
 * state is shown instead of guessing.
 */
export function SimulationBadge() {
    const query = useSystemInfo();

    if (query.isPending) return <Skeleton className="h-5 w-24" />;

    if (query.isError) {
        return (
            <Badge variant="outline" title="Could not read the transport mode from the backend.">
                Mode unknown
            </Badge>
        );
    }

    if (query.data.transport_mode === "simulation") {
        return (
            <Badge variant="simulation" title="Transport is simulated. No real bookings or deliveries are being made.">
                <span className="sr-only">Transport mode: </span>
                SIMULATION
            </Badge>
        );
    }

    return (
        <Badge variant="info">
            <span className="sr-only">Transport mode: </span>
            LIVE TRANSPORT
        </Badge>
    );
}