"""Захист застосунку: CSRF, обмеження спроб входу, заголовки безпеки, перевірка конфігурації."""
import hmac
import math
import secrets
import time
from collections import defaultdict, deque

from flask import abort, current_app, request, session

# ----------------------------------------------------------------------------- CSRF
# Атака CSRF: зловмисний сайт змушує браузер залогіненого користувача надіслати POST-форму
# на наш сайт (браузер сам додає куки сесії). Захист: у кожну форму вставляємо секретний
# токен, який знає лише наша сторінка, і перевіряємо його при надсиланні.

CSRF_FIELD = 'csrf_token'
CSRF_HEADER = 'X-CSRF-Token'
SAFE_METHODS = {'GET', 'HEAD', 'OPTIONS'}


def csrf_token():
    """Токен поточної сесії (створюється при першому зверненні). Доступний у шаблонах як csrf_token()."""
    token = session.get('_csrf')
    if not token:
        token = session['_csrf'] = secrets.token_hex(16)
    return token


def check_csrf():
    """before_request: відхиляє POST-запити сайту без правильного токена (код 400)."""
    if not current_app.config.get('CSRF_ENABLED', True):
        return
    if request.method in SAFE_METHODS or request.path.startswith('/api/'):
        return  # API авторизується заголовком Authorization, а не куками, тому CSRF до нього не застосовний
    sent = request.form.get(CSRF_FIELD) or request.headers.get(CSRF_HEADER, '')
    expected = session.get('_csrf', '')
    # Порівнюємо байти: compare_digest для рядків із кирилицею кидає TypeError (було б 500 замість 400)
    if not expected or not hmac.compare_digest(sent.encode(), expected.encode()):
        abort(400)


# ------------------------------------------------------------- обмеження спроб входу

class LoginLimiter:
    """Блокує підбір пароля: не більше `max_attempts` невдалих входів для пари (IP, логін)
    і не більше `ip_max_attempts` з одного IP за вікно `window` секунд.

    Лічильники зберігаються в пам'яті процесу. Це підходить, поки працює один процес gunicorn
    (як у нашому Dockerfile); для кількох процесів потрібне спільне сховище (наприклад, Redis).
    """

    def __init__(self, max_attempts=5, window=300, ip_max_attempts=20, clock=time.monotonic):
        self.max_attempts, self.window, self.ip_max_attempts = max_attempts, window, ip_max_attempts
        self.clock = clock
        self._failures = defaultdict(deque)

    def _recent(self, key):
        attempts, now = self._failures[key], self.clock()
        while attempts and now - attempts[0] >= self.window:
            attempts.popleft()
        return attempts

    def retry_after(self, ip, username):
        """Скільки секунд чекати до наступної спроби (0, якщо входити можна)."""
        waits = []
        for key, limit in (((ip, username.lower()), self.max_attempts), ((ip, None), self.ip_max_attempts)):
            attempts = self._recent(key)
            if len(attempts) >= limit:
                waits.append(attempts[0] + self.window - self.clock())
        return math.ceil(max(waits)) if waits else 0

    def register_failure(self, ip, username):
        now = self.clock()
        self._failures[(ip, username.lower())].append(now)
        self._failures[(ip, None)].append(now)

    def reset(self, ip, username):
        """Успішний вхід обнуляє лічильник для цього логіна."""
        self._failures.pop((ip, username.lower()), None)

    def clear(self):
        self._failures.clear()


login_limiter = LoginLimiter()


def client_ip():
    return request.remote_addr or 'unknown'


# ------------------------------------------------------------------ заголовки безпеки

CSP = ("default-src 'self'; img-src 'self' data:; "
       "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src 'self' https://fonts.gstatic.com; script-src 'self' 'unsafe-inline'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
CSP_EXEMPT = ('/apidocs', '/flasgger_static', '/apispec', '/oauth2-redirect')  # Swagger UI потребує inline-скриптів


def add_security_headers(response):
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'DENY')  # сторінку не можна вбудувати в чужий iframe
    response.headers.setdefault('Referrer-Policy', 'same-origin')
    response.headers.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
    if not request.path.startswith(CSP_EXEMPT):
        response.headers.setdefault('Content-Security-Policy', CSP)
    if request.is_secure:
        response.headers.setdefault('Strict-Transport-Security', 'max-age=31536000')
    return response


# ---------------------------------------------------------------- перевірка конфігурації

WEAK_SECRET_KEYS = {'', 'dev-only-change-me', 'change-this-to-random-string'}
WEAK_ADMIN_PASSWORDS = {'', 'admin', 'admin123', 'password', '123456', 'change-me-please'}


def config_warnings(secret_key, admin_password, debug):
    """Попередження про небезпечні значення. У режимі розробки (debug) їх немає."""
    if debug:
        return []
    warnings = []
    if secret_key in WEAK_SECRET_KEYS or len(secret_key) < 16:
        warnings.append('SECRET_KEY слабкий або стандартний: сесії можна підробити. '
                        'Згенеруйте: python -c "import secrets; print(secrets.token_hex(32))"')
    if admin_password in WEAK_ADMIN_PASSWORDS:
        warnings.append('ADMIN_PASSWORD стандартний: змініть його в .env (діє при створенні нової бази).')
    return warnings


def init_app(app, debug):
    app.config.setdefault('CSRF_ENABLED', True)
    app.jinja_env.globals['csrf_token'] = csrf_token
    app.before_request(check_csrf)
    app.after_request(add_security_headers)
    for warning in config_warnings(app.secret_key, app.config['ADMIN_PASSWORD'], debug):
        app.logger.warning('Безпека: %s', warning)
