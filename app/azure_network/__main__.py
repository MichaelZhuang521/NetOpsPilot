"""Local-only Azure network review entry point."""
import argparse
import json
from app.aws_network.import_review import load_review_json
from .route_review import review_routes
from .route_change_review import review_route_change


def main():
    parser = argparse.ArgumentParser(description='Offline Azure NIC routing policy review')
    parser.add_argument('mode', choices=['route-review', 'route-change-review'])
    parser.add_argument('--snapshot')
    parser.add_argument('--before')
    parser.add_argument('--after')
    parser.add_argument('--policy', required=True)
    args = parser.parse_args()
    try:
        policy = load_review_json(args.policy)
        if args.mode == 'route-review':
            if not args.snapshot or args.before or args.after:
                parser.error('route-review requires --snapshot only')
            report = review_routes(load_review_json(args.snapshot), policy)
        else:
            if args.snapshot or not args.before or not args.after:
                parser.error('route-change-review requires --before and --after only')
            report = review_route_change(load_review_json(args.before), load_review_json(args.after), policy)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
