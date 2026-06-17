import sys

from lib.FlexUnlimited import FlexUnlimited
from lib.Log import Log


def print_usage() -> None:
    print(
        """
Amazon Flex Notification-Only POC

Commands:
  python app.py
      Start notification-only offer monitoring.

  python app.py getAllServiceAreas
  python app.py --w
      Show eligible service areas / warehouse IDs.

  python app.py help
  python app.py --help
      Show this help message.

Important:
  This POC does not auto-accept, reserve, grab, or modify offers.
  It only detects matching offers and sends notifications.
"""
    )


if __name__ == "__main__":
    print("*** Amazon Flex Whole Foods Instant Offer Notification POC ***\n")

    args = sys.argv[1:]

    if len(args) > 1:
        Log.error("Only one command argument is supported.")
        print_usage()
        sys.exit(1)

    if len(args) == 1:
        command = args[0]

        if command in ("help", "--help", "-h"):
            print_usage()
            sys.exit(0)

        flex_unlimited = FlexUnlimited()

        if command in ("getAllServiceAreas", "--w"):
            print("\nYour service area options:")
            print(flex_unlimited.getAllServiceAreas())
            sys.exit(0)

        Log.error(f"Invalid argument provided: {command}")
        print_usage()
        sys.exit(1)

    flex_unlimited = FlexUnlimited()
    flex_unlimited.run()