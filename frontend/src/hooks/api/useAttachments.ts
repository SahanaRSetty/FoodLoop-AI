import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { AUTH_TOKEN_STORAGE_KEY, apiClient, buildUrl } from "@/services/api/client";

export type AttachmentCategory =
    | "safety_document"
    | "pickup_photo"
    | "delivery_photo"
    | "supporting_document";

export type AttachmentEntityType =
    | "safety_evidence"
    | "delivery_confirmation"
    | "donation";

export interface AttachmentRecord {
    id: string;
    original_filename: string;
    mime_type: string;
    file_extension: string;
    file_size_bytes: number;
    sha256_checksum: string;
    uploader_user_id: string | null;
    organisation_id: string | null;
    related_entity_type: AttachmentEntityType;
    related_entity_id: string;
    category: AttachmentCategory;
    created_at: string;
}

export function useEntityAttachments(
    entityType: AttachmentEntityType,
    entityId: string | undefined,
    enabled = true,
) {
    const path =
        entityType === "safety_evidence"
            ? `/api/v1/safety-evidence/${entityId}/attachments`
            : entityType === "delivery_confirmation"
              ? `/api/v1/delivery-confirmations/${entityId}/attachments`
              : "";
    return useQuery({
        queryKey: ["attachments", entityType, entityId] as const,
        queryFn: ({ signal }) => apiClient.get<AttachmentRecord[]>(path, { signal }),
        enabled: enabled && Boolean(entityId && path),
        retry: false,
    });
}

export function useUploadAttachment() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: async (input: {
            file: File;
            relatedEntityType: AttachmentEntityType;
            relatedEntityId: string;
            category: AttachmentCategory;
        }) => {
            const form = new FormData();
            form.append("file", input.file);
            form.append("related_entity_type", input.relatedEntityType);
            form.append("related_entity_id", input.relatedEntityId);
            form.append("category", input.category);
            return apiClient.postForm<AttachmentRecord>("/api/v1/attachments/upload", form);
        },
        onSuccess: (created) => {
            void qc.invalidateQueries({
                queryKey: ["attachments", created.related_entity_type, created.related_entity_id],
            });
        },
    });
}

export function useDeleteAttachment() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: (input: {
            attachmentId: string;
            relatedEntityType: AttachmentEntityType;
            relatedEntityId: string;
        }) => apiClient.delete<{ message: string }>(`/api/v1/attachments/${input.attachmentId}`),
        onSuccess: (_data, vars) => {
            void qc.invalidateQueries({
                queryKey: ["attachments", vars.relatedEntityType, vars.relatedEntityId],
            });
        },
    });
}

export async function downloadAttachment(attachmentId: string, filename: string): Promise<void> {
    const url = buildUrl(`/api/v1/attachments/${attachmentId}/download`);
    const headers: Record<string, string> = {};
    if (typeof window !== "undefined") {
        const token = window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
        if (token) {
            headers.Authorization = `Bearer ${token}`;
        }
    }
    const res = await fetch(url, { method: "GET", headers });
    if (!res.ok) {
        throw new Error(`Download failed (HTTP ${res.status})`);
    }
    const blob = await res.blob();
    const objectUrl = URL.createObjectURL(blob);
    try {
        const link = document.createElement("a");
        link.href = objectUrl;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
    } finally {
        URL.revokeObjectURL(objectUrl);
    }
}
