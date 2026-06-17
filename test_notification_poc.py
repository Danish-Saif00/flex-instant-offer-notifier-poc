from datetime import UTC, datetime, timedelta

from lib.Log import Log
from lib.Notifier import Notifier
from lib.Offer import Offer
from lib.Rules import Rules


def unix_timestamp(value: datetime) -> int:
    return int(value.timestamp())


def main() -> None:
    now = datetime.now(UTC)

    config = {
        "notificationChannel": "console",
        "sentAlertsLogPath": "logs/sent_alerts.jsonl",
        "detectedOffersLogPath": "logs/detected_offers.jsonl",
        "latencyLogPath": "logs/latency_log.jsonl",
        "minBlockRate": 20,
        "minPayRatePerHour": 15,
        "maxDistanceMiles": 15,
        "arrivalBuffer": 10,
        "desiredWarehouses": ["WHOLE_FOODS_TEST_MARKET"],
        "desiredStores": ["Whole Foods Market Test Store"],
        "targetMarketName": "test-market",
    }

    mock_raw_offer = {
        "offerId": "MOCK-WHOLE-FOODS-INSTANT-OFFER-001",
        "hidden": False,
        "serviceAreaId": "WHOLE_FOODS_TEST_MARKET",
        "market": "test-market",
        "storeName": "Whole Foods Market Test Store",
        "distanceMiles": 6.5,
        "expirationDate": unix_timestamp(now + timedelta(minutes=5)),
        "startTime": unix_timestamp(now + timedelta(minutes=45)),
        "endTime": unix_timestamp(now + timedelta(hours=2, minutes=45)),
        "rateInfo": {
            "currencyCode": "USD",
            "priceAmount": 48,
        },
    }

    offer = Offer(mock_raw_offer)

    Log.detected_offer(
        file_path=config["detectedOffersLogPath"],
        offer_payload=offer.to_dict(),
    )

    rules = Rules(
        config=config,
        desired_weekdays=None,
    )

    should_alert, reasons = rules.evaluate(offer)

    print("\n--- MOCK OFFER TEST RESULT ---")
    print(f"Offer ID: {offer.id}")
    print(f"Should alert: {should_alert}")
    print(f"Reasons: {reasons}")

    if not should_alert:
        Log.latency(
            file_path=config["latencyLogPath"],
            latency_payload={
                "offerId": offer.id,
                "decision": "ignore",
                "reasons": reasons,
                "systemDetectedAt": offer.systemDetectedAt.isoformat() + "Z",
                "notificationSentAt": None,
                "notificationSuccess": False,
                "notificationChannel": None,
                "notificationLatencyMs": None,
            },
        )
        raise RuntimeError(f"Mock offer should have passed rules but failed: {reasons}")

    notifier = Notifier(config=config)
    result = notifier.send_offer_alert(offer=offer, reasons=reasons)

    print("\n--- NOTIFICATION RESULT ---")
    print(result)

    if not result.get("success"):
        raise RuntimeError(f"Notification failed: {result}")

    notification_latency_ms = None

    if result.get("sentAt"):
        sent_at = datetime.fromisoformat(result["sentAt"].replace("Z", "+00:00"))
        detected_at = offer.systemDetectedAt.replace(tzinfo=UTC)
        notification_latency_ms = int((sent_at - detected_at).total_seconds() * 1000)

    Log.latency(
        file_path=config["latencyLogPath"],
        latency_payload={
            "offerId": offer.id,
            "decision": "alert",
            "reasons": reasons,
            "systemDetectedAt": offer.systemDetectedAt.isoformat() + "Z",
            "notificationSentAt": result.get("sentAt"),
            "notificationSuccess": bool(result.get("success")),
            "notificationChannel": result.get("channel"),
            "notificationLatencyMs": notification_latency_ms,
        },
    )

    print("\nMock notification-only POC test passed successfully.")
    print("\nGenerated logs:")
    print(f"- {config['detectedOffersLogPath']}")
    print(f"- {config['sentAlertsLogPath']}")
    print(f"- {config['latencyLogPath']}")


if __name__ == "__main__":
    main()