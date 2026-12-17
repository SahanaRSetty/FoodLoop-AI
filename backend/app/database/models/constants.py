"""Domain constants, allowed statuses, and state transition definitions."""

from __future__ import annotations

# Actor attribution
ACTOR_TYPES: tuple[str, ...] = ("user", "agent", "system", "webhook")

# Identity & access control
PLATFORM_ROLES: tuple[str, ...] = (
    "platform_admin",
    "admin",
    "human_reviewer",
    "operator",
    "donor",
    "donor_user",
    "ngo_user",
    "volunteer",
    "logistics_coordinator",
    "verifier",
)

# Organisations
ORGANISATION_TYPES: tuple[str, ...] = (
    "donor",
    "ngo",
    "transport_partner",
    "regulator",
    "internal",
)

ORG_MEMBERSHIP_ROLES: tuple[str, ...] = (
    "owner",
    "admin",
    "manager",
    "staff",
    "viewer",
)

NGO_VERIFICATION_STATUSES: tuple[str, ...] = (
    "pending",
    "under_review",
    "verified",
    "rejected",
    "suspended",
    "expired",
)

# Donations
DONATION_STATUSES: tuple[str, ...] = (
    "draft",
    "submitted",
    "safety_pending",
    "safety_rejected",
    "approved",
    "matching",
    "matched",
    "pickup_scheduled",
    "in_transit",
    "delivered",
    "verified",
    "completed_simulated",
    "cancelled",
    "expired",
)

DONATION_TERMINAL_STATUSES: frozenset[str] = frozenset(
    {"verified", "completed_simulated", "cancelled", "expired"}
)

DONATION_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted", "cancelled"),
    "submitted": ("safety_pending", "cancelled", "expired"),
    "safety_pending": ("approved", "safety_rejected", "cancelled", "expired"),
    "safety_rejected": ("safety_pending", "cancelled", "expired"),
    "approved": ("matching", "cancelled", "expired"),
    "matching": ("matched", "cancelled", "expired"),
    "matched": ("pickup_scheduled", "matching", "cancelled", "expired"),
    "pickup_scheduled": ("in_transit", "matched", "cancelled", "expired"),
    "in_transit": ("delivered", "cancelled"),
    "delivered": ("verified", "completed_simulated", "cancelled"),
}

STORAGE_REQUIREMENTS: tuple[str, ...] = (
    "ambient",
    "chilled",
    "frozen",
    "hot_held",
)

# Food safety — automated assessments must NEVER emit "safe"
SAFETY_VERDICTS: tuple[str, ...] = (
    "pass_pending_human",
    "fail",
    "needs_info",
    "needs_human_review",
)

SAFETY_REVIEW_DECISIONS: tuple[str, ...] = (
    "approved",
    "rejected",
    "needs_info",
)

SAFETY_EVIDENCE_TYPES: tuple[str, ...] = (
    "photo",
    "temperature_log",
    "packaging_label",
    "checklist",
    "document",
    "other",
)

# Matching
MATCHING_REQUEST_STATUSES: tuple[str, ...] = (
    "pending",
    "in_progress",
    "completed",
    "failed",
    "cancelled",
)

MATCH_DECISION_OUTCOMES: tuple[str, ...] = (
    "accepted",
    "rejected",
    "overridden",
    "expired",
)

# Logistics & transportation
EXECUTION_MODES: tuple[str, ...] = ("simulation", "live")

VEHICLE_TYPES: tuple[str, ...] = (
    "bicycle",
    "motorcycle",
    "car",
    "van",
    "refrigerated_van",
    "truck",
    "refrigerated_truck",
)

PICKUP_PLAN_STATUSES: tuple[str, ...] = (
    "draft",
    "scheduled",
    "active",
    "completed",
    "cancelled",
)

ASSIGNMENT_STATUSES: tuple[str, ...] = (
    "offered",
    "accepted",
    "declined",
    "en_route_pickup",
    "picked_up",
    "in_transit",
    "delivered",
    "failed",
    "cancelled",
)

ASSIGNMENT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "offered": ("accepted", "declined", "cancelled"),
    "accepted": ("en_route_pickup", "cancelled"),
    "en_route_pickup": ("picked_up", "failed", "cancelled"),
    "picked_up": ("in_transit", "failed", "cancelled"),
    "in_transit": ("delivered", "failed", "cancelled"),
}

# Transport bookings (Phase 22)
BOOKING_STATUSES: tuple[str, ...] = (
    "draft",
    "requested",
    "confirmed",
    "driver_assigned",
    "vehicle_assigned",
    "pickup_in_progress",
    "in_transit",
    "completed",
    "cancel_requested",
    "cancelled",
    "failed",
)

BOOKING_TERMINAL_STATUSES: frozenset[str] = frozenset({"completed", "cancelled"})

BOOKING_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("requested", "cancelled", "failed"),
    "requested": ("confirmed", "cancel_requested", "cancelled", "failed"),
    "confirmed": (
        "driver_assigned",
        "vehicle_assigned",
        "pickup_in_progress",
        "in_transit",
        "cancel_requested",
        "cancelled",
        "failed",
    ),
    "driver_assigned": ("vehicle_assigned", "pickup_in_progress", "in_transit", "cancel_requested", "cancelled", "failed"),
    "vehicle_assigned": ("pickup_in_progress", "in_transit", "cancel_requested", "cancelled", "failed"),
    "pickup_in_progress": ("in_transit", "cancel_requested", "cancelled", "failed"),
    "in_transit": ("completed", "cancel_requested", "cancelled", "failed"),
    "cancel_requested": ("cancelled", "failed"),
    "failed": ("requested", "cancelled"),
}

# Distribution verification
VERIFICATION_STATUSES: tuple[str, ...] = (
    "pending",
    "under_review",
    "verified",
    "disputed",
    "rejected",
)

VERIFICATION_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "pending": ("under_review", "verified", "disputed", "rejected"),
    "under_review": ("verified", "disputed", "rejected"),
    "disputed": ("under_review", "verified", "rejected"),
}
