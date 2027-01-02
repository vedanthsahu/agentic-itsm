"""Users get a short message with a reference number. The log has the details under the same number."""
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from logger import enhanced_logger


class NoTextFound(ValueError):
    """Search could never find this file. The user sees the message."""


def log_with_reference(context: str, error: BaseException) -> str:
    """Log the error in full and return the message for the user."""
    if isinstance(error, HTTPException) and error.status_code < 500:
        return error.detail
    return _log(context, error)[1]


def _log(context: str, error: BaseException) -> tuple[str, str]:
    reference = uuid.uuid4().hex[:8]
    details = error.detail if isinstance(error, HTTPException) else f"{type(error).__name__}: {error}"
    enhanced_logger.error(f"[{reference}] {context}: {details}",
                          exc_info=error)
    return reference, f"Something went wrong. Please try again. Reference: {reference}"


async def _handle(request: Request, error: Exception) -> JSONResponse:
    status = error.status_code if isinstance(error, HTTPException) else 500
    headers = getattr(error, "headers", None)
    # Text is often str(exception), which can name servers and files. Other details were built for the user.
    if status < 500 or (isinstance(error, HTTPException) and not isinstance(error.detail, str)):
        return JSONResponse({"detail": error.detail, "message": _message(error.detail)}, status, headers)
    reference, message = _log(f"{request.method} {request.url.path}", error)
    return JSONResponse({"detail": message, "message": message, "reference": reference}, status, headers)


def _message(detail):
    """The web client shows `message`; FastAPI itself only sends `detail`."""
    return detail.get("message") if isinstance(detail, dict) else detail


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(HTTPException, _handle)
    app.add_exception_handler(Exception, _handle)
