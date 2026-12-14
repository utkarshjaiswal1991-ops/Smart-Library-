import os
from app import create_app
from app.extensions import db
from app.seed import seed_seats, seed_initial_users

env_mode = os.environ.get('FLASK_ENV', 'development')
app = create_app(env_mode)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed_seats()
        seed_initial_users(include_dev_defaults=True)

    port = int(os.environ.get('PORT', 5000))
    host = os.environ.get('HOST', '127.0.0.1')
    print(f"Smart Library running on http://{host}:{port}")
    app.run(host=host, port=port, debug=app.config.get('DEBUG', False))
