# Creator Dashboard — TODO

## Сделано
- [x] Фундамент: структура проекта, БД, миграции, конфиг
- [x] YouTube коллектор (API Key) + метрики по видео + комментарии
- [x] YouTube Analytics API (OAuth2) — импорт истории с первого дня
- [x] Instagram коллектор (instagrapi, вход по sessionid)
- [x] FastAPI + дашборд (тёмная тема, графики по всем метрикам)
- [x] Лента комментариев (хронологическая, из всех платформ)
- [x] Выбор конкретных дат (date picker)
- [x] CLI для терминала (add, collect, show, delta, videos, accounts)

## В процессе
- [ ] TikTok коллектор
- [ ] APScheduler — автосбор каждые 6 часов

## Запланировано
- [ ] Зарегистрироваться на Meta Developer (developers.facebook.com)
  - Подтвердить номер телефона
  - Создать приложение → добавить Instagram Graph API
  - Получить токен с правами instagram_basic + instagram_manage_insights
  - Дополнить Instagram коллектор: подтягивать reach, impressions, profile views за 30 дней
- [ ] Деплой на VPS — дашборд работает удалённо, не с локалки
  - Выбрать VPS (Hetzner CX11 ~$4/мес или аналог)
  - Установить Python 3.11+, Nginx, certbot
  - Перенести проект, настроить .env с токенами
  - systemd сервис для uvicorn (автозапуск при перезагрузке)
  - Nginx reverse proxy + HTTPS (Let's Encrypt)
  - instagrapi работает с сервера (sessionid обновлять при истечении)
  - APScheduler крутится на сервере 24/7 — автосбор без участия
  - cron бэкап БД ежедневно
  - Мониторинг uptime (UptimeRobot, бесплатно)
- [ ] Модуль портфеля продуктов (отдельное ТЗ)
- [ ] Learning Map (отдельное ТЗ)
