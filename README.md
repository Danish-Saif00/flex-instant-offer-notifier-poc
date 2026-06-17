# Flex Instant Offer Notifier POC

Notification-only proof-of-concept for monitoring Amazon Flex offer signals and sending alerts for matching offers.

This project is designed as a controlled POC for validating whether eligible Amazon Flex / Whole Foods offer data can be detected and converted into manual notification alerts.

## Important Scope Notice

This project is **notification-only**.

It does **not**:

* auto-accept offers
* reserve offers
* grab blocks
* bypass CAPTCHA
* bypass anti-bot systems
* manipulate offer allocation
* guarantee account safety
* guarantee real-time detection latency

The user must manually open the official Amazon Flex app and manually accept or decline any offer.

## Current POC Status

The local mock POC is working.

Confirmed locally:

* mock Whole Foods offer parsing
* filter/rules evaluation
* console alert notification
* detected offer logging
* sent alert logging
* latency logging
* auto-accept disabled

Real Amazon Flex live monitoring still requires controlled testing with an authorized Amazon Flex account.

## Project Structure

```txt
.
├── app.py
├── config.json
├── requirements.txt
├── test_notification_poc.py
└── lib/
    ├── FlexUnlimited.py
    ├── Log.py
    ├── Notifier.py
    ├── Offer.py
    └── Rules.py
```

## Main Components

### `lib/Offer.py`

Parses and normalizes offer data.

It extracts fields such as:

* offer ID
* service area ID
* store name
* market
* payout
* pay rate per hour
* distance
* start time
* end time
* expiration time

### `lib/Rules.py`

Applies notification rules.

Supported filters:

* minimum payout
* minimum pay/hour
* max distance
* desired warehouse/service area
* desired store
* target market
* weekday filter
* arrival buffer

### `lib/Notifier.py`

Sends notification-only alerts.

Supported channels:

* console
* Telegram
* Twilio SMS

Default channel is console.

### `lib/Log.py`

Writes local JSONL logs.

Generated logs:

```txt
logs/detected_offers.jsonl
logs/sent_alerts.jsonl
logs/latency_log.jsonl
```

### `lib/FlexUnlimited.py`

Main monitoring flow.

This file has been adjusted for notification-only behavior. Auto-accept logic is not included in this POC flow.

## Setup

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Local Mock Test

Run:

```bash
python test_notification_poc.py
```

Expected success output:

```txt
Mock notification-only POC test passed successfully.
```

The mock test confirms that:

* a test Whole Foods offer can be parsed
* rules can detect it as eligible
* a notification alert is generated
* logs are written successfully

## App Commands

Show help:

```bash
python app.py --help
```

Get service area options:

```bash
python app.py getAllServiceAreas
```

Start notification-only monitoring:

```bash
python app.py
```

## Configuration

Main configuration file:

```txt
config.json
```

Recommended safe live POC settings:

```json
{
  "notificationOnlyMode": true,
  "enableAutoAccept": false,
  "alertOncePerOffer": true,
  "minBlockRate": 0,
  "minPayRatePerHour": 0,
  "maxDistanceMiles": null,
  "arrivalBuffer": 0,
  "desiredWarehouses": [],
  "desiredStores": [],
  "targetMarketName": "",
  "retryLimit": 5,
  "refreshInterval": 30,
  "notificationChannel": "console"
}
```

For controlled live testing, keep:

```json
"notificationOnlyMode": true,
"enableAutoAccept": false,
"refreshInterval": 30
```

Do not use aggressive polling during POC testing.

## Notification Channels

### Console

Default mode:

```json
"notificationChannel": "console"
```

### Telegram

Required config:

```json
"notificationChannel": "telegram",
"telegramEnabled": true,
"telegramBotToken": "YOUR_BOT_TOKEN",
"telegramChatId": "YOUR_CHAT_ID"
```

### SMS / Twilio

Required config:

```json
"notificationChannel": "sms",
"twilioSmsEnabled": true,
"twilioAcctSid": "YOUR_TWILIO_ACCOUNT_SID",
"twilioAuthToken": "YOUR_TWILIO_AUTH_TOKEN",
"twilioFromNumber": "YOUR_TWILIO_FROM_NUMBER",
"twilioToNumber": "YOUR_PHONE_NUMBER"
```

## Live POC Testing Notes

Real monitoring cannot be validated with mock data only.

For live validation, an authorized Amazon Flex account is required.

Recommended live POC process:

1. Use one authorized account.
2. Use one market / Whole Foods area.
3. Start with console notifications.
4. Keep retry count low.
5. Keep refresh interval conservative.
6. Save and review logs after testing.
7. Confirm whether real eligible offers appear in the monitored source.

## Client Safety Notes

Use only with explicit authorization from the account owner.

Do not store or commit credentials, tokens, logs, or personal data.

Do not push these files to GitHub:

```txt
config.json
logs/
*.jsonl
.env
.env.local
lib/auth.sh
```

Recommended `.gitignore` entries:

```gitignore
config.json
logs/
*.jsonl
.env
.env.local
lib/auth.sh
__pycache__/
*.py[cod]
```

## Current Limitation

The local POC proves the notification pipeline.

It does not yet prove:

* real Amazon Flex offer detection
* Whole Foods Instant Offer visibility
* actual live detection latency
* production reliability
* multi-account scaling
* iPhone push notification delivery

These items require a controlled live POC with an authorized account.

## Production Readiness

This is not production-ready yet.

Current status:

```txt
Local mock POC: Working
Notification-only flow: Working
Live Amazon Flex monitoring: Pending controlled test
Production readiness: Not complete
```

Production-level work would require:

* secure credential/session handling
* dashboard
* encrypted account storage
* account isolation
* monitoring health checks
* deployment setup
* alert retry handling
* latency reporting dashboard
* multi-account architecture
* maintenance plan

## Disclaimer

This project is for controlled notification-only feasibility testing.

It does not provide auto-accept, block grabbing, bypassing, or any functionality intended to manipulate platform offer allocation.
