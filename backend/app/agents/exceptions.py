"""Agent framework exceptions mapped cleanly to structured API errors."""

from __future__ import annotations

from app.core.errors import AppError, BadRequestError, ForbiddenError, NotFoundError


class AgentError(AppError):
    """Base error for AI agent framework failures."""

    status_code = 500
    code = "agent_error"


class AgentNotFoundError(NotFoundError):
    """Raised when an unknown agent_id is requested."""

    code = "agent_not_found"


class AgentValidationError(BadRequestError):
    """Raised when agent input validation fails."""

    code = "agent_validation_error"


class AgentPermissionError(ForbiddenError):
    """Raised when the caller lacks permission to execute an agent."""

    code = "agent_permission_denied"


class AgentExecutionError(AgentError):
    """Raised when an agent fails unexpectedly during execution."""

    status_code = 500
    code = "agent_execution_failed"
