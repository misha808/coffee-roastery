/* Покращення інтерфейсу (lab09, крок 4). Сайт працює і без цього файла:
   повідомлення лишаються на сторінці, форми надсилаються як зазвичай. */
(function () {
  'use strict';

  // ---- Toast: кнопка закриття й автозникання (помилки не зникають самі) ----
  var CLOSE_SVG = '<svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg>';

  function dismiss(toast) {
    toast.classList.add('leaving');
    setTimeout(function () { toast.remove(); }, 220);
  }

  document.querySelectorAll('.toast').forEach(function (toast) {
    var close = document.createElement('button');
    close.type = 'button';
    close.className = 'toast-close';
    close.setAttribute('aria-label', 'Закрити повідомлення');
    close.innerHTML = CLOSE_SVG;
    close.addEventListener('click', function () { dismiss(toast); });
    toast.appendChild(close);

    if (!toast.classList.contains('error')) {
      var timer = setTimeout(function () { dismiss(toast); }, 5000);
      // Поки користувач читає (миша або фокус на повідомленні), таймер зупиняємо
      var stop = function () { clearTimeout(timer); };
      toast.addEventListener('mouseenter', stop);
      toast.addEventListener('focusin', stop);
    }
  });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') document.querySelectorAll('.toast').forEach(dismiss);
  });

  // ---- Підтвердження небезпечних дій: <form data-confirm="Текст питання"> ----
  // ---- Індикатор завантаження: кнопка показує спінер і блокується від подвійного кліку ----
  var bar = document.createElement('div');
  bar.className = 'page-loading';
  bar.setAttribute('aria-hidden', 'true');
  document.body.appendChild(bar);

  document.addEventListener('submit', function (event) {
    var form = event.target;
    var question = form.getAttribute('data-confirm');
    if (question && !window.confirm(question)) {
      event.preventDefault();
      return;
    }
    if (event.defaultPrevented) return;
    var button = event.submitter || form.querySelector('button[type="submit"]');
    if (button && !button.hasAttribute('data-no-loading')) {
      button.classList.add('is-loading');
      button.setAttribute('aria-busy', 'true');
      // Блокуємо після того, як браузер зібрав дані форми
      setTimeout(function () { button.disabled = true; }, 0);
    }
    bar.classList.add('go');
  });

  // Кнопка «Назад» повертає сторінку з кешу: знімаємо стан завантаження
  window.addEventListener('pageshow', function () {
    bar.classList.remove('go');
    document.querySelectorAll('.is-loading').forEach(function (button) {
      button.classList.remove('is-loading');
      button.removeAttribute('aria-busy');
      button.disabled = false;
    });
  });

  // ---- Доступність: після переходу фокус на змісті, щоб читачі екрана почали з нього ----
  if (location.hash === '#main') {
    var main = document.getElementById('main');
    if (main) main.focus();
  }
})();
