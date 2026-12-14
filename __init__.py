import os
from flask import Flask, render_template, jsonify
from werkzeug.middleware.proxy_fix import ProxyFix
from app.config import config_by_name, normalize_database_url
from app.extensions import db, cors


def create_app(config_name=None, test_config=None):
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'development')

    app = Flask(__name__, template_folder='templates', static_folder='static')
    app.config.from_object(config_by_name.get(config_name, config_by_name['default']))

    if test_config:
        app.config.update(test_config)

    if config_name == 'production' and not test_config:
        env_secret = os.environ.get('SECRET_KEY')
        if env_secret:
            app.config['SECRET_KEY'] = env_secret
        env_db = normalize_database_url(os.environ.get('DATABASE_URL'))
        if env_db:
            app.config['SQLALCHEMY_DATABASE_URI'] = env_db
        if not app.config.get('SECRET_KEY'):
            raise RuntimeError('SECRET_KEY environment variable is required in production.')
        if not app.config.get('SQLALCHEMY_DATABASE_URI'):
            raise RuntimeError('DATABASE_URL environment variable is required in production.')
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    db.init_app(app)
    cors.init_app(app)

    from app.routes.auth import auth_bp
    from app.routes.seats import seats_bp
    from app.routes.admin import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(seats_bp)
    app.register_blueprint(admin_bp)

    @app.route('/')
    @app.route('/login')
    def login_page():
        return render_template('login.html')

    @app.route('/dashboard')
    def dashboard_page():
        return render_template('dashboard.html')

    @app.route('/admin')
    def admin_page():
        return render_template('admin.html')

    @app.errorhandler(404)
    def not_found(_):
        return jsonify({'success': False, 'error': 'Resource not found.'}), 404

    return app
