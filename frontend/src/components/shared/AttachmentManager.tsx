import { Download, Paperclip, Trash2, Upload } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
    type AttachmentCategory,
    type AttachmentEntityType,
    downloadAttachment,
    useDeleteAttachment,
    useEntityAttachments,
    useUploadAttachment,
} from "@/hooks/api/useAttachments";

const ALLOWED_TYPES = new Set(["application/pdf", "image/jpeg", "image/png", "image/webp"]);
const ALLOWED_EXTS = new Set(["pdf", "jpg", "jpeg", "png", "webp"]);
const MAX_FILE_BYTES = 10 * 1024 * 1024;

function formatBytes(bytes: number): string {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export interface AttachmentManagerProps {
    entityType: AttachmentEntityType;
    entityId: string;
    category: AttachmentCategory;
    allowedCategories?: Array<{ value: AttachmentCategory; label: string }>;
    canUpload?: boolean;
    canDelete?: boolean;
    label?: string;
}

export function AttachmentManager({
    entityType,
    entityId,
    category,
    allowedCategories,
    canUpload = true,
    canDelete = true,
    label = "Attachments",
}: AttachmentManagerProps) {
    const fileInputRef = useRef<HTMLInputElement | null>(null);
    const [selectedCategory, setSelectedCategory] = useState<AttachmentCategory>(category);
    const [dragActive, setDragActive] = useState(false);
    const [clientError, setClientError] = useState<string | null>(null);
    const [statusMsg, setStatusMsg] = useState<string | null>(null);
    const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

    const listQuery = useEntityAttachments(entityType, entityId);
    const uploadMutation = useUploadAttachment();
    const deleteMutation = useDeleteAttachment();

    const validateAndUpload = async (file: File | undefined) => {
        if (!file) return;
        setClientError(null);
        setStatusMsg(null);

        if (file.size === 0) {
            setClientError("Selected file is empty.");
            return;
        }
        if (file.size > MAX_FILE_BYTES) {
            setClientError("File exceeds the 10 MB maximum upload limit.");
            return;
        }
        const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
        if (!ALLOWED_EXTS.has(ext) && !ALLOWED_TYPES.has(file.type)) {
            setClientError("Unsupported file type. Allowed formats: PDF, JPEG, PNG, WebP.");
            return;
        }

        try {
            const uploaded = await uploadMutation.mutateAsync({
                file,
                relatedEntityType: entityType,
                relatedEntityId: entityId,
                category: selectedCategory,
            });
            setStatusMsg(`Uploaded "${uploaded.original_filename}".`);
        } catch (err) {
            setClientError(err instanceof Error ? err.message : "Upload failed.");
        } finally {
            if (fileInputRef.current) {
                fileInputRef.current.value = "";
            }
        }
    };

    const handleDrop = (e: DragEvent<HTMLDivElement>) => {
        e.preventDefault();
        setDragActive(false);
        if (!canUpload || uploadMutation.isPending) return;
        void validateAndUpload(e.dataTransfer.files?.[0]);
    };

    const handleDownload = async (attachmentId: string, filename: string) => {
        setClientError(null);
        try {
            await downloadAttachment(attachmentId, filename);
        } catch (err) {
            setClientError(err instanceof Error ? err.message : "Download failed.");
        }
    };

    const handleDelete = async (attachmentId: string) => {
        setClientError(null);
        setStatusMsg(null);
        try {
            await deleteMutation.mutateAsync({
                attachmentId,
                relatedEntityType: entityType,
                relatedEntityId: entityId,
            });
            setConfirmDeleteId(null);
            setStatusMsg("Attachment deleted.");
        } catch (err) {
            setClientError(err instanceof Error ? err.message : "Delete failed.");
        }
    };

    return (
        <div className="mt-2 space-y-2 rounded border bg-muted/10 p-2 text-xs">
            <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1 font-medium text-foreground">
                    <Paperclip className="size-3.5" aria-hidden="true" />
                    {label} ({listQuery.data?.length ?? 0})
                </span>
                {allowedCategories && allowedCategories.length > 1 ? (
                    <select
                        aria-label="Attachment category"
                        value={selectedCategory}
                        onChange={(e) => setSelectedCategory(e.target.value as AttachmentCategory)}
                        className="h-6 rounded border border-input bg-background px-1.5 text-[11px]"
                    >
                        {allowedCategories.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                                {opt.label}
                            </option>
                        ))}
                    </select>
                ) : null}
            </div>

            {canUpload ? (
                <div
                    onDragOver={(e) => {
                        e.preventDefault();
                        setDragActive(true);
                    }}
                    onDragLeave={() => setDragActive(false)}
                    onDrop={handleDrop}
                    className={`flex flex-wrap items-center justify-between gap-2 rounded border border-dashed p-2 transition-colors ${
                        dragActive ? "border-primary bg-primary/5" : "border-border"
                    }`}
                >
                    <span className="text-[11px] text-muted-foreground">
                        PDF, JPEG, PNG, or WebP (max 10 MB)
                    </span>
                    <input
                        ref={fileInputRef}
                        type="file"
                        accept=".pdf,.jpg,.jpeg,.png,.webp"
                        aria-label={`Upload ${label}`}
                        className="hidden"
                        onChange={(e) => void validateAndUpload(e.target.files?.[0])}
                    />
                    <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-7 px-2 text-[11px]"
                        disabled={uploadMutation.isPending}
                        onClick={() => fileInputRef.current?.click()}
                    >
                        <Upload className="mr-1 size-3" aria-hidden="true" />
                        {uploadMutation.isPending ? "Uploading…" : "Upload file"}
                    </Button>
                </div>
            ) : null}

            {clientError ? (
                <p role="alert" className="text-[11px] text-destructive">
                    {clientError}
                </p>
            ) : null}
            {statusMsg ? (
                <p role="status" className="text-[11px] text-primary">
                    {statusMsg}
                </p>
            ) : null}

            {listQuery.isLoading ? (
                <div className="text-[11px] text-muted-foreground">Loading attachments…</div>
            ) : listQuery.isError ? (
                <div className="text-[11px] text-destructive">Unable to load attachments.</div>
            ) : (listQuery.data?.length ?? 0) === 0 ? (
                <div className="text-[11px] text-muted-foreground">No files uploaded yet.</div>
            ) : (
                <ul className="space-y-1">
                    {listQuery.data?.map((att) => (
                        <li
                            key={att.id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded border bg-background px-2 py-1.5"
                        >
                            <div className="min-w-0 flex-1 space-y-0.5">
                                <div className="truncate font-medium">{att.original_filename}</div>
                                <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-muted-foreground">
                                    <Badge variant="outline" className="text-[10px]">
                                        {att.file_extension.toUpperCase()}
                                    </Badge>
                                    <span>{formatBytes(att.file_size_bytes)}</span>
                                    <span>·</span>
                                    <span>{new Date(att.created_at).toLocaleDateString()}</span>
                                </div>
                            </div>
                            <div className="flex items-center gap-1">
                                <Button
                                    type="button"
                                    size="sm"
                                    variant="ghost"
                                    className="h-6 px-2 text-[11px]"
                                    aria-label={`Download ${att.original_filename}`}
                                    onClick={() => void handleDownload(att.id, att.original_filename)}
                                >
                                    <Download className="mr-1 size-3" aria-hidden="true" />
                                    Download
                                </Button>
                                {canDelete ? (
                                    confirmDeleteId === att.id ? (
                                        <>
                                            <Button
                                                type="button"
                                                size="sm"
                                                variant="destructive"
                                                className="h-6 px-2 text-[11px]"
                                                disabled={deleteMutation.isPending}
                                                onClick={() => void handleDelete(att.id)}
                                            >
                                                Confirm
                                            </Button>
                                            <Button
                                                type="button"
                                                size="sm"
                                                variant="ghost"
                                                className="h-6 px-1.5 text-[11px]"
                                                onClick={() => setConfirmDeleteId(null)}
                                            >
                                                Cancel
                                            </Button>
                                        </>
                                    ) : (
                                        <Button
                                            type="button"
                                            size="icon"
                                            variant="ghost"
                                            className="size-6 text-muted-foreground hover:text-destructive"
                                            aria-label={`Delete ${att.original_filename}`}
                                            onClick={() => setConfirmDeleteId(att.id)}
                                        >
                                            <Trash2 className="size-3" aria-hidden="true" />
                                        </Button>
                                    )
                                ) : null}
                            </div>
                        </li>
                    ))}
                </ul>
            )}
        </div>
    );
}
