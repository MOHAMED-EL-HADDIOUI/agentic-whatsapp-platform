"""Development-only fixture seeder for synthetic P01/P02 pairs.

Never imported by production business logic. Requires explicit invocation against a disposable DB.
"""

import argparse
import asyncio
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from predylics.config import Settings
from predylics.db.session import create_engine
from predylics.messaging.envelopes import Envelopes
from predylics.prescriptions.auth import create_doctor
from predylics.prescriptions.models import Doctor, Patient
from predylics.prescriptions.service import (
    authorize_prescription,
    register_patient,
    upload_prescription,
)
from predylics.storage.store import build_storage

DEFAULT_FIXTURES = (
    ("P01", "+33600000001", "ordonnance-P01.pdf"),
    ("P02", "+33600000002", "ordonnance-P02.pdf"),
)


async def seed_fixtures(fixtures_dir: Path, *, authorize: bool = False) -> None:
    settings = Settings()
    codec = Envelopes(settings)
    storage = build_storage(settings)
    engine = create_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as db:
            doctor = await db.scalar(select(Doctor).where(Doctor.username == "dr.demo"))
            if doctor is None:
                doctor, _ = await create_doctor(db, username="dr.demo", display_name="Dr Demo")
            for patient_key, phone, filename in DEFAULT_FIXTURES:
                existing = await db.scalar(
                    select(Patient).where(Patient.patient_key == patient_key)
                )
                if existing is not None:
                    continue
                patient, _ = await register_patient(
                    db,
                    doctor_id=doctor.id,
                    patient_key=patient_key,
                    whatsapp_number=phone,
                    codec=codec,
                    settings=settings,
                )
                pdf_path = fixtures_dir / filename
                _, auth = await upload_prescription(
                    db,
                    doctor_id=doctor.id,
                    patient_id=patient.id,
                    pdf_bytes=pdf_path.read_bytes(),
                    filename=filename,
                    storage=storage,
                    settings=settings,
                )
                if authorize:
                    await authorize_prescription(db, doctor_id=doctor.id, authorization_id=auth.id)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures-dir", type=Path, default=Path("."))
    parser.add_argument(
        "--authorize",
        action="store_true",
        help="Explicitly authorize seeded prescriptions (default leaves them pending)",
    )
    args = parser.parse_args()
    asyncio.run(seed_fixtures(args.fixtures_dir, authorize=args.authorize))


if __name__ == "__main__":
    main()
