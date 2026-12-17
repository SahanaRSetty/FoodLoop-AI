"""FoodLoop AI SQLAlchemy models package.

Importing this package registers all 41 tables in `Base.metadata`.
"""

from app.database.models.attachments import Attachment
from app.database.models.audit import AuditEvent, StatusTransition
from app.database.models.donations import (
    Donation,
    DonationItem,
    DonationStatusHistory,
    FoodCategory,
)
from app.database.models.exceptions import OperationalException
from app.database.models.identity import (
    EmailVerificationToken,
    Role,
    RolePermission,
    User,
    UserPlatformRole,
)
from app.database.models.impact import (
    ImpactAssumptionSet,
    ImpactEstimate,
    VerifiedDistribution,
)
from app.database.models.logistics import (
    AssignmentStatusHistory,
    GpsDevice,
    GpsLocationRecord,
    PickupPlan,
    TransportAssignment,
    TransportBooking,
    TransportBookingStatusHistory,
    TransportPartner,
    TransportSimulationRecord,
    Vehicle,
)
from app.database.models.matching import (
    MatchDecision,
    MatchingCandidate,
    MatchingRequest,
)
from app.database.models.notifications import Notification, NotificationPreference
from app.database.models.organisations import (
    DonorProfile,
    Location,
    NgoAcceptedCategory,
    NgoAvailability,
    NgoCapacity,
    NgoProfile,
    NgoServiceArea,
    NgoVerification,
    Organisation,
    OrganisationMembership,
)
from app.database.models.rag import KnowledgeChunk, KnowledgeDocument
from app.database.models.safety import (
    SafetyAssessment,
    SafetyAssessmentRule,
    SafetyEvidence,
    SafetyReview,
    SafetyRule,
    SafetyRuleSource,
)
from app.database.models.verification import (
    DeliveryConfirmation,
    DistributionVerification,
    VerificationStatusHistory,
)

__all__ = [
    "AssignmentStatusHistory",
    "Attachment",
    "AuditEvent",
    "DeliveryConfirmation",
    "DistributionVerification",
    "Donation",
    "DonationItem",
    "DonationStatusHistory",
    "DonorProfile",
    "EmailVerificationToken",
    "FoodCategory",
    "ImpactAssumptionSet",
    "ImpactEstimate",
    "KnowledgeChunk",
    "KnowledgeDocument",
    "Location",
    "MatchDecision",
    "MatchingCandidate",
    "MatchingRequest",
    "NgoAcceptedCategory",
    "NgoAvailability",
    "NgoCapacity",
    "NgoProfile",
    "NgoServiceArea",
    "NgoVerification",
    "Notification",
    "NotificationPreference",
    "OperationalException",
    "Organisation",
    "OrganisationMembership",
    "PickupPlan",
    "Role",
    "RolePermission",
    "SafetyAssessment",
    "SafetyAssessmentRule",
    "SafetyEvidence",
    "SafetyReview",
    "SafetyRule",
    "SafetyRuleSource",
    "StatusTransition",
    "TransportAssignment",
    "TransportPartner",
    "TransportSimulationRecord",
    "User",
    "UserPlatformRole",
    "Vehicle",
    "VerificationStatusHistory",
    "VerifiedDistribution",
]
