"""Особистий кабінет (крок 3, lab09): профіль і зміна пароля, скасування замовлення,
«Обране», сторінка товару з оцінками."""
from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, session, url_for)

import models
from security import client_ip, login_limiter
from .auth import login_required, safe_next

account_bp = Blueprint('account', __name__)


# ------------------------------------------------------------------ профіль

@account_bp.route('/profile')
@login_required
def profile():
    info = models.get_profile(session['user_id'])
    if info is None:  # користувача видалили, а сесія лишилася
        session.clear()
        return redirect(url_for('auth.login'))
    return render_template('profile.html', info=info)


@account_bp.route('/profile/password', methods=['POST'])
@login_required
def change_password():
    # Той самий захист від підбору, що й на вході: старий пароль теж можна вгадувати
    key = 'pw:' + session['username']
    wait = login_limiter.retry_after(client_ip(), key)
    if wait:
        flash(f'Забагато невдалих спроб. Спробуйте через {-(-wait // 60)} хв.', 'error')
        return redirect(url_for('account.profile')), 303
    try:
        models.change_password(session['user_id'], request.form.get('old_password', ''),
                               request.form.get('new_password', ''), request.form.get('confirm', ''))
    except models.AccountError as error:
        if 'Поточний пароль' in str(error):
            login_limiter.register_failure(client_ip(), key)
        flash(str(error), 'error')
    else:
        login_limiter.reset(client_ip(), key)
        flash('Пароль змінено.', 'success')
    return redirect(url_for('account.profile'))


# ---------------------------------------------------- скасування замовлення

@account_bp.route('/orders/<int:order_id>/cancel', methods=['POST'])
@login_required
def cancel_order(order_id):
    try:
        models.cancel_order_by_client(order_id, session['user_id'])
        flash(f'Замовлення №{order_id} скасовано.', 'success')
    except models.AccountError as error:
        flash(str(error), 'error')
    return redirect(url_for('shop.orders'))


# ------------------------------------------------------------------- обране

@account_bp.route('/favorites')
@login_required
def favorites():
    return render_template('favorites.html', products=models.get_favorites(session['user_id']))


@account_bp.route('/favorites/toggle/<int:product_id>', methods=['POST'])
@login_required
def toggle_favorite(product_id):
    try:
        added = models.toggle_favorite(session['user_id'], product_id)
    except models.AccountError as error:
        flash(str(error), 'error')
    else:
        flash('Додано в обране.' if added else 'Прибрано з обраного.', 'success')
    return redirect(safe_next(request.form.get('next')))


# ------------------------------------------------------ товар та його оцінки

@account_bp.route('/product/<int:product_id>')
def product(product_id):
    item = models.get_product(product_id)
    if item is None:
        abort(404)
    uid = session.get('user_id')
    return render_template(
        'product.html', p=item,
        breakdown=models.get_rating_breakdown(product_id),
        my_rating=models.get_user_rating(uid, product_id) if uid else None,
        can_rate=bool(uid) and models.has_purchased(uid, product_id),
    )


@account_bp.route('/product/<int:product_id>/rate', methods=['POST'])
@login_required
def rate(product_id):
    try:
        models.rate_product(session['user_id'], product_id, request.form.get('stars'))
        flash('Дякуємо за оцінку!', 'success')
    except models.AccountError as error:
        flash(str(error), 'error')
    return redirect(url_for('account.product', product_id=product_id))
