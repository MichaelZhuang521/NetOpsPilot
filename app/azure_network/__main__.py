"""Local-only Azure network review entry point."""
import argparse
import json
from app.aws_network.import_review import load_review_json
from .route_review import review_routes


def main():
    parser = argparse.ArgumentParser(description='Offline Azure NIC routing policy review')
    parser.add_argument('mode', choices=['route-review'])
    parser.add_argument('--snapshot', required=True)
    parser.add_argument('--policy', required=True)
    args = parser.parse_args()
    try:
        report = review_routes(load_review_json(args.snapshot), load_review_json(args.policy))
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
