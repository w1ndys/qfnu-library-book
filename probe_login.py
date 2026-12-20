"""Validate CAS authentication with local credentials without printing secrets."""
import argparse
import sys

sys.path.insert(0, "py")

from config_loader import load_config
from get_ids_token import get_token
from get_bearer_token import exchange_ticket, has_cas_ticket


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bearer", action="store_true", help="also exchange the ticket for a Bearer Token")
    args = parser.parse_args()
    config = load_config()
    if not config["USERNAME"] or not config["PASSWORD"]:
        print("RESULT: missing credentials (QFNU_USER/QFNU_PASS or py/config.local.yml)")
        return 2

    try:
        location = get_token(config["USERNAME"], config["PASSWORD"])
        if not has_cas_ticket(location):
            print("RESULT: CAS service ticket missing")
            return 1
        print("RESULT: CAS service ticket issued")
        if args.bearer:
            _, token = exchange_ticket(location)
            if not token:
                print("RESULT: Bearer Token missing")
                return 1
            print("RESULT: Bearer Token issued")
        return 0
    except Exception as exc:
        print(f"RESULT: authentication error ({type(exc).__name__})")
        return 1


if __name__ == "__main__":
    sys.exit(main())
