/** Phase 12 TypeScript contracts for Impact Analytics and Reporting. */

export interface VerifiedDistributionSummary {
    total_verified_distributions: number;
    total_verified_deliveries: number;
    total_verified_weight_kg: string;
    total_beneficiaries_reached: number;
    participating_verified_ngos: number;
    verified_meals_supported: string | null;
    verified_meals_assumption_version: string | null;
}

export interface EstimatedImpactSummary {
    real_estimated_meals: string;
    real_estimated_co2e_kg: string;
    real_estimated_water_liters: string;
    simulated_estimated_meals: string;
    simulated_estimated_co2e_kg: string;
    simulated_estimated_water_liters: string;
    assumption_sets_used: string[];
}

export interface SimulatedActivitySummary {
    demo_donations_count: number;
    simulated_assignments_count: number;
    simulated_deliveries_count: number;
    simulated_weight_kg: string;
    simulation_records_count: number;
}

export interface TimeSeriesImpactPoint {
    date: string;
    verified_weight_kg: string;
    estimated_meals: string;
    simulated_deliveries: number;
}

export interface CategoryImpactItem {
    category_code: string;
    category_name: string;
    item_count: number;
    estimated_weight_kg: string;
}

export interface NgoImpactItem {
    ngo_profile_id: string;
    organisation_id: string;
    ngo_type: string;
    is_verified: boolean;
    verified_distribution_count: number;
    verified_weight_kg: string;
    beneficiaries_reached: number;
}

export interface ImpactAssumptionSetItem {
    id: string;
    version_code: string;
    name: string;
    source_citation: string | null;
    kg_per_meal: string;
    co2e_kg_per_kg_food: string;
    water_liters_per_kg_food: string;
    is_active: boolean;
    created_at: string;
    updated_at: string;
}

export interface ImpactAnalyticsSummary {
    start_date: string | null;
    end_date: string | null;
    total_real_donations: number;
    total_real_estimated_weight_kg: string;
    donations_by_status: Record<string, number>;
    verified_ngo_count: number;
    verified_distributions: VerifiedDistributionSummary;
    estimated_impact: EstimatedImpactSummary;
    simulated_activity: SimulatedActivitySummary;
    rescued_over_time: TimeSeriesImpactPoint[];
    by_food_category: CategoryImpactItem[];
    data_limitations: string[];
    generated_at: string;
}
