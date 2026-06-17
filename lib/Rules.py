from datetime import datetime
from typing import Any

from lib.Offer import Offer


class Rules:
    """
    Alert eligibility rules for notification-only POC.

    This class only decides whether an offer should trigger a notification.
    It does not accept, reserve, grab, or modify any offer.
    """

    def __init__(self, config: dict[str, Any], desired_weekdays: set[int] | None) -> None:
        self.config = config
        self.desired_weekdays = desired_weekdays

        self.min_block_rate = config.get("minBlockRate", 0)
        self.min_pay_rate_per_hour = config.get("minPayRatePerHour", 0)
        self.max_distance_miles = config.get("maxDistanceMiles")

        self.arrival_buffer = config.get("arrivalBuffer", 0)

        self.desired_warehouses = set(config.get("desiredWarehouses", []))
        self.desired_stores = {
            store.lower().strip()
            for store in config.get("desiredStores", [])
            if isinstance(store, str) and store.strip()
        }

        self.target_market_name = str(config.get("targetMarketName", "")).lower().strip()

    def evaluate(self, offer: Offer) -> tuple[bool, list[str]]:
        reasons: list[str] = []

        if not offer.is_valid():
            return False, ["invalid_offer_missing_id"]

        if offer.hidden:
            return False, ["offer_hidden"]

        if self.desired_weekdays:
            if offer.weekday not in self.desired_weekdays:
                return False, ["weekday_not_allowed"]

            reasons.append("weekday_allowed")

        if self.desired_warehouses:
            if not offer.serviceAreaId or offer.serviceAreaId not in self.desired_warehouses:
                return False, ["service_area_not_allowed"]

            reasons.append("service_area_allowed")

        if self.desired_stores:
            store_name = (offer.storeName or "").lower().strip()

            if store_name not in self.desired_stores:
                return False, ["store_not_allowed"]

            reasons.append("store_allowed")

        if self.target_market_name:
            market = (offer.market or "").lower().strip()

            if market != self.target_market_name:
                return False, ["market_not_allowed"]

            reasons.append("market_allowed")

        if self.min_block_rate:
            if offer.blockRate < self.min_block_rate:
                return False, ["payout_below_minimum"]

            reasons.append("payout_allowed")

        if self.min_pay_rate_per_hour:
            if offer.ratePerHour < self.min_pay_rate_per_hour:
                return False, ["pay_rate_per_hour_below_minimum"]

            reasons.append("pay_rate_per_hour_allowed")

        if self.max_distance_miles is not None:
            if not offer.matches_max_distance(self.max_distance_miles):
                return False, ["distance_above_maximum_or_missing"]

            reasons.append("distance_allowed")

        if self.arrival_buffer:
            if not offer.startTime:
                return False, ["start_time_missing"]

            delta_time_minutes = (offer.startTime - datetime.utcnow()).total_seconds() / 60

            if delta_time_minutes < self.arrival_buffer:
                return False, ["arrival_buffer_not_satisfied"]

            reasons.append("arrival_buffer_allowed")

        if not reasons:
            reasons.append("no_filter_blocked_offer")

        return True, reasons