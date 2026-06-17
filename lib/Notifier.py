from datetime import datetime
from typing import Any, Optional

import requests

from lib.Log import Log
from lib.Offer import Offer


class Notifier:
    """
    Notification dispatcher for the notification-only POC.

    Supported channels:
    - console
    - twilio sms
    - telegram

    This class does not accept, reserve, grab, or modify Amazon Flex offers.
    """

    def __init__(self, config: dict[str, Any], twilio_client: Optional[Any] = None) -> None:
        self.config = config
        self.twilio_client = twilio_client

        self.notification_channel = config.get("notificationChannel", "console")

        self.twilio_sms_enabled = bool(config.get("twilioSmsEnabled", False))
        self.twilio_from_number = config.get("twilioFromNumber", "")
        self.twilio_to_number = config.get("twilioToNumber", "")

        self.telegram_enabled = bool(config.get("telegramEnabled", False))
        self.telegram_bot_token = config.get("telegramBotToken", "")
        self.telegram_chat_id = config.get("telegramChatId", "")

        self.sent_alerts_log_path = config.get("sentAlertsLogPath", "logs/sent_alerts.jsonl")

    def send_offer_alert(self, offer: Offer, reasons: list[str]) -> dict[str, Any]:
        sent_at = datetime.utcnow()
        message = self.__build_offer_message(offer=offer, reasons=reasons)

        result = {
            "offerId": offer.id,
            "channel": self.notification_channel,
            "sentAt": sent_at.isoformat() + "Z",
            "success": False,
            "error": None,
            "reasons": reasons,
        }

        try:
            if self.notification_channel == "telegram":
                self.__send_telegram(message)
                result["success"] = True

            elif self.notification_channel == "sms":
                self.__send_sms(message)
                result["success"] = True

            else:
                self.__send_console(message)
                result["success"] = True
                result["channel"] = "console"

        except Exception as error:
            result["success"] = False
            result["error"] = str(error)
            Log.error(f"Failed to send alert for offer {offer.id}: {error}")

        Log.sent_alert(self.sent_alerts_log_path, result)
        return result

    def __send_console(self, message: str) -> None:
        Log.info("\n" + message)

    def __send_sms(self, message: str) -> None:
        if not self.twilio_sms_enabled:
            raise RuntimeError("SMS channel selected but twilioSmsEnabled is false.")

        if self.twilio_client is None:
            raise RuntimeError("SMS channel selected but Twilio client is not configured.")

        if not self.twilio_from_number or not self.twilio_to_number:
            raise RuntimeError("Twilio from/to numbers are missing.")

        self.twilio_client.messages.create(
            to=self.twilio_to_number,
            from_=self.twilio_from_number,
            body=message,
        )

    def __send_telegram(self, message: str) -> None:
        if not self.telegram_enabled:
            raise RuntimeError("Telegram channel selected but telegramEnabled is false.")

        if not self.telegram_bot_token or not self.telegram_chat_id:
            raise RuntimeError("Telegram bot token or chat ID is missing.")

        url = f"https://api.telegram.org/bot{self.telegram_bot_token}/sendMessage"

        response = requests.post(
            url,
            json={
                "chat_id": self.telegram_chat_id,
                "text": message,
                "disable_web_page_preview": True,
            },
            timeout=15,
        )

        if response.status_code >= 400:
            raise RuntimeError(
                f"Telegram request failed with status {response.status_code}: {response.text}"
            )

    @staticmethod
    def __build_offer_message(offer: Offer, reasons: list[str]) -> str:
        message = offer.to_alert_message()

        message += "\n\nPOC Status: Notification-only alert."
        message += "\nMatched Rules: " + ", ".join(reasons)
        message += "\n\nImportant: This system did not accept or reserve this offer."

        return message