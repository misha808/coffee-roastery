import os
import re
import sqlite3
from datetime import datetime

from flasgger import Swagger
from flask import Flask, render_template, request, session
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

import models
import security
from routes import account_bp, admin_bp, api_v1, api_v2, auth_bp, feedback_bp, shop_bp
from routes.api.common import ApiError, handle_api_error, handle_http_error, make_token
from routes.api.docs import SWAGGER_CONFIG, SWAGGER_TEMPLATE

app = Flask(__name__)
app.json.ensure_ascii = False  # кирилиця в JSON-відповідях читається як є, а не як \uXXXX
# Шлях до файлу БД зберігаємо в конфігурації (поруч з app.py, незалежно від поточної теки)
app.config['DATABASE'] = (os.environ.get('DATABASE_PATH') or os.environ.get('DATABASE')
                          or os.path.join(app.root_path, 'db.sqlite'))
os.makedirs(os.path.dirname(os.path.abspath(app.config['DATABASE'])), exist_ok=True)
# Ключ підписує сесію (кошик, вхід). Для реального сайту задайте власний через змінну середовища SECRET_KEY.
app.secret_key = os.environ.get('SECRET_KEY', 'dev-only-change-me')
# Адміністратор, який створюється при першому запуску
app.config['ADMIN_USERNAME'] = os.environ.get('ADMIN_USERNAME', 'admin')
app.config['ADMIN_PASSWORD'] = os.environ.get('ADMIN_PASSWORD', 'admin123')

# Cookie сесії недоступна для JavaScript (HttpOnly за замовчуванням) і не надсилається з чужих сайтів;
# за HTTPS увімкніть COOKIE_SECURE=1, щоб cookie ходила лише захищеним каналом
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = os.environ.get('COOKIE_SECURE') == '1'
if os.environ.get('BEHIND_PROXY') == '1':
    # Застосунок стоїть за Nginx: справжню адресу клієнта беремо із заголовка X-Forwarded-For
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
# CSRF-токени, заголовки безпеки, попередження про слабку конфігурацію
security.init_app(app, debug=os.environ.get('FLASK_DEBUG', '1') == '1')

# Закриваємо з'єднання з БД після кожного запиту
app.teardown_appcontext(models.close_db)

# Створюємо таблиці під час запуску (якщо їх ще немає)
with app.app_context():
    models.init_db()

app.register_blueprint(auth_bp)
app.register_blueprint(feedback_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(shop_bp)
app.register_blueprint(account_bp)
app.register_blueprint(api_v1)  # REST API, версія 1: /api/v1/...
app.register_blueprint(api_v2)  # REST API, версія 2: /api/v2/...

# Документація API (Swagger UI): http://127.0.0.1:5000/apidocs/
Swagger(app, config=SWAGGER_CONFIG, template=SWAGGER_TEMPLATE)

# Помилки API віддаємо у форматі JSON
app.register_error_handler(ApiError, handle_api_error)


app.jinja_env.globals['status_options'] = models.status_options
app.jinja_env.globals['cancellable'] = models.CLIENT_CANCELLABLE


@app.template_filter('money')
def money(value):
    """Форматує суму: 1299.9 -> '1299.90 грн'."""
    return f'{value:.2f} грн'


@app.template_filter('ink_on')
def ink_on(color):
    """Колір тексту (темний або білий), який читається на фоні `color` формату #rrggbb."""
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', color or ''):
        return '#ffffff'
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return '#1d1a16' if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else '#ffffff'


@app.context_processor
def inject_globals():
    """Змінні, доступні в усіх шаблонах."""
    return {
        'current_year': datetime.now().year,
        'cart_count': sum(session.get('cart', {}).values()),
        'is_admin': session.get('role') == 'admin',
        'username': session.get('username'),
        # id товарів в «Обраному» поточного користувача (для сердечок на картках)
        'favorite_ids': models.get_favorite_ids(session['user_id']) if 'user_id' in session else set(),
    }


@app.route('/')
def home():
    return render_template(
        'home.html',
        roasts=models.get_roasts(),
        products=models.get_products(sort='new')[:3],
        reviews=models.get_feedback(limit=3),
    )



@app.route('/api-demo')
def api_demo():
    # Для входу через сайт видаємо підписаний токен API: JavaScript надсилає його
    # в заголовку Authorization, тож POST /api/v1/products лишається захищеним.
    token = make_token(session['user_id']) if 'user_id' in session else None
    return render_template('api-demo.html', api_token=token)

@app.route('/health')
def health():
    """Перевірка працездатності для Docker health check: чи відповідає застосунок і чи доступна БД."""
    try:
        models.get_db().execute('SELECT 1').fetchone()
    except sqlite3.Error as error:
        return {'status': 'unhealthy', 'database': 'unavailable', 'error': str(error)}, 500
    return {'status': 'healthy', 'database': 'connected'}, 200


@app.errorhandler(HTTPException)
def error_page(error):
    """Для адрес /api/... — JSON, для сайту — HTML-сторінка помилки."""
    if request.path.startswith('/api/'):
        return handle_http_error(error)
    if error.code in (400, 403, 404, 429):
        return render_template('error.html', error=error), error.code
    return error


if __name__ == '__main__':
    # Локально: http://127.0.0.1:5000 з debug (як раніше). У контейнері замість цього працює gunicorn,
    # а для режиму розробки в Docker (compose.dev.yaml) задаються FLASK_HOST=0.0.0.0 і FLASK_DEBUG=1.
    app.run(host=os.environ.get('FLASK_HOST', '127.0.0.1'),
            port=int(os.environ.get('PORT', 5000)),
            debug=os.environ.get('FLASK_DEBUG', '1') == '1')
