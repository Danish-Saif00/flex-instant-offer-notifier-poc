from datetime import datetime
from typing import Any, Optional


class Offer:
    """
    Normalized Amazon Flex offer model.

    This class is only responsible for parsing and formatting offer data.
    It does not accept, reserve, grab, or modify any offer.

    Client requirement:
    - Detect eligible offers
    - Apply alert rules
    - Send notification
    - User manually accepts/declines inside official Amazon Flex app
    """

    def __init__(self, offerResponseObject: dict[str, Any]) -> None:
        self.rawPayload = offerResponseObject

        self.id: Optional[str] = offerResponseObject.get("offerId")
        self.hidden: bool = bool(offerResponseObject.get("hidden", False))

        self.expirationDate = self.__from_timestamp(
            offerResponseObject.get("expirationDate")
        )
        self.startTime = self.__from_timestamp(
            offerResponseObject.get("startTime")
        )
        self.endTime = self.__from_timestamp(
            offerResponseObject.get("endTime")
        )

        self.location: Optional[str] = offerResponseObject.get("serviceAreaId")
        self.serviceAreaId: Optional[str] = offerResponseObject.get("serviceAreaId")

        self.market: Optional[str] = offerResponseObject.get("market")
        self.storeName: Optional[str] = (
            offerResponseObject.get("storeName")
            or offerResponseObject.get("serviceAreaName")
            or offerResponseObject.get("pickupLocationName")
        )

        rate_info = offerResponseObject.get("rateInfo") or {}

        self.currency: str = rate_info.get("currencyCode") or "USD"
        self.blockRate: float = self.__to_float(rate_info.get("priceAmount"))

        self.distanceMiles: Optional[float] = self.__optional_float(
            offerResponseObject.get("distanceMiles")
            or offerResponseObject.get("mileage")
            or offerResponseObject.get("totalDistance")
        )

        self.ratePerHour: float = self.__calculate_rate_per_hour()
        self.weekday: Optional[int] = (
            self.expirationDate.weekday() if self.expirationDate else None
        )

        self.systemDetectedAt: datetime = datetime.utcnow()

    def is_valid(self) -> bool:
        return bool(self.id)

    def matches_minimum_payout(self, minimum_payout: Optional[float]) -> bool:
        if minimum_payout is None:
            return True

        return self.blockRate >= minimum_payout

    def matches_max_distance(self, max_distance_miles: Optional[float]) -> bool:
        if max_distance_miles is None:
            return True

        if self.distanceMiles is None:
            return False

        return self.distanceMiles <= max_distance_miles

    def to_alert_message(self) -> str:
        """
        Message format for notification-only alerts.
        This message tells the user to manually check Amazon Flex app.
        """

        body = "Amazon Flex Offer Detected\n\n"
        body += f"Offer ID: {self.id or 'Unknown'}\n"
        body += f"Location: {self.storeName or self.location or 'Unknown'}\n"
        body += f"Service Area ID: {self.serviceAreaId or 'Unknown'}\n"
        body += f"Pay: {self.currency} {self.blockRate:.2f}\n"

        if self.ratePerHour:
            body += f"Pay rate per hour: {self.currency} {self.ratePerHour:.2f}\n"

        if self.distanceMiles is not None:
            body += f"Distance: {self.distanceMiles} miles\n"

        if self.startTime:
            body += f"Start time: {self.startTime.strftime('%Y-%m-%d %H:%M:%S UTC')}\n"

        if self.endTime:
            body += f"End time: {self.endTime.strftime('%Y-%m-%d %H:%M:%S UTC')}\n"

        if self.expirationDate:
            body += f"Expires at: {self.expirationDate.strftime('%Y-%m-%d %H:%M:%S UTC')}\n"

        body += "\nAction: Please open the official Amazon Flex app and manually accept or decline."

        return body

    def toString(self) -> str:
        """
        Backward-compatible method name used by the old code.
        Internally it now returns the notification-only alert message.
        """

        return self.to_alert_message()

    def to_dict(self) -> dict[str, Any]:
        return {
            "offerId": self.id,
            "hidden": self.hidden,
            "serviceAreaId": self.serviceAreaId,
            "market": self.market,
            "storeName": self.storeName,
            "currency": self.currency,
            "blockRate": self.blockRate,
            "ratePerHour": self.ratePerHour,
            "distanceMiles": self.distanceMiles,
            "expirationDate": self.__datetime_to_string(self.expirationDate),
            "startTime": self.__datetime_to_string(self.startTime),
            "endTime": self.__datetime_to_string(self.endTime),
            "systemDetectedAt": self.__datetime_to_string(self.systemDetectedAt),
        }

    def __calculate_rate_per_hour(self) -> float:
        if not self.startTime or not self.endTime:
            return 0.0

        duration_hours = (self.endTime - self.startTime).total_seconds() / 3600

        if duration_hours <= 0:
            return 0.0

        return self.blockRate / duration_hours

    @staticmethod
    def __from_timestamp(value: Any) -> Optional[datetime]:
        if value is None:
            return None

        try:
            return datetime.utcfromtimestamp(float(value))
        except (TypeError, ValueError, OSError):
            return None

    @staticmethod
    def __to_float(value: Any) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def __optional_float(value: Any) -> Optional[float]:
        if value is None:
            return None

        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def __datetime_to_string(value: Optional[datetime]) -> Optional[str]:
        return value.isoformat() if value else None