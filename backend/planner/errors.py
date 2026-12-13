"""Errors that are safe to show to the user as they are."""


class PlanError(Exception):
    """The trip cannot be planned as asked. `field` points at the form input to fix, if any."""

    status = 422

    def __init__(self, code: str, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field


class UpstreamError(PlanError):
    """A routing, weather or geocoding service failed. Trying again may work."""

    status = 502
