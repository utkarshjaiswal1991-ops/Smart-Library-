import os
from app.extensions import db
from app.models import Seat, User


INITIAL_STUDENTS = [
    ('SL001', 'Utkarsh Jaiswal', 'utkarsh.jaiswal@library.local'),
    ('SL002', 'Yash', 'yash@library.local'),
    ('SL003', 'Rishi', 'rishi@library.local'),
    ('SL004', 'Utkarsh Singh', 'utkarsh.singh@library.local'),
    ('SL005', 'Shivam Singh', 'shivam.singh@library.local'),
]


def seed_seats():
    """Initialize 10 Section A seats (A1-A10) if missing."""
    for i in range(1, 11):
        code = f"A{i}"
        if not Seat.query.filter_by(seat_number=code).first():
            db.session.add(Seat(
                seat_number=code,
                section='Section A',
                status='available',
                has_power=(i % 2 == 1),
                is_quiet_zone=(i <= 5),
                is_active=True,
            ))
    db.session.commit()


def seed_initial_users(include_dev_defaults: bool = True):
    """Create the 5 unique students and 1 admin account safely without duplicates."""
    temp_student_pw = os.environ.get('INITIAL_STUDENT_PASSWORD') or ('TempPass@123' if include_dev_defaults else None)
    if temp_student_pw:
        for uid, name, contact in INITIAL_STUDENTS:
            if not User.query.filter_by(user_id=uid).first():
                u = User(
                    user_id=uid,
                    full_name=name,
                    contact=contact,
                    role='student',
                    must_change_password=True,
                    is_active=True,
                )
                u.set_password(temp_student_pw)
                db.session.add(u)

    if User.query.filter_by(role='admin').count() == 0:
        admin_id = (os.environ.get('INITIAL_ADMIN_ID') or ('ADMIN001' if include_dev_defaults else '')).strip().upper()
        admin_pw = os.environ.get('INITIAL_ADMIN_PASSWORD') or ('Admin@12345' if include_dev_defaults else '')
        admin_name = (os.environ.get('INITIAL_ADMIN_NAME') or 'Library Administrator').strip()
        if admin_id and admin_pw:
            adm = User(
                user_id=admin_id,
                full_name=admin_name,
                contact='admin@library.local',
                role='admin',
                must_change_password=False,
                is_active=True,
            )
            adm.set_password(admin_pw)
            db.session.add(adm)

    db.session.commit()
