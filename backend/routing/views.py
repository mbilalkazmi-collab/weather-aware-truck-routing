import logging
from datetime import UTC

from django.conf import settings
from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import clients
from .planner import PlanError, TripRequest, plan_trip
from .serializers import PlanRequestSerializer

log = logging.getLogger(__name__)


@api_view(["POST"])
def plan(request):
    """Plan a trip: three routes with weather risk at each checkpoint and a recommendation."""
    form = PlanRequestSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    try:
        origin = clients.geocode(data["origin"])
        destination = clients.geocode(data["destination"])
        missing = [name for name, place in (("origin", origin), ("destination", destination)) if place is None]
        if missing:
            return Response({name: ["Place not found in the US."] for name in missing}, status=status.HTTP_400_BAD_REQUEST)
        result = plan_trip(
            TripRequest(origin, destination, data["departure"].astimezone(UTC), data["load_lb"], data["interval_mi"])
        )
    except PlanError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    except clients.UpstreamError as exc:
        log.warning("upstream failure: %s", exc)
        detail = (
            "The free weather/routing APIs are rate-limiting this server. Please retry in a minute."
            if isinstance(exc, clients.RateLimited)
            else "A routing or weather service is unavailable. Please retry in a minute."
        )
        return Response({"detail": detail}, status=status.HTTP_502_BAD_GATEWAY)
    return Response(result)


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


def spa_index(request):
    """Serve the built React app (index.html); its assets are served by WhiteNoise."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        return HttpResponse("Frontend not built. Run `npm run build` in frontend/.", status=503)
    return HttpResponse(index.read_bytes(), content_type="text/html")
