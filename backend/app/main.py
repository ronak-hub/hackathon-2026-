import calendar
import hashlib
import math
import os
import re
import secrets
import time
from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from uuid import uuid4

import httpx
import redis.asyncio as redis
from fastapi import (
    Cookie,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from .db import SessionLocal
from .models import (
    Account,
    BankingGlossary,
    BankingGuide,
    BillScan,
    CatalogItem,
    CoopGroup,
    CoopMembership,
    ExpiryDigest,
    ExpiryRule,
    ForecastSnapshot,
    GroupOrder,
    GroupOrderItem,
    GroupOrderPayment,
    GroupOrderTier,
    GuideProgress,
    Invoice,
    InvoiceClient,
    InvoiceItem,
    InvoicePayment,
    InvoiceReminder,
    JobApplication,
    JobPost,
    ListingReport,
    Notification,
    OrgPreference,
    OrgProfile,
    OtpCode,
    PriceListing,
    Product,
    RecurringItem,
    RefreshToken,
    ScamAlert,
    ScamIdentifier,
    ScamQuizAttempt,
    ScamReport,
    SeekerProfile,
    StockBatch,
    StockMovement,
    TourismAvailability,
    TourismBooking,
    TourismReview,
    TourismService,
    TrainingResource,
    Transaction,
    User,
    UserRole,
    Vendor,
    VendorFavourite,
    VendorLead,
    VendorReview,
    VendorVerification,
    WastageLog,
    WasteListing,
    WasteMatch,
    WasteMessage,
    WasteRating,
    WasteRequest,
    utc_now,
)

APP_ENV = os.getenv("APP_ENV", "development")
JWT_SECRET = os.getenv("JWT_SECRET", "local-development-only-change-this-secret")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
OTP_MOCK_CODE = os.getenv("OTP_MOCK_CODE", "123456")
REFRESH_TOKEN_DAYS = int(os.getenv("REFRESH_TOKEN_DAYS", "7"))
ADMIN_PHONES = {re.sub(r"[^0-9+]", "", phone) for phone in os.getenv("ADMIN_PHONES", "").split(",") if phone.strip()}
if APP_ENV == "production" and JWT_SECRET == "local-development-only-change-this-secret":
    raise RuntimeError("Set a strong JWT_SECRET before running in production.")
REDIS_URL = os.getenv("REDIS_URL")
if APP_ENV == "production" and not REDIS_URL:
    raise RuntimeError("Set REDIS_URL to a shared Redis instance before running in production.")
RATE_LIMIT_REDIS = redis.from_url(REDIS_URL, decode_responses=True) if REDIS_URL else None
RATE_LIMIT_PREFIX = os.getenv("RATE_LIMIT_PREFIX", "kirana")

app = FastAPI(title="Kirana Connect API", version="0.1.0", docs_url="/docs" if APP_ENV != "production" else None)
origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if origin.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"])
security = HTTPBearer(auto_error=False)
PROHIBITED = ("asbestos", "expired medicine", "explosive", "illegal drug", "battery waste")
RATE_BUCKETS: dict[str, list[float]] = {}
RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""
INVOICE_STATUS_TRANSITIONS = {
    "draft": {"sent", "cancelled"},
    "sent": {"viewed", "overdue", "cancelled"},
    "viewed": {"overdue", "cancelled"},
    "partially_paid": {"overdue", "cancelled"},
    "overdue": {"cancelled"},
}
GROUP_ORDER_STATUS_TRANSITIONS = {
    "open": {"locked"},
    "locked": {"confirmed", "cancelled"},
    "confirmed": {"ordered"},
    "ordered": {"delivered"},
    "delivered": {"closed"},
}
JOB_APPLICATION_STATUS_TRANSITIONS = {
    "applied": {"shortlisted", "rejected", "hired"},
    "shortlisted": {"rejected", "hired"},
}
TOUR_BOOKING_STATUS_TRANSITIONS = {
    "pending": {"confirmed", "declined", "cancelled"},
    "confirmed": {"cancelled", "completed"},
}


async def enforce_rate_limit(scope: str, key: str, limit: int, window_seconds: int) -> None:
    if RATE_LIMIT_REDIS:
        hashed_key = hashlib.sha256(f"{scope}:{key}".encode()).hexdigest()
        redis_key = f"{RATE_LIMIT_PREFIX}:rate-limit:{hashed_key}"
        count = await RATE_LIMIT_REDIS.eval(RATE_LIMIT_SCRIPT, 1, redis_key, window_seconds)
        if int(count) > limit:
            raise HTTPException(status_code=429, detail="Too many requests. Try again later.")
        return
    now = time.monotonic()
    bucket_key = f"{scope}:{key}"
    recent = [stamp for stamp in RATE_BUCKETS.get(bucket_key, []) if now - stamp < window_seconds]
    if len(recent) >= limit:
        raise HTTPException(status_code=429, detail="Too many requests. Try again later.")
    recent.append(now)
    RATE_BUCKETS[bucket_key] = recent


def validate_status_transition(current: str, target: str, transitions: dict[str, set[str]], label: str) -> None:
    if target != current and target not in transitions.get(current, set()):
        raise HTTPException(status_code=409, detail=f"Cannot move {label} from {current} to {target}")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def digest(value: str) -> str:
    return hashlib.sha256(f"{JWT_SECRET}:{value}".encode()).hexdigest()


def make_token(user: User, token_id: str) -> str:
    expires = datetime.now(UTC) + timedelta(minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "15")))
    return jwt.encode({"sub": user.id, "role": user.role, "jti": token_id, "exp": expires}, JWT_SECRET, algorithm=JWT_ALGORITHM)


def store_refresh_token(db: Session, user: User, access_token_id: str, family_id: str | None = None) -> tuple[str, str]:
    raw_token = secrets.token_urlsafe(48)
    csrf_token = secrets.token_urlsafe(32)
    db.add(RefreshToken(
        user_id=user.id,
        family_id=family_id or str(uuid4()),
        access_token_id=access_token_id,
        token_hash=digest(raw_token),
        csrf_hash=digest(csrf_token),
        expires_at=utc_now() + timedelta(days=REFRESH_TOKEN_DAYS),
    ))
    return raw_token, csrf_token


def set_session_cookies(response: Response, raw_token: str, csrf_token: str) -> None:
    response.set_cookie(
        "refresh_token",
        raw_token,
        max_age=REFRESH_TOKEN_DAYS * 24 * 60 * 60,
        httponly=True,
        secure=APP_ENV == "production",
        samesite="none" if APP_ENV == "production" else "lax",
        path="/api/v1/auth",
    )
    response.set_cookie(
        "csrf_token",
        csrf_token,
        max_age=REFRESH_TOKEN_DAYS * 24 * 60 * 60,
        httponly=False,
        secure=APP_ENV == "production",
        samesite="none" if APP_ENV == "production" else "lax",
        path="/api/v1/auth",
    )


def remove_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        "refresh_token",
        httponly=True,
        secure=APP_ENV == "production",
        samesite="none" if APP_ENV == "production" else "lax",
        path="/api/v1/auth",
    )
    response.delete_cookie(
        "csrf_token",
        secure=APP_ENV == "production",
        samesite="none" if APP_ENV == "production" else "lax",
        path="/api/v1/auth",
    )


def validate_csrf(token: RefreshToken, cookie_value: str | None, header_value: str | None) -> None:
    if not cookie_value or not header_value or not secrets.compare_digest(cookie_value, header_value):
        raise HTTPException(status_code=403, detail="CSRF token is missing or invalid")
    if not secrets.compare_digest(digest(cookie_value), token.csrf_hash):
        raise HTTPException(status_code=403, detail="CSRF token is missing or invalid")


def current_user(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)], db: Annotated[Session, Depends(get_db)]) -> User:
    if not credentials:
        raise HTTPException(status_code=401, detail="Sign in required")
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user = db.get(User, payload.get("sub"))
        session = db.scalar(select(RefreshToken).where(RefreshToken.access_token_id == payload.get("jti"), RefreshToken.user_id == payload.get("sub")))
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Session expired or invalid") from exc
    if not user or not user.is_active or not session or session.revoked_at:
        raise HTTPException(status_code=401, detail="Session expired or revoked")
    session_expiry = session.expires_at.replace(tzinfo=UTC) if session.expires_at.tzinfo is None else session.expires_at
    if session_expiry <= utc_now():
        raise HTTPException(status_code=401, detail="Session expired or revoked")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
Database = Annotated[Session, Depends(get_db)]


def distance_km(lat_a: float, lng_a: float, lat_b: float, lng_b: float) -> float:
    radius = 6371.0
    lat_delta = math.radians(lat_b - lat_a)
    lng_delta = math.radians(lng_b - lng_a)
    value = math.sin(lat_delta / 2) ** 2 + math.cos(math.radians(lat_a)) * math.cos(math.radians(lat_b)) * math.sin(lng_delta / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(value), math.sqrt(1 - value))


class PhoneInput(BaseModel):
    phone: str = Field(min_length=8, max_length=20)


class OtpVerify(PhoneInput):
    code: str = Field(min_length=4, max_length=8)
    role: str = Field(default="shop_owner", pattern="^(shop_owner|customer|org_buyer|vendor|job_seeker|admin)$")


class RoleChange(BaseModel):
    role: str = Field(pattern="^(shop_owner|customer|org_buyer|vendor|job_seeker|admin)$")


class ProductInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: str = Field(default="Other", max_length=80)
    unit: str = Field(default="pieces", max_length=30)
    quantity: float = Field(ge=0)
    expiry_date: datetime | None = None
    reorder_level: float = Field(default=0, ge=0)
    is_food: bool = False
    storage_type: str = Field(default="ambient", pattern="^(ambient|chilled|frozen)$")
    opened_on: datetime | None = None
    opened_shelf_life_days: int | None = Field(default=None, ge=1, le=3650)
    barcode: str | None = Field(default=None, max_length=80)
    mrp: float | None = Field(default=None, ge=0)
    cost_price: float | None = Field(default=None, ge=0)
    selling_price: float | None = Field(default=None, ge=0)
    image_url: str | None = Field(default=None, max_length=500)
    supplier_id: str | None = Field(default=None, max_length=36)


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    category: str | None = Field(default=None, max_length=80)
    unit: str | None = Field(default=None, max_length=30)
    reorder_level: float | None = Field(default=None, ge=0)
    is_food: bool | None = None
    barcode: str | None = Field(default=None, max_length=80)
    mrp: float | None = Field(default=None, ge=0)
    cost_price: float | None = Field(default=None, ge=0)
    selling_price: float | None = Field(default=None, ge=0)
    image_url: str | None = Field(default=None, max_length=500)
    supplier_id: str | None = Field(default=None, max_length=36)


class CsvImportRow(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: str = Field(default="Other", max_length=80)
    unit: str = Field(default="pieces", max_length=30)
    quantity: float = Field(ge=0)
    expiry_date: datetime | None = None
    reorder_level: float = Field(default=0, ge=0)
    is_food: bool = False
    barcode: str | None = Field(default=None, max_length=80)
    cost_price: float | None = Field(default=None, ge=0)
    selling_price: float | None = Field(default=None, ge=0)


class CsvImportInput(BaseModel):
    rows: list[CsvImportRow] = Field(min_length=1, max_length=1000)


class BillScanInput(BaseModel):
    ocr_text: str = Field(min_length=1, max_length=20000)


class BillScanItem(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    quantity: float = Field(gt=0)
    unit: str = Field(default="pieces", min_length=1, max_length=30)
    cost_price: float = Field(default=0, ge=0)


class BillScanConfirmInput(BaseModel):
    items: list[BillScanItem] = Field(min_length=1, max_length=100)


class BatchInput(BaseModel):
    quantity: float = Field(gt=0)
    expiry_date: datetime | None = None
    storage_type: str = Field(default="ambient", pattern="^(ambient|chilled|frozen)$")
    opened_on: datetime | None = None
    opened_shelf_life_days: int | None = Field(default=None, ge=1, le=3650)


class ExpiryRuleInput(BaseModel):
    warning_days: int = Field(default=7, ge=1, le=365)
    use_today_days: int = Field(default=1, ge=0, le=30)
    opened_shelf_life_days: int | None = Field(default=None, ge=1, le=3650)


class AdjustmentInput(BaseModel):
    product_id: str
    quantity: float
    expiry_date: datetime | None = None
    note: str = Field(default="Stock correction", max_length=240)


class WastageInput(BaseModel):
    product_id: str
    quantity: float = Field(gt=0)
    reason: str = Field(pattern="^(expired|spoiled|over_prepared|damaged|other)$")
    value_lost: float = Field(default=0, ge=0)


class BatchListingInput(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=160)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    description: str = Field(default="", max_length=2000)
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, min_length=1, max_length=30)
    available_until: datetime | None = None
    price_type: str = Field(default="free", pattern="^(free|fixed|negotiable)$")
    price_per_unit: float | None = Field(default=None, ge=0)


class SaleItem(BaseModel):
    product_id: str
    quantity: float = Field(gt=0)


class SaleInput(BaseModel):
    items: list[SaleItem] = Field(min_length=1, max_length=100)
    payment_mode: str = Field(default="cash", pattern="^(cash|upi|card|credit)$")


class ListingInput(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=2000)
    quantity: float = Field(gt=0)
    unit: str = Field(min_length=1, max_length=30)
    price_type: str = Field(default="free", pattern="^(free|fixed|negotiable)$")
    price_per_unit: float | None = Field(default=None, ge=0)
    available_until: datetime | None = None
    hazardous: bool = False
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    recurrence: str = Field(default="none", pattern="^(none|daily|weekly|monthly)$")
    next_publish_at: datetime | None = None


class RequestInput(BaseModel):
    quantity: float = Field(gt=0)
    message: str = Field(default="", max_length=500)


class RequestUpdate(BaseModel):
    status: str = Field(pattern="^(accepted|rejected|withdrawn|pickup_scheduled|picked_up|no_show|mock_paid)$")
    pickup_slot: datetime | None = None
    pickup_code: str | None = Field(default=None, pattern="^[0-9]{4}$")


class OrgProfileInput(BaseModel):
    org_name: str = Field(min_length=2, max_length=160)
    org_type: str = Field(min_length=2, max_length=60)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    pickup_radius_km: float = Field(default=10, gt=0, le=500)


class OrgPreferencesInput(BaseModel):
    categories: list[str] = Field(default_factory=list, max_length=30)
    min_quantity: float = Field(default=0, ge=0)
    max_quantity: float | None = Field(default=None, gt=0)
    vehicle_capacity_kg: float | None = Field(default=None, gt=0)
    pickup_days: list[str] = Field(default_factory=list, max_length=7)


class MessageInput(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class RatingInput(BaseModel):
    stars: int = Field(ge=1, le=5)
    tags: list[str] = Field(default_factory=list, max_length=5)
    comment: str = Field(default="", max_length=1000)


class ListingReportInput(BaseModel):
    reason: str = Field(min_length=3, max_length=60)
    details: str = Field(default="", max_length=1000)


class ReportDecision(BaseModel):
    status: str = Field(pattern="^(reviewed|removed|dismissed)$")


class VendorInput(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=2000)
    phone: str = Field(default="", max_length=20)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    services: list[str] = Field(default_factory=list, max_length=30)
    price_min: float | None = Field(default=None, ge=0)
    price_max: float | None = Field(default=None, ge=0)
    area: str = Field(default="", max_length=120)
    radius_km: float = Field(default=10, gt=0, le=500)
    hours: dict[str, str] = Field(default_factory=dict)
    languages: list[str] = Field(default_factory=list, max_length=20)
    whatsapp: str = Field(default="", max_length=20)
    social_links: dict[str, str] = Field(default_factory=dict)
    is_open: bool = True


class VendorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    phone: str | None = Field(default=None, max_length=20)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    services: list[str] | None = Field(default=None, max_length=30)
    price_min: float | None = Field(default=None, ge=0)
    price_max: float | None = Field(default=None, ge=0)
    area: str | None = Field(default=None, max_length=120)
    radius_km: float | None = Field(default=None, gt=0, le=500)
    hours: dict[str, str] | None = None
    languages: list[str] | None = Field(default=None, max_length=20)
    whatsapp: str | None = Field(default=None, max_length=20)
    social_links: dict[str, str] | None = None
    is_open: bool | None = None


class VendorVerificationInput(BaseModel):
    proof_ref: str = Field(min_length=3, max_length=500)


class VendorLeadInput(BaseModel):
    lead_type: str = Field(pattern="^(call|whatsapp|message)$")


class VendorReviewInput(BaseModel):
    stars: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class TransactionInput(BaseModel):
    type: str = Field(pattern="^(income|expense)$")
    amount: float = Field(gt=0)
    category: str = Field(min_length=1, max_length=80)
    mode: str = Field(pattern="^(cash|upi|card|credit)$")
    note: str = Field(default="", max_length=500)
    occurred_on: datetime | None = None


class AccountInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    type: str = Field(pattern="^(cash|bank|wallet)$")
    opening_balance: float = Field(default=0)


class RecurringInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    type: str = Field(pattern="^(income|expense)$")
    amount: float = Field(gt=0)
    category: str = Field(min_length=1, max_length=80)
    next_due: datetime
    frequency_days: int = Field(ge=1, le=365)


class InvoiceClientInput(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    phone: str = Field(default="", max_length=20)
    email: str = Field(default="", max_length=160)
    address: str = Field(default="", max_length=500)
    gstin: str = Field(default="", max_length=30)


class InvoiceLineInput(BaseModel):
    description: str = Field(min_length=1, max_length=160)
    quantity: float = Field(gt=0)
    unit: str = Field(default="pieces", min_length=1, max_length=30)
    unit_price: float = Field(ge=0)


class InvoiceInput(BaseModel):
    client_id: str
    number: str = Field(min_length=1, max_length=60)
    due_date: datetime
    subtotal: float = Field(ge=0)
    tax: float = Field(default=0, ge=0)
    discount: float = Field(default=0, ge=0)
    notes: str = Field(default="", max_length=3000)
    items: list[InvoiceLineInput] = Field(default_factory=list, max_length=100)


class InvoiceStatusInput(BaseModel):
    status: str = Field(pattern="^(draft|sent|viewed|partially_paid|paid|overdue|cancelled)$")


class InvoiceReminderInput(BaseModel):
    scheduled_at: datetime
    tone: str = Field(default="friendly", pattern="^(friendly|formal|firm)$")
    message: str = Field(min_length=5, max_length=3000)


class PriceInput(BaseModel):
    item_name: str = Field(min_length=2, max_length=160)
    pack_size: float = Field(gt=0)
    pack_unit: str = Field(min_length=1, max_length=30)
    price: float = Field(gt=0)
    seller_name: str = Field(min_length=2, max_length=160)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class BasketItemInput(BaseModel):
    item_name: str = Field(min_length=1, max_length=160)
    quantity: float = Field(gt=0)


class BasketCompareInput(BaseModel):
    items: list[BasketItemInput] = Field(min_length=1, max_length=50)


class CoopGroupInput(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    area: str = Field(min_length=2, max_length=160)


class CoopJoinInput(BaseModel):
    join_code: str = Field(min_length=4, max_length=12)


class GroupTierInput(BaseModel):
    min_qty: float = Field(gt=0)
    unit_price: float = Field(gt=0)


class GroupOrderInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    min_total_qty: float = Field(gt=0)
    cutoff_at: datetime
    delivery_fee: float = Field(default=0, ge=0)
    delivery_date: datetime | None = None
    delivery_location: str = Field(default="", max_length=160)
    supplier_name: str = Field(default="", max_length=160)
    refund_terms: str = Field(default="", max_length=500)
    tiers: list[GroupTierInput] = Field(default_factory=list, max_length=20)


class GroupOrderItemInput(BaseModel):
    item_name: str = Field(min_length=2, max_length=160)
    quantity: float = Field(gt=0)
    unit_price: float = Field(gt=0)


class GroupStatusInput(BaseModel):
    status: str = Field(pattern="^(open|locked|confirmed|cancelled|ordered|delivered|closed)$")


class GroupPaymentInput(BaseModel):
    amount: float = Field(gt=0)


class SeekerProfileInput(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=30)
    languages: list[str] = Field(default_factory=list, max_length=10)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    education: str = Field(default="", max_length=160)
    availability: str = Field(default="full_time", max_length=40)
    expected_wage: float | None = Field(default=None, ge=0)
    radius_km: float = Field(default=10, gt=0, le=500)


class JobPostInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    skills: list[str] = Field(default_factory=list, max_length=30)
    wage_min: float = Field(ge=0)
    wage_max: float = Field(ge=0)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    languages: list[str] = Field(default_factory=list, max_length=20)
    hours: str = Field(default="", max_length=80)
    location: str = Field(default="", max_length=160)
    openings: int = Field(default=1, ge=1)
    deadline: datetime | None = None


class JobApplicationStatusInput(BaseModel):
    status: str = Field(pattern="^(shortlisted|rejected|hired)$")


class TourismServiceInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    base_price: float = Field(gt=0)
    taxes_pct: float = Field(default=0, ge=0)
    fees: float = Field(default=0, ge=0)
    capacity: int = Field(default=1, ge=1)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    duration: str = Field(default="", max_length=80)
    inclusions: list[str] = Field(default_factory=list, max_length=30)
    exclusions: list[str] = Field(default_factory=list, max_length=30)
    languages: list[str] = Field(default_factory=list, max_length=20)
    meeting_point: str = Field(default="", max_length=160)
    cancellation_policy: str = Field(default="", max_length=500)
    photos: list[str] = Field(default_factory=list, max_length=20)


class TourismBookingInput(BaseModel):
    date: datetime
    participants: int = Field(ge=1)


class TourismAvailabilityInput(BaseModel):
    date: datetime
    capacity: int = Field(ge=0)
    blackout: bool = False


class TourismBookingStatusInput(BaseModel):
    status: str = Field(pattern="^(confirmed|declined|cancelled|completed)$")


class TourismReviewInput(BaseModel):
    stars: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class ScamCheckInput(BaseModel):
    text: str = Field(max_length=5000)


class BankingAskInput(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    slug: str = Field(min_length=2, max_length=80)


class GuideProgressInput(BaseModel):
    slug: str = Field(min_length=2, max_length=80)
    completed: bool = True


class JobCheckInput(BaseModel):
    text: str = Field(min_length=3, max_length=5000)


class ScamQuizInput(BaseModel):
    answers: list[int] = Field(min_length=1, max_length=10)


class ScamReportInput(BaseModel):
    category: str = Field(pattern="^(upi|kyc|job|delivery|advance_payment|other)$")
    description: str = Field(min_length=10, max_length=2000)
    identifier_type: str | None = Field(default=None, pattern="^(phone|upi|url)$")
    identifier: str | None = Field(default=None, min_length=3, max_length=255)


class ScamReportDecision(BaseModel):
    status: str = Field(pattern="^(accepted|rejected)$")


class ScamAlertInput(BaseModel):
    title: str = Field(min_length=5, max_length=160)
    body: str = Field(min_length=10, max_length=3000)
    region: str = Field(default="India", min_length=2, max_length=120)


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "kirana-connect-api"}


@app.post("/api/v1/auth/otp/request")
async def request_otp(payload: PhoneInput, request: Request, db: Database):
    phone = re.sub(r"[^0-9+]", "", payload.phone)
    if len(re.sub(r"\D", "", phone)) < 8:
        raise HTTPException(status_code=422, detail="Enter a valid phone number")
    await enforce_rate_limit("otp-phone", phone, 3, 3600)
    await enforce_rate_limit("otp-ip", request.client.host if request.client else "unknown", 10, 3600)
    now = utc_now()
    recent_count = db.scalar(select(func.count()).select_from(OtpCode).where(OtpCode.phone == phone, OtpCode.created_at >= now - timedelta(hours=1))) or 0
    if recent_count >= 3:
        raise HTTPException(status_code=429, detail="Too many OTP requests. Try again later.")
    provider = os.getenv("OTP_PROVIDER", "mock")
    if provider == "mock":
        if APP_ENV == "production":
            raise HTTPException(status_code=503, detail="Configure a real OTP provider before production use")
        code = OTP_MOCK_CODE
        code_hash = digest(code)
    elif provider == "twilio":
        account_sid = os.getenv("TWILIO_ACCOUNT_SID", "")
        auth_token = os.getenv("TWILIO_AUTH_TOKEN", "")
        verify_sid = os.getenv("TWILIO_VERIFY_SID", "")
        if not all((account_sid, auth_token, verify_sid)):
            raise HTTPException(status_code=503, detail="Twilio Verify is not configured")
        url = f"https://verify.twilio.com/v2/Services/{verify_sid}/Verifications"
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(url, data={"To": phone, "Channel": "sms"}, auth=httpx.BasicAuth(account_sid, auth_token))
        if response.is_error:
            raise HTTPException(status_code=502, detail="OTP delivery failed")
        code_hash = digest(f"twilio:{phone}")
    else:
        raise HTTPException(status_code=503, detail="Unsupported OTP provider")
    otp = OtpCode(phone=phone, code_hash=code_hash, expires_at=now + timedelta(minutes=5))
    db.add(otp)
    db.commit()
    response = {"ok": True, "expires_in": 300}
    if provider == "mock":
        response["demo_code"] = code
    return response


@app.post("/api/v1/auth/otp/verify")
async def verify_otp(payload: OtpVerify, db: Database, response: Response):
    phone = re.sub(r"[^0-9+]", "", payload.phone)
    if payload.role == "admin" and phone not in ADMIN_PHONES:
        raise HTTPException(status_code=403, detail="Admin sign-in is not enabled for this phone")
    otp = db.scalar(select(OtpCode).where(OtpCode.phone == phone, OtpCode.consumed_at.is_(None)).order_by(OtpCode.expires_at.desc()))
    expiry = otp.expires_at.replace(tzinfo=UTC) if otp and otp.expires_at.tzinfo is None else otp.expires_at if otp else None
    if not otp or expiry < utc_now() or otp.attempts >= 5:
        raise HTTPException(status_code=400, detail="Code expired. Request a new one.")
    provider = os.getenv("OTP_PROVIDER", "mock")
    valid_code = False
    if provider == "mock":
        valid_code = digest(payload.code) == otp.code_hash
    elif provider == "twilio":
        account_sid = os.getenv("TWILIO_ACCOUNT_SID", "")
        auth_token = os.getenv("TWILIO_AUTH_TOKEN", "")
        verify_sid = os.getenv("TWILIO_VERIFY_SID", "")
        if not all((account_sid, auth_token, verify_sid)):
            raise HTTPException(status_code=503, detail="Twilio Verify is not configured")
        url = f"https://verify.twilio.com/v2/Services/{verify_sid}/VerificationCheck"
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(url, data={"To": phone, "Code": payload.code}, auth=httpx.BasicAuth(account_sid, auth_token))
        valid_code = response.is_success and response.json().get("status") == "approved"
    if not valid_code:
        otp.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Incorrect code")
    otp.consumed_at = utc_now()
    user = db.scalar(select(User).where(User.phone == phone))
    is_new_user = user is None
    if not user:
        user = User(phone=phone, role=payload.role)
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role=payload.role))
    else:
        roles = db.scalars(select(UserRole.role).where(UserRole.user_id == user.id)).all()
        if not roles:
            roles = [user.role]
            db.add(UserRole(user_id=user.id, role=user.role))
        if payload.role not in roles:
            db.rollback()
            raise HTTPException(status_code=403, detail="This account does not have the selected role")
        user.role = payload.role
    db.commit()
    db.refresh(user)
    access_token_id = str(uuid4())
    refresh_token, csrf_token = store_refresh_token(db, user, access_token_id)
    db.commit()
    roles = db.scalars(select(UserRole.role).where(UserRole.user_id == user.id)).all()
    set_session_cookies(response, refresh_token, csrf_token)
    return {"access_token": make_token(user, access_token_id), "csrf_token": csrf_token, "token_type": "bearer", "user": {"id": user.id, "phone": user.phone, "role": user.role, "roles": roles}, "is_new_user": is_new_user}


@app.post("/api/v1/auth/refresh")
def refresh_session(
    db: Database,
    response: Response,
    refresh_token: Annotated[str | None, Cookie()] = None,
    csrf_cookie: Annotated[str | None, Cookie(alias="csrf_token")] = None,
    csrf_header: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
):
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh token required")
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == digest(refresh_token)))
    if not token:
        raise HTTPException(status_code=401, detail="Refresh token is invalid")
    validate_csrf(token, csrf_cookie, csrf_header)
    if token.revoked_at:
        db.execute(update(RefreshToken).where(RefreshToken.family_id == token.family_id).values(revoked_at=utc_now()))
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh token reuse detected; sign in again")
    expiry = token.expires_at.replace(tzinfo=UTC) if token.expires_at.tzinfo is None else token.expires_at
    if expiry <= utc_now():
        token.revoked_at = utc_now()
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh token expired")
    user = db.get(User, token.user_id)
    if not user or not user.is_active:
        token.revoked_at = utc_now()
        db.commit()
        raise HTTPException(status_code=401, detail="Account is unavailable")
    access_token_id = str(uuid4())
    next_token, next_csrf = store_refresh_token(db, user, access_token_id, family_id=token.family_id)
    db.flush()
    replacement = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == digest(next_token)))
    token.revoked_at = utc_now()
    token.replaced_by = replacement.id
    db.commit()
    set_session_cookies(response, next_token, next_csrf)
    return {"access_token": make_token(user, access_token_id), "csrf_token": next_csrf, "token_type": "bearer"}


@app.post("/api/v1/auth/logout")
def logout(
    user: CurrentUser,
    db: Database,
    response: Response,
    refresh_token: Annotated[str | None, Cookie()] = None,
    csrf_cookie: Annotated[str | None, Cookie(alias="csrf_token")] = None,
    csrf_header: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
):
    if refresh_token:
        token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == digest(refresh_token), RefreshToken.user_id == user.id))
        if token:
            validate_csrf(token, csrf_cookie, csrf_header)
            if not token.revoked_at:
                token.revoked_at = utc_now()
                db.commit()
    remove_refresh_cookie(response)
    return {"ok": True}


@app.post("/api/v1/auth/logout-all")
def logout_all(
    user: CurrentUser,
    db: Database,
    response: Response,
    csrf_cookie: Annotated[str | None, Cookie(alias="csrf_token")] = None,
    csrf_header: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
):
    if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(status_code=403, detail="CSRF token is missing or invalid")
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=utc_now()))
    db.commit()
    remove_refresh_cookie(response)
    return {"ok": True}


@app.get("/api/v1/me")
def get_me(user: CurrentUser, db: Database):
    roles = db.scalars(select(UserRole.role).where(UserRole.user_id == user.id)).all()
    if not roles:
        roles = [user.role]
    return {"id": user.id, "phone": user.phone, "name": user.name, "role": user.role, "roles": roles}


@app.post("/api/v1/me/roles")
def switch_role(payload: RoleChange, user: CurrentUser, db: Database):
    roles = db.scalars(select(UserRole.role).where(UserRole.user_id == user.id)).all()
    if payload.role not in roles:
        raise HTTPException(status_code=403, detail="This role is not assigned to the account")
    user.role = payload.role
    db.commit()
    return {"active_role": user.role, "roles": roles}


def product_response(product: Product) -> dict:
    def batch_order(batch: StockBatch):
        value = batch.expiry_date or batch.received_at
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

    batches = sorted(product.batches, key=lambda batch: (batch.expiry_date is None, batch_order(batch)))
    return {
        "id": product.id,
        "name": product.name,
        "category": product.category,
        "unit": product.unit,
        "quantity": sum(batch.qty_remaining for batch in batches),
        "reorder_level": product.reorder_level,
        "is_food": product.is_food,
        "barcode": product.barcode,
        "mrp": product.mrp,
        "cost_price": product.cost_price,
        "selling_price": product.selling_price,
        "image_url": product.image_url,
        "supplier_id": product.supplier_id,
        "batches": [{"id": batch.id, "quantity": batch.qty_remaining, "qty_received": batch.qty_received, "expiry_date": batch.expiry_date, "storage_type": batch.storage_type, "opened_on": batch.opened_on, "opened_shelf_life_days": batch.opened_shelf_life_days} for batch in batches],
    }


@app.get("/api/v1/inventory/products")
def list_products(user: CurrentUser, db: Database):
    products = db.scalars(select(Product).where(Product.owner_id == user.id).options(selectinload(Product.batches))).all()
    return {"items": [product_response(product) for product in products], "total": len(products)}


@app.post("/api/v1/inventory/products", status_code=201)
def create_product(payload: ProductInput, user: CurrentUser, db: Database):
    product = Product(
        owner_id=user.id,
        name=payload.name,
        category=payload.category,
        unit=payload.unit,
        reorder_level=payload.reorder_level,
        is_food=payload.is_food,
        barcode=payload.barcode,
        mrp=payload.mrp,
        cost_price=payload.cost_price,
        selling_price=payload.selling_price,
        image_url=payload.image_url,
        supplier_id=payload.supplier_id,
    )
    db.add(product)
    db.flush()
    if payload.quantity > 0:
        batch = StockBatch(
            product_id=product.id,
            qty_remaining=payload.quantity,
            qty_received=payload.quantity,
            expiry_date=payload.expiry_date,
            storage_type=payload.storage_type,
            opened_on=payload.opened_on,
            opened_shelf_life_days=payload.opened_shelf_life_days,
        )
        db.add(batch)
        db.flush()
        db.add(StockMovement(owner_id=user.id, product_id=product.id, batch_id=batch.id, movement_type="purchase", quantity=payload.quantity, note="Opening stock"))
    db.commit()
    db.refresh(product)
    return product_response(product)


@app.patch("/api/v1/inventory/products/{product_id}")
def update_product(product_id: str, payload: ProductUpdate, user: CurrentUser, db: Database):
    product = db.scalar(select(Product).where(Product.id == product_id, Product.owner_id == user.id).options(selectinload(Product.batches)))
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(product, key, value)
    db.commit()
    db.refresh(product)
    return product_response(product)


@app.delete("/api/v1/inventory/products/{product_id}", status_code=204)
def delete_product(product_id: str, user: CurrentUser, db: Database):
    product = db.scalar(select(Product).where(Product.id == product_id, Product.owner_id == user.id))
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    for movement in db.scalars(select(StockMovement).where(StockMovement.product_id == product.id)).all():
        db.delete(movement)
    for log in db.scalars(select(WastageLog).where(WastageLog.product_id == product.id)).all():
        db.delete(log)
    db.delete(product)
    db.commit()
    return Response(status_code=204)


@app.post("/api/v1/inventory/import/csv")
def import_inventory_csv(payload: CsvImportInput, user: CurrentUser, db: Database):
    created = []
    for row in payload.rows:
        product = Product(
            owner_id=user.id,
            name=row.name,
            category=row.category,
            unit=row.unit,
            reorder_level=row.reorder_level,
            is_food=row.is_food,
            barcode=row.barcode,
            cost_price=row.cost_price,
            selling_price=row.selling_price,
        )
        db.add(product)
        db.flush()
        if row.quantity > 0:
            batch = StockBatch(product_id=product.id, qty_remaining=row.quantity, qty_received=row.quantity, expiry_date=row.expiry_date)
            db.add(batch)
            db.flush()
            db.add(StockMovement(owner_id=user.id, product_id=product.id, batch_id=batch.id, movement_type="purchase", quantity=row.quantity, note="CSV import"))
        created.append(product)
    db.commit()
    return {"items": [product_response(item) for item in created], "total": len(created)}


def parse_bill_items(text: str) -> list[dict]:
    pattern = re.compile(r"(?P<name>[A-Za-z][A-Za-z0-9 &()./-]*?)\s+(?P<quantity>\d+(?:\.\d+)?)\s*(?P<unit>kg|g|l|ml|pcs|pieces|packs|boxes|bags|tubs)\s+(?:₹|rs\.?\s*)?(?P<cost>\d+(?:\.\d+)?)", re.IGNORECASE)
    parsed = []
    for line in text.splitlines():
        match = pattern.search(line)
        if not match:
            continue
        quantity = float(match.group("quantity"))
        cost = float(match.group("cost"))
        parsed.append({
            "name": match.group("name").strip(),
            "quantity": quantity,
            "unit": match.group("unit").lower(),
            "cost_price": round(cost / quantity, 2) if quantity > 0 else 0,
        })
    return parsed


@app.post("/api/v1/inventory/bill-scan", status_code=201)
def create_bill_scan(payload: BillScanInput, user: CurrentUser, db: Database):
    scan = BillScan(owner_id=user.id, ocr_text=payload.ocr_text, parsed_items=parse_bill_items(payload.ocr_text), status="parsed")
    db.add(scan)
    db.commit()
    db.refresh(scan)
    return {"id": scan.id, "parsed_items": scan.parsed_items, "status": scan.status}


@app.post("/api/v1/inventory/bill-scan/{scan_id}/confirm")
def confirm_bill_scan(scan_id: str, payload: BillScanConfirmInput, user: CurrentUser, db: Database):
    scan = db.scalar(select(BillScan).where(BillScan.id == scan_id, BillScan.owner_id == user.id))
    if not scan:
        raise HTTPException(status_code=404, detail="Bill scan not found")
    created = []
    for item in payload.items:
        product = Product(owner_id=user.id, name=item.name, category="Imported", unit=item.unit, cost_price=item.cost_price)
        db.add(product)
        db.flush()
        batch = StockBatch(product_id=product.id, qty_remaining=item.quantity, qty_received=item.quantity)
        db.add(batch)
        db.flush()
        db.add(StockMovement(owner_id=user.id, product_id=product.id, batch_id=batch.id, movement_type="purchase", quantity=item.quantity, note="Bill scan"))
        created.append(product)
    scan.status = "confirmed"
    db.commit()
    return {"items": [product_response(item) for item in created], "total": len(created)}


@app.post("/api/v1/inventory/products/{product_id}/batches", status_code=201)
def add_stock_batch(product_id: str, payload: BatchInput, user: CurrentUser, db: Database):
    product = db.scalar(select(Product).where(Product.id == product_id, Product.owner_id == user.id).options(selectinload(Product.batches)))
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    batch = StockBatch(
        product_id=product.id,
        qty_remaining=payload.quantity,
        qty_received=payload.quantity,
        expiry_date=payload.expiry_date,
        storage_type=payload.storage_type,
        opened_on=payload.opened_on,
        opened_shelf_life_days=payload.opened_shelf_life_days,
    )
    db.add(batch)
    db.flush()
    db.add(StockMovement(owner_id=user.id, product_id=product.id, batch_id=batch.id, movement_type="purchase", quantity=payload.quantity, note="Stock-in batch"))
    db.commit()
    db.refresh(product)
    return product_response(product)


def consume_stock(db: Session, user: User, product: Product, quantity: float, movement_type: str, note: str, block_expired: bool = False) -> list[StockMovement]:
    batches = sorted(product.batches, key=lambda batch: (batch.expiry_date is None, batch.expiry_date.replace(tzinfo=UTC) if batch.expiry_date and batch.expiry_date.tzinfo is None else batch.expiry_date or batch.received_at))
    if block_expired:
        batches = [batch for batch in batches if batch.expiry_date is None or (batch.expiry_date.replace(tzinfo=UTC) if batch.expiry_date.tzinfo is None else batch.expiry_date) > utc_now()]
    available = sum(batch.qty_remaining for batch in batches)
    if available < quantity:
        raise HTTPException(status_code=409, detail=f"Not enough unexpired stock for {product.name}")
    movements = []
    remaining = quantity
    for batch in batches:
        consumed = min(batch.qty_remaining, remaining)
        if consumed <= 0:
            continue
        batch.qty_remaining -= consumed
        movements.append(StockMovement(owner_id=user.id, product_id=product.id, batch_id=batch.id, movement_type=movement_type, quantity=consumed, note=note))
        remaining -= consumed
        if remaining <= 0:
            break
    return movements


@app.post("/api/v1/inventory/adjustments")
def adjust_stock(payload: AdjustmentInput, user: CurrentUser, db: Database):
    product = db.scalar(select(Product).where(Product.id == payload.product_id, Product.owner_id == user.id).options(selectinload(Product.batches)))
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if payload.quantity == 0:
        raise HTTPException(status_code=422, detail="Adjustment quantity cannot be zero")
    if payload.quantity > 0:
        batch = StockBatch(product_id=product.id, qty_remaining=payload.quantity, qty_received=payload.quantity, expiry_date=payload.expiry_date)
        db.add(batch)
        db.flush()
        movements = [StockMovement(owner_id=user.id, product_id=product.id, batch_id=batch.id, movement_type="adjustment", quantity=payload.quantity, note=payload.note)]
    else:
        movements = consume_stock(db, user, product, abs(payload.quantity), "adjustment", payload.note)
    db.add_all(movements)
    db.commit()
    db.refresh(product)
    return product_response(product)


@app.post("/api/v1/inventory/wastage", status_code=201)
def log_wastage(payload: WastageInput, user: CurrentUser, db: Database):
    product = db.scalar(select(Product).where(Product.id == payload.product_id, Product.owner_id == user.id).options(selectinload(Product.batches)))
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    movements = consume_stock(db, user, product, payload.quantity, "wastage", payload.reason)
    db.add_all(movements)
    for movement in movements:
        db.add(WastageLog(owner_id=user.id, product_id=product.id, batch_id=movement.batch_id, quantity=movement.quantity, reason=payload.reason, value_lost=payload.value_lost * movement.quantity / payload.quantity))
    db.commit()
    return {"ok": True, "quantity": payload.quantity, "reason": payload.reason, "value_lost": payload.value_lost}


@app.get("/api/v1/inventory/alerts")
def inventory_alerts(user: CurrentUser, db: Database):
    products = db.scalars(select(Product).where(Product.owner_id == user.id).options(selectinload(Product.batches))).all()
    alerts = []
    now = utc_now()
    for product in products:
        quantity = sum(batch.qty_remaining for batch in product.batches)
        if quantity <= product.reorder_level:
            alerts.append({"type": "out_of_stock" if quantity <= 0 else "low_stock", "product_id": product.id, "product": product.name, "quantity": quantity, "reorder_level": product.reorder_level})
        for batch in product.batches:
            if not batch.expiry_date or batch.qty_remaining <= 0:
                continue
            expiry = batch.expiry_date.replace(tzinfo=UTC) if batch.expiry_date.tzinfo is None else batch.expiry_date
            days = (expiry - now).total_seconds() / 86400
            if days <= 3:
                alerts.append({"type": "expired" if days <= 0 else "expiring_soon", "product_id": product.id, "batch_id": batch.id, "product": product.name, "quantity": batch.qty_remaining, "days_to_expiry": max(0, round(days))})
    return {"items": alerts, "total": len(alerts)}


@app.get("/api/v1/inventory/movements")
def inventory_movements(user: CurrentUser, db: Database, limit: int = Query(default=100, ge=1, le=500)):
    movements = db.scalars(select(StockMovement).where(StockMovement.owner_id == user.id).order_by(StockMovement.created_at.desc()).limit(limit)).all()
    return {
        "items": [
            {
                "id": movement.id,
                "product_id": movement.product_id,
                "batch_id": movement.batch_id,
                "movement_type": movement.movement_type,
                "quantity": movement.quantity,
                "note": movement.note,
                "created_at": movement.created_at,
            }
            for movement in movements
        ],
        "total": len(movements),
    }


@app.get("/api/v1/inventory/reports/summary")
def inventory_report_summary(user: CurrentUser, db: Database):
    products = db.scalars(select(Product).where(Product.owner_id == user.id).options(selectinload(Product.batches))).all()
    cutoff = utc_now() - timedelta(days=30)
    sales = db.scalars(select(StockMovement).where(StockMovement.owner_id == user.id, StockMovement.movement_type == "sale", StockMovement.created_at >= cutoff)).all()
    sales_by_product: dict[str, float] = {}
    for movement in sales:
        sales_by_product[movement.product_id] = sales_by_product.get(movement.product_id, 0) + movement.quantity

    stock_value = 0.0
    potential_sales_value = 0.0
    estimated_profit = 0.0
    low_stock = 0
    expiring_soon = 0
    now = utc_now()
    for product in products:
        quantity = sum(batch.qty_remaining for batch in product.batches)
        stock_value += quantity * (product.cost_price or 0)
        potential_sales_value += quantity * (product.selling_price or 0)
        estimated_profit += sales_by_product.get(product.id, 0) * ((product.selling_price or 0) - (product.cost_price or 0))
        if quantity <= product.reorder_level:
            low_stock += 1
        for batch in product.batches:
            if batch.qty_remaining <= 0 or not batch.expiry_date:
                continue
            expiry = batch.expiry_date.replace(tzinfo=UTC) if batch.expiry_date.tzinfo is None else batch.expiry_date
            if 0 <= (expiry - now).total_seconds() / 86400 <= 3:
                expiring_soon += 1

    fast_movers = [
        {"product_id": product.id, "product": product.name, "sold_30_days": sales_by_product[product.id]}
        for product in products
        if sales_by_product.get(product.id, 0) > 0
    ]
    fast_movers.sort(key=lambda item: item["sold_30_days"], reverse=True)
    slow_movers = [
        {"product_id": product.id, "product": product.name, "quantity": sum(batch.qty_remaining for batch in product.batches)}
        for product in products
        if not sales_by_product.get(product.id, 0)
    ]
    return {
        "product_count": len(products),
        "units_available": sum(sum(batch.qty_remaining for batch in product.batches) for product in products),
        "stock_value": round(stock_value, 2),
        "potential_sales_value": round(potential_sales_value, 2),
        "estimated_profit_30_days": round(estimated_profit, 2),
        "low_stock": low_stock,
        "expiring_soon": expiring_soon,
        "fast_movers": fast_movers[:5],
        "slow_movers": slow_movers[:5],
    }


def effective_expiry(batch: StockBatch, default_opened_shelf_life_days: int | None = None) -> datetime | None:
    expiry = batch.expiry_date.replace(tzinfo=UTC) if batch.expiry_date and batch.expiry_date.tzinfo is None else batch.expiry_date
    shelf_life_days = batch.opened_shelf_life_days or default_opened_shelf_life_days
    if batch.opened_on and shelf_life_days:
        opened = batch.opened_on.replace(tzinfo=UTC) if batch.opened_on.tzinfo is None else batch.opened_on
        opened_expiry = opened + timedelta(days=shelf_life_days)
        expiry = opened_expiry if expiry is None else min(expiry, opened_expiry)
    return expiry


def expiry_rule(db: Session, category: str) -> dict:
    rule = db.get(ExpiryRule, category)
    if rule:
        return {"warning_days": rule.warning_days, "use_today_days": rule.use_today_days, "opened_shelf_life_days": rule.opened_shelf_life_days}
    return {"warning_days": 7, "use_today_days": 1, "opened_shelf_life_days": None}


@app.get("/api/v1/expiry/dashboard")
def expiry_dashboard(user: CurrentUser, db: Database):
    products = db.scalars(select(Product).where(Product.owner_id == user.id).options(selectinload(Product.batches))).all()
    rows = []
    now = utc_now()
    for product in products:
        for batch in product.batches:
            if batch.qty_remaining <= 0:
                continue
            rule = expiry_rule(db, product.category)
            expiry = effective_expiry(batch, rule["opened_shelf_life_days"])
            days = (expiry - now).total_seconds() / 86400 if expiry else None
            priority = "red" if days is not None and days <= rule["use_today_days"] else "orange" if days is not None and days <= rule["warning_days"] else "yellow" if days is not None and days <= rule["warning_days"] * 2 else "green"
            rows.append({"product_id": product.id, "product": product.name, "batch_id": batch.id, "quantity": batch.qty_remaining, "unit": product.unit, "expiry_date": expiry, "days_to_expiry": None if days is None else max(0, round(days)), "priority": priority, "storage_type": batch.storage_type, "opened_on": batch.opened_on, "effective_expiry": expiry, "suggestion": "List or safely discard expired stock" if days is not None and days <= 0 else "Rotate to front and use first" if days is not None and days <= 3 else "Monitor expiry"})
    rows.sort(key=lambda item: (item["expiry_date"] is None, item["expiry_date"] or datetime.max.replace(tzinfo=UTC)))
    return {"items": rows, "total": len(rows)}


def notification_response(notification: Notification) -> dict:
    return {
        "id": notification.id,
        "type": notification.type,
        "title": notification.title,
        "body": notification.body,
        "data": notification.data,
        "read_at": notification.read_at,
        "created_at": notification.created_at,
    }


def sync_inventory_notifications(user: User, db: Session) -> None:
    events = []
    for alert in inventory_alerts(user, db)["items"]:
        if alert["type"] not in {"low_stock", "out_of_stock"}:
            continue
        quantity = alert["quantity"]
        events.append({
            "source_key": f"stock:{alert['product_id']}",
            "type": alert["type"],
            "title": f"Out of stock: {alert['product']}" if alert["type"] == "out_of_stock" else f"Restock {alert['product']}",
            "body": f"{quantity:g} remaining · reorder threshold {alert['reorder_level']:g}",
            "data": {"product_id": alert["product_id"], "quantity": quantity},
        })

    for row in expiry_dashboard(user, db)["items"]:
        if row["priority"] not in {"red", "orange"}:
            continue
        events.append({
            "source_key": f"expiry:{row['batch_id']}",
            "type": "expiry_warning",
            "title": f"{row['product']} needs attention",
            "body": row["suggestion"],
            "data": {"product_id": row["product_id"], "batch_id": row["batch_id"]},
        })

    now = utc_now()
    current_keys = {event["source_key"] for event in events}
    existing = db.scalars(
        select(Notification).where(
            Notification.user_id == user.id,
            or_(
                Notification.source_key.like("stock:%"),
                Notification.source_key.like("expiry:%"),
            ),
        )
    ).all()
    by_source = {notification.source_key: notification for notification in existing}
    for notification in existing:
        if notification.resolved_at is None and notification.source_key not in current_keys:
            notification.resolved_at = now

    for event in events:
        notification = by_source.get(event["source_key"])
        if notification is None:
            db.add(Notification(user_id=user.id, created_at=now, **event))
            continue
        if notification.resolved_at is not None:
            notification.resolved_at = None
            notification.read_at = None
            notification.created_at = now
        notification.type = event["type"]
        notification.title = event["title"]
        notification.body = event["body"]
        notification.data = event["data"]
    db.commit()


@app.get("/api/v1/notifications")
def list_notifications(
    user: CurrentUser,
    db: Database,
    unread_only: bool = False,
    limit: int = Query(default=20, ge=1, le=100),
):
    sync_inventory_notifications(user, db)
    active = select(Notification).where(Notification.user_id == user.id, Notification.resolved_at.is_(None))
    unread_count = db.scalar(select(func.count(Notification.id)).where(
        Notification.user_id == user.id,
        Notification.resolved_at.is_(None),
        Notification.read_at.is_(None),
    )) or 0
    if unread_only:
        active = active.where(Notification.read_at.is_(None))
    notifications = db.scalars(active.order_by(Notification.created_at.desc()).limit(limit)).all()
    return {"items": [notification_response(item) for item in notifications], "unread_count": unread_count}


@app.patch("/api/v1/notifications/{notification_id}/read")
def mark_notification_read(notification_id: str, user: CurrentUser, db: Database):
    notification = db.scalar(select(Notification).where(
        Notification.id == notification_id,
        Notification.user_id == user.id,
        Notification.resolved_at.is_(None),
    ))
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    if notification.read_at is None:
        notification.read_at = utc_now()
        db.commit()
        db.refresh(notification)
    return notification_response(notification)


@app.get("/api/v1/expiry/suggestions/{batch_id}")
def expiry_suggestions(batch_id: str, user: CurrentUser, db: Database):
    batch = db.get(StockBatch, batch_id)
    product = db.get(Product, batch.product_id) if batch else None
    if not batch or not product or product.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Stock batch not found")
    rule = expiry_rule(db, product.category)
    expiry = effective_expiry(batch, rule["opened_shelf_life_days"])
    days = (expiry - utc_now()).total_seconds() / 86400 if expiry else None
    if days is not None and days <= 0:
        suggestions = ["Log as expired wastage and safely dispose"]
    elif days is not None and days <= 3:
        suggestions = ["Rotate to the front and use first", "Consider a clearly labelled markdown", "Create a surplus listing before the expiry time"]
    elif days is not None and days <= 7:
        suggestions = ["Monitor daily", "Use before newer stock"]
    else:
        suggestions = ["Store according to the product label", "Monitor the expiry date"]
    recipe = "Today's preparation"
    name = product.name.lower()
    if "paneer" in name:
        recipe = "Paneer butter masala special"
    elif "bread" in name:
        recipe = "Bread pudding or savoury toast"
    elif "tomato" in name:
        recipe = "Tomato chutney or soup"
    elif "milk" in name:
        recipe = "Kheer or a milk-based sauce"
    suggestions.append(f"Use {batch.qty_remaining:g} {product.unit} of {product.name} in {recipe}")
    return {
        "product": product.name,
        "batch_id": batch.id,
        "quantity": batch.qty_remaining,
        "unit": product.unit,
        "days_to_expiry": None if days is None else max(0, round(days)),
        "storage_type": batch.storage_type,
        "opened_on": batch.opened_on,
        "effective_expiry": expiry,
        "recipe_suggestion": recipe,
        "suggestions": suggestions,
    }


@app.get("/api/v1/expiry/rules")
def list_expiry_rules(user: CurrentUser, db: Database):
    rules = db.scalars(select(ExpiryRule).order_by(ExpiryRule.category)).all()
    return {"items": [{"category": rule.category, "warning_days": rule.warning_days, "use_today_days": rule.use_today_days, "opened_shelf_life_days": rule.opened_shelf_life_days} for rule in rules], "total": len(rules)}


@app.put("/api/v1/expiry/rules/{category}")
def save_expiry_rule(category: str, payload: ExpiryRuleInput, user: CurrentUser, db: Database):
    rule = db.get(ExpiryRule, category)
    if rule:
        rule.warning_days = payload.warning_days
        rule.use_today_days = payload.use_today_days
        rule.opened_shelf_life_days = payload.opened_shelf_life_days
    else:
        rule = ExpiryRule(
            category=category,
            warning_days=payload.warning_days,
            use_today_days=payload.use_today_days,
            opened_shelf_life_days=payload.opened_shelf_life_days,
        )
        db.add(rule)
    db.commit()
    return {"category": category, "warning_days": payload.warning_days, "use_today_days": payload.use_today_days, "opened_shelf_life_days": payload.opened_shelf_life_days}


@app.get("/api/v1/expiry/digest")
def expiry_digest(user: CurrentUser, db: Database):
    digest_date = date.today()
    digest = db.scalar(select(ExpiryDigest).where(ExpiryDigest.owner_id == user.id, ExpiryDigest.digest_date == digest_date))
    rows = expiry_dashboard(user, db)["items"]
    urgent = [row for row in rows if row["priority"] in {"red", "orange"}]
    if digest:
        batch_ids = set(digest.batch_ids)
        urgent = [row for row in urgent if row["batch_id"] in batch_ids]
    else:
        digest = ExpiryDigest(owner_id=user.id, digest_date=digest_date, batch_ids=[row["batch_id"] for row in urgent])
        db.add(digest)
        db.commit()
    return {"date": digest_date.isoformat(), "items": urgent, "total": len(urgent), "deduplicated": True}


@app.get("/api/v1/expiry/reports/waste")
def wastage_report(user: CurrentUser, db: Database, month: str = Query(pattern=r"^\d{4}-\d{2}$")):
    try:
        report_month = datetime.strptime(month, "%Y-%m")
        next_year = report_month.year + (1 if report_month.month == 12 else 0)
        next_month = 1 if report_month.month == 12 else report_month.month + 1
        end = datetime(next_year, next_month, 1, tzinfo=UTC)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Month must be a valid YYYY-MM value") from exc
    start = report_month.replace(tzinfo=UTC)
    rows = db.execute(
        select(WastageLog, Product)
        .join(Product, Product.id == WastageLog.product_id)
        .where(WastageLog.owner_id == user.id, WastageLog.logged_at >= start, WastageLog.logged_at < end)
        .order_by(WastageLog.logged_at.desc())
    ).all()
    totals: dict[tuple[str, str], dict[str, float | str]] = {}
    quantity_by_unit: dict[str, float] = {}
    for log, product in rows:
        quantity_by_unit[product.unit] = quantity_by_unit.get(product.unit, 0) + log.quantity
        key = (product.name, product.unit)
        aggregate = totals.setdefault(key, {"product": product.name, "unit": product.unit, "quantity": 0.0, "value_lost": 0.0})
        aggregate["quantity"] = float(aggregate["quantity"]) + log.quantity
        aggregate["value_lost"] = float(aggregate["value_lost"]) + log.value_lost
    top_items = sorted(totals.values(), key=lambda item: float(item["value_lost"]), reverse=True)
    return {
        "month": month,
        "log_count": len(rows),
        "value_lost": round(sum(log.value_lost for log, _ in rows), 2),
        "quantity_by_unit": {unit: round(quantity, 2) for unit, quantity in quantity_by_unit.items()},
        "top_items": top_items[:5],
    }


@app.post("/api/v1/expiry/batches/{batch_id}/to-listing", status_code=201)
def batch_to_listing(batch_id: str, user: CurrentUser, db: Database, payload: BatchListingInput | None = None):
    if payload is None:
        payload = BatchListingInput()
    batch = db.get(StockBatch, batch_id)
    product = db.get(Product, batch.product_id) if batch else None
    if not batch or not product or product.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Stock batch not found")
    if batch.qty_remaining <= 0:
        raise HTTPException(status_code=409, detail="This batch has no available stock")
    expiry = batch.expiry_date.replace(tzinfo=UTC) if batch.expiry_date and batch.expiry_date.tzinfo is None else batch.expiry_date
    if expiry and expiry <= utc_now():
        raise HTTPException(status_code=409, detail="Expired stock cannot be listed")
    quantity = payload.quantity if payload.quantity is not None else batch.qty_remaining
    if quantity > batch.qty_remaining:
        raise HTTPException(status_code=409, detail="Listing quantity exceeds this batch")
    category = payload.category or ("Food surplus" if product.is_food else "Other")
    available_until = payload.available_until or expiry
    if category == "Food surplus" and not available_until:
        raise HTTPException(status_code=422, detail="Food listings need an available-until time")
    if expiry and available_until and available_until > expiry:
        raise HTTPException(status_code=422, detail="Listing availability cannot exceed the batch expiry")
    title = payload.title or product.name
    if any(term in f"{title} {payload.description}".lower() for term in PROHIBITED):
        raise HTTPException(status_code=422, detail="This material cannot be listed")
    listing = WasteListing(supplier_id=user.id, title=title, category=category, description=payload.description or "Created from an inventory batch. Confirm condition and pickup details before publishing.", qty_total=quantity, qty_available=quantity, unit=payload.unit or product.unit, price_type=payload.price_type, price_per_unit=payload.price_per_unit, available_until=available_until, status="draft", source_ref_type="stock_batch", source_ref_id=batch.id)
    db.add(listing)
    db.commit()
    db.refresh(listing)
    return listing_response(listing)


@app.post("/api/v1/inventory/sales")
def create_sale(payload: SaleInput, user: CurrentUser, db: Database):
    movements: list[StockMovement] = []
    for item in payload.items:
        product = db.scalar(select(Product).where(Product.id == item.product_id, Product.owner_id == user.id).options(selectinload(Product.batches)))
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")
        movements.extend(consume_stock(db, user, product, item.quantity, "sale", payload.payment_mode, block_expired=True))
    db.add_all(movements)
    db.commit()
    return {"ok": True, "movements": len(movements)}


def listing_response(listing: WasteListing, supplier_verified: bool | None = None) -> dict:
    return {
        "id": listing.id,
        "title": listing.title,
        "category": listing.category,
        "description": listing.description,
        "quantity": listing.qty_available,
        "total_quantity": listing.qty_total,
        "unit": listing.unit,
        "price_type": listing.price_type,
        "price_per_unit": listing.price_per_unit,
        "available_until": listing.available_until,
        "status": listing.status,
        "hazardous": listing.hazardous,
        "source_ref_type": listing.source_ref_type,
        "source_ref_id": listing.source_ref_id,
        "lat": listing.lat,
        "lng": listing.lng,
        "supplier_verified": supplier_verified,
        "recurrence": listing.recurrence,
        "next_publish_at": listing.next_publish_at,
        "created_at": listing.created_at,
    }


def match_listing(db: Session, listing: WasteListing) -> None:
    organisations = db.scalars(select(OrgProfile).join(User, User.id == OrgProfile.user_id).where(User.role == "org_buyer", User.is_verified.is_(True))).all()
    for organisation in organisations:
        preferences = db.get(OrgPreference, organisation.user_id)
        if not preferences:
            continue
        reasons = []
        category_fit = 1.0 if listing.category in preferences.categories else 0.0
        if category_fit:
            reasons.append(f"Matches your {listing.category} preference")
        if organisation.lat is not None and organisation.lng is not None and listing.lat is not None and listing.lng is not None:
            km = distance_km(organisation.lat, organisation.lng, listing.lat, listing.lng)
            radius = organisation.pickup_radius_km
            distance_fit = max(0.0, 1.0 - km / radius) if radius > 0 else 0.0
            reasons.append(f"Within {km:.1f} km" if km <= radius else f"{km:.1f} km away, beyond your {radius:g} km radius")
        else:
            km = None
            distance_fit = 0.0
            reasons.append("Add pickup locations to calculate distance")
        quantity_fit = 1.0 if listing.qty_total >= preferences.min_quantity and (preferences.max_quantity is None or listing.qty_total <= preferences.max_quantity) else 0.0
        if quantity_fit:
            reasons.append("Quantity fits your range")
        elif preferences.vehicle_capacity_kg and listing.unit.lower() == "kg" and listing.qty_total > preferences.vehicle_capacity_kg:
            quantity_fit = 0.0
            reasons.append("Quantity exceeds your vehicle capacity")
        else:
            reasons.append("Quantity is outside your preferred range")
        available_until = listing.available_until.replace(tzinfo=UTC) if listing.available_until and listing.available_until.tzinfo is None else listing.available_until
        time_fit = 1.0 if available_until is None or available_until > utc_now() else 0.0
        if time_fit:
            reasons.append("Listing is currently available")
        trust_fit = 0.5
        score = round(40 * category_fit + 25 * distance_fit + 15 * quantity_fit + 10 * time_fit + 10 * trust_fit)
        match = db.scalar(select(WasteMatch).where(WasteMatch.listing_id == listing.id, WasteMatch.org_id == organisation.user_id))
        if match:
            match.score = score
            match.reasons = reasons
        else:
            db.add(WasteMatch(listing_id=listing.id, org_id=organisation.user_id, score=score, reasons=reasons))


@app.get("/api/v1/waste/listings")
def search_listings(db: Database, q: str = "", category: str = "", lat: float | None = Query(default=None, ge=-90, le=90), lng: float | None = Query(default=None, ge=-180, le=180), radius_km: float | None = Query(default=None, gt=0, le=500), verified_only: bool = False, page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=50)):
    if (lat is None) != (lng is None):
        raise HTTPException(status_code=422, detail="Both latitude and longitude are required")
    query = select(WasteListing).where(WasteListing.status == "active", WasteListing.qty_available > 0, or_(WasteListing.available_until.is_(None), WasteListing.available_until > utc_now()))
    if q:
        query = query.where(WasteListing.title.ilike(f"%{q}%"))
    if category:
        query = query.where(WasteListing.category == category)
    if verified_only:
        query = query.join(User, User.id == WasteListing.supplier_id).where(User.is_verified.is_(True))
    listings = db.scalars(query.order_by(WasteListing.created_at.desc())).all()
    distances = {}
    if radius_km is not None and lat is not None and lng is not None:
        listings = [item for item in listings if item.lat is not None and item.lng is not None and distance_km(lat, lng, item.lat, item.lng) <= radius_km]
    if lat is not None and lng is not None:
        distances = {item.id: distance_km(lat, lng, item.lat, item.lng) if item.lat is not None and item.lng is not None else None for item in listings}
        listings.sort(key=lambda item: distances[item.id] if distances[item.id] is not None else float("inf"))
    total = len(listings)
    page_items = listings[(page - 1) * page_size : page * page_size]
    items = [listing_response(item, db.get(User, item.supplier_id).is_verified) | {"distance_km": distances.get(item.id)} for item in page_items]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@app.get("/api/v1/waste/listings/mine")
def my_listings(user: CurrentUser, db: Database):
    items = db.scalars(select(WasteListing).where(WasteListing.supplier_id == user.id).order_by(WasteListing.created_at.desc())).all()
    return {"items": [listing_response(item) for item in items], "total": len(items)}


@app.get("/api/v1/waste/org/me")
def my_org_workspace(user: CurrentUser, db: Database):
    if user.role != "org_buyer":
        raise HTTPException(status_code=403, detail="Only reuse organisations can view organisation settings")
    profile = db.get(OrgProfile, user.id)
    preferences = db.get(OrgPreference, user.id) if profile else None
    return {
        "profile": {
            "user_id": profile.user_id,
            "org_name": profile.org_name,
            "org_type": profile.org_type,
            "lat": profile.lat,
            "lng": profile.lng,
            "pickup_radius_km": profile.pickup_radius_km,
            "is_verified": user.is_verified,
        } if profile else None,
        "preferences": {
            "categories": preferences.categories,
            "min_quantity": preferences.min_quantity,
            "max_quantity": preferences.max_quantity,
            "vehicle_capacity_kg": preferences.vehicle_capacity_kg,
            "pickup_days": preferences.pickup_days,
        } if preferences else None,
    }


@app.put("/api/v1/waste/org/profile")
def save_org_profile(payload: OrgProfileInput, user: CurrentUser, db: Database):
    if user.role != "org_buyer":
        raise HTTPException(status_code=403, detail="Only reuse organisations can manage an organisation profile")
    profile = db.get(OrgProfile, user.id)
    if profile:
        profile.org_name = payload.org_name
        profile.org_type = payload.org_type
        profile.lat = payload.lat
        profile.lng = payload.lng
        profile.pickup_radius_km = payload.pickup_radius_km
    else:
        profile = OrgProfile(user_id=user.id, org_name=payload.org_name, org_type=payload.org_type, lat=payload.lat, lng=payload.lng, pickup_radius_km=payload.pickup_radius_km)
        db.add(profile)
    db.commit()
    return {"user_id": profile.user_id, "org_name": profile.org_name, "org_type": profile.org_type, "lat": profile.lat, "lng": profile.lng, "pickup_radius_km": profile.pickup_radius_km, "is_verified": user.is_verified}


@app.put("/api/v1/waste/org/preferences")
def save_org_preferences(payload: OrgPreferencesInput, user: CurrentUser, db: Database):
    if user.role != "org_buyer":
        raise HTTPException(status_code=403, detail="Only reuse organisations can manage material preferences")
    if not db.get(OrgProfile, user.id):
        raise HTTPException(status_code=409, detail="Create an organisation profile first")
    preferences = db.get(OrgPreference, user.id)
    values = {"categories": payload.categories, "min_quantity": payload.min_quantity, "max_quantity": payload.max_quantity, "vehicle_capacity_kg": payload.vehicle_capacity_kg, "pickup_days": payload.pickup_days}
    if preferences:
        for key, value in values.items():
            setattr(preferences, key, value)
    else:
        preferences = OrgPreference(org_id=user.id, **values)
        db.add(preferences)
    db.commit()
    return values


@app.get("/api/v1/waste/matches/me")
def my_waste_matches(user: CurrentUser, db: Database, page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=50)):
    if user.role != "org_buyer":
        raise HTTPException(status_code=403, detail="Only reuse organisations can view match recommendations")
    if not user.is_verified:
        raise HTTPException(status_code=403, detail="Organisation verification is required to view matches")
    rows = db.execute(select(WasteMatch, WasteListing).join(WasteListing, WasteListing.id == WasteMatch.listing_id).where(WasteMatch.org_id == user.id, WasteListing.status == "active").order_by(WasteMatch.score.desc(), WasteMatch.created_at.desc())).all()
    total = len(rows)
    items = [{**listing_response(listing), "score": match.score, "reasons": match.reasons} for match, listing in rows[(page - 1) * page_size : page * page_size]]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@app.patch("/api/v1/admin/orgs/{user_id}/verify")
def verify_org(user_id: str, user: CurrentUser, db: Database):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    org_user = db.get(User, user_id)
    profile = db.get(OrgProfile, user_id)
    if not org_user or not profile or org_user.role != "org_buyer":
        raise HTTPException(status_code=404, detail="Reuse organisation not found")
    org_user.is_verified = True
    db.commit()
    return {"user_id": org_user.id, "org_name": profile.org_name, "is_verified": True}


@app.get("/api/v1/admin/waste/reports")
def listing_reports(user: CurrentUser, db: Database, status: str = "pending", page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=50)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    reports = db.scalars(select(ListingReport).where(ListingReport.status == status).order_by(ListingReport.created_at.desc())).all()
    items = []
    for report in reports[(page - 1) * page_size : page * page_size]:
        listing = db.get(WasteListing, report.listing_id)
        items.append({"id": report.id, "listing_id": report.listing_id, "listing_title": listing.title if listing else None, "reason": report.reason, "details": report.details, "status": report.status, "created_at": report.created_at})
    return {"items": items, "total": len(reports), "page": page, "page_size": page_size}


@app.patch("/api/v1/admin/waste/reports/{report_id}")
def decide_listing_report(report_id: str, payload: ReportDecision, user: CurrentUser, db: Database):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    report = db.get(ListingReport, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    report.status = payload.status
    if payload.status == "removed":
        listing = db.get(WasteListing, report.listing_id)
        if listing:
            listing.status = "cancelled"
    db.commit()
    return {"id": report.id, "status": report.status}


@app.post("/api/v1/waste/listings", status_code=201)
def create_listing(payload: ListingInput, user: CurrentUser, db: Database):
    if user.role not in {"shop_owner", "vendor"}:
        raise HTTPException(status_code=403, detail="Only a business can publish a listing")
    content = f"{payload.title} {payload.description}".lower()
    if any(term in content for term in PROHIBITED):
        raise HTTPException(status_code=422, detail="This material cannot be listed")
    if payload.category == "Food surplus" and not payload.available_until:
        raise HTTPException(status_code=422, detail="Food listings need an available-until time")
    if payload.hazardous and user.role != "org_buyer":
        raise HTTPException(status_code=403, detail="Regulated materials require a verified organisation")
    listing = WasteListing(supplier_id=user.id, title=payload.title, category=payload.category, description=payload.description, qty_total=payload.quantity, qty_available=payload.quantity, unit=payload.unit, price_type=payload.price_type, price_per_unit=payload.price_per_unit, available_until=payload.available_until, hazardous=payload.hazardous, lat=payload.lat, lng=payload.lng, recurrence=payload.recurrence, next_publish_at=payload.next_publish_at)
    db.add(listing)
    db.commit()
    db.refresh(listing)
    match_listing(db, listing)
    db.commit()
    return listing_response(listing)


@app.patch("/api/v1/waste/listings/{listing_id}")
def update_listing(listing_id: str, status: str, user: CurrentUser, db: Database):
    listing = db.get(WasteListing, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    if listing.supplier_id != user.id:
        raise HTTPException(status_code=403, detail="You do not own this listing")
    if status not in {"draft", "active", "cancelled"}:
        raise HTTPException(status_code=422, detail="Unsupported listing status")
    if status == "active" and listing.category == "Food surplus":
        expiry = listing.available_until.replace(tzinfo=UTC) if listing.available_until and listing.available_until.tzinfo is None else listing.available_until
        if not expiry or expiry <= utc_now():
            raise HTTPException(status_code=422, detail="Food listings need a future available-until time")
    if status == "active" and listing.status == "draft" and listing.source_ref_type == "stock_batch":
        batch = db.get(StockBatch, listing.source_ref_id)
        if not batch or batch.qty_remaining < listing.qty_total:
            raise HTTPException(status_code=409, detail="The source batch no longer has enough stock")
        batch.qty_remaining -= listing.qty_total
        db.add(StockMovement(owner_id=user.id, product_id=batch.product_id, batch_id=batch.id, movement_type="waste_listing", quantity=listing.qty_total, note="Published to Waste-to-Value"))
    if status == "cancelled" and listing.status == "active" and listing.source_ref_type == "stock_batch":
        outstanding = db.scalar(select(func.count()).select_from(WasteRequest).where(WasteRequest.listing_id == listing.id, WasteRequest.status.not_in({"rejected", "withdrawn", "completed", "no_show"}))) or 0
        if outstanding:
            raise HTTPException(status_code=409, detail="Resolve active pickup requests before cancelling")
        batch = db.get(StockBatch, listing.source_ref_id)
        if batch and listing.qty_available > 0:
            batch.qty_remaining += listing.qty_available
            db.add(StockMovement(owner_id=user.id, product_id=batch.product_id, batch_id=batch.id, movement_type="adjustment", quantity=listing.qty_available, note="Returned from cancelled listing"))
    listing.status = status
    if status == "active":
        match_listing(db, listing)
    db.commit()
    return listing_response(listing)


def next_publish_time(value: datetime, recurrence: str) -> datetime:
    if recurrence == "daily":
        return value + timedelta(days=1)
    if recurrence == "weekly":
        return value + timedelta(days=7)
    year = value.year + (1 if value.month == 12 else 0)
    month = 1 if value.month == 12 else value.month + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


@app.post("/api/v1/waste/listings/{listing_id}/repeat", status_code=201)
def repeat_listing(listing_id: str, user: CurrentUser, db: Database):
    listing = db.get(WasteListing, listing_id)
    if not listing or listing.supplier_id != user.id:
        raise HTTPException(status_code=404, detail="Listing not found")
    if listing.recurrence == "none" or not listing.next_publish_at:
        raise HTTPException(status_code=409, detail="This listing is not configured for recurrence")
    next_publish_at = next_publish_time(listing.next_publish_at, listing.recurrence)
    duplicate = WasteListing(
        supplier_id=user.id,
        title=listing.title,
        category=listing.category,
        description=listing.description,
        qty_total=listing.qty_total,
        qty_available=listing.qty_total,
        unit=listing.unit,
        price_type=listing.price_type,
        price_per_unit=listing.price_per_unit,
        available_until=listing.available_until,
        hazardous=listing.hazardous,
        lat=listing.lat,
        lng=listing.lng,
        recurrence=listing.recurrence,
        next_publish_at=next_publish_at,
        status="draft",
    )
    listing.next_publish_at = next_publish_at
    db.add(duplicate)
    db.commit()
    db.refresh(duplicate)
    return listing_response(duplicate)


@app.post("/api/v1/waste/listings/{listing_id}/report", status_code=201)
def report_listing(listing_id: str, payload: ListingReportInput, user: CurrentUser, db: Database):
    listing = db.get(WasteListing, listing_id)
    if not listing or listing.supplier_id == user.id:
        raise HTTPException(status_code=404, detail="Listing not found")
    report = ListingReport(listing_id=listing.id, reporter_id=user.id, reason=payload.reason, details=payload.details)
    db.add(report)
    db.commit()
    db.refresh(report)
    return {"id": report.id, "listing_id": report.listing_id, "status": report.status}


@app.post("/api/v1/waste/listings/{listing_id}/requests", status_code=201)
def request_listing(listing_id: str, payload: RequestInput, user: CurrentUser, db: Database):
    listing = db.get(WasteListing, listing_id)
    if not listing or listing.status != "active":
        raise HTTPException(status_code=404, detail="Listing is unavailable")
    if listing.supplier_id == user.id:
        raise HTTPException(status_code=400, detail="You cannot request your own listing")
    if user.role not in {"customer", "org_buyer"}:
        raise HTTPException(status_code=403, detail="This account cannot request marketplace pickups")
    if listing.category == "Food surplus" and (user.role != "org_buyer" or not user.is_verified):
        raise HTTPException(status_code=403, detail="Only verified reuse organisations can request edible food")
    if listing.hazardous and (user.role != "org_buyer" or not user.is_verified):
        raise HTTPException(status_code=403, detail="Only verified organisations can request regulated materials")
    if payload.quantity > listing.qty_available:
        raise HTTPException(status_code=409, detail="Requested quantity exceeds availability")
    request = WasteRequest(listing_id=listing.id, buyer_id=user.id, quantity=payload.quantity, message=payload.message, pickup_code=f"{secrets.randbelow(10000):04d}")
    db.add(request)
    db.commit()
    db.refresh(request)
    return {"id": request.id, "listing_id": request.listing_id, "quantity": request.quantity, "status": request.status, "pickup_code": request.pickup_code}


@app.patch("/api/v1/waste/requests/{request_id}")
def update_request(request_id: str, payload: RequestUpdate, user: CurrentUser, db: Database):
    request = db.get(WasteRequest, request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Request not found")
    listing = db.get(WasteListing, request.listing_id)
    supplier_action = user.id == listing.supplier_id
    buyer_action = user.id == request.buyer_id
    if not supplier_action and not buyer_action:
        raise HTTPException(status_code=403, detail="You are not part of this request")
    transitions = {
        "pending": {"accepted", "rejected", "withdrawn"},
        "accepted": {"pickup_scheduled", "withdrawn", "mock_paid"},
        "pickup_scheduled": {"picked_up", "withdrawn", "no_show"},
        "picked_up": {"picked_up", "no_show"},
        "mock_paid": {"pickup_scheduled", "withdrawn"},
    }
    if payload.status not in transitions.get(request.status, set()):
        raise HTTPException(status_code=409, detail=f"Cannot move request from {request.status} to {payload.status}")
    if payload.status in {"accepted", "rejected", "no_show"} and not supplier_action:
        raise HTTPException(status_code=403, detail="Only the supplier can perform this action")
    if payload.status == "withdrawn" and not buyer_action:
        raise HTTPException(status_code=403, detail="Only the buyer can withdraw")
    if payload.status == "picked_up" and (not payload.pickup_code or not secrets.compare_digest(payload.pickup_code, request.pickup_code)):
        raise HTTPException(status_code=422, detail="The pickup code does not match")
    if payload.status == "accepted":
        if request.quantity > listing.qty_available:
            raise HTTPException(status_code=409, detail="Listing quantity has changed")
        listing.qty_available -= request.quantity
        if listing.qty_available <= 0:
            listing.status = "reserved"
    if payload.status == "withdrawn" and request.status in {"accepted", "mock_paid"}:
        listing.qty_available += request.quantity
        listing.status = "active"
    if payload.status == "picked_up":
        if supplier_action:
            request.supplier_confirmed = True
        if buyer_action:
            request.buyer_confirmed = True
        request.status = "completed" if request.supplier_confirmed and request.buyer_confirmed else "picked_up"
        if request.status == "completed":
            request.completed_at = utc_now()
    else:
        request.status = payload.status
    request.pickup_slot = payload.pickup_slot or request.pickup_slot
    if payload.status == "mock_paid":
        request.mock_paid = True
    db.commit()
    return {"id": request.id, "status": request.status, "mock_paid": request.mock_paid, "supplier_confirmed": request.supplier_confirmed, "buyer_confirmed": request.buyer_confirmed}


@app.get("/api/v1/waste/requests")
def list_requests(user: CurrentUser, db: Database):
    requests = db.scalars(select(WasteRequest).join(WasteListing).where((WasteRequest.buyer_id == user.id) | (WasteListing.supplier_id == user.id)).order_by(WasteRequest.created_at.desc())).all()
    return {"items": [{"id": item.id, "listing_id": item.listing_id, "quantity": item.quantity, "status": item.status, "pickup_slot": item.pickup_slot, "pickup_code": item.pickup_code if item.buyer_id == user.id else None, "supplier_confirmed": item.supplier_confirmed, "buyer_confirmed": item.buyer_confirmed} for item in requests], "total": len(requests)}


@app.get("/api/v1/waste/requests/{request_id}/messages")
def get_request_messages(request_id: str, user: CurrentUser, db: Database):
    request = db.get(WasteRequest, request_id)
    listing = db.get(WasteListing, request.listing_id) if request else None
    if not request or (request.buyer_id != user.id and listing.supplier_id != user.id):
        raise HTTPException(status_code=404, detail="Request not found")
    messages = db.scalars(select(WasteMessage).where(WasteMessage.request_id == request.id).order_by(WasteMessage.created_at)).all()
    return {"items": [{"id": message.id, "sender_id": message.sender_id, "body": message.body, "created_at": message.created_at} for message in messages], "total": len(messages)}


@app.post("/api/v1/waste/requests/{request_id}/messages", status_code=201)
def send_request_message(request_id: str, payload: MessageInput, user: CurrentUser, db: Database):
    request = db.get(WasteRequest, request_id)
    listing = db.get(WasteListing, request.listing_id) if request else None
    if not request or (request.buyer_id != user.id and listing.supplier_id != user.id):
        raise HTTPException(status_code=404, detail="Request not found")
    message = WasteMessage(request_id=request.id, sender_id=user.id, body=payload.body.strip())
    if not message.body:
        raise HTTPException(status_code=422, detail="Message cannot be blank")
    db.add(message)
    db.commit()
    db.refresh(message)
    return {"id": message.id, "sender_id": message.sender_id, "body": message.body, "created_at": message.created_at}


@app.post("/api/v1/waste/requests/{request_id}/rating", status_code=201)
def rate_request(request_id: str, payload: RatingInput, user: CurrentUser, db: Database):
    request = db.get(WasteRequest, request_id)
    listing = db.get(WasteListing, request.listing_id) if request else None
    if not request or not listing or request.status != "completed":
        raise HTTPException(status_code=409, detail="Ratings are available after both sides confirm pickup")
    if user.id == request.buyer_id:
        ratee_id = listing.supplier_id
    elif user.id == listing.supplier_id:
        ratee_id = request.buyer_id
    else:
        raise HTTPException(status_code=404, detail="Request not found")
    if db.scalar(select(WasteRating).where(WasteRating.request_id == request.id, WasteRating.rater_id == user.id)):
        raise HTTPException(status_code=409, detail="You have already rated this pickup")
    rating = WasteRating(request_id=request.id, rater_id=user.id, ratee_id=ratee_id, stars=payload.stars, tags=payload.tags, comment=payload.comment)
    db.add(rating)
    db.commit()
    return {"ok": True, "stars": rating.stars}


@app.get("/api/v1/waste/impact/me")
def impact_summary(user: CurrentUser, db: Database):
    completed = db.scalars(select(WasteRequest).join(WasteListing).where(WasteRequest.status == "completed", (WasteRequest.buyer_id == user.id) | (WasteListing.supplier_id == user.id))).all()
    kg = sum(item.quantity for item in completed if db.get(WasteListing, item.listing_id).unit.lower() == "kg")
    value = sum((db.get(WasteListing, item.listing_id).price_per_unit or 0) * item.quantity for item in completed if db.get(WasteListing, item.listing_id).price_type == "fixed")
    return {"completed_pickups": len(completed), "kg_diverted_estimate": round(kg, 2), "co2e_avoided_estimate": round(kg * 1.8, 2), "value_recovered_estimate": round(value, 2)}


SCAM_LESSONS = [
    {
        "slug": "upi-collect-request",
        "title": "A collect request is not a payment",
        "story": "A buyer says they sent money and asks you to approve a UPI collect request to receive it.",
        "red_flags": ["Receiving money does not require your UPI PIN.", "Approving a collect request can send money out of your account."],
        "actions": ["Decline the request.", "Check your bank app balance directly.", "Call your bank using its official number if money moved."],
        "question": "What should you do to receive money?",
        "options": ["Enter your UPI PIN on a collect request", "Decline the request and verify your balance in your bank app", "Share your OTP with the buyer"],
        "answer": 1,
        "explanation": "A UPI PIN authorises money leaving your account; it is never needed to receive a payment.",
    },
    {
        "slug": "qr-code-scam",
        "title": "Scan-to-pay QR tricks",
        "story": "A caller sends a QR code and says scanning it will deposit a refund or prize into your account.",
        "red_flags": ["QR codes can initiate payments.", "Unexpected refunds should not require a PIN or a QR scan."],
        "actions": ["Do not scan unexpected payment QR codes.", "Contact the company through its official website or app.", "Report unauthorised transfers to your bank and 1930."],
        "question": "A QR code is sent to receive a refund. What is safest?",
        "options": ["Scan it and enter your PIN", "Ask the caller to confirm the OTP", "Do not scan it; verify the refund through the official app"],
        "answer": 2,
        "explanation": "Verify refunds through the official app; scanning a QR code can authorise a payment.",
    },
    {
        "slug": "kyc-sim-block",
        "title": "Urgent KYC or SIM-block messages",
        "story": "A text says your bank account or SIM will be blocked today unless you open a link and verify personal details.",
        "red_flags": ["Urgency and threats are common pressure tactics.", "Unexpected links can steal passwords, OTPs, or identity details."],
        "actions": ["Do not open the link or share an OTP.", "Open the bank or telecom provider's official app yourself.", "Forward suspicious messages to the provider's official reporting channel."],
        "question": "How should you check an urgent KYC message?",
        "options": ["Use the link in the message", "Open the provider's official app or call its published number", "Reply with your OTP"],
        "answer": 1,
        "explanation": "Use a channel you find independently, not contact details or links in the suspicious message.",
    },
    {
        "slug": "job-fee",
        "title": "Pay-to-get-a-job offers",
        "story": "A recruiter promises a guaranteed job but asks for a registration, interview, or training fee over chat.",
        "red_flags": ["A fee is demanded before a real interview or contract.", "The recruiter refuses an independently verifiable company contact."],
        "actions": ["Do not pay to secure an offer.", "Verify the employer using its official website and phone number.", "Keep screenshots and report suspected fraud to the platform and cybercrime.gov.in."],
        "question": "A recruiter asks for an upfront fee to guarantee a job. What should you do?",
        "options": ["Pay a small amount to reserve the role", "Pause, verify the employer independently, and do not pay", "Send an identity document and OTP"],
        "answer": 1,
        "explanation": "A guaranteed job in exchange for an upfront fee is a warning sign; verify independently and do not share OTPs.",
    },
    {
        "slug": "delivery-otp",
        "title": "Delivery and account OTPs",
        "story": "Someone claiming to be a courier or support agent asks you to read out an OTP to release a parcel or fix an account.",
        "red_flags": ["An OTP can authorise a login, reset, or payment.", "A legitimate courier does not need your banking OTP."],
        "actions": ["Never read out an OTP or PIN.", "Contact the courier through its official app.", "Change credentials and contact your bank if you already shared a code."],
        "question": "A caller asks for a banking OTP to release a parcel. What is safest?",
        "options": ["Share only the first few digits", "Share it if they know your address", "Do not share it; contact the courier through its official app"],
        "answer": 2,
        "explanation": "Do not share OTPs with callers, even if they know personal details.",
    },
    {
        "slug": "advance-payment",
        "title": "Advance-payment pressure",
        "story": "A seller offers a very low price but demands an immediate deposit to a personal account before you can inspect the goods.",
        "red_flags": ["Pressure to pay immediately.", "The payment account or seller cannot be independently verified."],
        "actions": ["Verify the seller and item through a trusted channel.", "Use a protected payment method and written terms.", "Do not send money you cannot afford to lose."],
        "question": "What is the safest response to an unverified urgent deposit request?",
        "options": ["Send the deposit before the offer expires", "Verify the seller and terms first; do not rush a transfer", "Send your card PIN to prove your identity"],
        "answer": 1,
        "explanation": "Pause and verify; urgency should not replace safe payment checks.",
    },
    {
        "slug": "fake-customer-care",
        "title": "Fake customer-care numbers",
        "story": "A search result or social-media post gives a support number. The caller asks you to install a remote-access app to fix a payment.",
        "red_flags": ["The number is not listed on the organisation's official site or app.", "Remote-access tools can let a stranger control your device."],
        "actions": ["Disconnect and uninstall any remote-access app you did not choose.", "Find support details inside the official app.", "Call your bank immediately if you shared credentials or approved a payment."],
        "question": "A support caller asks you to install a screen-sharing app. What should you do?",
        "options": ["Install it and open your bank app", "Refuse and contact support using the official app", "Share your OTP so they can verify you"],
        "answer": 1,
        "explanation": "Never give an unsolicited caller remote access to your device or banking app.",
    },
    {
        "slug": "lottery-prize",
        "title": "Lottery and prize fees",
        "story": "A message says you won a prize but must pay a tax, courier, or processing fee before it can be delivered.",
        "red_flags": ["An unexpected prize requires an upfront payment.", "The sender pressures you to pay before you can verify the claim."],
        "actions": ["Do not pay the fee or share financial details.", "Verify the promotion on the organisation's official website.", "Block and report the sender if the offer is fraudulent."],
        "question": "You must pay a fee to claim a surprise prize. What is safest?",
        "options": ["Pay the fee to unlock the prize", "Do not pay; verify the promotion independently", "Share your card details for a refund"],
        "answer": 1,
        "explanation": "Upfront fees for unexpected prizes are a common scam warning sign.",
    },
]


@app.get("/api/v1/scam/lessons")
def scam_lessons():
    return {"items": [{key: value for key, value in lesson.items() if key != "answer"} for lesson in SCAM_LESSONS]}


@app.post("/api/v1/scam/lessons/{slug}/quiz")
def submit_scam_quiz(slug: str, payload: ScamQuizInput, user: CurrentUser, db: Database):
    lesson = next((item for item in SCAM_LESSONS if item["slug"] == slug), None)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    if len(payload.answers) != 1:
        raise HTTPException(status_code=422, detail="Submit one answer for this lesson")
    correct = payload.answers[0] == lesson["answer"]
    db.add(ScamQuizAttempt(user_id=user.id, lesson_slug=slug, score=100 if correct else 0, answers=payload.answers))
    db.commit()
    return {"score": 100 if correct else 0, "correct": correct, "answer": lesson["answer"], "explanation": lesson["explanation"]}


@app.get("/api/v1/scam/progress")
def scam_learning_progress(user: CurrentUser, db: Database):
    attempts = db.scalars(select(ScamQuizAttempt).where(ScamQuizAttempt.user_id == user.id)).all()
    average = round(sum(item.score for item in attempts) / len(attempts), 1) if attempts else 0
    return {
        "attempts": len(attempts),
        "average_score": average,
        "badge": "Scam-savvy" if len(attempts) >= 3 and average >= 80 else None,
    }


@app.post("/api/v1/scam/reports", status_code=201)
async def report_scam(payload: ScamReportInput, request: Request, user: CurrentUser, db: Database):
    await enforce_rate_limit("scam-report-user", user.id, 5, 86400)
    identifier_hash = None
    identifier_type = None
    if payload.identifier:
        if not payload.identifier_type:
            raise HTTPException(status_code=422, detail="Choose whether the identifier is a phone, UPI ID, or URL")
        identifier_type = payload.identifier_type
        normalized = payload.identifier.strip().lower()
        identifier_hash = digest(f"scam-identifier:{identifier_type}:{normalized}")
        record = db.get(ScamIdentifier, identifier_hash)
        if record:
            record.report_count += 1
            record.updated_at = utc_now()
        else:
            db.add(ScamIdentifier(identifier_hash=identifier_hash, identifier_type=identifier_type, report_count=1))
    elif payload.identifier_type:
        raise HTTPException(status_code=422, detail="Identifier value is required when a type is selected")
    report = ScamReport(
        reporter_id=user.id,
        category=payload.category,
        description=payload.description,
        identifier_hash=identifier_hash,
        identifier_type=identifier_type,
        status="pending",
    )
    db.add(report)
    db.commit()
    return {"id": report.id, "status": "pending", "identifier_recorded": identifier_hash is not None}


@app.get("/api/v1/scam/reports/mine")
def my_scam_reports(user: CurrentUser, db: Database):
    reports = db.scalars(select(ScamReport).where(ScamReport.reporter_id == user.id).order_by(ScamReport.created_at.desc())).all()
    return {"items": [{"id": item.id, "category": item.category, "description": item.description, "identifier_type": item.identifier_type, "created_at": item.created_at, "status": item.status} for item in reports]}


@app.get("/api/v1/admin/scam/reports")
def admin_scam_reports(user: CurrentUser, db: Database, status: str = "pending"):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    reports = db.scalars(select(ScamReport).where(ScamReport.status == status).order_by(ScamReport.created_at.desc())).all()
    return {"items": [{"id": item.id, "category": item.category, "description": item.description, "identifier_type": item.identifier_type, "created_at": item.created_at, "status": item.status} for item in reports], "total": len(reports)}


@app.patch("/api/v1/admin/scam/reports/{report_id}")
def moderate_scam_report(report_id: str, payload: ScamReportDecision, user: CurrentUser, db: Database):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    report = db.get(ScamReport, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Scam report not found")
    report.status = payload.status
    db.commit()
    return {"id": report.id, "status": report.status}


@app.get("/api/v1/scam/identifier")
async def scam_identifier_risk(request: Request, db: Database, value: str = Query(min_length=3, max_length=255), identifier_type: str = Query(pattern="^(phone|upi|url)$")):
    await enforce_rate_limit("scam-identifier-ip", request.client.host if request.client else "unknown", 30, 3600)
    normalized = value.strip().lower()
    record = db.get(ScamIdentifier, digest(f"scam-identifier:{identifier_type}:{normalized}"))
    count = record.report_count if record else 0
    score = min(95, count * 20)
    level = "high" if score >= 60 else "medium" if score >= 20 else "low"
    return {"report_count": count, "score": score, "level": level, "advice": "Community reports are a signal, not proof. Verify through an official channel and never share an OTP or PIN."}


@app.get("/api/v1/scam/alerts")
def scam_alerts(db: Database):
    alerts = db.scalars(select(ScamAlert).where(ScamAlert.published.is_(True)).order_by(ScamAlert.created_at.desc()).limit(50)).all()
    return {"items": [{"id": item.id, "title": item.title, "body": item.body, "region": item.region, "created_at": item.created_at} for item in alerts]}


@app.post("/api/v1/admin/scam/alerts", status_code=201)
def publish_scam_alert(payload: ScamAlertInput, user: CurrentUser, db: Database):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    alert = ScamAlert(author_id=user.id, title=payload.title, body=payload.body, region=payload.region, published=True)
    db.add(alert)
    db.commit()
    return {"id": alert.id, "title": alert.title, "body": alert.body, "region": alert.region, "published": alert.published}


@app.post("/api/v1/public/scam/check")
async def scam_check(payload: ScamCheckInput, request: Request):
    await enforce_rate_limit("scam-ip", request.client.host if request.client else "unknown", 20, 3600)
    text = payload.text.lower()
    rules = {"urgent": 15, "otp": 25, "blocked": 18, "collect request": 22, "prize": 15, "fee": 15, "verify": 8, "click": 8, "kyc": 12, "deposit": 15, "guaranteed job": 20}
    flags = [term for term in rules if term in text]
    score = min(95, sum(rules[term] for term in flags))
    level = "high" if score >= 55 else "medium" if score >= 25 else "low"
    return {"score": score, "level": level, "flags": flags, "advice": "Never share your OTP or UPI PIN. Contact your bank through its official number; call 1930 in India to report financial cyber fraud."}


@app.post("/api/v1/public/scam/job-check")
async def job_scam_check(payload: JobCheckInput, request: Request):
    await enforce_rate_limit("scam-job-ip", request.client.host if request.client else "unknown", 20, 3600)
    text = payload.text.lower()
    rules = {
        "fee": 25,
        "deposit": 25,
        "registration charge": 25,
        "whatsapp only": 15,
        "pay to apply": 30,
        "guaranteed job": 20,
        "unrealistic pay": 15,
        "send otp": 25,
        "telegram": 10,
    }
    flags = [term for term in rules if term in text]
    score = min(95, sum(rules[term] for term in flags))
    level = "high" if score >= 55 else "medium" if score >= 25 else "low"
    return {
        "score": score,
        "level": level,
        "flags": flags,
        "advice": "Never pay a fee or deposit to get a job. Verify the employer through an official site or phone number; do not share OTPs or banking details.",
    }


def vendor_response(vendor: Vendor, db: Session, distance: float | None = None) -> dict:
    reviews = db.scalars(select(VendorReview).where(VendorReview.vendor_id == vendor.id)).all()
    rating = round(sum(review.stars for review in reviews) / len(reviews), 1) if reviews else None
    return {
        "id": vendor.id,
        "name": vendor.name,
        "category": vendor.category,
        "description": vendor.description,
        "phone": vendor.phone,
        "lat": vendor.lat,
        "lng": vendor.lng,
        "services": vendor.services,
        "price_min": vendor.price_min,
        "price_max": vendor.price_max,
        "area": vendor.area,
        "radius_km": vendor.radius_km,
        "hours": vendor.hours,
        "languages": vendor.languages,
        "whatsapp": vendor.whatsapp,
        "social_links": vendor.social_links,
        "is_open": vendor.is_open,
        "verified_level": vendor.verified_level,
        "verification_status": vendor.verification_status,
        "rating": rating,
        "review_count": len(reviews),
        "distance_km": distance,
    }


@app.post("/api/v1/vendors", status_code=201)
def create_vendor(payload: VendorInput, user: CurrentUser, db: Database):
    if user.role not in {"vendor", "shop_owner", "admin"}:
        raise HTTPException(status_code=403, detail="Only vendors or shop owners can publish a profile")
    vendor = Vendor(
        owner_id=user.id,
        name=payload.name,
        category=payload.category,
        description=payload.description,
        phone=payload.phone,
        lat=payload.lat,
        lng=payload.lng,
        services=payload.services,
        price_min=payload.price_min,
        price_max=payload.price_max,
        area=payload.area,
        radius_km=payload.radius_km,
        hours=payload.hours,
        languages=payload.languages,
        whatsapp=payload.whatsapp,
        social_links=payload.social_links,
        is_open=payload.is_open,
    )
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    return vendor_response(vendor, db)


@app.get("/api/v1/vendors")
def search_vendors(db: Database, q: str = "", category: str = "", lat: float | None = Query(default=None, ge=-90, le=90), lng: float | None = Query(default=None, ge=-180, le=180), radius_km: float | None = Query(default=None, gt=0, le=500), verified_only: bool = False, open_now: bool = False, sort: str = Query(default="name", pattern="^(name|rating|distance)$")):
    if (lat is None) != (lng is None):
        raise HTTPException(status_code=422, detail="Both latitude and longitude are required")
    query = select(Vendor)
    if q:
        query = query.where(Vendor.name.ilike(f"%{q}%") | Vendor.description.ilike(f"%{q}%") | Vendor.category.ilike(f"%{q}%"))
    if category:
        query = query.where(Vendor.category == category)
    if verified_only:
        query = query.where(Vendor.verified_level == "admin_verified")
    if open_now:
        query = query.where(Vendor.is_open.is_(True))
    items = db.scalars(query).all()
    distances = {}
    if lat is not None and lng is not None:
        distances = {item.id: distance_km(lat, lng, item.lat, item.lng) if item.lat is not None and item.lng is not None else None for item in items}
        if radius_km is not None:
            items = [item for item in items if distances[item.id] is not None and distances[item.id] <= radius_km]
    responses = [vendor_response(item, db, distances.get(item.id)) for item in items]
    if sort == "rating":
        responses.sort(key=lambda item: item["rating"] if item["rating"] is not None else -1, reverse=True)
    elif sort == "distance":
        responses.sort(key=lambda item: item["distance_km"] if item["distance_km"] is not None else float("inf"))
    else:
        responses.sort(key=lambda item: item["name"].lower())
    return {"items": responses, "total": len(responses)}


@app.get("/api/v1/vendors/{vendor_id}")
def vendor_detail(vendor_id: str, db: Database):
    vendor = db.get(Vendor, vendor_id)
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    return vendor_response(vendor, db)


@app.patch("/api/v1/vendors/{vendor_id}")
def update_vendor(vendor_id: str, payload: VendorUpdate, user: CurrentUser, db: Database):
    vendor = db.get(Vendor, vendor_id)
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    if vendor.owner_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="You do not own this vendor profile")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(vendor, key, value)
    db.commit()
    db.refresh(vendor)
    return vendor_response(vendor, db)


@app.post("/api/v1/vendors/{vendor_id}/favourite")
def favourite_vendor(vendor_id: str, user: CurrentUser, db: Database):
    if not db.get(Vendor, vendor_id):
        raise HTTPException(status_code=404, detail="Vendor not found")
    favourite = db.scalar(select(VendorFavourite).where(VendorFavourite.vendor_id == vendor_id, VendorFavourite.user_id == user.id))
    if favourite:
        db.delete(favourite)
        db.commit()
        return {"favourited": False}
    db.add(VendorFavourite(vendor_id=vendor_id, user_id=user.id))
    db.commit()
    return {"favourited": True}


@app.post("/api/v1/vendors/{vendor_id}/lead", status_code=201)
def vendor_lead(vendor_id: str, payload: VendorLeadInput, user: CurrentUser, db: Database):
    if not db.get(Vendor, vendor_id):
        raise HTTPException(status_code=404, detail="Vendor not found")
    lead = VendorLead(vendor_id=vendor_id, user_id=user.id, lead_type=payload.lead_type)
    db.add(lead)
    db.commit()
    return {"ok": True, "lead_type": payload.lead_type}


@app.post("/api/v1/vendors/{vendor_id}/verify-request", status_code=201)
def request_vendor_verification(vendor_id: str, payload: VendorVerificationInput, user: CurrentUser, db: Database):
    vendor = db.get(Vendor, vendor_id)
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    if vendor.owner_id != user.id:
        raise HTTPException(status_code=403, detail="You do not own this vendor profile")
    request = VendorVerification(vendor_id=vendor.id, requester_id=user.id, proof_ref=payload.proof_ref)
    db.add(request)
    vendor.verification_status = "pending"
    db.commit()
    return {"id": request.id, "status": request.status}


@app.patch("/api/v1/admin/vendors/{vendor_id}/verify")
def verify_vendor(vendor_id: str, user: CurrentUser, db: Database):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    vendor = db.get(Vendor, vendor_id)
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    vendor.verified_level = "admin_verified"
    vendor.verification_status = "approved"
    request = db.scalar(select(VendorVerification).where(VendorVerification.vendor_id == vendor.id, VendorVerification.status == "pending").order_by(VendorVerification.created_at.desc()))
    if request:
        request.status = "approved"
    db.commit()
    return vendor_response(vendor, db)


@app.get("/api/v1/vendors/mine/dashboard")
def vendor_dashboard(user: CurrentUser, db: Database):
    vendors = db.scalars(select(Vendor).where(Vendor.owner_id == user.id)).all()
    items = []
    for vendor in vendors:
        lead_count = db.scalar(select(func.count()).select_from(VendorLead).where(VendorLead.vendor_id == vendor.id)) or 0
        favourite_count = db.scalar(select(func.count()).select_from(VendorFavourite).where(VendorFavourite.vendor_id == vendor.id)) or 0
        review_count = db.scalar(select(func.count()).select_from(VendorReview).where(VendorReview.vendor_id == vendor.id)) or 0
        items.append({**vendor_response(vendor, db), "lead_count": lead_count, "favourite_count": favourite_count, "review_count": review_count})
    return {"items": items, "total": len(items)}


@app.post("/api/v1/vendors/{vendor_id}/reviews", status_code=201)
def review_vendor(vendor_id: str, payload: VendorReviewInput, user: CurrentUser, db: Database):
    if not db.get(Vendor, vendor_id):
        raise HTTPException(status_code=404, detail="Vendor not found")
    review = VendorReview(vendor_id=vendor_id, reviewer_id=user.id, stars=payload.stars, comment=payload.comment)
    db.add(review)
    db.commit()
    db.refresh(review)
    return {"id": review.id, "stars": review.stars}


@app.post("/api/v1/cashflow/transactions", status_code=201)
def create_cashflow_transaction(payload: TransactionInput, user: CurrentUser, db: Database):
    transaction = Transaction(owner_id=user.id, type=payload.type, amount=payload.amount, category=payload.category, mode=payload.mode, note=payload.note, occurred_on=payload.occurred_on or utc_now())
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return {"id": transaction.id, "type": transaction.type, "amount": transaction.amount, "category": transaction.category}


@app.get("/api/v1/cashflow/transactions")
def cashflow_transactions(user: CurrentUser, db: Database):
    items = db.scalars(select(Transaction).where(Transaction.owner_id == user.id).order_by(Transaction.occurred_on.desc())).all()
    income = sum(item.amount for item in items if item.type == "income")
    expense = sum(item.amount for item in items if item.type == "expense")
    return {"items": [{"id": item.id, "type": item.type, "amount": item.amount, "category": item.category, "mode": item.mode, "occurred_on": item.occurred_on} for item in items], "income": income, "expense": expense, "balance": income - expense}


@app.post("/api/v1/cashflow/accounts", status_code=201)
def create_cashflow_account(payload: AccountInput, user: CurrentUser, db: Database):
    account = Account(owner_id=user.id, name=payload.name, type=payload.type, opening_balance=payload.opening_balance)
    db.add(account)
    db.commit()
    db.refresh(account)
    return {"id": account.id, "name": account.name, "type": account.type, "opening_balance": account.opening_balance}


@app.get("/api/v1/cashflow/accounts")
def cashflow_accounts(user: CurrentUser, db: Database):
    items = db.scalars(select(Account).where(Account.owner_id == user.id)).all()
    return {"items": [{"id": item.id, "name": item.name, "type": item.type, "opening_balance": item.opening_balance} for item in items], "total": len(items)}


@app.post("/api/v1/cashflow/recurring", status_code=201)
def create_recurring_item(payload: RecurringInput, user: CurrentUser, db: Database):
    item = RecurringItem(
        owner_id=user.id,
        name=payload.name,
        type=payload.type,
        amount=payload.amount,
        category=payload.category,
        next_due=payload.next_due,
        frequency_days=payload.frequency_days,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "name": item.name, "type": item.type, "amount": item.amount, "category": item.category, "next_due": item.next_due, "frequency_days": item.frequency_days}


@app.get("/api/v1/cashflow/recurring")
def recurring_items(user: CurrentUser, db: Database):
    items = db.scalars(select(RecurringItem).where(RecurringItem.owner_id == user.id, RecurringItem.active.is_(True)).order_by(RecurringItem.next_due)).all()
    return {"items": [{"id": item.id, "name": item.name, "type": item.type, "amount": item.amount, "category": item.category, "next_due": item.next_due, "frequency_days": item.frequency_days} for item in items], "total": len(items)}


def cashflow_forecast(user: User, db: Session, days: int) -> dict:
    now = utc_now()
    horizon = now + timedelta(days=days)
    accounts = db.scalars(select(Account).where(Account.owner_id == user.id)).all()
    transactions = db.scalars(select(Transaction).where(Transaction.owner_id == user.id).order_by(Transaction.occurred_on)).all()
    opening_balance = sum(account.opening_balance for account in accounts) + sum(item.amount if item.type == "income" else -item.amount for item in transactions)
    cutoff = now - timedelta(days=30)
    recent = [
        item
        for item in transactions
        if (item.occurred_on.replace(tzinfo=UTC) if item.occurred_on.tzinfo is None else item.occurred_on) >= cutoff
    ]
    avg_income = sum(item.amount for item in recent if item.type == "income") / 30
    avg_expense = sum(item.amount for item in recent if item.type == "expense") / 30

    recurring = db.scalars(select(RecurringItem).where(RecurringItem.owner_id == user.id, RecurringItem.active.is_(True))).all()
    recurring_by_date: dict[str, float] = {}
    for item in recurring:
        due = item.next_due.replace(tzinfo=UTC) if item.next_due.tzinfo is None else item.next_due
        while due <= horizon:
            if due >= now:
                recurring_by_date[due.date().isoformat()] = recurring_by_date.get(due.date().isoformat(), 0) + (item.amount if item.type == "income" else -item.amount)
            due += timedelta(days=item.frequency_days)

    invoices = db.scalars(select(Invoice).where(Invoice.owner_id == user.id, Invoice.status != "paid", Invoice.due_date >= now, Invoice.due_date <= horizon)).all()
    invoice_by_date: dict[str, float] = {}
    for invoice in invoices:
        due = invoice.due_date.replace(tzinfo=UTC) if invoice.due_date.tzinfo is None else invoice.due_date
        invoice_by_date[due.date().isoformat()] = invoice_by_date.get(due.date().isoformat(), 0) + invoice.total

    balance = opening_balance
    daily = []
    gap_days = []
    for offset in range(days):
        day = (now + timedelta(days=offset)).date()
        day_key = day.isoformat()
        recurring_net = recurring_by_date.get(day_key, 0)
        income = avg_income + invoice_by_date.get(day_key, 0) + max(0, recurring_net)
        expense = avg_expense
        if recurring_net < 0:
            expense += abs(recurring_net)
        balance += income - expense
        if balance < 0:
            gap_days.append(day_key)
        daily.append({"date": day_key, "income": round(income, 2), "expense": round(expense, 2), "balance": round(balance, 2)})
    snapshot = ForecastSnapshot(owner_id=user.id, days=days, opening_balance=opening_balance, projected_balance=balance, gap_days=gap_days)
    db.add(snapshot)
    db.commit()
    return {
        "days": days,
        "opening_balance": round(opening_balance, 2),
        "projected_balance": round(balance, 2),
        "avg_daily_income": round(avg_income, 2),
        "avg_daily_expense": round(avg_expense, 2),
        "gap_days": gap_days,
        "daily": daily,
        "assumptions": ["Uses the last 30 days of transactions for average daily income and expense.", "Recurring items and unpaid invoice due dates are added on their due dates.", "No confidence band is applied; this is a deterministic planning estimate."],
    }


@app.get("/api/v1/cashflow/forecast")
def cashflow_forecast_endpoint(user: CurrentUser, db: Database, days: int = Query(default=30)):
    if days not in {30, 60, 90}:
        raise HTTPException(status_code=422, detail="Forecast days must be 30, 60, or 90")
    return cashflow_forecast(user, db, days)


@app.get("/api/v1/cashflow/gaps")
def cashflow_gaps(user: CurrentUser, db: Database):
    forecast = cashflow_forecast(user, db, 30)
    return {"gap_days": forecast["gap_days"], "projected_balance": forecast["projected_balance"], "total": len(forecast["gap_days"])}


@app.get("/api/v1/cashflow/advice")
def cashflow_advice(user: CurrentUser, db: Database):
    forecast = cashflow_forecast(user, db, 30)
    if not forecast["gap_days"]:
        return {"advice": "No cash gap is projected in the next 30 days. Keep monitoring upcoming bills and overdue invoices.", "gap_days": []}
    due_invoices = db.scalars(select(Invoice).where(Invoice.owner_id == user.id, Invoice.status != "paid", Invoice.due_date >= utc_now())).all()
    overdue = sum(invoice.total for invoice in due_invoices if invoice.due_date < utc_now())
    return {
        "advice": f"A cash gap is projected on {forecast['gap_days'][0]}. Collect due invoices or defer a supplier payment before that date.",
        "gap_days": forecast["gap_days"],
        "due_invoice_total": round(sum(invoice.total for invoice in due_invoices), 2),
        "overdue_invoice_total": round(overdue, 2),
    }


@app.get("/api/v1/cashflow/summary")
def cashflow_summary(user: CurrentUser, db: Database):
    transactions = db.scalars(select(Transaction).where(Transaction.owner_id == user.id)).all()
    income = sum(item.amount for item in transactions if item.type == "income")
    expense = sum(item.amount for item in transactions if item.type == "expense")
    recurring = db.scalars(select(RecurringItem).where(RecurringItem.owner_id == user.id, RecurringItem.active.is_(True))).all()
    return {
        "income": round(income, 2),
        "expense": round(expense, 2),
        "balance": round(income - expense, 2),
        "recurring_count": len(recurring),
        "transaction_count": len(transactions),
    }


@app.post("/api/v1/invoices/clients", status_code=201)
def create_invoice_client(payload: InvoiceClientInput, user: CurrentUser, db: Database):
    client = InvoiceClient(owner_id=user.id, name=payload.name, phone=payload.phone, email=payload.email, address=payload.address, gstin=payload.gstin)
    db.add(client)
    db.commit()
    db.refresh(client)
    return {"id": client.id, "name": client.name}


@app.get("/api/v1/invoices/clients")
def invoice_clients(user: CurrentUser, db: Database):
    items = db.scalars(select(InvoiceClient).where(InvoiceClient.owner_id == user.id)).all()
    return {"items": [{"id": item.id, "name": item.name, "phone": item.phone, "email": item.email, "address": item.address, "gstin": item.gstin} for item in items], "total": len(items)}


def invoice_response(invoice: Invoice, db: Session) -> dict:
    client = db.get(InvoiceClient, invoice.client_id)
    items = db.scalars(select(InvoiceItem).where(InvoiceItem.invoice_id == invoice.id).order_by(InvoiceItem.id)).all()
    paid_amount = db.scalar(select(func.coalesce(func.sum(InvoicePayment.amount), 0)).where(InvoicePayment.invoice_id == invoice.id)) or 0
    amount_due = 0 if invoice.status in {"paid", "cancelled"} else max(0, invoice.total - paid_amount)
    return {
        "id": invoice.id,
        "number": invoice.number,
        "subtotal": invoice.subtotal,
        "tax": invoice.tax,
        "discount": invoice.discount,
        "total": invoice.total,
        "paid_amount": round(paid_amount, 2),
        "amount_due": round(amount_due, 2),
        "status": invoice.status,
        "due_date": invoice.due_date,
        "notes": invoice.notes,
        "public_token": invoice.public_token,
        "client": {"id": client.id, "name": client.name, "phone": client.phone, "email": client.email, "address": client.address, "gstin": client.gstin} if client else None,
        "items": [{"id": item.id, "description": item.description, "quantity": item.quantity, "unit": item.unit, "unit_price": item.unit_price, "line_total": item.line_total} for item in items],
    }


@app.post("/api/v1/invoices", status_code=201)
def create_invoice(payload: InvoiceInput, user: CurrentUser, db: Database):
    client = db.get(InvoiceClient, payload.client_id)
    if not client or client.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Client not found")
    subtotal = sum(item.quantity * item.unit_price for item in payload.items) if payload.items else payload.subtotal
    total = subtotal - payload.discount + payload.tax
    invoice = Invoice(owner_id=user.id, client_id=client.id, number=payload.number, due_date=payload.due_date, subtotal=subtotal, tax=payload.tax, discount=payload.discount, total=total, notes=payload.notes)
    db.add(invoice)
    db.flush()
    for item in payload.items:
        db.add(InvoiceItem(invoice_id=invoice.id, description=item.description, quantity=item.quantity, unit=item.unit, unit_price=item.unit_price, line_total=item.quantity * item.unit_price))
    db.commit()
    db.refresh(invoice)
    return invoice_response(invoice, db)


@app.get("/api/v1/invoices")
def invoices(user: CurrentUser, db: Database):
    items = db.scalars(select(Invoice).where(Invoice.owner_id == user.id).order_by(Invoice.due_date)).all()
    return {"items": [invoice_response(item, db) for item in items], "total": len(items)}


@app.get("/api/v1/invoices/{invoice_id}")
def invoice_detail(invoice_id: str, user: CurrentUser, db: Database):
    invoice = db.get(Invoice, invoice_id)
    if not invoice or invoice.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return invoice_response(invoice, db)


@app.patch("/api/v1/invoices/{invoice_id}/status")
def update_invoice_status(invoice_id: str, payload: InvoiceStatusInput, user: CurrentUser, db: Database):
    invoice = db.get(Invoice, invoice_id)
    if not invoice or invoice.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Invoice not found")
    validate_status_transition(invoice.status, payload.status, INVOICE_STATUS_TRANSITIONS, "invoice")
    invoice.status = payload.status
    db.commit()
    return invoice_response(invoice, db)


@app.post("/api/v1/invoices/{invoice_id}/reminders", status_code=201)
def create_invoice_reminder(invoice_id: str, payload: InvoiceReminderInput, user: CurrentUser, db: Database):
    invoice = db.get(Invoice, invoice_id)
    if not invoice or invoice.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if invoice.status not in {"sent", "viewed", "partially_paid", "overdue"}:
        raise HTTPException(status_code=409, detail="Reminders are available for active invoices only")
    reminder = InvoiceReminder(invoice_id=invoice.id, scheduled_at=payload.scheduled_at, tone=payload.tone, message=payload.message)
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    return {"id": reminder.id, "scheduled_at": reminder.scheduled_at, "tone": reminder.tone, "message": reminder.message, "status": reminder.status}


@app.get("/api/v1/invoices/{invoice_id}/reminders")
def invoice_reminders(invoice_id: str, user: CurrentUser, db: Database):
    invoice = db.get(Invoice, invoice_id)
    if not invoice or invoice.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Invoice not found")
    reminders = db.scalars(select(InvoiceReminder).where(InvoiceReminder.invoice_id == invoice.id).order_by(InvoiceReminder.scheduled_at)).all()
    return {"items": [{"id": item.id, "scheduled_at": item.scheduled_at, "tone": item.tone, "message": item.message, "status": item.status, "sent_at": item.sent_at} for item in reminders], "total": len(reminders)}


@app.get("/api/v1/invoices/aging/summary")
def invoice_aging(user: CurrentUser, db: Database):
    invoices = db.scalars(select(Invoice).where(Invoice.owner_id == user.id, Invoice.status.not_in({"paid", "cancelled"}))).all()
    now = utc_now()
    buckets = {"0-7": 0.0, "8-30": 0.0, "30+": 0.0}
    for invoice in invoices:
        due = invoice.due_date.replace(tzinfo=UTC) if invoice.due_date.tzinfo is None else invoice.due_date
        days = (now - due).days
        if days <= 7:
            buckets["0-7"] += invoice.total
        elif days <= 30:
            buckets["8-30"] += invoice.total
        else:
            buckets["30+"] += invoice.total
    return {"items": [{"bucket": key, "total": round(value, 2)} for key, value in buckets.items()], "total": round(sum(buckets.values()), 2)}


@app.get("/api/v1/public/invoices/{public_token}")
def public_invoice(public_token: str, db: Database):
    invoice = db.scalar(select(Invoice).where(Invoice.public_token == public_token))
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return invoice_response(invoice, db)


@app.post("/api/v1/invoices/{invoice_id}/payments")
def pay_invoice(invoice_id: str, amount: float, user: CurrentUser, db: Database):
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id, Invoice.owner_id == user.id).with_for_update())
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if invoice.status not in {"sent", "viewed", "partially_paid", "overdue"}:
        raise HTTPException(status_code=409, detail="Only active invoices can receive payments")
    if not math.isfinite(amount) or amount <= 0:
        raise HTTPException(status_code=422, detail="Payment amount must be positive")
    paid_amount = db.scalar(select(func.coalesce(func.sum(InvoicePayment.amount), 0)).where(InvoicePayment.invoice_id == invoice.id)) or 0
    amount_due = round(invoice.total - paid_amount, 2)
    if amount > amount_due + 1e-8:
        raise HTTPException(status_code=409, detail="Payment exceeds the invoice balance")
    payment = InvoicePayment(invoice_id=invoice.id, amount=amount, mode="mock", is_mock=True)
    invoice.status = "paid" if amount >= amount_due - 1e-8 else "partially_paid"
    db.add(payment)
    transaction = Transaction(owner_id=user.id, type="income", amount=amount, category="invoice", mode="mock", note=f"Mock payment for invoice {invoice.number}")
    db.add(transaction)
    db.commit()
    return {"ok": True, "mock": True, "invoice_status": invoice.status, "amount_due": round(max(0, amount_due - amount), 2)}


def price_response(listing: PriceListing, item: CatalogItem, distance: float | None = None) -> dict:
    stale = (utc_now() - listing.observed_at.replace(tzinfo=UTC) if listing.observed_at.tzinfo is None else utc_now() - listing.observed_at).total_seconds() > 7 * 86400
    return {
        "id": listing.id,
        "item_id": item.id,
        "item": item.name,
        "seller": listing.seller_name,
        "pack_size": listing.pack_size,
        "pack_unit": listing.pack_unit,
        "price": listing.price,
        "unit_price": listing.unit_price,
        "observed_at": listing.observed_at,
        "stale": stale,
        "source": listing.source,
        "is_community": listing.is_community,
        "is_verified": listing.is_verified,
        "distance_km": distance,
    }


def save_price(payload: PriceInput, user: User, db: Session, community: bool = False) -> dict:
    item = db.scalar(select(CatalogItem).where(CatalogItem.name == payload.item_name))
    if not item:
        item = CatalogItem(name=payload.item_name, category="Essentials", base_unit=payload.pack_unit)
        db.add(item)
        db.flush()
    factors = {"kg": 1.0, "g": 0.001, "l": 1.0, "ml": 0.001, "piece": 1.0}
    pack_factor = factors.get(payload.pack_unit.lower(), 1.0)
    unit_price = payload.price / (payload.pack_size * pack_factor) if pack_factor else payload.price
    listing = PriceListing(
        item_id=item.id,
        owner_id=user.id,
        seller_name=payload.seller_name,
        pack_size=payload.pack_size,
        pack_unit=payload.pack_unit,
        price=payload.price,
        unit_price=unit_price,
        lat=payload.lat,
        lng=payload.lng,
        source="community" if community else "shop",
        is_community=community,
        is_verified=user.is_verified,
    )
    db.add(listing)
    db.commit()
    db.refresh(listing)
    return price_response(listing, item)


@app.post("/api/v1/prices", status_code=201)
def publish_price(payload: PriceInput, user: CurrentUser, db: Database):
    if user.role not in {"shop_owner", "vendor", "customer"}:
        raise HTTPException(status_code=403, detail="This role cannot publish prices")
    return save_price(payload, user, db)


@app.post("/api/v1/prices/community", status_code=201)
def publish_community_price(payload: PriceInput, user: CurrentUser, db: Database):
    return save_price(payload, user, db, community=True)


@app.get("/api/v1/prices/search")
def search_prices(db: Database, q: str = "", sort: str = "unit_price", lat: float | None = Query(default=None, ge=-90, le=90), lng: float | None = Query(default=None, ge=-180, le=180), radius_km: float | None = Query(default=None, gt=0, le=500)):
    if (lat is None) != (lng is None):
        raise HTTPException(status_code=422, detail="Both latitude and longitude are required")
    query = select(PriceListing, CatalogItem).join(CatalogItem, CatalogItem.id == PriceListing.item_id)
    if q:
        query = query.where(CatalogItem.name.ilike(f"%{q}%"))
    rows = db.execute(query).all()
    items = []
    for listing, item in rows:
        distance = distance_km(lat, lng, listing.lat, listing.lng) if lat is not None and lng is not None and listing.lat is not None and listing.lng is not None else None
        if radius_km is not None and (distance is None or distance > radius_km):
            continue
        items.append(price_response(listing, item, distance))
    if sort == "unit_price":
        items.sort(key=lambda item: item["unit_price"])
    elif sort == "latest":
        items.sort(key=lambda item: item["observed_at"], reverse=True)
    return {"items": items, "total": len(items)}


@app.get("/api/v1/prices/items/{item_id}/history")
def price_history(item_id: str, db: Database):
    item = db.get(CatalogItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Catalogue item not found")
    listings = db.scalars(select(PriceListing).where(PriceListing.item_id == item.id).order_by(PriceListing.observed_at.desc())).all()
    return {"items": [price_response(listing, item) for listing in listings], "total": len(listings)}


@app.post("/api/v1/prices/basket/compare")
def compare_basket(payload: BasketCompareInput, db: Database):
    cheapest = []
    split_total = 0.0
    seller_totals: dict[str, float] = {}
    seller_coverage: dict[str, set[str]] = {}
    for requested in payload.items:
        item = db.scalar(select(CatalogItem).where(CatalogItem.name == requested.item_name))
        if not item:
            raise HTTPException(status_code=404, detail=f"Catalogue item not found: {requested.item_name}")
        listings = db.scalars(select(PriceListing).where(PriceListing.item_id == item.id).order_by(PriceListing.unit_price)).all()
        if not listings:
            raise HTTPException(status_code=404, detail=f"No price listings for: {requested.item_name}")
        lowest = listings[0]
        line_total = lowest.unit_price * requested.quantity
        split_total += line_total
        cheapest.append({"item": item.name, "quantity": requested.quantity, "seller": lowest.seller_name, "unit_price": lowest.unit_price, "line_total": round(line_total, 2)})
        seller_prices: dict[str, float] = {}
        for listing in listings:
            seller_prices[listing.seller_name] = min(seller_prices.get(listing.seller_name, float("inf")), listing.unit_price)
        for seller, unit_price in seller_prices.items():
            seller_totals[seller] = seller_totals.get(seller, 0.0) + unit_price * requested.quantity
            seller_coverage.setdefault(seller, set()).add(item.name)
    complete_sellers = [(seller, total) for seller, total in seller_totals.items() if seller_coverage[seller] == {item["item"] for item in cheapest}]
    single_shop = min(complete_sellers, key=lambda entry: entry[1]) if complete_sellers else ("", 0.0)
    return {
        "cheapest": cheapest,
        "split_shop_total": round(split_total, 2),
        "single_shop": {"seller": single_shop[0], "total": round(single_shop[1], 2)},
        "saving_by_split": round(max(0.0, single_shop[1] - split_total), 2),
    }


@app.post("/api/v1/groups", status_code=201)
def create_coop_group(payload: CoopGroupInput, user: CurrentUser, db: Database):
    code = secrets.token_hex(3).upper()
    group = CoopGroup(name=payload.name, area=payload.area, join_code=code, organiser_id=user.id)
    db.add(group)
    db.flush()
    db.add(CoopMembership(group_id=group.id, user_id=user.id, role="organiser"))
    db.commit()
    return {"id": group.id, "name": group.name, "join_code": group.join_code}


@app.get("/api/v1/groups")
def list_coop_groups(user: CurrentUser, db: Database):
    groups = db.scalars(select(CoopGroup).join(CoopMembership, CoopMembership.group_id == CoopGroup.id).where(CoopMembership.user_id == user.id).order_by(CoopGroup.name)).all()
    return {"items": [{"id": group.id, "name": group.name, "area": group.area, "join_code": group.join_code} for group in groups], "total": len(groups)}


@app.post("/api/v1/groups/join")
def join_coop_group(payload: CoopJoinInput, user: CurrentUser, db: Database):
    group = db.scalar(select(CoopGroup).where(CoopGroup.join_code == payload.join_code.upper()))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if db.scalar(select(CoopMembership).where(CoopMembership.group_id == group.id, CoopMembership.user_id == user.id)):
        raise HTTPException(status_code=409, detail="Already a member")
    db.add(CoopMembership(group_id=group.id, user_id=user.id, role="member"))
    db.commit()
    return {"id": group.id, "name": group.name}


@app.post("/api/v1/groups/{group_id}/orders", status_code=201)
def create_group_order(group_id: str, payload: GroupOrderInput, user: CurrentUser, db: Database):
    membership = db.scalar(select(CoopMembership).where(CoopMembership.group_id == group_id, CoopMembership.user_id == user.id, CoopMembership.role == "organiser"))
    if not membership:
        raise HTTPException(status_code=403, detail="Only the group organiser can create an order")
    order = GroupOrder(
        group_id=group_id,
        title=payload.title,
        min_total_qty=payload.min_total_qty,
        cutoff_at=payload.cutoff_at,
        delivery_fee=payload.delivery_fee,
        delivery_date=payload.delivery_date,
        delivery_location=payload.delivery_location,
        supplier_name=payload.supplier_name,
        refund_terms=payload.refund_terms,
    )
    db.add(order)
    db.flush()
    for tier in payload.tiers:
        db.add(GroupOrderTier(order_id=order.id, min_qty=tier.min_qty, unit_price=tier.unit_price))
    db.commit()
    db.refresh(order)
    return {"id": order.id, "title": order.title, "status": order.status}


@app.post("/api/v1/group-orders/{order_id}/items", status_code=201)
def add_group_order_item(order_id: str, payload: GroupOrderItemInput, user: CurrentUser, db: Database):
    order = db.get(GroupOrder, order_id)
    if not order or order.status != "open":
        raise HTTPException(status_code=404, detail="Order is unavailable")
    membership = db.scalar(select(CoopMembership).where(CoopMembership.group_id == order.group_id, CoopMembership.user_id == user.id))
    if not membership:
        raise HTTPException(status_code=403, detail="Join the cooperative group first")
    item = GroupOrderItem(order_id=order.id, member_id=user.id, item_name=payload.item_name, quantity=payload.quantity, unit_price=payload.unit_price)
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "quantity": item.quantity, "unit_price": item.unit_price, "order_status": order.status}


def group_order_tier(db: Session, order_id: str, total_qty: float) -> float | None:
    tiers = db.scalars(select(GroupOrderTier).where(GroupOrderTier.order_id == order_id, GroupOrderTier.min_qty <= total_qty).order_by(GroupOrderTier.min_qty.desc())).all()
    return tiers[0].unit_price if tiers else None


@app.get("/api/v1/group-orders/{order_id}")
def group_order_detail(order_id: str, user: CurrentUser, db: Database):
    order = db.get(GroupOrder, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Group order not found")
    membership = db.scalar(select(CoopMembership).where(CoopMembership.group_id == order.group_id, CoopMembership.user_id == user.id))
    if not membership:
        raise HTTPException(status_code=403, detail="Join the cooperative group first")
    items = db.scalars(select(GroupOrderItem).where(GroupOrderItem.order_id == order.id)).all()
    tiers = db.scalars(select(GroupOrderTier).where(GroupOrderTier.order_id == order.id).order_by(GroupOrderTier.min_qty)).all()
    return {
        "id": order.id,
        "title": order.title,
        "status": order.status,
        "min_total_qty": order.min_total_qty,
        "cutoff_at": order.cutoff_at,
        "delivery_fee": order.delivery_fee,
        "delivery_date": order.delivery_date,
        "delivery_location": order.delivery_location,
        "supplier_name": order.supplier_name,
        "refund_terms": order.refund_terms,
        "can_manage": membership.role == "organiser",
        "tiers": [{"min_qty": tier.min_qty, "unit_price": tier.unit_price} for tier in tiers],
        "items": [{"id": item.id, "member_id": item.member_id, "item_name": item.item_name, "quantity": item.quantity, "unit_price": item.unit_price} for item in items],
    }


@app.get("/api/v1/group-orders/{order_id}/summary")
def group_order_summary(order_id: str, user: CurrentUser, db: Database):
    order = db.get(GroupOrder, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Group order not found")
    membership = db.scalar(select(CoopMembership).where(CoopMembership.group_id == order.group_id, CoopMembership.user_id == user.id))
    if not membership:
        raise HTTPException(status_code=403, detail="Join the cooperative group first")
    items = db.scalars(select(GroupOrderItem).where(GroupOrderItem.order_id == order.id)).all()
    total_qty = sum(item.quantity for item in items)
    effective_price = group_order_tier(db, order.id, total_qty)
    member_totals: dict[str, float] = {}
    for item in items:
        unit_price = effective_price if effective_price is not None else item.unit_price
        member_totals[item.member_id] = member_totals.get(item.member_id, 0.0) + item.quantity * unit_price
    member_count = len(member_totals) or 1
    delivery_share = order.delivery_fee / member_count
    members = [
        {"member_id": member_id, "items_total": round(total, 2), "delivery_share": round(delivery_share, 2), "payable": round(total + delivery_share, 2)}
        for member_id, total in member_totals.items()
    ]
    return {
        "status": order.status,
        "total_quantity": round(total_qty, 2),
        "min_total_qty": order.min_total_qty,
        "progress": round(min(100.0, total_qty / order.min_total_qty * 100), 2),
        "effective_unit_price": effective_price,
        "delivery_fee": order.delivery_fee,
        "members": members,
        "total": round(sum(member["payable"] for member in members), 2),
    }


@app.patch("/api/v1/group-orders/{order_id}/status")
def update_group_order_status(order_id: str, payload: GroupStatusInput, user: CurrentUser, db: Database):
    order = db.get(GroupOrder, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Group order not found")
    membership = db.scalar(select(CoopMembership).where(CoopMembership.group_id == order.group_id, CoopMembership.user_id == user.id, CoopMembership.role == "organiser"))
    if not membership:
        raise HTTPException(status_code=403, detail="Only the group organiser can update status")
    validate_status_transition(order.status, payload.status, GROUP_ORDER_STATUS_TRANSITIONS, "group order")
    total_qty = db.scalar(select(func.coalesce(func.sum(GroupOrderItem.quantity), 0)).where(GroupOrderItem.order_id == order.id)) or 0
    if payload.status == "confirmed" and total_qty < order.min_total_qty:
        raise HTTPException(status_code=409, detail="Minimum total quantity has not been reached")
    if payload.status == "cancelled" and total_qty >= order.min_total_qty:
        raise HTTPException(status_code=409, detail="The minimum quantity was reached; confirm the order instead")
    order.status = payload.status
    db.commit()
    return {"id": order.id, "status": order.status}


@app.post("/api/v1/group-orders/{order_id}/payments/mock", status_code=201)
def group_order_mock_payment(order_id: str, payload: GroupPaymentInput, user: CurrentUser, db: Database):
    order = db.get(GroupOrder, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Group order not found")
    membership = db.scalar(select(CoopMembership).where(CoopMembership.group_id == order.group_id, CoopMembership.user_id == user.id))
    if not membership:
        raise HTTPException(status_code=403, detail="Join the cooperative group first")
    if order.status not in {"confirmed", "ordered"}:
        raise HTTPException(status_code=409, detail="Payments are available after the order is confirmed")
    payment = GroupOrderPayment(order_id=order.id, member_id=user.id, amount=payload.amount, mode="mock")
    db.add(payment)
    db.commit()
    return {"ok": True, "mock": True, "amount": payload.amount}


@app.put("/api/v1/jobs/profile")
def save_seeker_profile(payload: SeekerProfileInput, user: CurrentUser, db: Database):
    if user.role != "job_seeker":
        raise HTTPException(status_code=403, detail="Switch to job-seeker role first")
    profile = db.scalar(select(SeekerProfile).where(SeekerProfile.user_id == user.id))
    if profile:
        profile.skills = payload.skills
        profile.languages = payload.languages
        profile.lat = payload.lat
        profile.lng = payload.lng
        profile.education = payload.education
        profile.availability = payload.availability
        profile.expected_wage = payload.expected_wage
        profile.radius_km = payload.radius_km
    else:
        profile = SeekerProfile(
            user_id=user.id,
            skills=payload.skills,
            languages=payload.languages,
            lat=payload.lat,
            lng=payload.lng,
            education=payload.education,
            availability=payload.availability,
            expected_wage=payload.expected_wage,
            radius_km=payload.radius_km,
        )
        db.add(profile)
    db.commit()
    return {"id": profile.id, "skills": profile.skills}


@app.post("/api/v1/jobs", status_code=201)
def create_job(payload: JobPostInput, user: CurrentUser, db: Database):
    if user.role not in {"shop_owner", "vendor"}:
        raise HTTPException(status_code=403, detail="Only employers can post jobs")
    scam_text = f"{payload.title} {' '.join(payload.skills)}".lower()
    fee_required = any(term in scam_text for term in ["fee", "deposit", "registration charge", "pay to apply"])
    job = JobPost(
        employer_id=user.id,
        title=payload.title,
        skills=payload.skills,
        wage_min=payload.wage_min,
        wage_max=payload.wage_max,
        lat=payload.lat,
        lng=payload.lng,
        languages=payload.languages,
        hours=payload.hours,
        location=payload.location,
        openings=payload.openings,
        deadline=payload.deadline,
        fee_required=fee_required,
        scam_flagged=fee_required,
        status="blocked" if fee_required else "open",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    if fee_required:
        raise HTTPException(status_code=422, detail="This job post asks for a fee or deposit and was blocked")
    return {"id": job.id, "title": job.title}


@app.get("/api/v1/jobs")
def jobs(db: Database):
    items = db.scalars(select(JobPost).where(JobPost.status == "open")).all()
    return {"items": [{"id": item.id, "title": item.title, "skills": item.skills, "wage_min": item.wage_min, "wage_max": item.wage_max, "languages": item.languages, "hours": item.hours, "location": item.location, "openings": item.openings, "deadline": item.deadline} for item in items], "total": len(items)}


@app.get("/api/v1/jobs/matches")
def job_matches(user: CurrentUser, db: Database):
    if user.role != "job_seeker":
        raise HTTPException(status_code=403, detail="Switch to job-seeker role first")
    profile = db.scalar(select(SeekerProfile).where(SeekerProfile.user_id == user.id))
    if not profile:
        raise HTTPException(status_code=404, detail="Create a job-seeker profile first")
    posts = db.scalars(select(JobPost).where(JobPost.status == "open")).all()
    profile_skills = {skill.lower() for skill in profile.skills}
    profile_languages = {language.lower() for language in profile.languages}
    matches = []
    for post in posts:
        job_skills = {skill.lower() for skill in post.skills}
        overlap = profile_skills & job_skills
        union = profile_skills | job_skills
        skill_score = len(overlap) / len(union) if union else 0.0
        distance_score = 0.5
        reasons = []
        if profile.lat is not None and profile.lng is not None and post.lat is not None and post.lng is not None:
            km = distance_km(profile.lat, profile.lng, post.lat, post.lng)
            distance_score = max(0.0, 1.0 - km / profile.radius_km) if profile.radius_km > 0 else 0.0
            reasons.append(f"{km:.1f} km from your location")
        language_score = len(profile_languages & {language.lower() for language in post.languages}) / len(post.languages) if post.languages else 0.5
        availability_score = 0.5
        score = round(55 * skill_score + 20 * distance_score + 15 * language_score + 10 * availability_score)
        missing = sorted(job_skills - profile_skills)
        training = []
        if missing:
            resources = db.scalars(select(TrainingResource)).all()
            resources = [resource for resource in resources if set(resource.skills) & set(missing)]
            training = [{"title": resource.title, "provider": resource.provider, "url": resource.url} for resource in resources[:3]]
        matches.append({
            "id": post.id,
            "title": post.title,
            "skills": post.skills,
            "wage_min": post.wage_min,
            "wage_max": post.wage_max,
            "score": score,
            "reasons": reasons or ["Skills match this role"],
            "missing_skills": missing,
            "training": training,
        })
    matches.sort(key=lambda item: item["score"], reverse=True)
    return {"items": matches, "total": len(matches)}


@app.get("/api/v1/jobs/training")
def job_training(db: Database, skills: str = ""):
    wanted = {skill.strip().lower() for skill in skills.split(",") if skill.strip()}
    resources = db.scalars(select(TrainingResource)).all()
    items = [resource for resource in resources if not wanted or wanted & {skill.lower() for skill in resource.skills}]
    return {"items": [{"id": resource.id, "title": resource.title, "provider": resource.provider, "skills": resource.skills, "url": resource.url} for resource in items], "total": len(items)}


@app.post("/api/v1/jobs/{job_id}/apply", status_code=201)
def apply_job(job_id: str, user: CurrentUser, db: Database):
    job = db.get(JobPost, job_id)
    if not job or job.status != "open":
        raise HTTPException(status_code=404, detail="Job not found")
    if db.scalar(select(JobApplication).where(JobApplication.job_id == job.id, JobApplication.seeker_id == user.id)):
        raise HTTPException(status_code=409, detail="Already applied")
    application = JobApplication(job_id=job.id, seeker_id=user.id)
    db.add(application)
    db.commit()
    return {"id": application.id, "ok": True, "status": "applied"}


@app.patch("/api/v1/jobs/applications/{application_id}")
def update_job_application(application_id: str, payload: JobApplicationStatusInput, user: CurrentUser, db: Database):
    application = db.get(JobApplication, application_id)
    job = db.get(JobPost, application.job_id) if application else None
    if not application or not job or job.employer_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    validate_status_transition(application.status, payload.status, JOB_APPLICATION_STATUS_TRANSITIONS, "job application")
    application.status = payload.status
    db.commit()
    return {"id": application.id, "status": application.status}


@app.get("/api/v1/jobs/applications/mine")
def my_job_applications(user: CurrentUser, db: Database):
    applications = db.scalars(select(JobApplication).where(JobApplication.seeker_id == user.id).order_by(JobApplication.id)).all()
    return {"items": [{"id": item.id, "job_id": item.job_id, "status": item.status} for item in applications], "total": len(applications)}


@app.get("/api/v1/banking/guides")
def banking_guides(lang: str = "en", db: Database = None):
    items = db.scalars(select(BankingGuide).where(BankingGuide.language == lang)).all()
    return {"items": [banking_guide_response(item) for item in items], "total": len(items)}


def banking_guide_response(item: BankingGuide) -> dict:
    return {
        "id": item.id,
        "slug": item.slug,
        "title": item.title,
        "steps": item.steps,
        "estimated_time": item.estimated_time,
        "documents": item.documents,
        "common_mistakes": item.common_mistakes,
        "safety_tips": item.safety_tips,
    }


@app.get("/api/v1/banking/guides/{slug}")
def banking_guide_detail(slug: str, lang: str = "en", db: Database = None):
    item = db.scalar(select(BankingGuide).where(BankingGuide.slug == slug, BankingGuide.language == lang))
    if not item:
        raise HTTPException(status_code=404, detail="Banking guide not found")
    return banking_guide_response(item)


@app.get("/api/v1/banking/glossary")
def banking_glossary(lang: str = "en", db: Database = None):
    items = db.scalars(select(BankingGlossary).where(BankingGlossary.language == lang).order_by(BankingGlossary.term)).all()
    return {"items": [{"term": item.term, "definition": item.definition} for item in items], "total": len(items)}


@app.post("/api/v1/banking/ask")
def banking_ask(payload: BankingAskInput, db: Database):
    guide = db.scalar(select(BankingGuide).where(BankingGuide.slug == payload.slug))
    if not guide:
        raise HTTPException(status_code=404, detail="Banking guide not found")
    terms = {term for term in re.findall(r"[a-z0-9]+", payload.question.lower()) if len(term) > 2}
    matches = [step for step in guide.steps if terms & {term for term in re.findall(r"[a-z0-9]+", step.lower()) if len(term) > 2}]
    if not matches:
        return {"answer": "This guide does not cover that question. Contact your bank using the official number in its app or website.", "grounded": False}
    return {"answer": " ".join(matches), "grounded": True}


@app.post("/api/v1/banking/progress")
def save_guide_progress(payload: GuideProgressInput, user: CurrentUser, db: Database):
    progress = db.scalar(select(GuideProgress).where(GuideProgress.user_id == user.id, GuideProgress.slug == payload.slug))
    if progress:
        progress.completed = payload.completed
    else:
        progress = GuideProgress(user_id=user.id, slug=payload.slug, completed=payload.completed)
        db.add(progress)
    db.commit()
    return {"slug": payload.slug, "completed": payload.completed}


@app.get("/api/v1/banking/progress")
def banking_progress(user: CurrentUser, db: Database):
    items = db.scalars(select(GuideProgress).where(GuideProgress.user_id == user.id)).all()
    return {"items": [{"slug": item.slug, "completed": item.completed} for item in items], "total": len(items)}


def tourism_response(service: TourismService) -> dict:
    return {
        "id": service.id,
        "title": service.title,
        "category": service.category,
        "base_price": service.base_price,
        "taxes_pct": service.taxes_pct,
        "fees": service.fees,
        "capacity": service.capacity,
        "lat": service.lat,
        "lng": service.lng,
        "duration": service.duration,
        "inclusions": service.inclusions,
        "exclusions": service.exclusions,
        "languages": service.languages,
        "meeting_point": service.meeting_point,
        "cancellation_policy": service.cancellation_policy,
        "photos": service.photos,
    }


def tourism_booking_response(booking: TourismBooking, service: TourismService, user: User) -> dict:
    return {
        "id": booking.id,
        "service_id": service.id,
        "service_title": service.title,
        "date": booking.date,
        "participants": booking.participants,
        "total_price": booking.total_price,
        "code": booking.code,
        "status": booking.status,
        "can_manage": service.operator_id == user.id,
        "is_tourist": booking.tourist_id == user.id,
    }


@app.post("/api/v1/tourism/services", status_code=201)
def create_tourism_service(payload: TourismServiceInput, user: CurrentUser, db: Database):
    if user.role not in {"vendor", "shop_owner"}:
        raise HTTPException(status_code=403, detail="Only operators can publish tourism services")
    service = TourismService(
        operator_id=user.id,
        title=payload.title,
        category=payload.category,
        base_price=payload.base_price,
        taxes_pct=payload.taxes_pct,
        fees=payload.fees,
        capacity=payload.capacity,
        lat=payload.lat,
        lng=payload.lng,
        duration=payload.duration,
        inclusions=payload.inclusions,
        exclusions=payload.exclusions,
        languages=payload.languages,
        meeting_point=payload.meeting_point,
        cancellation_policy=payload.cancellation_policy,
        photos=payload.photos,
    )
    db.add(service)
    db.commit()
    db.refresh(service)
    return tourism_response(service)


@app.get("/api/v1/tourism/services")
def tourism_services(db: Database):
    items = db.scalars(select(TourismService)).all()
    return {"items": [tourism_response(item) for item in items], "total": len(items)}


@app.get("/api/v1/tourism/services/{service_id}")
def tourism_service_detail(service_id: str, db: Database):
    service = db.get(TourismService, service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Tour service not found")
    return tourism_response(service)


@app.get("/api/v1/tourism/search")
def tourism_search(db: Database, category: str = "", lang: str = "", max_price: float | None = Query(default=None, gt=0), date: datetime | None = None):
    query = select(TourismService)
    if category:
        query = query.where(TourismService.category == category)
    if max_price is not None:
        query = query.where(TourismService.base_price <= max_price)
    items = db.scalars(query).all()
    if lang:
        items = [item for item in items if lang in item.languages]
    if date is not None:
        date_key = date.date()
        available = db.scalars(select(TourismAvailability).where(TourismAvailability.date >= datetime.combine(date_key, datetime.min.time(), tzinfo=UTC), TourismAvailability.date < datetime.combine(date_key + timedelta(days=1), datetime.min.time(), tzinfo=UTC))).all()
        allowed = {item.service_id for item in available if not item.blackout}
        items = [item for item in items if item.id in allowed]
    return {"items": [tourism_response(item) for item in items], "total": len(items)}


@app.put("/api/v1/tourism/services/{service_id}/availability")
def set_tour_availability(service_id: str, payload: TourismAvailabilityInput, user: CurrentUser, db: Database):
    service = db.get(TourismService, service_id)
    if not service or service.operator_id != user.id:
        raise HTTPException(status_code=404, detail="Tour service not found")
    availability = db.scalar(select(TourismAvailability).where(TourismAvailability.service_id == service_id, TourismAvailability.date == payload.date))
    if availability:
        availability.capacity = payload.capacity
        availability.blackout = payload.blackout
    else:
        availability = TourismAvailability(service_id=service_id, date=payload.date, capacity=payload.capacity, blackout=payload.blackout)
        db.add(availability)
    db.commit()
    return {"service_id": service_id, "date": payload.date, "capacity": payload.capacity, "blackout": payload.blackout}


@app.get("/api/v1/tourism/services/{service_id}/availability")
def tour_availability(service_id: str, db: Database):
    service = db.get(TourismService, service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Tour service not found")
    items = db.scalars(select(TourismAvailability).where(TourismAvailability.service_id == service_id).order_by(TourismAvailability.date)).all()
    return {"items": [{"date": item.date, "capacity": item.capacity, "blackout": item.blackout} for item in items], "total": len(items)}


@app.post("/api/v1/tourism/services/{service_id}/bookings", status_code=201)
def book_tour(service_id: str, payload: TourismBookingInput, user: CurrentUser, db: Database):
    service = db.get(TourismService, service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Tour service not found")
    if service.operator_id == user.id:
        raise HTTPException(status_code=409, detail="Operators cannot book their own service")
    if payload.participants > service.capacity:
        raise HTTPException(status_code=409, detail="Participants exceed available capacity")
    availability = db.scalar(select(TourismAvailability).where(TourismAvailability.service_id == service_id, TourismAvailability.date == payload.date))
    if availability and availability.blackout:
        raise HTTPException(status_code=409, detail="This date is blacked out")
    available_capacity = availability.capacity if availability else service.capacity
    if payload.participants > available_capacity:
        raise HTTPException(status_code=409, detail="Participants exceed available capacity")
    existing = db.scalar(select(func.sum(TourismBooking.participants)).where(TourismBooking.service_id == service_id, TourismBooking.date == payload.date, TourismBooking.status.in_({"pending", "confirmed"}))) or 0
    if existing + payload.participants > available_capacity:
        raise HTTPException(status_code=409, detail="Double booking prevented by capacity check")
    base_total = service.base_price * payload.participants
    taxes = base_total * service.taxes_pct / 100
    total = base_total + taxes + service.fees
    code = secrets.token_hex(4).upper()
    booking = TourismBooking(service_id=service.id, tourist_id=user.id, date=payload.date, participants=payload.participants, total_price=total, code=code)
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return {
        **tourism_booking_response(booking, service, user),
        "id": booking.id,
        "base_total": round(base_total, 2),
        "taxes": round(taxes, 2),
        "fees": round(service.fees, 2),
        "is_mock_paid": False,
    }


@app.get("/api/v1/tourism/bookings/mine")
def my_tourism_bookings(user: CurrentUser, db: Database):
    rows = db.execute(
        select(TourismBooking, TourismService)
        .join(TourismService, TourismService.id == TourismBooking.service_id)
        .where(or_(TourismBooking.tourist_id == user.id, TourismService.operator_id == user.id))
        .order_by(TourismBooking.date.desc(), TourismBooking.id)
    ).all()
    return {"items": [tourism_booking_response(booking, service, user) for booking, service in rows], "total": len(rows)}


@app.patch("/api/v1/tourism/bookings/{booking_id}")
def update_tour_booking(booking_id: str, payload: TourismBookingStatusInput, user: CurrentUser, db: Database):
    booking = db.get(TourismBooking, booking_id)
    service = db.get(TourismService, booking.service_id) if booking else None
    if not booking or not service:
        raise HTTPException(status_code=404, detail="Booking not found")
    is_operator = service.operator_id == user.id
    is_tourist = booking.tourist_id == user.id
    if not is_operator and not is_tourist:
        raise HTTPException(status_code=404, detail="Booking not found")
    allowed_actions = {"confirmed", "declined", "completed"} if is_operator else {"cancelled"}
    if payload.status not in allowed_actions:
        raise HTTPException(status_code=403, detail="This account cannot perform that booking action")
    validate_status_transition(booking.status, payload.status, TOUR_BOOKING_STATUS_TRANSITIONS, "tourism booking")
    booking.status = payload.status
    db.commit()
    return {"id": booking.id, "status": booking.status}


@app.post("/api/v1/tourism/bookings/{booking_id}/reviews", status_code=201)
def review_tour_booking(booking_id: str, payload: TourismReviewInput, user: CurrentUser, db: Database):
    booking = db.get(TourismBooking, booking_id)
    if not booking or booking.tourist_id != user.id or booking.status != "completed":
        raise HTTPException(status_code=409, detail="Only completed bookings can be reviewed")
    review = TourismReview(booking_id=booking.id, tourist_id=user.id, stars=payload.stars, comment=payload.comment)
    db.add(review)
    db.commit()
    return {"id": review.id, "stars": review.stars}
