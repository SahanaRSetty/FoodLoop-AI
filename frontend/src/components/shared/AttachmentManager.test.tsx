import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { AttachmentManager } from "@/components/shared/AttachmentManager";
import { jsonResponse } from "@/test/mockFetch";
import { renderWithProviders } from "@/test/render";

describe("AttachmentManager", () => {
    let fetchMock: Mock;

    beforeEach(() => {
        fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
    });

    it("validates invalid files, uploads valid PDF, downloads, and confirms before deleting", async () => {
        const user = userEvent.setup({ pointerEventsCheck: 0 });
        let attachments = [
            {
                id: "att-1",
                original_filename: "existing.pdf",
                mime_type: "application/pdf",
                file_extension: "pdf",
                file_size_bytes: 2048,
                sha256_checksum: "a".repeat(64),
                uploader_user_id: "u1",
                organisation_id: "org-1",
                related_entity_type: "safety_evidence",
                related_entity_id: "ev-1",
                category: "safety_document",
                created_at: "2026-12-17T00:00:00Z",
            },
        ];

        fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
            const url = typeof input === "string" ? input : input.toString();
            if (url.endsWith("/api/v1/safety-evidence/ev-1/attachments")) {
                return Promise.resolve(jsonResponse(attachments));
            }
            if (url.endsWith("/api/v1/attachments/upload") && init?.method === "POST") {
                const created = {
                    id: "att-2",
                    original_filename: "new-cert.pdf",
                    mime_type: "application/pdf",
                    file_extension: "pdf",
                    file_size_bytes: 1024,
                    sha256_checksum: "b".repeat(64),
                    uploader_user_id: "u1",
                    organisation_id: "org-1",
                    related_entity_type: "safety_evidence",
                    related_entity_id: "ev-1",
                    category: "safety_document",
                    created_at: "2026-12-17T01:00:00Z",
                };
                attachments = [created, ...attachments];
                return Promise.resolve(jsonResponse(created, 201));
            }
            if (url.endsWith("/api/v1/attachments/att-1/download")) {
                return Promise.resolve(new Response(new Blob(["%PDF-1.4"], { type: "application/pdf" }), { status: 200 }));
            }
            if (url.endsWith("/api/v1/attachments/att-1") && init?.method === "DELETE") {
                attachments = attachments.filter((a) => a.id !== "att-1");
                return Promise.resolve(jsonResponse({ message: "Attachment deleted" }));
            }
            return Promise.resolve(jsonResponse({}));
        });

        // Stub URL.createObjectURL / revokeObjectURL without replacing the global URL constructor
        Object.defineProperty(URL, "createObjectURL", { value: vi.fn(() => "blob:test"), configurable: true });
        Object.defineProperty(URL, "revokeObjectURL", { value: vi.fn(), configurable: true });

        renderWithProviders(
            <AttachmentManager entityType="safety_evidence" entityId="ev-1" category="safety_document" />,
        );

        expect(await screen.findByText("existing.pdf")).toBeInTheDocument();

        // Reject unsupported file client-side
        const fileInput = screen.getByLabelText("Upload Attachments") as HTMLInputElement;
        fireEvent.change(fileInput, {
            target: { files: [new File(["exe"], "malware.exe", { type: "application/x-msdownload" })] },
        });
        expect(await screen.findByText(/Unsupported file type/i)).toBeInTheDocument();

        // Upload valid PDF
        fireEvent.change(fileInput, {
            target: { files: [new File(["%PDF-1.4"], "new-cert.pdf", { type: "application/pdf" })] },
        });
        expect(await screen.findByText('Uploaded "new-cert.pdf".')).toBeInTheDocument();
        expect(await screen.findByText("new-cert.pdf")).toBeInTheDocument();

        // Download existing.pdf
        await user.click(screen.getByRole("button", { name: "Download existing.pdf" }));
        await waitFor(() =>
            expect(fetchMock).toHaveBeenCalledWith(
                expect.stringContaining("/api/v1/attachments/att-1/download"),
                expect.anything(),
            ),
        );

        // Delete requires confirmation
        await user.click(screen.getByRole("button", { name: "Delete existing.pdf" }));
        await user.click(screen.getByRole("button", { name: "Confirm" }));
        expect(await screen.findByText("Attachment deleted.")).toBeInTheDocument();
    });

    it("hides upload and delete controls when RBAC flags disable them", async () => {
        fetchMock.mockResolvedValueOnce(jsonResponse([]));
        renderWithProviders(
            <AttachmentManager
                entityType="safety_evidence"
                entityId="ev-2"
                category="safety_document"
                canUpload={false}
                canDelete={false}
            />,
        );
        expect(await screen.findByText("No files uploaded yet.")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /upload file/i })).not.toBeInTheDocument();
    });
});
