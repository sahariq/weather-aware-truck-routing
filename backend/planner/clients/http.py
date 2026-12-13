import logging

import requests
from django.conf import settings

from planner.errors import UpstreamError

logger = logging.getLogger(__name__)


def get_json(service: str, url: str, params: dict, timeout: float = 30) -> tuple[int, dict | list]:
    """GET a JSON document. Returns (status, body); raises UpstreamError when there is none.

    A 4xx body is returned because these services explain the problem in it.
    """
    try:
        response = requests.get(
            url,
            params=params,
            timeout=timeout,
            headers={"User-Agent": settings.HTTP_USER_AGENT},
        )
        if response.status_code == 429:
            raise UpstreamError(
                "rate_limited",
                f"The free {service} service is busy right now. Wait a minute and try again.",
            )
        if response.status_code >= 500:
            raise UpstreamError(
                "upstream_failed", f"The {service} service is not responding. Try again shortly."
            )
        return response.status_code, response.json()
    except requests.RequestException as error:  # also covers a body that is not JSON
        # Not the error's text: it holds the full URL, with the places the user typed.
        logger.warning("%s request failed: %s", service, type(error).__name__)
        raise UpstreamError(
            "upstream_failed", f"Could not reach the {service} service. Try again shortly."
        ) from error
