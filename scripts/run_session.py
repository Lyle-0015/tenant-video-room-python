import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.room_service import InfraiClient, example_request, start_session


def main() -> None:
    result = start_session(InfraiClient(), example_request())
    print(f"Room created: {result['room']}")
    print("Client token and artifact upload URL are ready")


if __name__ == "__main__":
    main()
