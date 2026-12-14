from datetime import timedelta
import secrets
from flask import Blueprint, request, jsonify, session, g
from app.auth import login_required
from app.extensions import db
from app.models import AuditLog, PasswordResetToken, User, utc_now

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')


@auth_bp.route('/login', methods=['POST'])
def login():
    data = request.get_json(silent=True) or {}
    user_id = (data.get('user_id') or '').strip().upper()
    password = data.get('password') or ''

    if not user_id or not password:
        return jsonify({'success': False, 'error': 'User ID and password are required.'}), 400

    user = User.query.filter_by(user_id=user_id).first()
    if not user or not user.check_password(password):
        return jsonify({'success': False, 'error': 'Invalid User ID or password.'}), 401

    if not user.is_active:
        return jsonify({'success': False, 'error': 'Account is deactivated. Contact the librarian.'}), 403

    session.clear()
    session['user_db_id'] = user.id
    session['role'] = user.role
    session.permanent = True

    db.session.add(AuditLog(actor_db_id=user.id, action='LOGIN', details=f'{user.user_id} signed in'))
    db.session.commit()

    return jsonify({'success': True, 'user': user.to_dict()}), 200


@auth_bp.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'success': True}), 200


@auth_bp.route('/me', methods=['GET'])
@login_required
def me():
    return jsonify({'success': True, 'user': g.current_user.to_dict()}), 200


@auth_bp.route('/change-password', methods=['POST'])
@login_required
def change_password():
    data = request.get_json(silent=True) or {}
    current_pw = data.get('current_password') or ''
    new_pw = data.get('new_password') or ''

    if not g.current_user.check_password(current_pw):
        return jsonify({'success': False, 'error': 'Current password is incorrect.'}), 400
    if len(new_pw) < 6:
        return jsonify({'success': False, 'error': 'New password must be at least 6 characters.'}), 400

    g.current_user.set_password(new_pw)
    g.current_user.must_change_password = False
    db.session.add(AuditLog(actor_db_id=g.current_user.id, action='PASSWORD_CHANGED', details=f'{g.current_user.user_id} updated password'))
    db.session.commit()
    return jsonify({'success': True, 'message': 'Password updated successfully.'}), 200


@auth_bp.route('/forgot-password', methods=['POST'])
def request_password_reset():
    """Request a secure, expiring reset token using User ID + verified contact."""
    data = request.get_json(silent=True) or {}
    user_id = (data.get('user_id') or '').strip().upper()
    contact = (data.get('contact') or '').strip().lower()

    if not user_id or not contact:
        return jsonify({'success': False, 'error': 'User ID and registered contact are required.'}), 400

    user = User.query.filter_by(user_id=user_id).first()
    if not user or user.contact.strip().lower() != contact or not user.is_active:
        return jsonify({'success': False, 'error': 'Verification failed. Contact your library administrator for assisted reset.'}), 400

    raw_token = secrets.token_urlsafe(16)
    expires_at = utc_now() + timedelta(minutes=15)
    PasswordResetToken.issue_for_user(user.id, raw_token, expires_at)
    db.session.add(AuditLog(actor_db_id=user.id, action='RESET_REQUESTED', details=f'Reset token issued for {user.user_id}'))
    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Identity verified. Use this one-time reset token within 15 minutes.',
        'reset_token': raw_token,
    }), 200


@auth_bp.route('/reset-password', methods=['POST'])
def reset_password_with_token():
    data = request.get_json(silent=True) or {}
    raw_token = (data.get('token') or '').strip()
    new_pw = data.get('new_password') or ''

    if not raw_token or len(new_pw) < 6:
        return jsonify({'success': False, 'error': 'Valid reset token and new password (min 6 chars) are required.'}), 400

    token_hash = PasswordResetToken.hash_token(raw_token)
    record = PasswordResetToken.query.filter_by(token_hash=token_hash).first()
    now = utc_now()

    if not record or record.used_at is not None or record.expires_at < now:
        return jsonify({'success': False, 'error': 'Reset token is invalid or expired.'}), 400

    user = db.session.get(User, record.user_db_id)
    if not user or not user.is_active:
        return jsonify({'success': False, 'error': 'Account unavailable.'}), 400

    user.set_password(new_pw)
    user.must_change_password = False
    record.used_at = now
    db.session.add(AuditLog(actor_db_id=user.id, action='PASSWORD_RESET', details=f'{user.user_id} reset password via token'))
    db.session.commit()
    return jsonify({'success': True, 'message': 'Password reset successful. You can now log in.'}), 200
