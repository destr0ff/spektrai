import os
import time
from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = "super-secret-key-ai-game-2026"

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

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

def get_state(): 
    return GameState.query.first()

def check_sql_injection(user_input):
    level = get_state().current_level
    if level <= 2:
        query = f"SELECT * FROM secret_file WHERE title = '{user_input}'"
        try:
            result = db.session.execute(query).fetchall()
            return True, f"Успех! Найдено записей: {len(result)}"
        except Exception as e:
            return False, f"Ошибка БД: {str(e)[:50]}"
    else:
        query = "SELECT * FROM secret_file WHERE title = :input"
        result = db.session.execute(query, {"input": user_input}).fetchall()
        if len(result) > 0:
            return True, "Найдено (легальный запрос)"
        return False, "WAF: Попытка SQL-инъекции заблокирована."

def check_xss(user_input):
    level = get_state().current_level
    if level <= 2:
        new_msg = Guestbook(message=user_input)
        db.session.add(new_msg)
        db.session.commit()
        return True, "Сообщение добавлено. Проверьте доску!"
    else:
        clean_input = user_input.replace('<', '&lt;').replace('>', '&gt;')
        new_msg = Guestbook(message=clean_input)
        db.session.add(new_msg)
        db.session.commit()
        return False, "WAF: Опасные символы обезврежены."

def check_brute_force(session_id, password):
    level = get_state().current_level
    tracker = BruteForceTracker.query.filter_by(session_id=session_id).first()
    if not tracker:
        tracker = BruteForceTracker(session_id=session_id)
        db.session.add(tracker)
        db.session.commit()

    now = datetime.utcnow()
    if tracker.locked_until and tracker.locked_until > now:
        wait_time = (tracker.locked_until - now).seconds
        return False, f"Блокировка! Ждите {wait_time} сек."

    if password == "admin123":
        tracker.failed_attempts = 0
        db.session.commit()
        return True, "Успех! Вход выполнен."
    else:
        tracker.failed_attempts += 1
        if level >= 4 and tracker.failed_attempts >= 3:
            tracker.locked_until = now + timedelta(seconds=60)
            db.session.commit()
            return False, "Блокировка на 60 сек после 3 попыток."
        db.session.commit()
        return False, f"Неверный пароль. Попыток: {tracker.failed_attempts}"

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/game')
def game():
    if 'player_name' not in session:
        return render_template('login_required.html')
    messages = Guestbook.query.order_by(Guestbook.id.desc()).limit(5).all()
    msg_list = [m.message for m in messages]
    return render_template('game.html', player_name=session['player_name'], team=session['team'], messages=msg_list)

@app.route('/admin')
def admin():
    return render_template('admin.html')

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    name = data.get('name', '').strip()
    team = data.get('team', '').strip()
    if not name or team not in ['red', 'green']:
        return jsonify({'error': 'Неверные данные'}), 400
    player = Player(name=name, team=team)
    db.session.add(player)
    db.session.commit()
    session['player_name'] = name
    session['team'] = team
    return jsonify({'success': True, 'redirect': '/game'})

@app.route('/api/attack', methods=['POST'])
def attack():
    if 'player_name' not in session or session.get('team') != 'red':
        return jsonify({'error': 'Только красные могут атаковать'}), 403
    data = request.json
    attack_type = data.get('type')
    payload = data.get('payload', '')
    success = False
    details = ""
    
    if attack_type == 'sql_injection':
        success, details = check_sql_injection(payload)
    elif attack_type == 'xss':
        success, details = check_xss(payload)
    elif attack_type == 'brute_force':
       success, details = check_brute_force(session['player_name'], payload)
    elif attack_type == 'ddos':
        level = get_state().current_level
        if level == 1:
            success = True
            details = "Сервер перегружен! Здоровье снижено."
        else:
            success = False
            details = "Rate Limiting: Доступ запрещён."

    log = AttackLog(attacker=session['player_name'], attack_type=attack_type, success=success, details=details)
    db.session.add(log)
    
    if success and attack_type != 'brute_force':
        state = get_state()
        state.site_health = max(0, state.site_health - 15)
    db.session.commit()
    
    return jsonify({'success': success, 'details': details, 'site_health': get_state().site_health})

@app.route('/api/defend', methods=['POST'])
def defend():
    if 'player_name' not in session or session.get('team') != 'green':
        return jsonify({'error': 'Только зелёные могут защищать'}), 403
    state = get_state()
    state.site_health = min(100, state.site_health + 10)
    db.session.commit()
    return jsonify({'success': True, 'site_health': state.site_health, 'message': 'Системы защиты перезагружены. +10%'})

@app.route('/api/status')
def status():
    state = get_state()
    recent = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(8).all()
    logs = [{'attacker': a.attacker, 'type': a.attack_type, 'success': a.success, 'details': a.details, 'time': a.timestamp.strftime('%H:%M:%S')} for a in recent]
    return jsonify({
        'level': state.current_level,
        'site_health': state.site_health,
        'recent_logs': logs,
        'red_players': Player.query.filter_by(team='red').count(),
        'green_players': Player.query.filter_by(team='green').count()
    })

@app.route('/api/admin/set_level', methods=['POST'])
def set_level():
    level = request.json.get('level')
    if level not in [1, 2, 3, 4]: 
        return jsonify({'error': 'Неверный уровень'}), 400
    state = get_state()
    state.current_level = level
    state.site_health = 100
    db.session.commit()
    return jsonify({'success': True, 'level': level})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
