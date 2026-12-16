/**
 * Shared API types.
 *
 * Mirrors the backend error format defined in backend/app/core/errors.py.
 * Every error response from the FastAPI backend has this shape:
 *
 *   { "error": { "code": "...", "message": "...", "request_id": "...", "details": ... } }
 *
 * `details` is present only when the backend has something safe to show.
 */

/** One entry of `details` on a 422 validation error. The backend never echoes submitted values. */
export interface ValidationErrorDetail {
    loc: Array<string | number>;
    msg: string;
    type: string;
}

/**
 * Error codes the backend currently produces:
 * "http_<status>" (for example "http_404"), "validation_error", "internal_error",
 * "bad_request", "unauthenticated", "forbidden", "not_found", "conflict".
 * Kept as `string` because later phases add codes.
 */
export type ApiErrorCode = string;

export interface ApiErrorBody {
    code: ApiErrorCode;
    message: string;
    request_id: string;
    /** For "validation_error" this is ValidationErrorDetail[]; other errors may use other shapes. */
    details?: unknown;
}

export interface ApiErrorEnvelope {
    error: ApiErrorBody;
}