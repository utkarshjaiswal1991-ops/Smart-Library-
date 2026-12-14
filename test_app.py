import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from app.extensions import db
from app.models import Reservation, Seat, User
from app.seed import seed_initial_users, seed_seats


@pytest.fixture
def client():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        seed_seats()
        seed_initial_users(include_dev_defaults=True)
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def test_five_unique_students_seeded(client):
    with client.application.app_context():
        students = User.query.filter_by(role='student').order_by(User.user_id).all()
        names = [s.full_name for s in students]
        assert len(students) == 5
        assert names == ['Utkarsh Jaiswal', 'Yash', 'Rishi', 'Utkarsh Singh', 'Shivam Singh']


def test_student_and_admin_login_and_password_change(client):
    # Wrong password rejected
    bad = client.post('/api/auth/login', json={'user_id': 'SL001', 'password': 'wrong'})
    assert bad.status_code == 401

    # Valid student login
    ok = client.post('/api/auth/login', json={'user_id': 'SL001', 'password': 'TempPass@123'})
    assert ok.status_code == 200
    assert ok.get_json()['user']['must_change_password'] is True

    # Change password after first login
    chg = client.post('/api/auth/change-password', json={'current_password': 'TempPass@123', 'new_password': 'NewSecure@99'})
    assert chg.status_code == 200

    client.post('/api/auth/logout')
    assert client.post('/api/auth/login', json={'user_id': 'SL001', 'password': 'NewSecure@99'}).status_code == 200


def test_forgot_and_reset_password_flow(client):
    # Wrong contact rejected
    bad = client.post('/api/auth/forgot-password', json={'user_id': 'SL003', 'contact': 'wrong@library.local'})
    assert bad.status_code == 400

    # Verified contact issues token
    req = client.post('/api/auth/forgot-password', json={'user_id': 'SL003', 'contact': 'rishi@library.local'})
    assert req.status_code == 200
    token = req.get_json()['reset_token']

    # Reset password with token
    rst = client.post('/api/auth/reset-password', json={'token': token, 'new_password': 'RishiNew@2026'})
    assert rst.status_code == 200

    # Token cannot be reused
    reuse = client.post('/api/auth/reset-password', json={'token': token, 'new_password': 'Another@2026'})
    assert reuse.status_code == 400

    assert client.post('/api/auth/login', json={'user_id': 'SL003', 'password': 'RishiNew@2026'}).status_code == 200


def test_reservation_qr_checkin_checkout_and_admin_manual_backup(client):
    # Student 1 reserves A1 and uses QR check-in + check-out
    client.post('/api/auth/login', json={'user_id': 'SL001', 'password': 'TempPass@123'})
    res = client.post('/api/reservations', json={'seat_number': 'A1', 'duration_minutes': 120})
    assert res.status_code == 201
    qr = res.get_json()['reservation']['qr_token']
    res_id = res.get_json()['reservation']['id']

    # Double booking rejected
    client.post('/api/auth/logout')
    client.post('/api/auth/login', json={'user_id': 'SL002', 'password': 'TempPass@123'})
    dup = client.post('/api/reservations', json={'seat_number': 'A1', 'duration_minutes': 60})
    assert dup.status_code == 409

    # Student 1 QR check-in + check-out
    client.post('/api/auth/login', json={'user_id': 'SL001', 'password': 'TempPass@123'})
    assert client.post('/api/reservations/qr-check-in', json={'qr_token': qr}).status_code == 200
    assert client.post(f'/api/reservations/{res_id}/check-out').status_code == 200

    # Student 2 reserves A2, Admin performs manual check-in backup
    client.post('/api/auth/login', json={'user_id': 'SL002', 'password': 'TempPass@123'})
    r2 = client.post('/api/reservations', json={'seat_number': 'A2', 'duration_minutes': 60})
    r2_id = r2.get_json()['reservation']['id']

    # Non-admin blocked from admin endpoints
    assert client.get('/api/admin/overview').status_code == 403

    client.post('/api/auth/login', json={'user_id': 'ADMIN001', 'password': 'Admin@12345'})
    assert client.get('/api/admin/overview').status_code == 200
    assert client.post(f'/api/admin/reservations/{r2_id}/manual-check-in').status_code == 200
