"""integrity_triggers_and_reference_data

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-16 11:15:00.000000

Seeds reference data (platform roles, allowed status transitions) and installs
PostgreSQL triggers enforcing:
- Transaction-local actor attribution for all lifecycle status changes
- Append-only status history tables and immutable evidence/review/audit tables
- Food safety review rules (no automated 'safe', active human_reviewer, no self-review,
  latest-assessment & latest-review checks with advisory-lock concurrency control)
- Donation lifecycle transitions, hard-delete protection, verified & completed_simulated rules
- Transport assignment mode immutability and simulation/live partner separation
- Distribution verification eligibility & counted-record protection
- NGO verification lifecycle auditing in audit_events
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from app.database.models.constants import (
    ASSIGNMENT_TRANSITIONS,
    DONATION_TRANSITIONS,
    PLATFORM_ROLES,
    VERIFICATION_TRANSITIONS,
)

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _seed_reference_data() -> None:
    for role_name in PLATFORM_ROLES:
        op.execute(
            f"""
            INSERT INTO roles (id, name, description, is_system)
            VALUES (gen_random_uuid(), '{role_name}', 'System platform role: {role_name}', true)
            ON CONFLICT (name) DO NOTHING;
            """
        )

    transition_groups = (
        ("donation", DONATION_TRANSITIONS),
        ("transport_assignment", ASSIGNMENT_TRANSITIONS),
        ("distribution_verification", VERIFICATION_TRANSITIONS),
    )
    for entity_type, mapping in transition_groups:
        for from_status, targets in mapping.items():
            for to_status in targets:
                op.execute(
                    f"""
                    INSERT INTO status_transitions (id, entity_type, from_status, to_status, is_active)
                    VALUES (gen_random_uuid(), '{entity_type}', '{from_status}', '{to_status}', true)
                    ON CONFLICT (entity_type, from_status, to_status) DO NOTHING;
                    """
                )


def upgrade() -> None:
    _seed_reference_data()

    # ------------------------------------------------------------------
    # 1. Actor attribution helper
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_require_actor(
            OUT actor_type text,
            OUT actor_user_id uuid,
            OUT actor_ref text,
            OUT actor_reason text
        ) AS $$
        DECLARE
            v_user_id_raw text;
        BEGIN
            actor_type := NULLIF(btrim(current_setting('app.actor_type', true)), '');
            v_user_id_raw := NULLIF(btrim(current_setting('app.actor_user_id', true)), '');
            actor_ref := NULLIF(btrim(current_setting('app.actor_ref', true)), '');
            actor_reason := NULLIF(btrim(current_setting('app.actor_reason', true)), '');

            IF actor_type IS NULL OR actor_type NOT IN ('user', 'agent', 'system', 'webhook') THEN
                RAISE EXCEPTION 'Actor attribution required: app.actor_type must be one of user, agent, system, webhook (got %)',
                    COALESCE(actor_type, '<NULL>');
            END IF;

            IF actor_type = 'user' AND v_user_id_raw IS NULL THEN
                RAISE EXCEPTION 'Actor attribution required: app.actor_user_id is required when actor_type = user';
            END IF;

            IF v_user_id_raw IS NOT NULL THEN
                BEGIN
                    actor_user_id := v_user_id_raw::uuid;
                EXCEPTION WHEN invalid_text_representation THEN
                    RAISE EXCEPTION 'Invalid app.actor_user_id UUID: %', v_user_id_raw;
                END;
            ELSE
                actor_user_id := NULL;
            END IF;

            IF actor_user_id IS NULL AND actor_ref IS NULL THEN
                RAISE EXCEPTION 'Actor attribution required: either app.actor_user_id or app.actor_ref must be set';
            END IF;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    # ------------------------------------------------------------------
    # 2. Append-only history & immutable table guards
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_guard_append_only_history()
        RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF COALESCE(current_setting('app.allow_history_write', true), 'off') <> 'on' THEN
                    RAISE EXCEPTION 'Direct inserts into % are forbidden; update the parent entity instead', TG_TABLE_NAME;
                END IF;
                RETURN NEW;
            END IF;

            RAISE EXCEPTION 'Table % is append-only; % is forbidden', TG_TABLE_NAME, TG_OP;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_guard_immutable_table()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'Table % is immutable; % is forbidden', TG_TABLE_NAME, TG_OP;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    for hist_tbl in (
        "donation_status_history",
        "assignment_status_history",
        "verification_status_history",
    ):
        op.execute(
            f"""
            CREATE TRIGGER trg_{hist_tbl}_append_only
            BEFORE INSERT OR UPDATE OR DELETE ON {hist_tbl}
            FOR EACH ROW EXECUTE FUNCTION _foodloop_guard_append_only_history();
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_{hist_tbl}_no_truncate
            BEFORE TRUNCATE ON {hist_tbl}
            FOR EACH STATEMENT EXECUTE FUNCTION _foodloop_guard_append_only_history();
            """
        )

    for imm_tbl in ("safety_reviews", "safety_evidence", "audit_events", "verified_distributions"):
        op.execute(
            f"""
            CREATE TRIGGER trg_{imm_tbl}_immutable
            BEFORE UPDATE OR DELETE ON {imm_tbl}
            FOR EACH ROW EXECUTE FUNCTION _foodloop_guard_immutable_table();
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_{imm_tbl}_no_truncate
            BEFORE TRUNCATE ON {imm_tbl}
            FOR EACH STATEMENT EXECUTE FUNCTION _foodloop_guard_immutable_table();
            """
        )

    # ------------------------------------------------------------------
    # 3. Food safety assessments & human reviews
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_safety_assessments_bi()
        RETURNS trigger AS $$
        BEGIN
            PERFORM pg_advisory_xact_lock(hashtext(NEW.donation_id::text));
            SELECT COALESCE(MAX(assessment_seq), 0) + 1
            INTO NEW.assessment_seq
            FROM safety_assessments
            WHERE donation_id = NEW.donation_id;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_safety_assessments_bi
        BEFORE INSERT ON safety_assessments
        FOR EACH ROW EXECUTE FUNCTION _foodloop_safety_assessments_bi();
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_safety_reviews_bi()
        RETURNS trigger AS $$
        DECLARE
            v_donation_id uuid;
            v_created_by uuid;
            v_latest_assessment_id uuid;
            v_has_reviewer_role boolean;
        BEGIN
            SELECT sa.donation_id, d.created_by_user_id
            INTO v_donation_id, v_created_by
            FROM safety_assessments sa
            JOIN donations d ON d.id = sa.donation_id
            WHERE sa.id = NEW.assessment_id;

            IF v_donation_id IS NULL THEN
                RAISE EXCEPTION 'Referenced safety_assessment % not found', NEW.assessment_id;
            END IF;

            PERFORM pg_advisory_xact_lock(hashtext(v_donation_id::text));

            IF NEW.reviewer_user_id = v_created_by THEN
                RAISE EXCEPTION 'Self-review is forbidden: reviewer cannot review a donation they created';
            END IF;

            SELECT EXISTS (
                SELECT 1
                FROM user_platform_roles upr
                JOIN roles r ON r.id = upr.role_id
                WHERE upr.user_id = NEW.reviewer_user_id
                  AND r.name = 'human_reviewer'
                  AND upr.is_active = true
                  AND (upr.expires_at IS NULL OR upr.expires_at > now())
            ) INTO v_has_reviewer_role;

            IF NOT v_has_reviewer_role THEN
                RAISE EXCEPTION 'Reviewer % must hold an active human_reviewer platform role', NEW.reviewer_user_id;
            END IF;

            SELECT id
            INTO v_latest_assessment_id
            FROM safety_assessments
            WHERE donation_id = v_donation_id
            ORDER BY assessment_seq DESC
            LIMIT 1;

            IF v_latest_assessment_id IS DISTINCT FROM NEW.assessment_id THEN
                RAISE EXCEPTION 'Only the latest safety assessment (%) for donation % may be reviewed',
                    v_latest_assessment_id, v_donation_id;
            END IF;

            SELECT COALESCE(MAX(review_seq), 0) + 1
            INTO NEW.review_seq
            FROM safety_reviews
            WHERE assessment_id = NEW.assessment_id;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_safety_reviews_bi
        BEFORE INSERT ON safety_reviews
        FOR EACH ROW EXECUTE FUNCTION _foodloop_safety_reviews_bi();
        """
    )

    # ------------------------------------------------------------------
    # 4. Donations lifecycle & integrity triggers
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_donations_before_iud()
        RETURNS trigger AS $$
        DECLARE
            v_actor record;
            v_allowed boolean;
            v_latest_assessment_id uuid;
            v_latest_review_decision text;
            v_has_counted_verif boolean;
            v_has_live_assign boolean;
            v_has_sim_delivered boolean;
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF EXISTS (SELECT 1 FROM donation_status_history WHERE donation_id = OLD.id) THEN
                    RAISE EXCEPTION 'Cannot hard-delete donation % because status history exists', OLD.id;
                END IF;
                RETURN OLD;
            END IF;

            IF TG_OP = 'INSERT' THEN
                IF NEW.status <> 'draft' THEN
                    RAISE EXCEPTION 'New donations must start in draft status (got %)', NEW.status;
                END IF;
                SELECT * INTO v_actor FROM _foodloop_require_actor();
                RETURN NEW;
            END IF;

            -- TG_OP = 'UPDATE'
            IF NEW.status IS DISTINCT FROM OLD.status THEN
                SELECT EXISTS (
                    SELECT 1 FROM status_transitions
                    WHERE entity_type = 'donation'
                      AND from_status = OLD.status
                      AND to_status = NEW.status
                      AND is_active = true
                ) INTO v_allowed;

                IF NOT v_allowed THEN
                    RAISE EXCEPTION 'Invalid donation status transition from % to %', OLD.status, NEW.status;
                END IF;

                SELECT * INTO v_actor FROM _foodloop_require_actor();

                IF NEW.status = 'approved' THEN
                    PERFORM pg_advisory_xact_lock(hashtext(NEW.id::text));

                    SELECT id INTO v_latest_assessment_id
                    FROM safety_assessments
                    WHERE donation_id = NEW.id
                    ORDER BY assessment_seq DESC
                    LIMIT 1;

                    IF v_latest_assessment_id IS NULL THEN
                        RAISE EXCEPTION 'Cannot approve donation % without a safety assessment', NEW.id;
                    END IF;

                    SELECT decision INTO v_latest_review_decision
                    FROM safety_reviews
                    WHERE assessment_id = v_latest_assessment_id
                    ORDER BY review_seq DESC
                    LIMIT 1;

                    IF v_latest_review_decision IS DISTINCT FROM 'approved' THEN
                        RAISE EXCEPTION 'Cannot approve donation %: latest safety assessment % has latest review decision % (requires approved)',
                            NEW.id, v_latest_assessment_id, COALESCE(v_latest_review_decision, '<NONE>');
                    END IF;
                END IF;

                IF NEW.status = 'verified' THEN
                    IF NEW.is_demo THEN
                        RAISE EXCEPTION 'Demo donation % cannot transition to verified status', NEW.id;
                    END IF;

                    SELECT EXISTS (
                        SELECT 1 FROM distribution_verifications
                        WHERE donation_id = NEW.id
                          AND status = 'verified'
                          AND counts_toward_verified_metrics = true
                    ) INTO v_has_counted_verif;

                    IF NOT v_has_counted_verif THEN
                        RAISE EXCEPTION 'Donation % cannot transition to verified without an eligible counted distribution verification', NEW.id;
                    END IF;
                END IF;

                IF NEW.status = 'completed_simulated' THEN
                    SELECT EXISTS (
                        SELECT 1 FROM transport_assignments
                        WHERE donation_id = NEW.id
                          AND execution_mode = 'live'
                    ) INTO v_has_live_assign;

                    IF v_has_live_assign THEN
                        RAISE EXCEPTION 'Donation % has a live transport assignment and cannot be completed as simulated', NEW.id;
                    END IF;

                    SELECT EXISTS (
                        SELECT 1 FROM transport_assignments
                        WHERE donation_id = NEW.id
                          AND execution_mode = 'simulation'
                          AND status = 'delivered'
                    ) INTO v_has_sim_delivered;

                    IF NOT v_has_sim_delivered THEN
                        RAISE EXCEPTION 'Donation % requires a delivered simulated transport assignment for completed_simulated', NEW.id;
                    END IF;
                END IF;
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_donations_before_iud
        BEFORE INSERT OR UPDATE OR DELETE ON donations
        FOR EACH ROW EXECUTE FUNCTION _foodloop_donations_before_iud();
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_donations_after_iu()
        RETURNS trigger AS $$
        DECLARE
            v_actor record;
            v_from text;
        BEGIN
            IF TG_OP = 'INSERT' OR (TG_OP = 'UPDATE' AND NEW.status IS DISTINCT FROM OLD.status) THEN
                SELECT * INTO v_actor FROM _foodloop_require_actor();
                v_from := CASE WHEN TG_OP = 'INSERT' THEN NULL ELSE OLD.status END;

                PERFORM set_config('app.allow_history_write', 'on', true);
                INSERT INTO donation_status_history (
                    id, donation_id, from_status, to_status,
                    actor_type, actor_user_id, actor_ref, reason
                ) VALUES (
                    gen_random_uuid(), NEW.id, v_from, NEW.status,
                    v_actor.actor_type, v_actor.actor_user_id, v_actor.actor_ref, v_actor.actor_reason
                );
                PERFORM set_config('app.allow_history_write', 'off', true);
            END IF;
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_donations_after_iu
        AFTER INSERT OR UPDATE ON donations
        FOR EACH ROW EXECUTE FUNCTION _foodloop_donations_after_iu();
        """
    )

    # ------------------------------------------------------------------
    # 5. Transport assignments & simulation records triggers
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_assignments_before_iu()
        RETURNS trigger AS $$
        DECLARE
            v_actor record;
            v_allowed boolean;
            v_partner_is_demo boolean;
            v_donation_is_demo boolean;
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF NEW.status <> 'offered' THEN
                    RAISE EXCEPTION 'New transport assignments must start in offered status (got %)', NEW.status;
                END IF;
                SELECT * INTO v_actor FROM _foodloop_require_actor();
            ELSE
                IF NEW.execution_mode IS DISTINCT FROM OLD.execution_mode THEN
                    RAISE EXCEPTION 'Transport assignment execution_mode cannot be changed after creation';
                END IF;
                IF NEW.status IS DISTINCT FROM OLD.status THEN
                    SELECT EXISTS (
                        SELECT 1 FROM status_transitions
                        WHERE entity_type = 'transport_assignment'
                          AND from_status = OLD.status
                          AND to_status = NEW.status
                          AND is_active = true
                    ) INTO v_allowed;
                    IF NOT v_allowed THEN
                        RAISE EXCEPTION 'Invalid assignment status transition from % to %', OLD.status, NEW.status;
                    END IF;
                    SELECT * INTO v_actor FROM _foodloop_require_actor();
                END IF;
            END IF;

            SELECT is_demo INTO v_partner_is_demo FROM transport_partners WHERE id = NEW.partner_id;
            IF NEW.execution_mode = 'live' AND v_partner_is_demo THEN
                RAISE EXCEPTION 'Live transport assignments cannot use demo transport partners';
            END IF;
            IF NEW.execution_mode = 'simulation' AND NOT v_partner_is_demo THEN
                RAISE EXCEPTION 'Simulated transport assignments must use demo transport partners';
            END IF;

            SELECT is_demo INTO v_donation_is_demo FROM donations WHERE id = NEW.donation_id;
            IF NEW.execution_mode = 'live' AND v_donation_is_demo THEN
                RAISE EXCEPTION 'Demo donations cannot have live transport assignments';
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_transport_assignments_before_iu
        BEFORE INSERT OR UPDATE ON transport_assignments
        FOR EACH ROW EXECUTE FUNCTION _foodloop_assignments_before_iu();
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_assignments_after_iu()
        RETURNS trigger AS $$
        DECLARE
            v_actor record;
            v_from text;
        BEGIN
            IF TG_OP = 'INSERT' OR (TG_OP = 'UPDATE' AND NEW.status IS DISTINCT FROM OLD.status) THEN
                SELECT * INTO v_actor FROM _foodloop_require_actor();
                v_from := CASE WHEN TG_OP = 'INSERT' THEN NULL ELSE OLD.status END;

                PERFORM set_config('app.allow_history_write', 'on', true);
                INSERT INTO assignment_status_history (
                    id, assignment_id, from_status, to_status,
                    actor_type, actor_user_id, actor_ref, reason
                ) VALUES (
                    gen_random_uuid(), NEW.id, v_from, NEW.status,
                    v_actor.actor_type, v_actor.actor_user_id, v_actor.actor_ref, v_actor.actor_reason
                );
                PERFORM set_config('app.allow_history_write', 'off', true);
            END IF;
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_transport_assignments_after_iu
        AFTER INSERT OR UPDATE ON transport_assignments
        FOR EACH ROW EXECUTE FUNCTION _foodloop_assignments_after_iu();
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_sim_records_before_iu()
        RETURNS trigger AS $$
        DECLARE
            v_mode text;
        BEGIN
            SELECT execution_mode INTO v_mode FROM transport_assignments WHERE id = NEW.assignment_id;
            IF v_mode IS DISTINCT FROM 'simulation' THEN
                RAISE EXCEPTION 'Simulation records may only belong to simulated assignments (got %)', COALESCE(v_mode, '<NULL>');
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_sim_records_before_iu
        BEFORE INSERT OR UPDATE ON transport_simulation_records
        FOR EACH ROW EXECUTE FUNCTION _foodloop_sim_records_before_iu();
        """
    )

    # ------------------------------------------------------------------
    # 6. Distribution verifications & verified distributions triggers
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_verifications_before_iud()
        RETURNS trigger AS $$
        DECLARE
            v_actor record;
            v_allowed boolean;
            v_assign_donation_id uuid;
            v_assign_mode text;
            v_donation_is_demo boolean;
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF OLD.counts_toward_verified_metrics THEN
                    RAISE EXCEPTION 'Counted distribution verification % cannot be deleted', OLD.id;
                END IF;
                RETURN OLD;
            END IF;

            IF TG_OP = 'UPDATE' THEN
                IF OLD.counts_toward_verified_metrics THEN
                    RAISE EXCEPTION 'Counted distribution verification % cannot be altered', OLD.id;
                END IF;
                IF NEW.status IS DISTINCT FROM OLD.status THEN
                    SELECT EXISTS (
                        SELECT 1 FROM status_transitions
                        WHERE entity_type = 'distribution_verification'
                          AND from_status = OLD.status
                          AND to_status = NEW.status
                          AND is_active = true
                    ) INTO v_allowed;
                    IF NOT v_allowed THEN
                        RAISE EXCEPTION 'Invalid verification status transition from % to %', OLD.status, NEW.status;
                    END IF;
                    SELECT * INTO v_actor FROM _foodloop_require_actor();
                END IF;
            ELSE
                -- INSERT
                IF NEW.status <> 'pending' THEN
                    RAISE EXCEPTION 'New distribution verifications must start in pending status (got %)', NEW.status;
                END IF;
                SELECT * INTO v_actor FROM _foodloop_require_actor();
            END IF;

            IF NEW.assignment_id IS NOT NULL THEN
                SELECT donation_id, execution_mode
                INTO v_assign_donation_id, v_assign_mode
                FROM transport_assignments
                WHERE id = NEW.assignment_id;

                IF v_assign_donation_id IS DISTINCT FROM NEW.donation_id THEN
                    RAISE EXCEPTION 'Transport assignment % does not belong to donation %',
                        NEW.assignment_id, NEW.donation_id;
                END IF;
            END IF;

            IF NEW.counts_toward_verified_metrics THEN
                IF NEW.status <> 'verified' THEN
                    RAISE EXCEPTION 'Only verified distribution records can count toward verified metrics';
                END IF;
                IF NEW.verified_by_user_id IS NULL THEN
                    RAISE EXCEPTION 'Human verification (verified_by_user_id) is required to count toward verified metrics';
                END IF;
                SELECT is_demo INTO v_donation_is_demo FROM donations WHERE id = NEW.donation_id;
                IF v_donation_is_demo THEN
                    RAISE EXCEPTION 'Demo donations can never count toward verified metrics';
                END IF;
                IF NEW.assignment_id IS NOT NULL AND v_assign_mode = 'simulation' THEN
                    RAISE EXCEPTION 'Simulated assignments can never count toward verified metrics';
                END IF;
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_distribution_verifications_before_iud
        BEFORE INSERT OR UPDATE OR DELETE ON distribution_verifications
        FOR EACH ROW EXECUTE FUNCTION _foodloop_verifications_before_iud();
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_verifications_after_iu()
        RETURNS trigger AS $$
        DECLARE
            v_actor record;
            v_from text;
        BEGIN
            IF TG_OP = 'INSERT' OR (TG_OP = 'UPDATE' AND NEW.status IS DISTINCT FROM OLD.status) THEN
                SELECT * INTO v_actor FROM _foodloop_require_actor();
                v_from := CASE WHEN TG_OP = 'INSERT' THEN NULL ELSE OLD.status END;

                PERFORM set_config('app.allow_history_write', 'on', true);
                INSERT INTO verification_status_history (
                    id, verification_id, from_status, to_status,
                    actor_type, actor_user_id, actor_ref, reason
                ) VALUES (
                    gen_random_uuid(), NEW.id, v_from, NEW.status,
                    v_actor.actor_type, v_actor.actor_user_id, v_actor.actor_ref, v_actor.actor_reason
                );
                PERFORM set_config('app.allow_history_write', 'off', true);
            END IF;
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_distribution_verifications_after_iu
        AFTER INSERT OR UPDATE ON distribution_verifications
        FOR EACH ROW EXECUTE FUNCTION _foodloop_verifications_after_iu();
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_verified_distributions_bi()
        RETURNS trigger AS $$
        DECLARE
            v_verif_ok boolean;
            v_is_demo boolean;
        BEGIN
            SELECT (status = 'verified' AND counts_toward_verified_metrics = true)
            INTO v_verif_ok
            FROM distribution_verifications
            WHERE id = NEW.verification_id AND donation_id = NEW.donation_id;

            IF NOT COALESCE(v_verif_ok, false) THEN
                RAISE EXCEPTION 'verified_distributions requires an eligible counted distribution_verification for the same donation';
            END IF;

            SELECT is_demo INTO v_is_demo FROM donations WHERE id = NEW.donation_id;
            IF v_is_demo THEN
                RAISE EXCEPTION 'Demo donations cannot be recorded in verified_distributions';
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_verified_distributions_bi
        BEFORE INSERT ON verified_distributions
        FOR EACH ROW EXECUTE FUNCTION _foodloop_verified_distributions_bi();
        """
    )

    # ------------------------------------------------------------------
    # 7. NGO verification lifecycle audit trail
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE OR REPLACE FUNCTION _foodloop_ngo_verif_audit_after_iu()
        RETURNS trigger AS $$
        DECLARE
            v_actor record;
            v_action text;
            v_before jsonb;
            v_after jsonb;
        BEGIN
            IF TG_OP = 'INSERT' OR (TG_OP = 'UPDATE' AND NEW.status IS DISTINCT FROM OLD.status) THEN
                SELECT * INTO v_actor FROM _foodloop_require_actor();
                v_action := CASE WHEN TG_OP = 'INSERT' THEN 'created' ELSE 'status_changed' END;
                v_before := CASE WHEN TG_OP = 'INSERT' THEN NULL ELSE jsonb_build_object('status', OLD.status) END;
                v_after := jsonb_build_object('status', NEW.status, 'ngo_profile_id', NEW.ngo_profile_id);

                INSERT INTO audit_events (
                    id, entity_type, entity_id, action,
                    actor_type, actor_user_id, actor_ref, reason,
                    before_state, after_state
                ) VALUES (
                    gen_random_uuid(), 'ngo_verification', NEW.id, v_action,
                    v_actor.actor_type, v_actor.actor_user_id, v_actor.actor_ref, v_actor.actor_reason,
                    v_before, v_after
                );
            END IF;
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_ngo_verifications_audit_after_iu
        AFTER INSERT OR UPDATE ON ngo_verifications
        FOR EACH ROW EXECUTE FUNCTION _foodloop_ngo_verif_audit_after_iu();
        """
    )


def downgrade() -> None:
    # Drop triggers
    op.execute("DROP TRIGGER IF EXISTS trg_ngo_verifications_audit_after_iu ON ngo_verifications;")
    op.execute("DROP TRIGGER IF EXISTS trg_verified_distributions_bi ON verified_distributions;")
    op.execute("DROP TRIGGER IF EXISTS trg_distribution_verifications_after_iu ON distribution_verifications;")
    op.execute("DROP TRIGGER IF EXISTS trg_distribution_verifications_before_iud ON distribution_verifications;")
    op.execute("DROP TRIGGER IF EXISTS trg_sim_records_before_iu ON transport_simulation_records;")
    op.execute("DROP TRIGGER IF EXISTS trg_transport_assignments_after_iu ON transport_assignments;")
    op.execute("DROP TRIGGER IF EXISTS trg_transport_assignments_before_iu ON transport_assignments;")
    op.execute("DROP TRIGGER IF EXISTS trg_donations_after_iu ON donations;")
    op.execute("DROP TRIGGER IF EXISTS trg_donations_before_iud ON donations;")
    op.execute("DROP TRIGGER IF EXISTS trg_safety_reviews_bi ON safety_reviews;")
    op.execute("DROP TRIGGER IF EXISTS trg_safety_assessments_bi ON safety_assessments;")

    for imm_tbl in ("safety_reviews", "safety_evidence", "audit_events", "verified_distributions"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{imm_tbl}_no_truncate ON {imm_tbl};")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{imm_tbl}_immutable ON {imm_tbl};")

    for hist_tbl in (
        "donation_status_history",
        "assignment_status_history",
        "verification_status_history",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{hist_tbl}_no_truncate ON {hist_tbl};")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{hist_tbl}_append_only ON {hist_tbl};")

    # Drop functions
    for fn in (
        "_foodloop_ngo_verif_audit_after_iu()",
        "_foodloop_verified_distributions_bi()",
        "_foodloop_verifications_after_iu()",
        "_foodloop_verifications_before_iud()",
        "_foodloop_sim_records_before_iu()",
        "_foodloop_assignments_after_iu()",
        "_foodloop_assignments_before_iu()",
        "_foodloop_donations_after_iu()",
        "_foodloop_donations_before_iud()",
        "_foodloop_safety_reviews_bi()",
        "_foodloop_safety_assessments_bi()",
        "_foodloop_guard_immutable_table()",
        "_foodloop_guard_append_only_history()",
        "_foodloop_require_actor()",
    ):
        op.execute(f"DROP FUNCTION IF EXISTS {fn};")

    # Delete seeded reference data ONLY if not referenced by any table
    op.execute(
        """
        DELETE FROM roles r
        WHERE r.is_system = true
          AND NOT EXISTS (SELECT 1 FROM user_platform_roles upr WHERE upr.role_id = r.id)
          AND NOT EXISTS (SELECT 1 FROM role_permissions rp WHERE rp.role_id = r.id);
        """
    )
    op.execute("DELETE FROM status_transitions;")
