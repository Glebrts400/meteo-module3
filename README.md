# Метеостанция — заготовка

Flask + SQLite + scikit-learn. Имитация климат-системы с ручным и автоматическим режимами.

## Запуск

```bash
python init_db.py # уже сделано, Вам это не нужно
python app.py
```

Приложение: http://127.0.0.1:5000

## Внутри

- `app.py` — серверная часть
- `climate.py` — климат-логика
- `data_gen.py` — генератор показаний
- `init_db.py` — создаёт `meteo.db` и `model.pkl`
- `meteo.db` — база SQLite
- `model.pkl` — обученная модель 
- `templates/index.html` — HTML-шаблон
- `static/style.css` — таблица стилей
- `static/script.js` — клиентский скрипт

## Задание

В интерфейсе — пустой блок для дообучения модели. Добавить рабочие кнопку, статус дообучения, таблицу логов. В `app.py` — `POST /api/train` и `GET /api/training_logs`. Модель дообучать, а не обучать заново. Данные для обучения брать из data_gen.py.
