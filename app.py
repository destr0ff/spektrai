import os
import time
from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

app = Flask(__name__)
app.secret_key = "super-secret-key-ai-game-2026"

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# === ТАБЛИЦЫ ===
class Player(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    team = db.Column(db.String(10), nullable=False)

class AttackLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    attacker = db.Column(db.String(50))
    attack_type = db.Column(db.String(50))
    success = db.Column(db.Boolean)
    details = db.Column(db.String(200))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class GameState(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    current_level = db.Column(db.Integer, default=1)
    site_health = db.Column(db.Integer, default=100)

# Новые таблицы для реальных атак
class SecretFile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100))
    content = db.Column(db.String(200))

class Guestbook(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    message = db.Column(db.String(500))

class BruteForceTracker(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(100))
    failed_attempts = db.Column(db.Integer, default=0)
    locked_until = db.Column(db.DateTime, nullable=True)

# Инициализация базы
with app.app_context():
    db.create_all()
    if not GameState.query.first():
        db.session.add(GameState(current_level=1, site_health=100))
    if not SecretFile.query.first():
        db.session.add(SecretFile(title="Пароль от Wi-Fi", content="SuperSecret123"))
        db.session.add(SecretFile(title="Домашка по ИИ", content="Сделать сайт с ИИ"))
    if not Guestbook.query.first():
        db.session.add(Guestbook(message="Добро пожаловать на сайт!"))
    db.session.commit()

def get_state(): return GameState.query.first()

# === РЕАЛЬНЫЕ ПРОВЕРКИ АТАК ПО УРОВНЯМ ===
def check_sql_injection(user_input):
    level = get_state().current_level
    if level <= 2:
        # УЯЗВИМОСТЬ: Прямая подстановка строки (Реальная SQL-инъекция!)
        # Если ввести: ' OR '1'='1
        query = f"SELECT * FROM secret_file WHERE title = '{user_input}'"
        try:
            result = db.session.execute(query).fetchall()
            return True, f"Успех! Найдено записей: {len(result)}"
        except Exception as e:
            return False, f"Ошибка базы данных (но защита не сработала): {str(e)[:50]}"
    else:
        # ЗАЩИТА: Параметризованный запрос (Реальная защита!)
        query = "SELECT * FROM secret_file WHERE title = :input"
        result = db.session.execute(query, {"input": user_input}).fetchall()
        if len(result) > 0:
            return True, "Найдено (легальный запрос)"
        return False, "WAF: Обнаружена попытка SQL-инъекции. Запрос заблокирован."

def check_xss(user_input):
    level = get_state().current_level
    if level <= 2:
        # УЯЗВИМОСТЬ: Сохраняем и отдаём как есть
        new_msg = Guestbook(message=user_input)
        db.session.add(new_msg)
        db.session.commit()
        return True, "Сообщение добавлено. Проверьте доску объявлений!"
    else:
        # ЗАЩИТА: Очистка от HTML-тегов (Реальная защита!)
        clean_input = user_input.replace('<', '&lt;').replace('>', '&gt;')
        new_msg = Guestbook(message=clean_input)
        db.session.add(new_msg)
        db.session.commit()
        return False, "WAF: Опасные символы < и > были обезврежены."

def check_brute_force(session_id, password):
    level = get_state().current_level
    tracker = BruteForceTracker.query.filter_by(session_id=session_id).first()
    if not tracker:
        tracker = BruteForceTracker(session_id=session_id)
        db.session.add(tracker)
        db.session.commit()

    now = datetime.utcnow()
    if tracker.locked_until and tracker.locked_until > now:
        return False, f"Блокировка! Попробуйте через {(tracker.locked_until - now).seconds} сек."

    if password == "admin123": # Правильный пароль
        tracker.failed_attempts = 0
        db.session.commit()
        return True, "Успех! Вы вошли как администратор."
    else:
        tracker.failed_attempts += 1
        if level >= 4 and tracker.failed_attempts >= 3:
            from datetime import timedelta
            tracker.locked_until = now + timedelta(seconds=60) # Блокировка на 60 сек
            db.session.commit()
            return False, "Защита: Аккаунт заблокирован на 60 секунд после 3 попы
