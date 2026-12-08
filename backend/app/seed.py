from datetime import date, datetime, timedelta, timezone

from app.database import SessionLocal
from app.models.inventory import InventoryItem
from app.models.lab_info import LabInfo
from app.models.maintenance import MaintenanceLog
from app.models.patient import Patient
from app.models.tests import Instrument, Physician, ResultStatus, SampleType, Test
from app.models.user import User
from app.security import password_hash



# TEMPORARY: demo accounts for development. Remove once real accounts exist.
DEMO_USERS = [
    ("tech@example.com", "technician", "changeme123"),
    ("collector@example.com", "specimen_collector", "changeme123"),
    ("mason@example.com", "lab_manager", "password456"),
    ("cashier@example.com", "cashier", "changeme123"),
    ("pathologist@example.com", "pathologist", "changeme123"),
    ("billing@example.com", "billing", "changeme123"),
]

DEMO_PHYSICIANS = [
    "Dr. Gregory House",
    "Dr. Allison Cameron",
    "Dr. Robert Chase",
    "Dr. Lisa Cuddy",
    "Dr. James Wilson",
]

DEMO_INSTRUMENTS = [
    "Sysmex XN-1000",
    "Roche Cobas 6000",
    "Abbott Architect c8000",
    "Beckman Coulter DxH 900",
]


def seed_demo_users() -> None:
    db = SessionLocal()
    try:
        for email, role, password in DEMO_USERS:
            if not db.query(User).filter(User.email == email).first():
                username = email.split('@')[0]
                db.add(User(username=username, email=email, role=role, password_hash=password_hash.hash(password)))

        for p_name in DEMO_PHYSICIANS:
            if not db.query(Physician).filter(Physician.name == p_name).first():
                db.add(Physician(name=p_name))

        for inst_name in DEMO_INSTRUMENTS:
            if not db.query(Instrument).filter(Instrument.name == inst_name).first():
                db.add(Instrument(name=inst_name))

        db.flush()
        instruments = {inst.name: inst for inst in db.query(Instrument).all()}
        now = datetime.now(timezone.utc)
        today = date.today()

        if not db.query(MaintenanceLog).first():
            tech_user = db.query(User).filter(User.role == "technician").first()

            sample_logs = [
                MaintenanceLog(
                    instrument_id=instruments["Sysmex XN-1000"].id,
                    maintenance_type="Calibration",
                    maintenance_date=now - timedelta(days=2),
                    performed_by_id=tech_user.id if tech_user else None,
                    performed_by_name="tech@example.com",
                    status="Passed",
                    notes="Three-level hematology control checks within 1 SD tolerance.",
                    next_due_date=today + timedelta(days=28),
                ),
                MaintenanceLog(
                    instrument_id=instruments["Sysmex XN-1000"].id,
                    maintenance_type="Routine Cleaning",
                    maintenance_date=now - timedelta(days=7),
                    performed_by_id=tech_user.id if tech_user else None,
                    performed_by_name="tech@example.com",
                    status="Completed",
                    notes="Aspiration probe rinsed and waste trap emptied.",
                    next_due_date=today + timedelta(days=7),
                ),
                MaintenanceLog(
                    instrument_id=instruments["Roche Cobas 6000"].id,
                    maintenance_type="Preventative Maintenance",
                    maintenance_date=now - timedelta(days=12),
                    performed_by_id=tech_user.id if tech_user else None,
                    performed_by_name="Field Service Engineer",
                    status="Completed",
                    notes="Photometer lamp replaced, sample syringe seals lubricated.",
                    next_due_date=today + timedelta(days=168),
                ),
                MaintenanceLog(
                    instrument_id=instruments["Abbott Architect c8000"].id,
                    maintenance_type="Monthly Inspection",
                    maintenance_date=now - timedelta(days=20),
                    performed_by_id=tech_user.id if tech_user else None,
                    performed_by_name="tech@example.com",
                    status="Completed",
                    notes="Water bath flushed and re-filled. Temperature confirmed at 37.0°C.",
                    next_due_date=today + timedelta(days=10),
                ),
                MaintenanceLog(
                    instrument_id=instruments["Beckman Coulter DxH 900"].id,
                    maintenance_type="Flow Cell Alignment",
                    maintenance_date=now - timedelta(days=1),
                    performed_by_id=tech_user.id if tech_user else None,
                    performed_by_name="Senior Lab Technician",
                    status="Completed",
                    notes="Optical alignment confirmed with calibration bead standard.",
                    next_due_date=today + timedelta(days=60),
                ),
            ]
            db.add_all(sample_logs)

        if not db.query(InventoryItem).first():
            cobas = instruments.get("Roche Cobas 6000")
            sysmex = instruments.get("Sysmex XN-1000")
            today = date.today()

            db.add_all([
                # 1 < 10 * 0.2 (2) -> LOW STOCK and expiring in 12 days!
                InventoryItem(
                    item_name="Lipid Reagent Kit",
                    lot_number="LOT-LRK-101",
                    batch_number="B-2026-A",
                    quantity=1,
                    reorder_threshold=10,
                    expiration_date=today + timedelta(days=12),
                    machine_id=cobas.id if cobas else None,
                ),
                # 2 < 20 * 0.2 (4) -> LOW STOCK and expiring in 5 days!
                InventoryItem(
                    item_name="CBC Reagent Pack",
                    lot_number="LOT-CBC-404",
                    batch_number="B-2026-C",
                    quantity=2,
                    reorder_threshold=20,
                    expiration_date=today + timedelta(days=5),
                    machine_id=sysmex.id if sysmex else None,
                ),
                # 4 < 50 * 0.2 (10) -> LOW STOCK and expiring in 20 days!
                InventoryItem(
                    item_name="Urine Test Strip",
                    lot_number="LOT-UTS-222",
                    batch_number="B-2026-U",
                    quantity=4,
                    reorder_threshold=50,
                    expiration_date=today + timedelta(days=20),
                ),
                # Expired 2 days ago!
                InventoryItem(
                    item_name="Serum Separator Tube",
                    lot_number="LOT-SST-888",
                    batch_number="B-2025-X",
                    quantity=45,
                    reorder_threshold=10,
                    expiration_date=today - timedelta(days=2),
                ),
                # Plenty in stock and unexpired
                InventoryItem(
                    item_name="EDTA Tube",
                    lot_number="LOT-EDTA-500",
                    batch_number="B-2026-E",
                    quantity=150,
                    reorder_threshold=25,
                    expiration_date=today + timedelta(days=180),
                ),
            ])

        seed_standard_stock(db, instruments)
        seed_lab_info(db)
        seed_demo_patient_portal(db, now)
        seed_demo_provider(db, now)

        db.commit()


    finally:
        db.close()


# Working stock for every test type on the Test Intake page (app/inventory.py
# TEST_SUPPLIES). The demo lots above are deliberately low or expiring to show
# the alerts; without these, only two CBCs could be ordered on a fresh install
# and lipid panels, urinalysis, CMP, A1c, TSH and biopsies not at all.
# Keyed by lot number, so existing databases receive them on next startup.
STANDARD_STOCK = [
    # (item_name, lot_number, quantity, reorder_threshold, days_until_expiry, instrument)
    ("CBC Reagent Pack", "LOT-CBC-510", 60, 20, 240, "Sysmex XN-1000"),
    ("Lipid Reagent Kit", "LOT-LRK-210", 40, 10, 240, "Roche Cobas 6000"),
    ("CMP Reagent Kit", "LOT-CMP-310", 40, 10, 240, "Roche Cobas 6000"),
    ("HbA1c Reagent Kit", "LOT-A1C-410", 40, 10, 240, "Abbott Architect c8000"),
    ("TSH Reagent Kit", "LOT-TSH-610", 40, 10, 240, "Abbott Architect c8000"),
    ("Urine Test Strip", "LOT-UTS-330", 100, 50, 240, None),
    ("EDTA Tube", "LOT-EDTA-520", 150, 25, 365, None),
    ("Serum Tube", "LOT-SRT-120", 150, 25, 365, None),
    ("Urine Cup", "LOT-UCP-140", 150, 25, 365, None),
    ("Biopsy Container", "LOT-BXC-150", 30, 5, 365, None),
    ("Formalin Fixative", "LOT-FRM-160", 30, 5, 365, None),
]


def seed_standard_stock(db, instruments: dict) -> None:
    today = date.today()
    for name, lot, qty, threshold, days, instrument in STANDARD_STOCK:
        if db.query(InventoryItem).filter(InventoryItem.lot_number == lot).first():
            continue
        machine = instruments.get(instrument) if instrument else None
        db.add(InventoryItem(
            item_name=name, lot_number=lot, batch_number=f"B-STD-{lot[-3:]}", quantity=qty,
            reorder_threshold=threshold, expiration_date=today + timedelta(days=days),
            machine_id=machine.id if machine else None,
        ))


# Placeholder laboratory information (ConOps 6.1.1); the lab manager replaces it
# on the Lab Information page. Only added when none exists.
DEFAULT_LAB_INFO = {
    "name": "CLMS Clinical Laboratory",
    "website": "https://clms.example.com",
    "address": "123 Example Ave, Tucson, AZ 85701",
    "owner": "Laboratory owner (set on the Lab Information page)",
    "phone": "520-555-0100",
    "working_hours": "Mon-Fri 7:00 AM - 6:00 PM; Sat 8:00 AM - 12:00 PM; Closed Sunday",
}


def seed_lab_info(db) -> None:
    if db.query(LabInfo).first() is None:
        db.add(LabInfo(**DEFAULT_LAB_INFO))


# TEMPORARY: demo patient portal account and results for development.
DEMO_PATIENT_EMAIL = "patient@example.com"
DEMO_PATIENT_PASSWORD = "changeme123"


def seed_demo_patient_portal(db, now: datetime) -> None:
    """Create a demo patient, a linked patient login, and a few of their results.

    Each step is checked on its own, so a partly seeded database is completed
    on the next startup.
    """
    user = db.query(User).filter(User.email == DEMO_PATIENT_EMAIL).first()
    patient = db.get(Patient, user.patient_id) if user and user.patient_id else None

    if patient is None:
        patient = Patient(
            first_name="Ana",
            last_name="Lopez",
            date_of_birth=date(1990, 4, 12),
            sex="F",
            email=DEMO_PATIENT_EMAIL,
            phone="520-555-0100",
        )
        db.add(patient)
        db.flush()

    if user is None:
        db.add(User(
            username="patient",
            email=DEMO_PATIENT_EMAIL,
            role="patient",
            patient_id=patient.id,
            password_hash=password_hash.hash(DEMO_PATIENT_PASSWORD),
        ))
    elif user.patient_id != patient.id:
        user.patient_id = patient.id

    if db.query(Test).filter(Test.patient_id == patient.id).first():
        return

    collector = db.query(User).filter(User.role == "specimen_collector").first()
    physician = db.query(Physician).order_by(Physician.id).first()
    if collector is None or physician is None:
        return

    def make_test(n, days_ago, name, value, units, low, high, status=ResultStatus.VALIDATED, sample=SampleType.BLOOD):
        collected = now - timedelta(days=days_ago)
        has_result = status != ResultStatus.PENDING
        return Test(
            report_id=f"DEMO-RPT-{patient.id}-{n}",
            sample_id=f"DEMO-SMP-{patient.id}-{n}",
            patient_id=patient.id,
            physician_id=physician.id,
            sample_type=sample,
            collection_datetime=collected,
            collected_by_id=collector.id,
            test_name=name,
            result_numeric=value if has_result else None,
            units=units,
            reference_range_low=low,
            reference_range_high=high,
            status=status,
            results_received_datetime=collected + timedelta(hours=6) if has_result else None,
        )

    db.add_all([
        make_test(1, 180, "Glucose", 92, "mg/dL", 70, 99),
        make_test(2, 120, "Glucose", 104, "mg/dL", 70, 99),
        make_test(3, 60, "Glucose", 97, "mg/dL", 70, 99),
        make_test(4, 14, "Glucose", 110, "mg/dL", 70, 99),
        make_test(5, 60, "Hemoglobin", 13.1, "g/dL", 12.0, 15.5),
        make_test(6, 14, "Potassium", 3.2, "mmol/L", 3.5, 5.1),
        make_test(7, 2, "TSH", 2.4, "mIU/L", 0.4, 4.0, status=ResultStatus.COMPLETED),
        make_test(8, 1, "Hemoglobin A1c", None, "%", 4.0, 5.6, status=ResultStatus.PENDING),
    ])


# TEMPORARY: demo provider (ordering physician) account for development.
DEMO_PROVIDER_EMAIL = "physician@example.com"
DEMO_PROVIDER_PASSWORD = "changeme123"


def seed_demo_provider(db, now: datetime) -> None:
    """Link a demo physician login to the physician who ordered the demo
    patient's tests, and give that physician a second patient with a critical
    and a preliminary result. Each step is checked on its own.
    """
    physician = db.query(Physician).order_by(Physician.id).first()
    collector = db.query(User).filter(User.role == "specimen_collector").first()
    if physician is None:
        return

    user = db.query(User).filter(User.email == DEMO_PROVIDER_EMAIL).first()
    if user is None:
        db.add(User(
            username="physician",
            email=DEMO_PROVIDER_EMAIL,
            role="physician",
            physician_id=physician.id,
            password_hash=password_hash.hash(DEMO_PROVIDER_PASSWORD),
        ))
    elif user.physician_id is None:
        user.physician_id = physician.id

    if collector is None or db.query(Test).filter(Test.report_id.like("DEMO-PRV-%")).first():
        return

    patient = Patient(
        first_name="Marcus",
        last_name="Reyes",
        date_of_birth=date(1961, 9, 3),
        sex="M",
        phone="520-555-0142",
    )
    db.add(patient)
    db.flush()

    def make_test(n, days_ago, name, value, units, low, high, status=ResultStatus.VALIDATED, critical=False):
        collected = now - timedelta(days=days_ago)
        has_result = status != ResultStatus.PENDING
        return Test(
            report_id=f"DEMO-PRV-{patient.id}-{n}",
            sample_id=f"DEMO-PRV-SMP-{patient.id}-{n}",
            patient_id=patient.id,
            physician_id=physician.id,
            sample_type=SampleType.BLOOD,
            collection_datetime=collected,
            collected_by_id=collector.id,
            test_name=name,
            result_numeric=value if has_result else None,
            units=units,
            reference_range_low=low,
            reference_range_high=high,
            status=status,
            is_critical=critical,
            results_received_datetime=collected + timedelta(hours=4) if has_result else None,
        )

    db.add_all([
        make_test(1, 90, "Potassium", 4.6, "mmol/L", 3.5, 5.1),
        make_test(2, 30, "Potassium", 5.4, "mmol/L", 3.5, 5.1),
        make_test(3, 1, "Potassium", 6.8, "mmol/L", 3.5, 5.1, critical=True),
        make_test(4, 30, "Creatinine", 1.9, "mg/dL", 0.7, 1.3),
        make_test(5, 1, "Creatinine", 2.3, "mg/dL", 0.7, 1.3, status=ResultStatus.COMPLETED),
        make_test(6, 0, "Hemoglobin A1c", None, "%", 4.0, 5.6, status=ResultStatus.PENDING),
    ])
