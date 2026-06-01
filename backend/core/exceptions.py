"""
Custom exceptions for the application.
"""


class AppException(Exception):
    """Base application exception."""

    def __init__(self, message: str, status_code: int = 500, error_code: str = "INTERNAL_ERROR"):
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        super().__init__(self.message)


class AuthenticationError(AppException):
    """Authentication related errors."""

    def __init__(self, message: str = "Authentication failed"):
        super().__init__(message, status_code=401, error_code="AUTHENTICATION_ERROR")


class AuthorizationError(AppException):
    """Authorization related errors."""

    def __init__(self, message: str = "Permission denied"):
        super().__init__(message, status_code=403, error_code="AUTHORIZATION_ERROR")


class NotFoundError(AppException):
    """Resource not found errors."""

    def __init__(self, message: str = "Resource not found"):
        super().__init__(message, status_code=404, error_code="NOT_FOUND")


class ValidationError(AppException):
    """Validation errors."""

    def __init__(self, message: str = "Validation failed"):
        super().__init__(message, status_code=422, error_code="VALIDATION_ERROR")


class LLMError(AppException):
    """LLM service errors."""

    def __init__(self, message: str = "LLM service error"):
        super().__init__(message, status_code=503, error_code="LLM_ERROR")


class DocumentProcessingError(AppException):
    """Document processing errors."""

    def __init__(self, message: str = "Document processing failed"):
        super().__init__(message, status_code=500, error_code="DOCUMENT_PROCESSING_ERROR")
