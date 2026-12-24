from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler


class AccountBlocked(APIException):
    status_code = 403
    default_code = "account_blocked"


class InvalidCredentials(APIException):
    status_code = 400
    default_code = "invalid_credentials"


class InvalidTransition(APIException):
    status_code = 400
    default_code = "invalid_transition"


def _messages(detail):
    if isinstance(detail, dict) and set(detail.keys()) == {"detail"}:
        return {}
    if isinstance(detail, dict):
        result = {}
        for field, value in detail.items():
            if isinstance(value, (list, tuple)):
                result[field] = [str(item) for item in value]
            else:
                result[field] = [str(value)]
        return result
    if isinstance(detail, (list, tuple)):
        return {"non_field_errors": [str(item) for item in detail]}
    return {}


def _detail_text(detail):
    if isinstance(detail, dict):
        for value in detail.values():
            if isinstance(value, (list, tuple)) and value:
                return str(value[0])
            if value:
                return str(value)
        return "Invalid input."
    if isinstance(detail, (list, tuple)) and detail:
        return str(detail[0])
    return str(detail)


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)

    if response is None:
        if isinstance(exc, DjangoValidationError):
            if hasattr(exc, "message_dict"):
                detail = exc.message_dict
            else:
                detail = exc.messages
            response = Response(detail, status=400)
        elif isinstance(exc, DjangoPermissionDenied):
            response = Response(
                {"detail": str(exc) or "You do not have permission."},
                status=403,
            )
        elif isinstance(exc, Http404):
            response = Response(
                {"detail": "Not found."},
                status=404,
            )
        else:
            return None

    detail = response.data.get("detail", response.data)
    errors = _messages(response.data) if isinstance(response.data, dict) else {}

    if isinstance(exc, AccountBlocked):
        code = "account_blocked"
    elif isinstance(exc, InvalidCredentials):
        code = "invalid_credentials"
    elif isinstance(exc, InvalidTransition):
        code = "invalid_transition"
    elif isinstance(exc, exceptions.Throttled):
        code = "throttled"
    elif isinstance(exc, exceptions.NotAuthenticated):
        code = "not_authenticated"
    elif isinstance(exc, exceptions.AuthenticationFailed):
        code = "not_authenticated"
    elif isinstance(exc, (exceptions.PermissionDenied, DjangoPermissionDenied)):
        code = "permission_denied"
    elif isinstance(exc, (exceptions.NotFound, Http404)):
        code = "not_found"
    elif isinstance(exc, (exceptions.ValidationError, DjangoValidationError)):
        code = "validation_error"
    else:
        code = getattr(exc, "default_code", "validation_error")

    payload = {
        "detail": _detail_text(detail),
        "code": code,
        "errors": errors,
    }
    if isinstance(exc, exceptions.Throttled):
        payload["retry_after"] = exc.wait

    return Response(payload, status=response.status_code)
