"""Authenticated doctor-only management endpoints for medical document automation.

Never exposes medical documents publicly. Never invokes AI or external messaging APIs.
"""

import hmac
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.api.doctor_session import (
    SESSION_COOKIE_NAME,
    clear_session_cookie,
    create_session_cookie_value,
    decode_session_cookie_value,
    set_session_cookie,
    token_fingerprint,
    verify_csrf,
    verify_same_origin,
)
from predylics.audit.models import AuditEvent
from predylics.config import Settings
from predylics.db.session import get_session
from predylics.messaging.envelopes import Envelopes
from predylics.prescriptions.auth import authenticate_doctor, create_doctor
from predylics.prescriptions.models import (
    Authorization,
    Delivery,
    Doctor,
    MedicalConfig,
    Patient,
    Prescription,
    Registration,
)
from predylics.prescriptions.service import (
    MedicalServiceError,
    active_business_id,
    authorize_prescription,
    reconcile_delivery,
    register_patient,
    revoke_authorization,
    revoke_patient_registration,
    update_business_number,
    update_doctor_contact,
    update_patient_whatsapp,
    upload_prescription,
)
from predylics.storage.store import DocumentStorage, build_storage

router = APIRouter(prefix="/api/medical", tags=["medical"])


# --- Schemas ---


class DoctorCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=1, max_length=150)


class DoctorCreatedResponse(BaseModel):
    doctor_id: UUID
    username: str
    display_name: str
    token: str = Field(repr=False)


class BusinessNumberUpdateRequest(BaseModel):
    business_id: str = Field(min_length=1, max_length=128)
    reason: str | None = Field(default=None, max_length=256)


class BusinessConfigResponse(BaseModel):
    business_id: str
    version: int | None


class MedicalConsoleConfigResponse(BaseModel):
    business_id: str
    doctor_contact_e164: str | None = None
    version: int | None
    storage_backend: str = "local"
    whatsapp_api_version: str = "v22.0"
    whatsapp_access_token_configured: bool = False


class DoctorContactUpdateRequest(BaseModel):
    contact_number: str | None = Field(default=None, max_length=32)


class DoctorSessionLoginRequest(BaseModel):
    token: str = Field(min_length=8, max_length=256, repr=False)


class PrescriptionWithPatientSummary(BaseModel):
    prescription_id: UUID
    patient_id: UUID
    patient_key: str
    version: int
    sha256: str
    byte_size: int | None
    uploaded_by: UUID | None
    authorization_id: UUID | None
    authorization_status: str | None
    approved_by: UUID | None
    authorized_at: datetime | None
    revoked_at: datetime | None
    revocation_reason: str | None
    superseded_by_prescription_id: UUID | None
    created_at: datetime


class PatientRegisterRequest(BaseModel):
    patient_key: str = Field(min_length=2, max_length=64)
    whatsapp_number: str = Field(min_length=7, max_length=32)


class PatientResponse(BaseModel):
    patient_id: UUID
    patient_key: str
    registration_id: UUID | None
    whatsapp_e164: str | None
    business_id: str | None
    active: bool
    created_at: datetime


class UpdateWhatsappRequest(BaseModel):
    whatsapp_number: str = Field(min_length=7, max_length=32)
    reason: str = Field(min_length=1, max_length=256)


class RevokeRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=256)


class AuthorizeRequest(BaseModel):
    supersede_existing: bool = False


class PrescriptionSummary(BaseModel):
    prescription_id: UUID
    patient_id: UUID
    version: int
    sha256: str
    byte_size: int | None
    uploaded_by: UUID | None
    authorization_id: UUID | None
    authorization_status: str | None
    approved_by: UUID | None
    authorized_at: datetime | None
    revoked_at: datetime | None
    revocation_reason: str | None
    created_at: datetime


class AuthorizationResponse(BaseModel):
    authorization_id: UUID
    patient_id: UUID
    prescription_id: UUID
    status: str
    created_by: UUID | None
    approved_by: UUID | None
    authorized_at: datetime | None
    revoked_at: datetime | None
    revoked_by: UUID | None
    revocation_reason: str | None
    superseded_by_prescription_id: UUID | None


class DeliveryResponse(BaseModel):
    delivery_id: UUID
    patient_id: UUID
    prescription_id: UUID | None
    authorization_id: UUID
    report_id: UUID
    status: str
    attempts: int
    provider_message_id: str | None
    failure_reason: str | None
    sent_at: datetime | None
    reconciled_by: UUID | None
    reconciled_at: datetime | None
    reconciliation_outcome: str | None
    created_at: datetime


class ReconcileRequest(BaseModel):
    outcome: Literal["confirmed_sent", "confirmed_not_sent"]
    note: str | None = Field(default=None, max_length=256)
    provider_message_id: str | None = Field(default=None, max_length=256)


class AuditRecordResponse(BaseModel):
    id: UUID
    correlation_id: UUID
    actor_id: UUID | None
    actor_role: str
    action: str
    outcome: str
    reason_code: str | None
    resource_id: UUID | None
    version: int | None
    created_at: datetime


class PatientHistoryResponse(BaseModel):
    patient_id: UUID
    patient_key: str
    prescriptions: list[PrescriptionSummary]
    deliveries: list[DeliveryResponse]


# --- Dependencies ---


def _get_storage(request: Request) -> DocumentStorage:
    override: DocumentStorage | None = getattr(request.app.state, "medical_storage", None)
    if override is not None:
        return override
    config: Settings = request.app.state.settings
    return build_storage(config)


def _get_envelopes(request: Request) -> Envelopes:
    config: Settings = request.app.state.settings
    try:
        return Envelopes(config)
    except ValueError:
        raise HTTPException(status_code=503, detail="Messaging encryption not configured") from None


class AuthenticatedDoctor(BaseModel):
    id: UUID
    username: str
    display_name: str
    role: str


class DoctorSessionResponse(BaseModel):
    authenticated: bool
    doctor: AuthenticatedDoctor
    csrf_token: str = Field(repr=False)


async def _resolve_session_doctor(
    request: Request, session: AsyncSession
) -> tuple[AuthenticatedDoctor | None, str | None]:
    """Validate HttpOnly session cookie against live unrevoked Doctor row."""
    raw_cookie = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_cookie:
        return None, None
    config: Settings = request.app.state.settings
    claims = decode_session_cookie_value(config, raw_cookie)
    if claims is None:
        return None, None
    doctor = await session.scalar(
        select(Doctor).where(
            Doctor.id == claims.doctor_id,
            Doctor.revoked_at.is_(None),
            Doctor.role == "doctor",
        )
    )
    if doctor is None or not hmac.compare_digest(
        token_fingerprint(doctor.token_hash), claims.token_fingerprint
    ):
        return None, None
    if not verify_csrf(request, claims):
        if session.in_transaction():
            await session.rollback()
        raise HTTPException(status_code=403, detail="csrf_validation_failed")
    return (
        AuthenticatedDoctor(
            id=doctor.id,
            username=doctor.username,
            display_name=doctor.display_name,
            role=doctor.role,
        ),
        claims.csrf_token,
    )


async def require_doctor(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    authorization: Annotated[str | None, Header()] = None,
) -> AuthenticatedDoctor:
    result: AuthenticatedDoctor | None = None
    if authorization is not None:
        if not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Doctor authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        raw_token = authorization.removeprefix("Bearer ").strip()
        if not raw_token:
            raise HTTPException(
                status_code=401,
                detail="Doctor authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        doctor = await authenticate_doctor(session, raw_token)
        if doctor is not None:
            result = AuthenticatedDoctor(
                id=doctor.id,
                username=doctor.username,
                display_name=doctor.display_name,
                role=doctor.role,
            )
    else:
        result, _ = await _resolve_session_doctor(request, session)

    # Close the implicit read-only transaction so write handlers can open session.begin().
    if session.in_transaction():
        await session.rollback()
    if result is None:
        raise HTTPException(
            status_code=401,
            detail="Doctor authentication required"
            if authorization is None
            else "Invalid or revoked doctor credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return result


def _to_http(exc: MedicalServiceError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.reason_code)


# --- Endpoints ---


@router.post("/doctors", response_model=DoctorCreatedResponse, status_code=201)
async def bootstrap_doctor(
    payload: DoctorCreateRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    x_bootstrap_token: Annotated[str | None, Header()] = None,
) -> DoctorCreatedResponse:
    config: Settings = request.app.state.settings
    expected = config.doctor_bootstrap_token
    if (
        expected is None
        or not x_bootstrap_token
        or not hmac.compare_digest(
            x_bootstrap_token.encode("utf-8"), expected.get_secret_value().encode("utf-8")
        )
    ):
        raise HTTPException(status_code=403, detail="Bootstrap authorization denied")
    try:
        async with session.begin():
            doctor, token = await create_doctor(
                session, username=payload.username, display_name=payload.display_name
            )
    except ValueError as exc:
        code = str(exc)
        status = 409 if code == "duplicate_username" else 400
        raise HTTPException(status_code=status, detail=code) from None
    return DoctorCreatedResponse(
        doctor_id=doctor.id,
        username=doctor.username,
        display_name=doctor.display_name,
        token=token,
    )


@router.post("/session/login", response_model=DoctorSessionResponse)
async def doctor_session_login(
    payload: DoctorSessionLoginRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DoctorSessionResponse:
    if not verify_same_origin(request):
        raise HTTPException(status_code=403, detail="cross_origin_rejected")
    config: Settings = request.app.state.settings
    doctor = await authenticate_doctor(session, payload.token.strip())
    if doctor is None:
        if session.in_transaction():
            await session.rollback()
        raise HTTPException(status_code=401, detail="Invalid or revoked doctor credentials")
    doc_info = AuthenticatedDoctor(
        id=doctor.id,
        username=doctor.username,
        display_name=doctor.display_name,
        role=doctor.role,
    )
    token_hash = doctor.token_hash
    if session.in_transaction():
        await session.rollback()
    try:
        sealed, csrf_token = create_session_cookie_value(
            config, doctor_id=doc_info.id, token_hash=token_hash
        )
    except ValueError:
        raise HTTPException(status_code=503, detail="Session encryption not configured") from None
    async with session.begin():
        session.add(
            AuditEvent(
                correlation_id=doc_info.id,
                actor_id=doc_info.id,
                actor_role="doctor",
                action="doctor_session_login",
                outcome="authenticated",
                resource_id=doc_info.id,
            )
        )
    set_session_cookie(response, request, sealed)
    response.headers["Cache-Control"] = "no-store"
    return DoctorSessionResponse(authenticated=True, doctor=doc_info, csrf_token=csrf_token)


@router.get("/session/me", response_model=DoctorSessionResponse)
async def doctor_session_me(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DoctorSessionResponse:
    doc_info, csrf_token = await _resolve_session_doctor(request, session)
    if session.in_transaction():
        await session.rollback()
    if doc_info is None or csrf_token is None:
        raise HTTPException(status_code=401, detail="Doctor session required")
    response.headers["Cache-Control"] = "no-store"
    return DoctorSessionResponse(authenticated=True, doctor=doc_info, csrf_token=csrf_token)


@router.post("/session/logout", response_model=dict[str, str])
async def doctor_session_logout(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, str]:
    doc_info, _ = await _resolve_session_doctor(request, session)
    if session.in_transaction():
        await session.rollback()
    if doc_info is not None:
        async with session.begin():
            session.add(
                AuditEvent(
                    correlation_id=doc_info.id,
                    actor_id=doc_info.id,
                    actor_role="doctor",
                    action="doctor_session_logout",
                    outcome="logged_out",
                    resource_id=doc_info.id,
                )
            )
    clear_session_cookie(response, request)
    response.headers["Cache-Control"] = "no-store"
    return {"status": "logged_out"}


def _config_response(
    config: Settings,
    *,
    business_id: str,
    doctor_contact_e164: str | None,
    version: int | None,
) -> MedicalConsoleConfigResponse:
    return MedicalConsoleConfigResponse(
        business_id=business_id,
        doctor_contact_e164=doctor_contact_e164,
        version=version,
        storage_backend=config.medical_storage_backend,
        whatsapp_api_version=config.whatsapp_api_version,
        whatsapp_access_token_configured=config.whatsapp_access_token is not None,
    )


@router.get("/config", response_model=MedicalConsoleConfigResponse)
async def get_medical_config(
    request: Request,
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> MedicalConsoleConfigResponse:
    _ = doctor
    config: Settings = request.app.state.settings
    row = await session.scalar(select(MedicalConfig).where(MedicalConfig.active.is_(True)))
    if row is not None:
        return _config_response(
            config,
            business_id=row.business_id,
            doctor_contact_e164=row.doctor_contact_e164,
            version=row.version,
        )
    try:
        business_id = await active_business_id(session, config)
    except MedicalServiceError as exc:
        raise _to_http(exc) from None
    return _config_response(
        config,
        business_id=business_id,
        doctor_contact_e164=None,
        version=None,
    )


@router.put("/config/business-number", response_model=BusinessConfigResponse)
async def set_business_number(
    payload: BusinessNumberUpdateRequest,
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> BusinessConfigResponse:
    try:
        async with session.begin():
            updated = await update_business_number(
                session,
                doctor_id=doctor.id,
                new_business_id=payload.business_id,
                reason=payload.reason,
            )
    except MedicalServiceError as exc:
        raise _to_http(exc) from None
    return BusinessConfigResponse(business_id=updated.business_id, version=updated.version)


@router.put("/config/contact-number", response_model=MedicalConsoleConfigResponse)
async def set_doctor_contact(
    payload: DoctorContactUpdateRequest,
    request: Request,
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> MedicalConsoleConfigResponse:
    config: Settings = request.app.state.settings
    try:
        async with session.begin():
            updated = await update_doctor_contact(
                session,
                doctor_id=doctor.id,
                contact_number=payload.contact_number,
                settings=config,
            )
    except MedicalServiceError as exc:
        raise _to_http(exc) from None
    return _config_response(
        config,
        business_id=updated.business_id,
        doctor_contact_e164=updated.doctor_contact_e164,
        version=updated.version,
    )


@router.post("/patients", response_model=PatientResponse, status_code=201)
async def create_patient(
    payload: PatientRegisterRequest,
    request: Request,
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PatientResponse:
    config: Settings = request.app.state.settings
    codec = _get_envelopes(request)
    try:
        async with session.begin():
            patient, reg = await register_patient(
                session,
                doctor_id=doctor.id,
                patient_key=payload.patient_key,
                whatsapp_number=payload.whatsapp_number,
                codec=codec,
                settings=config,
            )
    except MedicalServiceError as exc:
        raise _to_http(exc) from None
    return PatientResponse(
        patient_id=patient.id,
        patient_key=patient.patient_key,
        registration_id=reg.id,
        whatsapp_e164=reg.whatsapp_e164,
        business_id=reg.business_id,
        active=True,
        created_at=patient.created_at,
    )


@router.get("/patients", response_model=list[PatientResponse])
async def list_patients(
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[PatientResponse]:
    _ = doctor
    patients = (await session.scalars(select(Patient).order_by(Patient.created_at))).all()
    results: list[PatientResponse] = []
    for patient in patients:
        reg = await session.scalar(
            select(Registration)
            .where(Registration.patient_id == patient.id, Registration.revoked_at.is_(None))
            .order_by(Registration.created_at.desc())
            .limit(1)
        )
        results.append(
            PatientResponse(
                patient_id=patient.id,
                patient_key=patient.patient_key,
                registration_id=reg.id if reg else None,
                whatsapp_e164=reg.whatsapp_e164 if reg else None,
                business_id=reg.business_id if reg else None,
                active=reg is not None,
                created_at=patient.created_at,
            )
        )
    return results


@router.put("/patients/{patient_id}/whatsapp", response_model=PatientResponse)
async def change_patient_whatsapp(
    patient_id: UUID,
    payload: UpdateWhatsappRequest,
    request: Request,
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PatientResponse:
    config: Settings = request.app.state.settings
    codec = _get_envelopes(request)
    try:
        async with session.begin():
            reg = await update_patient_whatsapp(
                session,
                doctor_id=doctor.id,
                patient_id=patient_id,
                new_whatsapp_number=payload.whatsapp_number,
                reason=payload.reason,
                codec=codec,
                settings=config,
            )
            patient = await session.get_one(Patient, patient_id)
    except MedicalServiceError as exc:
        raise _to_http(exc) from None
    return PatientResponse(
        patient_id=patient.id,
        patient_key=patient.patient_key,
        registration_id=reg.id,
        whatsapp_e164=reg.whatsapp_e164,
        business_id=reg.business_id,
        active=True,
        created_at=patient.created_at,
    )


@router.post("/patients/{patient_id}/registration/revoke", response_model=dict[str, str])
async def revoke_registration_endpoint(
    patient_id: UUID,
    payload: RevokeRequest,
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, str]:
    try:
        async with session.begin():
            await revoke_patient_registration(
                session,
                doctor_id=doctor.id,
                patient_id=patient_id,
                reason=payload.reason,
            )
    except MedicalServiceError as exc:
        raise _to_http(exc) from None
    return {"status": "revoked"}


@router.post(
    "/patients/{patient_id}/prescriptions", response_model=PrescriptionSummary, status_code=201
)
async def upload_prescription_endpoint(
    patient_id: UUID,
    request: Request,
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
    file: Annotated[UploadFile, File()],
    replace_existing: Annotated[bool, Form()] = False,
    replace_reason: Annotated[str | None, Form()] = None,
) -> PrescriptionSummary:
    config: Settings = request.app.state.settings
    storage = _get_storage(request)
    limit = config.medical_pdf_max_bytes
    buffer = bytearray()
    while chunk := await file.read(65536):
        if len(buffer) + len(chunk) > limit:
            raise HTTPException(status_code=413, detail="file_too_large")
        buffer.extend(chunk)
    try:
        async with session.begin():
            prescription, auth = await upload_prescription(
                session,
                doctor_id=doctor.id,
                patient_id=patient_id,
                pdf_bytes=bytes(buffer),
                filename=file.filename,
                storage=storage,
                settings=config,
                replace_existing=replace_existing,
                replace_reason=replace_reason,
            )
    except MedicalServiceError as exc:
        raise _to_http(exc) from None
    return PrescriptionSummary(
        prescription_id=prescription.id,
        patient_id=prescription.patient_id,
        version=prescription.version,
        sha256=prescription.digest.hex(),
        byte_size=prescription.byte_size,
        uploaded_by=prescription.uploaded_by,
        authorization_id=auth.id,
        authorization_status=auth.status,
        approved_by=auth.approved_by,
        authorized_at=auth.authorized_at,
        revoked_at=auth.revoked_at,
        revocation_reason=auth.revocation_reason,
        created_at=prescription.created_at,
    )


@router.post("/authorizations/{authorization_id}/authorize", response_model=AuthorizationResponse)
async def authorize_prescription_endpoint(
    authorization_id: UUID,
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
    payload: AuthorizeRequest | None = None,
) -> AuthorizationResponse:
    req = payload or AuthorizeRequest()
    try:
        async with session.begin():
            auth = await authorize_prescription(
                session,
                doctor_id=doctor.id,
                authorization_id=authorization_id,
                supersede_existing=req.supersede_existing,
            )
    except MedicalServiceError as exc:
        raise _to_http(exc) from None
    return AuthorizationResponse(
        authorization_id=auth.id,
        patient_id=auth.patient_id,
        prescription_id=auth.prescription_id,
        status=auth.status,
        created_by=auth.created_by,
        approved_by=auth.approved_by,
        authorized_at=auth.authorized_at,
        revoked_at=auth.revoked_at,
        revoked_by=auth.revoked_by,
        revocation_reason=auth.revocation_reason,
        superseded_by_prescription_id=auth.superseded_by_prescription_id,
    )


@router.post("/authorizations/{authorization_id}/revoke", response_model=AuthorizationResponse)
async def revoke_authorization_endpoint(
    authorization_id: UUID,
    payload: RevokeRequest,
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AuthorizationResponse:
    try:
        async with session.begin():
            auth = await revoke_authorization(
                session,
                doctor_id=doctor.id,
                authorization_id=authorization_id,
                reason=payload.reason,
            )
    except MedicalServiceError as exc:
        raise _to_http(exc) from None
    return AuthorizationResponse(
        authorization_id=auth.id,
        patient_id=auth.patient_id,
        prescription_id=auth.prescription_id,
        status=auth.status,
        created_by=auth.created_by,
        approved_by=auth.approved_by,
        authorized_at=auth.authorized_at,
        revoked_at=auth.revoked_at,
        revoked_by=auth.revoked_by,
        revocation_reason=auth.revocation_reason,
        superseded_by_prescription_id=auth.superseded_by_prescription_id,
    )


@router.get("/prescriptions", response_model=list[PrescriptionWithPatientSummary])
async def list_prescriptions(
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
    patient_id: UUID | None = None,
    status: str | None = None,
) -> list[PrescriptionWithPatientSummary]:
    _ = doctor
    query = (
        select(Prescription, Patient.patient_key)
        .join(Patient, Patient.id == Prescription.patient_id)
        .order_by(Prescription.created_at.desc())
        .limit(200)
    )
    if patient_id is not None:
        query = query.where(Prescription.patient_id == patient_id)
    rows = (await session.execute(query)).all()
    results: list[PrescriptionWithPatientSummary] = []
    for p, patient_key in rows:
        auth = await session.scalar(
            select(Authorization)
            .where(Authorization.prescription_id == p.id)
            .order_by(Authorization.created_at.desc())
            .limit(1)
        )
        auth_status = auth.status if auth else None
        if status is not None and auth_status != status:
            continue
        results.append(
            PrescriptionWithPatientSummary(
                prescription_id=p.id,
                patient_id=p.patient_id,
                patient_key=patient_key,
                version=p.version,
                sha256=p.digest.hex(),
                byte_size=p.byte_size,
                uploaded_by=p.uploaded_by,
                authorization_id=auth.id if auth else None,
                authorization_status=auth_status,
                approved_by=auth.approved_by if auth else None,
                authorized_at=auth.authorized_at if auth else None,
                revoked_at=auth.revoked_at if auth else None,
                revocation_reason=auth.revocation_reason if auth else None,
                superseded_by_prescription_id=(
                    auth.superseded_by_prescription_id if auth else None
                ),
                created_at=p.created_at,
            )
        )
    return results


@router.get("/patients/{patient_id}/history", response_model=PatientHistoryResponse)
async def get_patient_history(
    patient_id: UUID,
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PatientHistoryResponse:
    _ = doctor
    patient = await session.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="patient_not_found")
    prescriptions = (
        await session.scalars(
            select(Prescription)
            .where(Prescription.patient_id == patient_id)
            .order_by(Prescription.version)
        )
    ).all()
    summaries: list[PrescriptionSummary] = []
    for p in prescriptions:
        auth = await session.scalar(
            select(Authorization)
            .where(Authorization.prescription_id == p.id)
            .order_by(Authorization.created_at.desc())
            .limit(1)
        )
        summaries.append(
            PrescriptionSummary(
                prescription_id=p.id,
                patient_id=p.patient_id,
                version=p.version,
                sha256=p.digest.hex(),
                byte_size=p.byte_size,
                uploaded_by=p.uploaded_by,
                authorization_id=auth.id if auth else None,
                authorization_status=auth.status if auth else None,
                approved_by=auth.approved_by if auth else None,
                authorized_at=auth.authorized_at if auth else None,
                revoked_at=auth.revoked_at if auth else None,
                revocation_reason=auth.revocation_reason if auth else None,
                created_at=p.created_at,
            )
        )
    deliveries = (
        await session.scalars(
            select(Delivery)
            .where(Delivery.patient_id == patient_id)
            .order_by(Delivery.created_at.desc())
        )
    ).all()
    return PatientHistoryResponse(
        patient_id=patient.id,
        patient_key=patient.patient_key,
        prescriptions=summaries,
        deliveries=[
            DeliveryResponse(
                delivery_id=d.id,
                patient_id=d.patient_id,
                prescription_id=d.prescription_id,
                authorization_id=d.authorization_id,
                report_id=d.report_id,
                status=d.status,
                attempts=d.attempts,
                provider_message_id=d.provider_message_id,
                failure_reason=d.failure_reason,
                sent_at=d.sent_at,
                reconciled_by=d.reconciled_by,
                reconciled_at=d.reconciled_at,
                reconciliation_outcome=d.reconciliation_outcome,
                created_at=d.created_at,
            )
            for d in deliveries
        ],
    )


@router.get("/deliveries", response_model=list[DeliveryResponse])
async def list_deliveries(
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
    patient_id: UUID | None = None,
    status: str | None = None,
) -> list[DeliveryResponse]:
    _ = doctor
    query = select(Delivery).order_by(Delivery.created_at.desc()).limit(200)
    if patient_id is not None:
        query = query.where(Delivery.patient_id == patient_id)
    if status is not None:
        query = query.where(Delivery.status == status)
    rows = (await session.scalars(query)).all()
    return [
        DeliveryResponse(
            delivery_id=d.id,
            patient_id=d.patient_id,
            prescription_id=d.prescription_id,
            authorization_id=d.authorization_id,
            report_id=d.report_id,
            status=d.status,
            attempts=d.attempts,
            provider_message_id=d.provider_message_id,
            failure_reason=d.failure_reason,
            sent_at=d.sent_at,
            reconciled_by=d.reconciled_by,
            reconciled_at=d.reconciled_at,
            reconciliation_outcome=d.reconciliation_outcome,
            created_at=d.created_at,
        )
        for d in rows
    ]


@router.post("/deliveries/{delivery_id}/reconcile", response_model=DeliveryResponse)
async def reconcile_delivery_endpoint(
    delivery_id: UUID,
    payload: ReconcileRequest,
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DeliveryResponse:
    try:
        async with session.begin():
            d = await reconcile_delivery(
                session,
                doctor_id=doctor.id,
                delivery_id=delivery_id,
                outcome=payload.outcome,
                note=payload.note,
                provider_message_id=payload.provider_message_id,
            )
    except MedicalServiceError as exc:
        raise _to_http(exc) from None
    return DeliveryResponse(
        delivery_id=d.id,
        patient_id=d.patient_id,
        prescription_id=d.prescription_id,
        authorization_id=d.authorization_id,
        report_id=d.report_id,
        status=d.status,
        attempts=d.attempts,
        provider_message_id=d.provider_message_id,
        failure_reason=d.failure_reason,
        sent_at=d.sent_at,
        reconciled_by=d.reconciled_by,
        reconciled_at=d.reconciled_at,
        reconciliation_outcome=d.reconciliation_outcome,
        created_at=d.created_at,
    )


@router.get("/audit", response_model=list[AuditRecordResponse])
async def list_audit_events(
    doctor: Annotated[AuthenticatedDoctor, Depends(require_doctor)],
    session: Annotated[AsyncSession, Depends(get_session)],
    correlation_id: UUID | None = None,
    action: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[AuditRecordResponse]:
    _ = doctor
    query = select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit)
    if correlation_id is not None:
        query = query.where(AuditEvent.correlation_id == correlation_id)
    if action is not None:
        query = query.where(AuditEvent.action == action)
    rows = (await session.scalars(query)).all()
    return [
        AuditRecordResponse(
            id=row.id,
            correlation_id=row.correlation_id,
            actor_id=row.actor_id,
            actor_role=row.actor_role,
            action=row.action,
            outcome=row.outcome,
            reason_code=row.reason_code,
            resource_id=row.resource_id,
            version=row.version,
            created_at=row.created_at,
        )
        for row in rows
    ]
