import os
from app import create_app
from app.extensions import db
from app.seed import seed_seats, seed_initial_users

env_mode = os.environ.get('FLASK_ENV', 'production')
app = create_app(env_mode)

with app.app_context():
    db.create_all()
    seed_seats()
    seed_initial_users(include_dev_defaults=(env_mode != 'production'))
