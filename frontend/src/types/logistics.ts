/** Phase 11 TypeScript contracts for Logistics, Route Optimization, Tracking, Verification, and Exceptions. */

export interface PaginatedResult<T> {
    items: T[];
    total: number;
    limit: number;
    offset: number;
}

export interface PickupPlanItem {
    id: string;
    donation_id: string;
    ngo_profile_id: string;
    pickup_location_id: string;
    dropoff_location_id: string;
    status: string;
    scheduled_pickup_at: string;
    scheduled_dropoff_at: string;
    estimated_distance_km: string | null;
    estimated_duration_min: number | null;
}

export interface TransportAssignmentItem {
    id: string;
    donation_id: string;
    pickup_plan_id: string | null;
    partner_id: string;
    vehicle_id: string | null;
    execution_mode: "simulation" | "live";
    status: string;
    assigned_at: string | null;
    picked_up_at: string | null;
    delivered_at: string | null;
}

export interface RouteStopItem {
    stop_order: number;
    stop_type: "pickup" | "dropoff";
    location_id: string;
    label: string;
    city: string;
    latitude: string;
    longitude: string;
    donation_id?: string | null;
    ngo_profile_id?: string | null;
}

export interface RouteRecommendationItem {
    route_id: string;
    route_status: "feasible" | "feasible_with_warnings" | "infeasible";
    execution_mode: string;
    simulation_label: string;
    ordered_stops: RouteStopItem[];
    estimated_distance_km: string;
    estimated_duration_min: number;
    is_road_distance: boolean;
    capacity_utilization_pct: string | null;
    storage_requirements: string[];
    warnings: string[];
    infeasibility_reasons: string[];
    routing_provider: string;
    generated_at: string;
}

export interface TrackingTimelineItem {
    event_id: string;
    event_type: string;
    from_status: string | null;
    to_status: string | null;
    actor_type: string;
    reason: string | null;
    simulation_label: string;
    occurred_at: string;
}

export interface AssignmentTrackingItem {
    assignment_id: string;
    donation_id: string;
    current_status: string;
    execution_mode: string;
    simulation_label: string;
    tracking_mode: string;
    gps_notice: string;
    assigned_at: string | null;
    picked_up_at: string | null;
    delivered_at: string | null;
    timeline: TrackingTimelineItem[];
}

export interface DistributionVerificationItem {
    id: string;
    donation_id: string;
    assignment_id: string | null;
    status: string;
    verified_weight_kg: string;
    discrepancy_pct: string | null;
    counts_toward_verified_metrics: boolean;
    verification_notes: string | null;
    verified_at: string | null;
}

export interface OperationalExceptionItem {
    id: string;
    donation_id: string | null;
    assignment_id: string | null;
    exception_type: string;
    severity: "low" | "medium" | "high" | "critical";
    description: string;
    detected_at: string;
    current_status: "open" | "acknowledged" | "resolved" | "escalated";
    responsible_actor: string;
    recommended_action: string;
    resolution_notes: string | null;
    resolved_at: string | null;
}
