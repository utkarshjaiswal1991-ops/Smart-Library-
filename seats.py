from datetime import timedelta
from flask import Blueprint, request, jsonify, g, current_app
from app.auth import login_required
from app.extensions import db
from app.models import AuditLog, Notification, Reservation, Seat, utc_now

seats_bp = Blueprint('seats', __name__, url_prefix='/api')


def expire_overdue():
    """Auto-expire un-checked-in reservations past grace window & completed sessions."""
    now = utc_now()
    changed = False

    overdue_pending = Reservation.query.filter(
        Reservation.status == 'active',
        Reservation.checked_in_at.is_(None),
        Reservation.check_in_deadline < now,
    ).all()
    for res in overdue_pending:
        res.status = 'expired'
        if res.seat and res.seat.status != 'maintenance':
            res.seat.status = 'available'
        db.session.add(Notification(
            user_db_id=res.user_db_id,
            title='Reservation Expired',
            message=f'Seat {res.seat.seat_number if res.seat else ""} was released (missed 15-min check-in).',
        ))
        db.session.add(AuditLog(actor_db_id=res.user_db_id, action='AUTO_EXPIRED', details=f'Seat {res.seat.seat_number if res.seat else ""}'))
        changed = True

    overdue_active = Reservation.query.filter(
        Reservation.status == 'checked_in',
        Reservation.end_time < now,
    ).all()
    for res in overdue_active:
        res.status = 'completed'
        res.checked_out_at = now
        if res.seat and res.seat.status != 'maintenance':
            res.seat.status = 'available'
        db.session.add(AuditLog(actor_db_id=res.user_db_id, action='AUTO_COMPLETED', details=f'Seat {res.seat.seat_number if res.seat else ""}'))
        changed = True

    if changed:
        db.session.commit()


@seats_bp.route('/seats', methods=['GET'])
@login_required
def list_seats():
    expire_overdue()
    seats = Seat.query.order_by(Seat.id).all()
    active_seats = [s for s in seats if s.status != 'maintenance']
    stats = {
        'total': len(active_seats),
        'available': sum(1 for s in active_seats if s.status == 'available'),
        'reserved': sum(1 for s in active_seats if s.status == 'reserved'),
        'occupied': sum(1 for s in active_seats if s.status == 'occupied'),
    }
    return jsonify({'success': True, 'seats': [s.to_dict() for s in seats], 'stats': stats}), 200


@seats_bp.route('/reservations', methods=['POST'])
@login_required
def create_reservation():
    expire_overdue()
    data = request.get_json(silent=True) or {}
    seat_number = (data.get('seat_number') or '').strip().upper()
    duration = int(data.get('duration_minutes') or current_app.config.get('DEFAULT_DURATION_MINUTES', 120))

    if not seat_number or duration < 30 or duration > 240:
        return jsonify({'success': False, 'error': 'Valid seat number and duration (30–240 mins) required.'}), 400

    existing_mine = Reservation.query.filter(
        Reservation.user_db_id == g.current_user.id,
        Reservation.status.in_(['active', 'checked_in']),
    ).first()
    if existing_mine:
        return jsonify({'success': False, 'error': f'You already have an active booking on Seat {existing_mine.seat.seat_number}.'}), 400

    seat = Seat.query.filter_by(seat_number=seat_number).first()
    if not seat or not seat.is_active or seat.status != 'available':
        return jsonify({'success': False, 'error': f'Seat {seat_number} is not available.'}), 409

    now = utc_now()
    grace = current_app.config.get('CHECK_IN_GRACE_MINUTES', 15)

    updated = Seat.query.filter(Seat.id == seat.id, Seat.status == 'available').update({'status': 'reserved'})
    if updated == 0:
        db.session.rollback()
        return jsonify({'success': False, 'error': f'Seat {seat_number} was just booked by another student.'}), 409

    res = Reservation(
        user_db_id=g.current_user.id,
        seat_id=seat.id,
        status='active',
        start_time=now,
        end_time=now + timedelta(minutes=duration),
        check_in_deadline=now + timedelta(minutes=grace),
    )
    res.generate_qr_token()
    db.session.add(res)
    db.session.add(Notification(
        user_db_id=g.current_user.id,
        title='Seat Reserved',
        message=f'Seat {seat.seat_number} reserved. Please check in within {grace} minutes.',
    ))
    db.session.add(AuditLog(actor_db_id=g.current_user.id, action='RESERVE', details=f'{g.current_user.user_id} reserved {seat.seat_number}'))
    db.session.commit()
    return jsonify({'success': True, 'reservation': res.to_dict()}), 201


@seats_bp.route('/reservations/my', methods=['GET'])
@login_required
def my_reservations():
    expire_overdue()
    items = Reservation.query.filter_by(user_db_id=g.current_user.id).order_by(Reservation.created_at.desc()).all()
    return jsonify({'success': True, 'reservations': [r.to_dict() for r in items]}), 200


@seats_bp.route('/reservations/<int:res_id>/check-in', methods=['POST'])
@login_required
def check_in(res_id):
    res = db.session.get(Reservation, res_id)
    if not res or res.user_db_id != g.current_user.id:
        return jsonify({'success': False, 'error': 'Reservation not found.'}), 404
    if res.status != 'active':
        return jsonify({'success': False, 'error': f'Cannot check in (status: {res.status}).'}), 400
    now = utc_now()
    if now > res.check_in_deadline:
        res.status = 'expired'
        res.seat.status = 'available'
        db.session.commit()
        return jsonify({'success': False, 'error': 'Grace period expired; seat released.'}), 400

    res.status = 'checked_in'
    res.checked_in_at = now
    res.seat.status = 'occupied'
    db.session.add(AuditLog(actor_db_id=g.current_user.id, action='CHECK_IN', details=f'{g.current_user.user_id} checked in to {res.seat.seat_number}'))
    db.session.commit()
    return jsonify({'success': True, 'reservation': res.to_dict()}), 200


@seats_bp.route('/reservations/qr-check-in', methods=['POST'])
@login_required
def qr_check_in():
    data = request.get_json(silent=True) or {}
    qr_token = (data.get('qr_token') or '').strip()
    if not qr_token:
        return jsonify({'success': False, 'error': 'QR token is required.'}), 400
    res = Reservation.query.filter_by(qr_token=qr_token).first()
    if not res:
        return jsonify({'success': False, 'error': 'Invalid QR token.'}), 404
    if res.user_db_id != g.current_user.id and g.current_user.role != 'admin':
        return jsonify({'success': False, 'error': 'This QR belongs to another student.'}), 403
    if res.status != 'active':
        return jsonify({'success': False, 'error': f'QR already used or expired (status: {res.status}).'}), 400

    now = utc_now()
    res.status = 'checked_in'
    res.checked_in_at = now
    res.seat.status = 'occupied'
    db.session.add(AuditLog(actor_db_id=g.current_user.id, action='QR_CHECK_IN', details=f'QR check-in for {res.seat.seat_number}'))
    db.session.commit()
    return jsonify({'success': True, 'reservation': res.to_dict()}), 200


@seats_bp.route('/reservations/<int:res_id>/check-out', methods=['POST'])
@login_required
def check_out(res_id):
    res = db.session.get(Reservation, res_id)
    if not res or (res.user_db_id != g.current_user.id and g.current_user.role != 'admin'):
        return jsonify({'success': False, 'error': 'Reservation not found.'}), 404
    if res.status != 'checked_in':
        return jsonify({'success': False, 'error': 'Only checked-in sessions can check out.'}), 400

    res.status = 'completed'
    res.checked_out_at = utc_now()
    if res.seat.status != 'maintenance':
        res.seat.status = 'available'
    db.session.add(AuditLog(actor_db_id=g.current_user.id, action='CHECK_OUT', details=f'{res.user.user_id} checked out of {res.seat.seat_number}'))
    db.session.commit()
    return jsonify({'success': True, 'reservation': res.to_dict()}), 200


@seats_bp.route('/reservations/<int:res_id>', methods=['DELETE'])
@login_required
def cancel_reservation(res_id):
    res = db.session.get(Reservation, res_id)
    if not res or (res.user_db_id != g.current_user.id and g.current_user.role != 'admin'):
        return jsonify({'success': False, 'error': 'Reservation not found.'}), 404
    if res.status not in ('active', 'checked_in'):
        return jsonify({'success': False, 'error': 'Reservation cannot be cancelled.'}), 400

    res.status = 'cancelled'
    if res.seat.status != 'maintenance':
        res.seat.status = 'available'
    db.session.add(AuditLog(actor_db_id=g.current_user.id, action='CANCEL', details=f'Cancelled {res.seat.seat_number}'))
    db.session.commit()
    return jsonify({'success': True}), 200


@seats_bp.route('/notifications', methods=['GET'])
@login_required
def get_notifications():
    items = Notification.query.filter_by(user_db_id=g.current_user.id).order_by(Notification.created_at.desc()).limit(25).all()
    return jsonify({'success': True, 'notifications': [n.to_dict() for n in items]}), 200
