"""Doctor bootstrap CLI. Creates a doctor account and prints its one-time bearer token."""

import argparse
import asyncio
import json

from sqlalchemy.ext.asyncio import async_sessionmaker

from predylics.config import Settings
from predylics.db.session import create_engine
from predylics.prescriptions.auth import create_doctor


async def _create_doctor(username: str, display_name: str) -> dict[str, str]:
    settings = Settings()
    engine = create_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as db:
            doctor, token = await create_doctor(db, username=username, display_name=display_name)
            return {
                "doctor_id": str(doctor.id),
                "username": doctor.username,
                "display_name": doctor.display_name,
                "token": token,
            }
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create_cmd = sub.add_parser("create-doctor", help="Register an active doctor account")
    create_cmd.add_argument("--username", required=True)
    create_cmd.add_argument("--display-name", required=True)
    args = parser.parse_args()
    if args.command == "create-doctor":
        result = asyncio.run(_create_doctor(args.username, args.display_name))
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
