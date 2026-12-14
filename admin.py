from datetime import timedelta
import secrets
from flask import Blueprint, request, jsonify, g
from app.auth import admin_required
from app.extensions import db
from app.models import AuditLog, PasswordResetToken, Reservation, Seat, User, utc_now

admin_bp = Blueprint('admin', __name__, url_prefix='/api/admin')


@admin_bp.route('/overview', methods=['GET'])
@admin_required
def overview():
    students = User.query.filter_by(role='student').order_by(User.user_id).all()
    reservations = Reservation.query.order_by(Reservation.created_at.desc()).limit(50).all()
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(50).all()
    seats = Seat.query.order_by(Seat.id).all()
    return jsonify({
        'success': True,
        'students': [s.to_dict() for s in students],
        'reservations': [r.to_dict() for r in reservations],
        'logs': [l.to_dict() for l in logs],
        'seats': [s.to_dict() for s in seats],
    }), 200


@admin_bp.route('/students', methods=['POST'])
@admin_required
def add_student():
    data = request.get_json(silent=True) or {}
    uid = (data.get('user_id') or '').strip().upper()
    name = (data.get('full_name') or '').strip()
    contact = (data.get('contact') or '').strip()
    temp_pw = data.get('password') or ''

    if not uid or not name or not contact or len(temp_pw) < 6:
        return jsonify({'success': False, 'error': 'User ID, name, contact, and temp password (min 6 chars) required.'}), 400
    if User.query.filter_by(user_id=uid).first():
        return jsonify({'success': False, 'error': f'User ID {uid} already exists.'}), 409

    u = User(user_id=uid, full_name=name, contact=contact, role='student', must_change_password=True, is_active=True)
    u.set_password(temp_pw)
    db.session.add(u)
    db.session.add(AuditLog(actor_db_id=g.current_user.id, action='STUDENT_CREATED', details=f'Created {uid} ({name})'))
    db.session.commit()
    return jsonify({'success': True, 'student': u.to_dict()}), 201


@admin_bp.route('/students/<int:student_id>/reset-token', methods=['POST'])
@admin_required
def admin_issue_reset_token(student_id):
    """Administrator-assisted password reset: issues a 15-min one-time reset token."""
    user = db.session.get(User, student_id)
    if not user:
        return jsonify({'success': False, 'error': 'Student not found.'}), 404

    raw_token = secrets.token_urlsafe(12)
    PasswordResetToken.issue_for_user(user.id, raw_token, utc_now() + timedelta(minutes=15))
    db.session.add(AuditLog(actor_db_id=g.current_user.id, action='ADMIN_RESET_TOKEN', details=f'Issued reset token for {user.user_id}'))
    db.session.commit()
    return jsonify({'success': True, 'user_id': user.user_id, 'reset_token': raw_token}), 200


@admin_bp.route('/students/<int:student_id>/toggle-active', methods=['PATCH'])
@admin_required
def toggle_student(student_id):
    user = db.session.get(User, student_id)
    if not user or user.role == 'admin':
        return jsonify({'success': False, 'error': 'Student not found.'}), 404
    user.is_active = not user.is_active
    db.session.add(AuditLog(actor_db_id=g.current_user.id, action='STUDENT_STATUS', details=f'{user.user_id} active={user.is_active}'))
    db.session.commit()
    return jsonify({'success': True, 'student': user.to_dict()}), 200


@admin_bp.route('/reservations/<int:res_id>/manual-check-in', methods=['POST'])
@admin_required
def manual_check_in(res_id):
    """Manual admin check-in backup when QR scanning fails."""
    res = db.session.get(Reservation, res_id)
    if not res:
        return jsonify({'success': False, 'error': 'Reservation not found.'}), 404
    if res.status != 'active':
        return jsonify({'success': False, 'error': f'Cannot check in (status: {res.status}).'}), 400

    res.status = 'checked_in'
    res.checked_in_at = utc_now()
    res.seat.status = 'occupied'
    db.session.add(AuditLog(actor_db_id=g.current_user.id, action='MANUAL_ADMIN_CHECK_IN', details=f'Admin checked in {res.user.user_id} to {res.seat.seat_number}'))
    db.session.commit()
    return jsonify({'success': True, 'reservation': res.to_dict()}), 200
