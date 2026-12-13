from datetime import datetime

from rest_framework import serializers


class PointSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class PlaceSerializer(PointSerializer):
    label = serializers.CharField(max_length=300)


class SearchSerializer(serializers.Serializer):
    q = serializers.CharField(min_length=2, max_length=100)


class WallClockField(serializers.DateTimeField):
    """A local date and time kept exactly as typed, with no time zone attached."""

    def __init__(self, **kwargs) -> None:
        # One strict format, so a value carrying a UTC offset is refused, not silently converted.
        super().__init__(input_formats=["%Y-%m-%dT%H:%M"], **kwargs)

    def enforce_timezone(self, value: datetime) -> datetime:
        return value


class TripSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = WallClockField()  # at the origin
    load_lb = serializers.IntegerField(min_value=0, max_value=200_000)
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50])
