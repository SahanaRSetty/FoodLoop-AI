import { AlertTriangle, CheckCircle2, ClipboardCheck, FileText, ShieldCheck } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { AttachmentManager } from "@/components/shared/AttachmentManager";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
    useAddSafetyEvidence,
    useAssessmentReviews,
    useCreateSafetyReview,
    useCurrentUser,
    useDonationSafetyAssessments,
    useDonationSafetyEvidence,
    useRunSafetyComplianceAgent,
    useSubmitForSafetyReview,
    useUpdateDonationItemSafety,
    type DonationItemRecord,
    type DonationRecord,
} from "@/hooks/api/usePlatform";

const EVIDENCE_TYPES = [
    "packaging_label",
    "photo",
    "temperature_log",
    "checklist",
    "document",
    "other",
] as const;

const EDITABLE_STATUSES = new Set(["draft", "submitted", "safety_pending", "safety_rejected"]);

function toDateTimeLocal(iso: string | null | undefined): string {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function ItemSafetyEditorRow({
    donationId,
    item,
    canEdit,
    onUpdated,
}: {
    donationId: string;
    item: DonationItemRecord;
    canEdit: boolean;
    onUpdated: (donation: DonationRecord) => void;
}) {
    const updateMutation = useUpdateDonationItemSafety();
    const [editing, setEditing] = useState(false);
    const [allergensText, setAllergensText] = useState((item.allergens ?? []).join(", "));
    const [packagingCondition, setPackagingCondition] = useState(item.packaging_condition ?? "");
    const [preparedAt, setPreparedAt] = useState(toDateTimeLocal(item.prepared_at));
    const [useByAt, setUseByAt] = useState(toDateTimeLocal(item.use_by_at));
    const [error, setError] = useState<string | null>(null);
    const [savedMsg, setSavedMsg] = useState<string | null>(null);

    useEffect(() => {
        setAllergensText((item.allergens ?? []).join(", "));
        setPackagingCondition(item.packaging_condition ?? "");
        setPreparedAt(toDateTimeLocal(item.prepared_at));
        setUseByAt(toDateTimeLocal(item.use_by_at));
    }, [item]);

    async function handleSave(e: FormEvent) {
        e.preventDefault();
        setError(null);
        setSavedMsg(null);

        if (preparedAt && useByAt && new Date(useByAt) < new Date(preparedAt)) {
            setError("Use-by date must be on or after prepared date.");
            return;
        }

        const allergensList = allergensText
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean);

        try {
            const updated = await updateMutation.mutateAsync({
                donationId,
                itemId: item.id,
                payload: {
                    allergens: allergensList,
                    packaging_condition: packagingCondition.trim() || null,
                    prepared_at: preparedAt ? new Date(preparedAt).toISOString() : null,
                    use_by_at: useByAt ? new Date(useByAt).toISOString() : null,
                },
            });
            onUpdated(updated);
            setEditing(false);
            setSavedMsg("Safety metadata saved.");
        } catch (err) {
            setError(err instanceof Error ? err.message : "Failed to save item safety metadata.");
        }
    }

    return (
        <li className="rounded-md border p-2.5 text-xs space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                    <div className="font-medium text-sm">{item.name}</div>
                    <div className="text-muted-foreground">
                        {item.quantity} {item.unit} ({item.estimated_weight_kg} kg) · {item.storage_requirement}
                    </div>
                </div>
                {canEdit ? (
                    <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                            setEditing((v) => !v);
                            setError(null);
                            setSavedMsg(null);
                        }}
                    >
                        {editing ? "Close" : "Edit safety details"}
                    </Button>
                ) : null}
            </div>

            <div className="grid gap-1 text-muted-foreground sm:grid-cols-2">
                <div>
                    Allergens:{" "}
                    <span className="text-foreground">
                        {item.allergens && item.allergens.length > 0
                            ? item.allergens.join(", ")
                            : item.allergens !== null && item.allergens !== undefined
                              ? "None declared"
                              : "Missing"}
                    </span>
                </div>
                <div>
                    Packaging:{" "}
                    <span className="text-foreground">{item.packaging_condition ?? "Missing"}</span>
                </div>
                <div>
                    Prepared:{" "}
                    <span className="text-foreground">
                        {item.prepared_at ? new Date(item.prepared_at).toLocaleString() : "Missing"}
                    </span>
                </div>
                <div>
                    Use by:{" "}
                    <span className="text-foreground">
                        {item.use_by_at ? new Date(item.use_by_at).toLocaleString() : "Missing"}
                    </span>
                </div>
            </div>

            {savedMsg ? (
                <div className="text-emerald-700 dark:text-emerald-300">{savedMsg}</div>
            ) : null}

            {editing ? (
                <form onSubmit={handleSave} className="space-y-2 border-t pt-2">
                    {error ? (
                        <div role="alert" className="text-destructive">
                            {error}
                        </div>
                    ) : null}
                    <div className="grid gap-2 sm:grid-cols-2">
                        <div className="space-y-1">
                            <Label htmlFor={`allergens-${item.id}`} className="text-xs">
                                Allergens (comma-separated)
                            </Label>
                            <Input
                                id={`allergens-${item.id}`}
                                placeholder="e.g. wheat, gluten, milk"
                                value={allergensText}
                                onChange={(e) => setAllergensText(e.target.value)}
                            />
                        </div>
                        <div className="space-y-1">
                            <Label htmlFor={`pkg-${item.id}`} className="text-xs">
                                Packaging Condition
                            </Label>
                            <Input
                                id={`pkg-${item.id}`}
                                placeholder="e.g. Sealed food-grade tray"
                                value={packagingCondition}
                                onChange={(e) => setPackagingCondition(e.target.value)}
                            />
                        </div>
                        <div className="space-y-1">
                            <Label htmlFor={`prep-${item.id}`} className="text-xs">
                                Prepared At
                            </Label>
                            <Input
                                id={`prep-${item.id}`}
                                type="datetime-local"
                                value={preparedAt}
                                onChange={(e) => setPreparedAt(e.target.value)}
                            />
                        </div>
                        <div className="space-y-1">
                            <Label htmlFor={`useby-${item.id}`} className="text-xs">
                                Use By At
                            </Label>
                            <Input
                                id={`useby-${item.id}`}
                                type="datetime-local"
                                value={useByAt}
                                onChange={(e) => setUseByAt(e.target.value)}
                            />
                        </div>
                    </div>
                    <div className="flex justify-end gap-2">
                        <Button type="submit" size="sm" disabled={updateMutation.isPending}>
                            {updateMutation.isPending ? "Saving…" : "Save safety metadata"}
                        </Button>
                    </div>
                </form>
            ) : null}
        </li>
    );
}

export function DonationSafetyPanel({
    donation,
    onDonationUpdated,
}: {
    donation: DonationRecord;
    onDonationUpdated: (donation: DonationRecord) => void;
}) {
    const currentUserQuery = useCurrentUser();
    const evidenceQuery = useDonationSafetyEvidence(donation.id);
    const assessmentsQuery = useDonationSafetyAssessments(donation.id);
    const addEvidenceMutation = useAddSafetyEvidence();
    const runAgentMutation = useRunSafetyComplianceAgent();
    const submitSafetyMutation = useSubmitForSafetyReview();
    const createReviewMutation = useCreateSafetyReview();

    const latestAssessment = assessmentsQuery.data?.[0];
    const reviewsQuery = useAssessmentReviews(latestAssessment?.id, Boolean(latestAssessment));

    const [evidenceType, setEvidenceType] = useState<string>("packaging_label");
    const [evidenceSummary, setEvidenceSummary] = useState("");
    const [evidenceFilePath, setEvidenceFilePath] = useState("");
    const [evidenceError, setEvidenceError] = useState<string | null>(null);

    const [reviewDecision, setReviewDecision] = useState<"approved" | "rejected" | "needs_info">("approved");
    const [reviewRationale, setReviewRationale] = useState("");
    const [reviewError, setReviewError] = useState<string | null>(null);
    const [workflowError, setWorkflowError] = useState<string | null>(null);

    const canEditItems = EDITABLE_STATUSES.has(donation.status);
    const currentUser = currentUserQuery.data;
    const isHumanReviewer = Boolean(currentUser?.roles?.includes("human_reviewer"));
    const isSelfDonation = Boolean(
        currentUser?.id && donation.created_by_user_id && currentUser.id === donation.created_by_user_id,
    );
    const canSubmitHumanReview = isHumanReviewer && !isSelfDonation && Boolean(latestAssessment);

    async function handleAddEvidence(e: FormEvent) {
        e.preventDefault();
        setEvidenceError(null);
        if (!evidenceSummary.trim()) {
            setEvidenceError("Please provide an evidence summary.");
            return;
        }
        try {
            await addEvidenceMutation.mutateAsync({
                donationId: donation.id,
                payload: {
                    evidence_type: evidenceType,
                    summary: evidenceSummary.trim(),
                    file_path: evidenceFilePath.trim() || null,
                    assessment_id: latestAssessment?.id ?? null,
                },
            });
            setEvidenceSummary("");
            setEvidenceFilePath("");
        } catch (err) {
            setEvidenceError(err instanceof Error ? err.message : "Failed to record safety evidence.");
        }
    }

    async function handleRunCompliance() {
        setWorkflowError(null);
        try {
            await runAgentMutation.mutateAsync({ donationId: donation.id, recordAssessment: true });
        } catch (err) {
            setWorkflowError(err instanceof Error ? err.message : "Failed to run safety compliance check.");
        }
    }

    async function handleSubmitForHumanReview() {
        setWorkflowError(null);
        try {
            const updated = await submitSafetyMutation.mutateAsync({ donationId: donation.id });
            onDonationUpdated(updated);
        } catch (err) {
            setWorkflowError(err instanceof Error ? err.message : "Failed to submit for human review.");
        }
    }

    async function handleReviewSubmit(e: FormEvent) {
        e.preventDefault();
        setReviewError(null);
        if (!latestAssessment) return;
        if (!reviewRationale.trim()) {
            setReviewError("Please provide a review rationale.");
            return;
        }
        try {
            await createReviewMutation.mutateAsync({
                assessmentId: latestAssessment.id,
                payload: {
                    decision: reviewDecision,
                    rationale: reviewRationale.trim(),
                },
            });
            setReviewRationale("");
        } catch (err) {
            setReviewError(err instanceof Error ? err.message : "Failed to submit human review.");
        }
    }

    return (
        <div className="space-y-4 border-t pt-4">
            {/* 1. Item Safety Metadata */}
            <div className="space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    Items &amp; Safety Metadata
                </div>
                <ul className="space-y-2">
                    {donation.items.map((item) => (
                        <ItemSafetyEditorRow
                            key={item.id}
                            donationId={donation.id}
                            item={item}
                            canEdit={canEditItems}
                            onUpdated={onDonationUpdated}
                        />
                    ))}
                </ul>
            </div>

            {/* 2. Safety Evidence */}
            <div className="space-y-2 border-t pt-3">
                <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    <FileText className="size-3.5" aria-hidden="true" />
                    Safety Evidence ({evidenceQuery.data?.length ?? 0})
                </div>
                {evidenceQuery.data && evidenceQuery.data.length > 0 ? (
                    <ul className="space-y-1.5">
                        {evidenceQuery.data.map((ev) => (
                            <li key={ev.id} className="rounded border p-2 text-xs">
                                <div className="flex items-center justify-between gap-2">
                                    <Badge variant="outline">{ev.evidence_type}</Badge>
                                    <span className="text-muted-foreground">
                                        {new Date(ev.created_at).toLocaleString()}
                                    </span>
                                </div>
                                {ev.summary ? <div className="mt-1">{ev.summary}</div> : null}
                                {ev.file_path ? (
                                    <div className="text-muted-foreground truncate">Ref: {ev.file_path}</div>
                                ) : null}
                                <AttachmentManager
                                    entityType="safety_evidence"
                                    entityId={ev.id}
                                    category="safety_document"
                                    label="Safety files"
                                />
                            </li>
                        ))}
                    </ul>
                ) : (
                    <div className="text-xs text-muted-foreground">No safety evidence recorded yet.</div>
                )}

                <form onSubmit={handleAddEvidence} className="space-y-2 rounded-md border bg-muted/20 p-2.5">
                    <div className="text-xs font-medium">Record safety evidence</div>
                    {evidenceError ? (
                        <div role="alert" className="text-xs text-destructive">
                            {evidenceError}
                        </div>
                    ) : null}
                    <div className="grid gap-2 sm:grid-cols-2">
                        <div className="space-y-1">
                            <Label htmlFor="evidence-type" className="text-xs">
                                Evidence Type
                            </Label>
                            <select
                                id="evidence-type"
                                value={evidenceType}
                                onChange={(e) => setEvidenceType(e.target.value)}
                                className="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                            >
                                {EVIDENCE_TYPES.map((t) => (
                                    <option key={t} value={t}>
                                        {t}
                                    </option>
                                ))}
                            </select>
                        </div>
                        <div className="space-y-1">
                            <Label htmlFor="evidence-file-ref" className="text-xs">
                                Document / Reference (optional)
                            </Label>
                            <Input
                                id="evidence-file-ref"
                                placeholder="e.g. label-batch-01.jpg"
                                value={evidenceFilePath}
                                onChange={(e) => setEvidenceFilePath(e.target.value)}
                                className="h-8 text-xs"
                            />
                        </div>
                    </div>
                    <div className="space-y-1">
                        <Label htmlFor="evidence-summary" className="text-xs">
                            Evidence Summary
                        </Label>
                        <Input
                            id="evidence-summary"
                            placeholder="Describe packaging integrity, allergens, or temperature log"
                            value={evidenceSummary}
                            onChange={(e) => setEvidenceSummary(e.target.value)}
                            className="h-8 text-xs"
                        />
                    </div>
                    <Button type="submit" size="sm" variant="secondary" disabled={addEvidenceMutation.isPending}>
                        {addEvidenceMutation.isPending ? "Recording…" : "Add Safety Evidence"}
                    </Button>
                </form>
            </div>

            {/* 3. Assessment History & Rule Evaluations */}
            <div className="space-y-2 border-t pt-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        <ClipboardCheck className="size-3.5" aria-hidden="true" />
                        Assessment History ({assessmentsQuery.data?.length ?? 0})
                    </div>
                    <div className="flex flex-wrap gap-2">
                        <Button
                            size="sm"
                            variant="outline"
                            disabled={runAgentMutation.isPending}
                            onClick={handleRunCompliance}
                        >
                            {runAgentMutation.isPending ? "Evaluating…" : "Run Safety Check"}
                        </Button>
                        {donation.status === "submitted" || donation.status === "safety_rejected" ? (
                            <Button
                                size="sm"
                                disabled={submitSafetyMutation.isPending}
                                onClick={handleSubmitForHumanReview}
                            >
                                {submitSafetyMutation.isPending
                                    ? "Submitting…"
                                    : "Submit for Human Review"}
                            </Button>
                        ) : null}
                    </div>
                </div>
                {workflowError ? (
                    <div role="alert" className="text-xs text-destructive">
                        {workflowError}
                    </div>
                ) : null}

                {assessmentsQuery.data && assessmentsQuery.data.length > 0 ? (
                    <div className="space-y-2">
                        {assessmentsQuery.data.map((assess) => (
                            <div key={assess.id} className="rounded-md border p-2.5 text-xs space-y-2">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                    <div className="font-medium">
                                        Assessment #{assess.assessment_seq} · {assess.agent_name}
                                    </div>
                                    <Badge
                                        variant={
                                            assess.verdict === "pass_pending_human"
                                                ? "secondary"
                                                : "destructive"
                                        }
                                    >
                                        {assess.verdict}
                                    </Badge>
                                </div>
                                <div className="text-muted-foreground">{assess.rationale}</div>
                                {assess.findings?.missing_information &&
                                assess.findings.missing_information.length > 0 ? (
                                    <div className="flex items-start gap-1.5 rounded bg-amber-500/10 p-2 text-amber-900 dark:text-amber-200">
                                        <AlertTriangle className="size-3.5 mt-0.5 shrink-0" aria-hidden="true" />
                                        <span>
                                            Missing information:{" "}
                                            {assess.findings.missing_information.join(", ")}
                                        </span>
                                    </div>
                                ) : null}
                                {assess.rule_evaluations.length > 0 ? (
                                    <ul className="space-y-1 pt-1">
                                        {assess.rule_evaluations.map((re) => (
                                            <li
                                                key={re.safety_rule_id}
                                                className="rounded bg-muted/40 p-2 space-y-0.5"
                                            >
                                                <div className="flex items-center justify-between gap-2">
                                                    <span className="font-medium">
                                                        {re.title ?? re.rule_code ?? re.safety_rule_id}
                                                    </span>
                                                    <Badge variant="outline">
                                                        {re.passed === true
                                                            ? "passed"
                                                            : re.passed === false
                                                              ? "failed"
                                                              : "needs_info"}
                                                    </Badge>
                                                </div>
                                                {re.notes ? (
                                                    <div className="text-muted-foreground">{re.notes}</div>
                                                ) : null}
                                                {re.source_name ? (
                                                    <div className="text-[11px] text-muted-foreground">
                                                        Source: {re.source_name}
                                                        {re.jurisdiction ? ` (${re.jurisdiction})` : ""}
                                                        {re.document_url ? (
                                                            <>
                                                                {" · "}
                                                                <a
                                                                    href={re.document_url}
                                                                    target="_blank"
                                                                    rel="noreferrer"
                                                                    className="underline"
                                                                >
                                                                    Citation
                                                                </a>
                                                            </>
                                                        ) : null}
                                                    </div>
                                                ) : null}
                                            </li>
                                        ))}
                                    </ul>
                                ) : null}
                            </div>
                        ))}
                    </div>
                ) : (
                    <div className="text-xs text-muted-foreground">
                        No safety assessments recorded yet. Click &ldquo;Run Safety Check&rdquo; to evaluate
                        against configured rules.
                    </div>
                )}
            </div>

            {/* 4. Human Reviewer Gate */}
            <div className="space-y-2 border-t pt-3">
                <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    <ShieldCheck className="size-3.5" aria-hidden="true" />
                    Human Safety Review
                </div>
                <div className="text-xs text-muted-foreground">
                    Food safety approval requires an active <strong>human_reviewer</strong> who did not
                    create this donation. AI assessments never approve food independently.
                </div>

                {reviewsQuery.data && reviewsQuery.data.length > 0 ? (
                    <ul className="space-y-1.5">
                        {reviewsQuery.data.map((rev) => (
                            <li key={rev.id} className="rounded border p-2 text-xs space-y-1">
                                <div className="flex items-center justify-between">
                                    <span className="font-medium flex items-center gap-1">
                                        <CheckCircle2 className="size-3.5" aria-hidden="true" />
                                        Review #{rev.review_seq}: {rev.decision}
                                    </span>
                                    <span className="text-muted-foreground">
                                        {new Date(rev.created_at).toLocaleString()}
                                    </span>
                                </div>
                                <div className="text-muted-foreground">{rev.rationale}</div>
                            </li>
                        ))}
                    </ul>
                ) : null}

                {canSubmitHumanReview ? (
                    <form onSubmit={handleReviewSubmit} className="space-y-2 rounded-md border p-2.5">
                        <div className="text-xs font-medium">Record Human Review Decision</div>
                        {reviewError ? (
                            <div role="alert" className="text-xs text-destructive">
                                {reviewError}
                            </div>
                        ) : null}
                        <div className="space-y-1">
                            <Label htmlFor="review-decision" className="text-xs">
                                Decision
                            </Label>
                            <select
                                id="review-decision"
                                value={reviewDecision}
                                onChange={(e) =>
                                    setReviewDecision(
                                        e.target.value as "approved" | "rejected" | "needs_info",
                                    )
                                }
                                className="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                            >
                                <option value="approved">approved</option>
                                <option value="rejected">rejected</option>
                                <option value="needs_info">needs_info</option>
                            </select>
                        </div>
                        <div className="space-y-1">
                            <Label htmlFor="review-rationale" className="text-xs">
                                Reviewer Rationale
                            </Label>
                            <Input
                                id="review-rationale"
                                placeholder="Document verification of packaging, allergens, and date marking"
                                value={reviewRationale}
                                onChange={(e) => setReviewRationale(e.target.value)}
                                className="h-8 text-xs"
                            />
                        </div>
                        <Button type="submit" size="sm" disabled={createReviewMutation.isPending}>
                            {createReviewMutation.isPending ? "Recording…" : "Submit Human Review"}
                        </Button>
                    </form>
                ) : (
                    <div className="rounded-md border bg-muted/30 p-2.5 text-xs text-muted-foreground">
                        {!isHumanReviewer
                            ? "Your current account does not hold the human_reviewer role."
                            : isSelfDonation
                              ? "Self-review is prohibited: you cannot review a donation you created."
                              : "Run and save a safety assessment first before recording a human review."}
                    </div>
                )}
            </div>
        </div>
    );
}
