from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from .db import SessionLocal
from .models import (
    BankingGlossary,
    BankingGuide,
    CatalogItem,
    CoopGroup,
    CoopMembership,
    GroupOrder,
    JobPost,
    PriceListing,
    Product,
    SeekerProfile,
    StockBatch,
    TourismService,
    User,
    Vendor,
    WasteListing,
)

now = datetime.now(UTC)

def main() -> None:
    with SessionLocal() as db:
        demo_users = {
            "9000000002": ("Meera's Oven", "shop_owner"),
            "9000000003": ("Green Basket Kitchen", "shop_owner"),
            "9000000004": ("Pune Community Food Bank", "org_buyer"),
            "9000000005": ("Deccan Urban Farm", "org_buyer"),
            "9000000007": ("Neighbourhood Buyer", "customer"),
        }
        users: dict[str, User] = {}
        for phone, (name, role) in demo_users.items():
            user = db.scalar(select(User).where(User.phone == phone))
            if not user:
                user = User(phone=phone, name=name, role=role, is_verified=role == "org_buyer")
                db.add(user)
                db.flush()
            elif role == "org_buyer":
                user.is_verified = True
            users[phone] = user

        inventory = [
            ("9000000002", "Fresh paneer", "Dairy", "packs", 4, 2),
            ("9000000002", "Whole wheat flour", "Staples", "bags", 18, 30),
            ("9000000003", "Vegetable prep mix", "Food", "kg", 12, 1),
        ]
        for phone, name, category, unit, quantity, days in inventory:
            product = db.scalar(select(Product).where(Product.owner_id == users[phone].id, Product.name == name))
            if not product:
                product = Product(owner_id=users[phone].id, name=name, category=category, unit=unit, reorder_level=5, is_food=True)
                db.add(product)
                db.flush()
                db.add(StockBatch(product_id=product.id, qty_remaining=quantity, qty_received=quantity, expiry_date=now + timedelta(days=days)))

        listings = [
            ("9000000002", "Fresh bakery surplus", "Food surplus", 12, "kg", "free", None, 2),
            ("9000000003", "Vegetable prep scraps", "Food scraps", 18, "kg", "fixed", 4, 1),
            ("9000000002", "Clean glass jars", "Packaging", 46, "pieces", "negotiable", None, 7),
        ]
        for phone, title, category, quantity, unit, price_type, price, days in listings:
            exists = db.scalar(select(WasteListing).where(WasteListing.supplier_id == users[phone].id, WasteListing.title == title))
            if not exists:
                db.add(WasteListing(supplier_id=users[phone].id, title=title, category=category, description="Clean, sorted and ready for local pickup.", qty_total=quantity, qty_available=quantity, unit=unit, price_type=price_type, price_per_unit=price, available_until=now + timedelta(days=days), status="active"))

        vendor_user = db.scalar(select(User).where(User.phone == "9000000006"))
        if not vendor_user:
            vendor_user = User(phone="9000000006", name="Suresh Repairs", role="vendor", is_verified=True)
            db.add(vendor_user)
            db.flush()
        if not db.scalar(select(Vendor).where(Vendor.owner_id == vendor_user.id)):
            db.add(Vendor(owner_id=vendor_user.id, name="Suresh Electrical Repairs", category="Electrical", description="Repairs, wiring and appliance checks", phone="+919000006006", verified_level="admin_verified", lat=18.5210, lng=73.8520))

        for name, category, base_unit in [("Atta", "Staples", "kg"), ("Rice", "Staples", "kg"), ("Toor Dal", "Pulses", "kg")]:
            item = db.scalar(select(CatalogItem).where(CatalogItem.name == name))
            if not item:
                item = CatalogItem(name=name, category=category, base_unit=base_unit)
                db.add(item)
                db.flush()
            if not db.scalar(select(PriceListing).where(PriceListing.item_id == item.id)):
                unit_price = {"Atta": 42.0, "Rice": 94.0, "Toor Dal": 126.0}[name]
                db.add(PriceListing(item_id=item.id, owner_id=users["9000000002"].id, seller_name="Meera's Provision Store", pack_size=1, pack_unit="kg", price=unit_price, unit_price=unit_price))

        coop = db.scalar(select(CoopGroup).where(CoopGroup.join_code == "LANE14"))
        if not coop:
            coop = CoopGroup(name="Lane 14 Cooperative", area="Deccan Gymkhana", join_code="LANE14", organiser_id=users["9000000007"].id)
            db.add(coop)
            db.flush()
            db.add(CoopMembership(group_id=coop.id, user_id=users["9000000007"].id, role="organiser"))
            db.add(GroupOrder(group_id=coop.id, title="Weekly staples pool", min_total_qty=25, cutoff_at=now + timedelta(days=2), delivery_fee=15, status="open"))

        job_user = db.scalar(select(User).where(User.phone == "9000000008"))
        if not job_user:
            job_user = User(phone="9000000008", name="Job Seeker", role="job_seeker")
            db.add(job_user)
            db.flush()
            db.add(SeekerProfile(user_id=job_user.id, skills=["packing", "hygiene", "Hindi"], languages=["Hindi", "Marathi"], lat=18.5204, lng=73.8567))
        if not db.scalar(select(JobPost).where(JobPost.title == "Bakery helper")):
            db.add(JobPost(employer_id=users["9000000003"].id, title="Bakery helper", skills=["packing", "hygiene"], wage_min=14000, wage_max=18000, lat=18.5204, lng=73.8567, status="open"))

        guide_specs = [
            ("open-account", "Open a basic savings account", ["Choose a bank or authorised banking correspondent", "Carry identity and address proof", "Ask for fees and minimum balance before signing"]),
            ("kyc", "Complete KYC safely", ["Use only the bank's official app or branch", "Never share OTP or PIN", "Keep a copy of submitted documents"]),
            ("upi-setup", "Set up UPI", ["Install the official bank or UPI app", "Verify your mobile number and account", "Create a PIN only inside the official app"]),
            ("send-money", "Send money by UPI", ["Verify the receiver name and amount", "Check the payment screen before approving", "Never approve a request to receive money"]),
            ("receive-money", "Receive money safely", ["Check your bank app balance directly", "Do not enter a PIN to receive money", "Decline unexpected collect requests"]),
            ("qr-payments", "Use QR payments", ["Confirm the receiver name before paying", "Do not scan unknown QR codes", "Never share the OTP shown by a payment screen"]),
            ("passbook", "Read a passbook or statement", ["Check date, description and balance", "Match debits and credits to known transactions", "Report unknown entries immediately"]),
            ("atm", "Use an ATM safely", ["Cover the keypad when entering your PIN", "Do not accept help from strangers", "Keep the transaction receipt private"]),
            ("mudra-loan", "Understand a Mudra loan", ["Ask for the exact interest and fees", "Check repayment dates", "Do not pay an agent before an official sanction"]),
            ("report-fraud", "Report payment fraud", ["Call your bank immediately", "Call 1930 for financial cyber fraud", "Report at cybercrime.gov.in"]),
            ("block-card", "Block a lost card", ["Use the bank app or official helpline", "Block the card immediately", "Request a replacement and review recent transactions"]),
            ("safe-upi", "Safe UPI habits", ["Never share OTP or PIN", "Use official apps and support numbers", "Verify every payment request independently"]),
        ]
        for slug, title, steps in guide_specs:
            for language, suffix in [("en", ""), ("hi", "-hi")]:
                localized_title = title if language == "en" else f"{title} - Hindi"
                localized_steps = steps if language == "en" else [f"Hindi guide: {step}" for step in steps]
                full_slug = f"{slug}{suffix}"
                if not db.scalar(select(BankingGuide).where(BankingGuide.slug == full_slug)):
                    db.add(BankingGuide(slug=full_slug, title=localized_title, language=language, steps=localized_steps, estimated_time="5 minutes", documents=["ID proof"], common_mistakes=["Sharing OTP or PIN"], safety_tips=["Use official bank channels"]))

        for slug, title, language, steps in [
            ("upi-safety", "UPI payments safely", "en", ["Never share OTP or PIN", "Verify the receiving name", "Do not scan unknown collect requests"]),
            ("upi-safety-hi", "UPI bhugtaan suraksha", "hi", ["OTP ya PIN kabhi share na karein", "Receiver ka naam verify karein", "Anjaan collect request approve na karein"]),
        ]:
            if not db.scalar(select(BankingGuide).where(BankingGuide.slug == slug)):
                db.add(BankingGuide(slug=slug, title=title, language=language, steps=steps))

        for term, definition, language in [
            ("UPI", "A payment system for instant bank-to-bank transfers.", "en"),
            ("IFSC", "A bank branch code used for electronic transfers.", "en"),
            ("KYC", "Identity verification required by banks and financial services.", "en"),
            ("NEFT", "A bank transfer system that settles transactions in batches.", "en"),
        ]:
            if not db.scalar(select(BankingGlossary).where(BankingGlossary.term == term, BankingGlossary.language == language)):
                db.add(BankingGlossary(term=term, definition=definition, language=language))

        tourist_user = db.scalar(select(User).where(User.phone == "9000000009"))
        if not tourist_user:
            tourist_user = User(phone="9000000009", name="Pune Local Experiences", role="vendor", is_verified=True)
            db.add(tourist_user)
            db.flush()
        tourism = db.scalar(select(TourismService).where(TourismService.title == "Old City Food Walk"))
        tourism_values = {
            "operator_id": tourist_user.id,
            "category": "Food tour",
            "base_price": 650,
            "taxes_pct": 5,
            "fees": 20,
            "capacity": 6,
            "lat": 18.5204,
            "lng": 73.8567,
            "duration": "2.5 hours",
            "inclusions": ["Local guide", "Six food tastings"],
            "exclusions": ["Hotel pickup", "Extra drinks"],
            "languages": ["Hindi", "Marathi", "English"],
            "meeting_point": "Shaniwar Wada east gate",
            "cancellation_policy": "Cancel up to 24 hours before the walk for a full refund.",
        }
        if tourism:
            for key, value in tourism_values.items():
                setattr(tourism, key, value)
        else:
            db.add(TourismService(title="Old City Food Walk", **tourism_values))
        db.commit()
    print("Kirana Connect demo data is ready.")


if __name__ == "__main__":
    main()
