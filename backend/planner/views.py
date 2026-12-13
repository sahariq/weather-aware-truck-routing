import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from django.http import HttpRequest, JsonResponse
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView, exception_handler

from . import clients
from .errors import PlanError
from .plan import Place, plan_trip
from .serializers import PointSerializer, SearchSerializer, TripSerializer

logger = logging.getLogger(__name__)


def health(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"ok": True})


class PlacesView(APIView):
    """GET /api/places?q=denver: suggestions for the origin and destination boxes."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "lookup"

    def get(self, request: Request) -> Response:
        query = _validated(SearchSerializer, request.query_params)["q"]
        return Response({"places": clients.geocoding_client().search(query)})


class LocalTimeView(APIView):
    """GET /api/local-time?lat=..&lon=..: the clock at the origin, to label the departure box."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "lookup"

    def get(self, request: Request) -> Response:
        point = _validated(PointSerializer, request.query_params)
        timezone = clients.weather_client().timezone_at(point["lon"], point["lat"])
        now = datetime.now(ZoneInfo(timezone))
        return Response({"timezone": timezone, "now": now.strftime("%Y-%m-%dT%H:%M")})


class PlanView(APIView):
    """POST /api/plan: the whole trip plan, including 48 hours of heatmap data."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "plan"

    def post(self, request: Request) -> Response:
        trip = _validated(TripSerializer, request.data)
        trip["origin"] = Place(**trip["origin"])
        trip["destination"] = Place(**trip["destination"])
        return Response(plan_trip(**trip))


def _validated(serializer_class: type[Serializer], data: dict) -> dict:
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def api_exception_handler(error: Exception, context: dict) -> Response:
    """Give every failure the same shape: {"error": {"code", "message", "field"}}."""
    if isinstance(error, PlanError):
        return _error_response(error.status, error.code, error.message, error.field)
    if isinstance(error, ValidationError):
        field, message = _first_problem(error.detail)
        return _error_response(400, "invalid", message, field)
    if isinstance(error, Throttled):
        return _error_response(
            429, "throttled", "Too many requests. Wait a minute and try again.", None
        )
    response = exception_handler(error, context)
    if response is not None:
        return _error_response(response.status_code, "bad_request", str(error), None)
    logger.error("Unexpected error", exc_info=error)
    message = "The planner ran into a problem. Try again in a moment."
    return _error_response(500, "internal", message, None)


def _error_response(status: int, code: str, message: str, field: str | None) -> Response:
    return Response({"error": {"code": code, "message": message, "field": field}}, status=status)


def _first_problem(detail: dict | list | str, field: str | None = None) -> tuple[str | None, str]:
    """The first message in DRF's nested error detail, with its top-level field name."""
    while isinstance(detail, (dict, list)):
        if isinstance(detail, dict):
            key, detail = next(iter(detail.items()))
            field = field or key
        else:
            detail = detail[0]
    return field, str(detail)
