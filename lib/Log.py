import json
import os
from datetime import datetime
from typing import Any


class Log:
    """
    Simple logger for the notification-only POC.

    Responsibilities:
    - Console logs
    - JSONL event logs
    - Detected offer logs
    - Sent alert logs
    - Latency logs

    This file does not perform monitoring, accepting, grabbing, or any Amazon action.
    """

    @staticmethod
    def info(message: Any) -> None:
        print(f"INFO: {message}", flush=True)

    @staticmethod
    def warning(message: Any) -> None:
        print(f"WARNING: {message}", flush=True)

    @staticmethod
    def error(message: Any) -> None:
        print(f"ERROR: {message}", flush=True)

    @staticmethod
    def event(event_name: str, payload: dict[str, Any] | None = None) -> None:
        data = {
            "timestamp": Log.utcnow_iso(),
            "event": event_name,
            "payload": payload or {},
        }
        print(f"EVENT: {json.dumps(data, default=str)}", flush=True)

    @staticmethod
    def write_jsonl(file_path: str, payload: dict[str, Any]) -> None:
        """
        Append one JSON object per line.

        Used for:
        - detected offer logs
        - sent alert logs
        - latency logs
        """

        if not file_path:
            return

        Log.ensure_parent_dir(file_path)

        record = {
            "loggedAt": Log.utcnow_iso(),
            **payload,
        }

        with open(file_path, "a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(record, default=str) + "\n")

    @staticmethod
    def detected_offer(file_path: str, offer_payload: dict[str, Any]) -> None:
        Log.write_jsonl(
            file_path=file_path,
            payload={
                "type": "detected_offer",
                "offer": offer_payload,
            },
        )

    @staticmethod
    def sent_alert(file_path: str, alert_payload: dict[str, Any]) -> None:
        Log.write_jsonl(
            file_path=file_path,
            payload={
                "type": "sent_alert",
                "alert": alert_payload,
            },
        )

    @staticmethod
    def latency(file_path: str, latency_payload: dict[str, Any]) -> None:
        Log.write_jsonl(
            file_path=file_path,
            payload={
                "type": "latency",
                "latency": latency_payload,
            },
        )

    @staticmethod
    def ensure_parent_dir(file_path: str) -> None:
        parent_dir = os.path.dirname(file_path)

        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

    @staticmethod
    def utcnow_iso() -> str:
        return datetime.utcnow().isoformat() + "Z"