from __future__ import annotations

import base64
import gzip
import hashlib
import hmac
import json
import secrets
import sys
import time
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import pyaes
import requests
from pbkdf2 import PBKDF2
from prettytable import PrettyTable
from requests.models import Response

try:
    from twilio.rest import Client
except Exception:
    Client = None

from lib.Log import Log
from lib.Notifier import Notifier
from lib.Offer import Offer
from lib.Rules import Rules

APP_NAME = "com.amazon.rabbit"
APP_VERSION = "303338310"
DEVICE_NAME = "Le X522"
MANUFACTURER = "LeMobile"
OS_VERSION = "LeEco/Le2_NA/le_s2_na:6.0.1/IFXNAOP5801910272S/61:user/release-keys"


class FlexUnlimited:
    allHeaders = {
        "AmazonApiRequest": {
            "x-amzn-identity-auth-domain": "api.amazon.com",
            "User-Agent": "AmazonWebView/Amazon Flex/0.0/iOS/15.2/iPhone",
        },
        "FlexCapacityRequest": {
            "Accept": "application/json",
            "x-amz-access-token": None,
            "Authorization": "RABBIT3-HMAC-SHA256 SignedHeaders=x-amz-access-token;x-amz-date, Signature=82e65bd06035d5bba38c733ac9c48559c52c7574fb7fa1d37178e83c712483c0",
            "X-Amz-Date": None,
            "Accept-Encoding": "gzip, deflate, br",
            "x-flex-instance-id": "BEEBE19A-FF23-47C5-B1D2-21507C831580",
            "Accept-Language": "en-US",
            "Content-Type": "application/json",
            "User-Agent": "iOS/16.1 (iPhone Darwin) Model/iPhone Platform/iPhone14,2 RabbitiOS/2.112.2",
            "Connection": "keep-alive",
        },
    }

    routes = {
        "GetOffers": "https://flex-capacity-na.amazon.com/GetOffersForProviderPost",
        "GetAuthToken": "https://api.amazon.com/auth/register",
        "RequestNewAccessToken": "https://api.amazon.com/auth/token",
        "GetEligibleServiceAreas": "https://flex-capacity-na.amazon.com/eligibleServiceAreas",
        "GetOfferFiltersOptions": "https://flex-capacity-na.amazon.com/getOfferFiltersOptions",
    }

    def __init__(self) -> None:
        self.config = self.__load_config()

        self.username = self.config.get("username", "")
        self.password = self.config.get("password", "")

        self.notification_only_mode = bool(self.config.get("notificationOnlyMode", True))
        self.enable_auto_accept = bool(self.config.get("enableAutoAccept", False))
        self.alert_once_per_offer = bool(self.config.get("alertOncePerOffer", True))

        if not self.notification_only_mode or self.enable_auto_accept:
            Log.warning("Auto-accept is disabled by this POC build. Switching to notification-only mode.")
            self.notification_only_mode = True
            self.enable_auto_accept = False

        self.desiredWarehouses = self.config.get("desiredWarehouses", []) or []
        self.desiredStartTime = self.config.get("desiredStartTime", "00:00")
        self.desiredEndTime = self.config.get("desiredEndTime", "23:59")
        self.retryLimit = int(self.config.get("retryLimit", 100))
        self.refreshInterval = float(self.config.get("refreshInterval", 2))

        self.detected_offers_log_path = self.config.get(
            "detectedOffersLogPath", "logs/detected_offers.jsonl"
        )
        self.latency_log_path = self.config.get("latencyLogPath", "logs/latency_log.jsonl")

        self.__retryCount = 0
        self.__rate_limit_number = 1
        self.__startTimestamp = time.time()
        self.__requestHeaders = FlexUnlimited.allHeaders.get("FlexCapacityRequest", {}).copy()
        self.__alerted_offer_ids: set[str] = set()

        self.refreshToken = self.config.get("refreshToken", "")
        self.accessToken = self.config.get("accessToken", "")
        self.session = requests.Session()

        self.desiredWeekdays: set[int] | None = set()
        self.__setDesiredWeekdays(self.config.get("desiredWeekdays", []))

        self.twilioClient = self.__build_twilio_client()
        self.notifier = Notifier(config=self.config, twilio_client=self.twilioClient)
        self.rules = Rules(config=self.config, desired_weekdays=self.desiredWeekdays)

        if self.refreshToken == "":
            self.__registerAccount()

        self.__requestHeaders["x-amz-access-token"] = self.accessToken
        self.__requestHeaders["X-Amz-Date"] = FlexUnlimited.__getAmzDate()

        self.serviceAreaIds = self.__getEligibleServiceAreas()
        self.__offersRequestBody = {
            "apiVersion": "V2",
            "filters": {
                "serviceAreaFilter": self.desiredWarehouses,
                "timeFilter": {
                    "endTime": self.desiredEndTime,
                    "startTime": self.desiredStartTime,
                },
            },
            "serviceAreaIds": self.serviceAreaIds,
        }

    @staticmethod
    def __load_config() -> dict[str, Any]:
        try:
            with open("config.json", "r", encoding="utf-8") as configFile:
                return json.load(configFile)
        except FileNotFoundError:
            Log.error("Config file not found. Ensure config.json exists in the root directory.")
            sys.exit(1)
        except json.JSONDecodeError as error:
            Log.error(f"config.json is not valid JSON: {error}")
            sys.exit(1)

    def __build_twilio_client(self) -> Any | None:
        twilio_acct_sid = self.config.get("twilioAcctSid", "")
        twilio_auth_token = self.config.get("twilioAuthToken", "")
        twilio_from_number = self.config.get("twilioFromNumber", "")
        twilio_to_number = self.config.get("twilioToNumber", "")

        if not all([twilio_acct_sid, twilio_auth_token, twilio_from_number, twilio_to_number]):
            return None

        if Client is None:
            Log.warning("Twilio credentials are configured, but twilio package is not available.")
            return None

        return Client(twilio_acct_sid, twilio_auth_token)

    def __setDesiredWeekdays(self, desiredWeekdays: list[str]) -> None:
        weekdayMap = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}

        if len(desiredWeekdays) == 0:
            self.desiredWeekdays = None
            return

        for day in desiredWeekdays:
            dayAbbreviated = day[:3].lower()

            if dayAbbreviated not in weekdayMap:
                Log.error(f"Weekday '{day}' is misspelled. Please correct config.json and restart.")
                sys.exit(1)

            if self.desiredWeekdays is not None:
                self.desiredWeekdays.add(weekdayMap[dayAbbreviated])

        if self.desiredWeekdays is not None and len(self.desiredWeekdays) == 7:
            self.desiredWeekdays = None

    def __registerAccount(self) -> None:
        link = "https://www.amazon.com/ap/signin?ie=UTF8&clientContext=134-9172090-0857541&openid.pape.max_auth_age=0&use_global_authentication=false&accountStatusPolicy=P1&openid.identity=http%3A%2F%2Fspecs.openid.net%2Fauth%2F2.0%2Fidentifier_select&use_audio_captcha=false&language=en_US&pageId=amzn_device_na&arb=97b4a0fe-13b8-45fd-b405-ae94b0fec45b&openid.return_to=https%3A%2F%2Fwww.amazon.com%2Fap%2Fmaplanding&openid.assoc_handle=amzn_device_na&openid.oa2.response_type=token&openid.mode=checkid_setup&openid.ns.pape=http%3A%2F%2Fwww.openid.net%2Fextensions%2Fpape%2F1.0&openid.ns.oa2=http%3A%2F%2Fwww.amazon.com%2Fap%2Fext%2Foauth%2F2&openid.oa2.scope=device_auth_access&openid.claimed_id=http%3A%2F%2Fspecs.openid.net%2Fauth%2F2.0%2Fidentifier_select&disableLoginPrepopulate=0&openid.oa2.client_id=device%3A32663430323338643639356262653236326265346136356131376439616135392341314d50534c4643374c3541464b&openid.ns=http%3A%2F%2Fspecs.openid.net%2Fauth%2F2.0"
        print("Link: " + link)
        maplanding_url = input(
            "Open the previous link in a browser, sign in, and enter the entire resulting URL here:\n"
        )

        parsed_query = parse_qs(urlparse(maplanding_url).query)
        reg_access_token = unquote(parsed_query["openid.oa2.access_token"][0])
        device_id = secrets.token_hex(16)

        amazon_reg_data = {
            "auth_data": {"access_token": reg_access_token},
            "cookies": {"domain": ".amazon.com", "website_cookies": []},
            "device_metadata": {
                "android_id": "52aee8aecab31ee3",
                "device_os_family": "android",
                "device_serial": device_id,
                "device_type": "A1MPSLFC7L5AFK",
                "mac_address": secrets.token_hex(64).upper(),
                "manufacturer": MANUFACTURER,
                "model": DEVICE_NAME,
                "os_version": "30",
                "product": DEVICE_NAME,
            },
            "registration_data": {
                "app_name": APP_NAME,
                "app_version": APP_VERSION,
                "device_model": DEVICE_NAME,
                "device_serial": device_id,
                "device_type": "A1MPSLFC7L5AFK",
                "domain": "Device",
                "os_version": OS_VERSION,
                "software_version": "130050002",
            },
            "requested_extensions": ["device_info", "customer_info"],
            "requested_token_type": [
                "bearer",
                "mac_dms",
                "store_authentication_cookie",
                "website_cookies",
            ],
            "user_context_map": {"frc": self.__generate_frc(device_id)},
        }

        reg_headers = {
            "Content-Type": "application/json",
            "Accept-Charset": "utf-8",
            "x-amzn-identity-auth-domain": "api.amazon.com",
            "Connection": "keep-alive",
            "Accept": "*/*",
            "Accept-Language": "en-US",
        }

        res = self.session.post(
            FlexUnlimited.routes.get("GetAuthToken"),
            json=amazon_reg_data,
            headers=reg_headers,
            verify=True,
        )

        if res.status_code != 200:
            Log.error("Amazon registration failed.")
            sys.exit(1)

        tokens = res.json()["response"]["success"]["tokens"]["bearer"]
        self.accessToken = tokens["access_token"]
        self.refreshToken = tokens["refresh_token"]

        self.__save_tokens_to_config()
        Log.info("Registration successful. Tokens were saved to config.json.")

    @staticmethod
    def __generate_frc(device_id: str) -> str:
        cookies = json.dumps(
            {
                "ApplicationName": APP_NAME,
                "ApplicationVersion": APP_VERSION,
                "DeviceLanguage": "en",
                "DeviceName": DEVICE_NAME,
                "DeviceOSVersion": OS_VERSION,
                "IpAddress": requests.get("https://api.ipify.org", timeout=15).text,
                "ScreenHeightPixels": "1920",
                "ScreenWidthPixels": "1280",
                "TimeZone": "00:00",
            }
        )
        compressed = gzip.compress(cookies.encode())
        key = PBKDF2(device_id, b"AES/CBC/PKCS7Padding").read(32)
        iv = secrets.token_bytes(16)
        encrypter = pyaes.Encrypter(pyaes.AESModeOfOperationCBC(key, iv=iv))
        ciphertext = encrypter.feed(compressed)
        ciphertext += encrypter.feed()
        hmac_ = hmac.new(
            PBKDF2(device_id, b"HmacSHA256").read(32),
            iv + ciphertext,
            hashlib.sha256,
        ).digest()
        return base64.b64encode(b"\0" + hmac_[:8] + iv + ciphertext).decode()

    def __getFlexAccessToken(self) -> None:
        data = {
            "app_name": APP_NAME,
            "app_version": APP_VERSION,
            "source_token_type": "refresh_token",
            "source_token": self.refreshToken,
            "requested_token_type": "access_token",
        }
        headers = {
            "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 10; Pixel 2 Build/OPM1.171019.021)",
            "x-amzn-identity-auth-domain": "api.amazon.com",
        }

        response = self.session.post(
            FlexUnlimited.routes.get("RequestNewAccessToken"),
            json=data,
            headers=headers,
        )

        if response.status_code >= 400:
            raise RuntimeError(
                f"Unable to refresh Flex access token. Status: {response.status_code}, body: {response.text}"
            )

        self.accessToken = response.json()["access_token"]
        self.__save_tokens_to_config()
        self.__requestHeaders["x-amz-access-token"] = self.accessToken

    def __save_tokens_to_config(self) -> None:
        config = self.__load_config()
        config["accessToken"] = self.accessToken
        config["refreshToken"] = self.refreshToken

        with open("config.json", "w", encoding="utf-8") as configFile:
            json.dump(config, configFile, indent=2)

    @staticmethod
    def __getAmzDate() -> str:
        return datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")

    def __getEligibleServiceAreas(self) -> list[str]:
        self.__requestHeaders["X-Amz-Date"] = FlexUnlimited.__getAmzDate()
        response = self.session.get(
            FlexUnlimited.routes.get("GetEligibleServiceAreas"),
            headers=self.__requestHeaders,
        )

        if response.status_code == 403:
            self.__getFlexAccessToken()
            response = self.session.get(
                FlexUnlimited.routes.get("GetEligibleServiceAreas"),
                headers=self.__requestHeaders,
            )

        if response.status_code >= 400:
            raise RuntimeError(
                f"Unable to get eligible service areas. Status: {response.status_code}, body: {response.text}"
            )

        return response.json().get("serviceAreaIds") or []

    def getAllServiceAreas(self) -> PrettyTable:
        self.__requestHeaders["X-Amz-Date"] = FlexUnlimited.__getAmzDate()
        response = self.session.get(
            FlexUnlimited.routes.get("GetOfferFiltersOptions"),
            headers=self.__requestHeaders,
        )

        if response.status_code == 403:
            self.__getFlexAccessToken()
            response = self.session.get(
                FlexUnlimited.routes.get("GetOfferFiltersOptions"),
                headers=self.__requestHeaders,
            )

        if response.status_code >= 400:
            raise RuntimeError(
                f"Unable to get service area options. Status: {response.status_code}, body: {response.text}"
            )

        serviceAreaPoolList = response.json().get("serviceAreaPoolList") or []
        serviceAreasTable = PrettyTable()
        serviceAreasTable.field_names = ["Service Area Name", "Service Area ID"]

        for serviceArea in serviceAreaPoolList:
            serviceAreasTable.add_row(
                [serviceArea.get("serviceAreaName"), serviceArea.get("serviceAreaId")]
            )

        return serviceAreasTable

    def __getOffers(self) -> Response:
        self.__requestHeaders["X-Amz-Date"] = FlexUnlimited.__getAmzDate()
        response = self.session.post(
            FlexUnlimited.routes.get("GetOffers"),
            headers=self.__requestHeaders,
            json=self.__offersRequestBody,
        )

        if response.status_code == 403:
            self.__getFlexAccessToken()
            response = self.session.post(
                FlexUnlimited.routes.get("GetOffers"),
                headers=self.__requestHeaders,
                json=self.__offersRequestBody,
            )

        return response

    def __processOffer(self, offer: Offer) -> None:
        if not offer.is_valid():
            Log.warning("Skipping invalid offer without offer ID.")
            return

        Log.detected_offer(self.detected_offers_log_path, offer.to_dict())

        should_alert, reasons = self.rules.evaluate(offer)

        if not should_alert:
            Log.event(
                "offer_ignored",
                {
                    "offerId": offer.id,
                    "reasons": reasons,
                },
            )
            self.__write_latency_log(
                offer=offer,
                decision="ignore",
                reasons=reasons,
                alert_result=None,
            )
            return

        if self.alert_once_per_offer and offer.id in self.__alerted_offer_ids:
            Log.event("offer_duplicate_skipped", {"offerId": offer.id})
            self.__write_latency_log(
                offer=offer,
                decision="duplicate_skipped",
                reasons=["already_alerted_for_offer"],
                alert_result=None,
            )
            return

        self.__alerted_offer_ids.add(offer.id)
        alert_result = self.notifier.send_offer_alert(offer=offer, reasons=reasons)

        self.__write_latency_log(
            offer=offer,
            decision="alert",
            reasons=reasons,
            alert_result=alert_result,
        )

    def __write_latency_log(
        self,
        offer: Offer,
        decision: str,
        reasons: list[str],
        alert_result: dict[str, Any] | None,
    ) -> None:
        notification_sent_at = alert_result.get("sentAt") if alert_result else None
        notification_latency_ms = None

        if notification_sent_at:
            try:
                sent_dt = datetime.fromisoformat(notification_sent_at.replace("Z", ""))
                notification_latency_ms = int(
                    (sent_dt - offer.systemDetectedAt).total_seconds() * 1000
                )
            except ValueError:
                notification_latency_ms = None

        Log.latency(
            self.latency_log_path,
            {
                "offerId": offer.id,
                "decision": decision,
                "reasons": reasons,
                "systemDetectedAt": offer.systemDetectedAt.isoformat() + "Z",
                "notificationSentAt": notification_sent_at,
                "notificationSuccess": bool(alert_result and alert_result.get("success")),
                "notificationChannel": alert_result.get("channel") if alert_result else None,
                "notificationLatencyMs": notification_latency_ms,
            },
        )

    @staticmethod
    def __offer_sort_key(raw_offer: dict[str, Any]) -> float:
        try:
            return float((raw_offer.get("rateInfo") or {}).get("priceAmount") or 0)
        except (TypeError, ValueError):
            return 0.0

    def run(self) -> None:
        Log.info("Starting notification-only offer monitoring POC...")
        Log.info("Auto-accept is disabled. This build only sends alerts.")

        while self.__retryCount < self.retryLimit:
            if self.__retryCount % 50 == 0:
                Log.info(f"{self.__retryCount} monitoring requests attempted.")

            offersResponse = self.__getOffers()

            if offersResponse.status_code == 200:
                currentOffers = offersResponse.json().get("offerList") or []
                currentOffers.sort(key=FlexUnlimited.__offer_sort_key, reverse=True)

                Log.event(
                    "offers_response_received",
                    {
                        "requestNumber": self.__retryCount + 1,
                        "offerCount": len(currentOffers),
                    },
                )

                for raw_offer in currentOffers:
                    offer = Offer(offerResponseObject=raw_offer)
                    self.__processOffer(offer)

                self.__retryCount += 1

            elif offersResponse.status_code == 400:
                minutes_to_wait = 30 * self.__rate_limit_number
                Log.info(f"Rate limit reached. Waiting for {minutes_to_wait} minutes.")
                time.sleep(minutes_to_wait * 60)

                if self.__rate_limit_number < 4:
                    self.__rate_limit_number += 1
                else:
                    self.__rate_limit_number = 1

                Log.info("Resuming monitoring.")

            else:
                Log.error(
                    {
                        "statusCode": offersResponse.status_code,
                        "body": offersResponse.text,
                    }
                )
                break

            time.sleep(self.refreshInterval)

        Log.info("Monitoring cycle ended.")
        Log.info(
            f"Alerts sent for {len(self.__alerted_offer_ids)} unique offers in "
            f"{time.time() - self.__startTimestamp:.2f} seconds."
        )