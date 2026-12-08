import os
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
    payload = db.Column(db.String(200))
    success = db.Column(db.Boolean)
    details = db.Column(db.String(500))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class GameState(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    current_level = db.Column(db.Integer, default=1)
    site_health = db.Column(db.Integer, default=100)
    server_load = db.Column(db.Integer, default=0)
    waf_active = db.Column(db.Boolean, default=False)
    ratelimit_active = db.Column(db.Boolean, default=False)
    reboot_cooldown = db.Column(db.DateTime, nullable=True)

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

# Автоматическое создание таблиц и миграция
with app.app_context():
    db.create_all()
    
    # Проверяем наличие нужных колонок и добавляем если нет
    try:
        GameState.query.first()
    except:
        db.session.execute("ALTER TABLE game_state ADD COLUMN server_load INTEGER DEFAULT 0")
        db.session.execute("ALTER TABLE game_state ADD COLUMN waf_active BOOLEAN DEFAULT 0")
        db.session.execute("ALTER TABLE game_state ADD COLUMN ratelimit_active BOOLEAN DEFAULT 0")
        db.session.execute("ALTER TABLE game_state ADD COLUMN reboot_cooldown DATETIME")
        db.session.commit()
    
    try:
        AttackLog.query.first()
    except:
        db.session.execute("ALTER TABLE attack_log ADD COLUMN payload VARCHAR(200)")
        db.session.commit()
    
    if not GameState.query.first():
        db.session.add(GameState(current_level=1, site_health=100, server_load=0))
    if not SecretFile.query.first():
        db.session.add(SecretFile(title="Пароль от Wi-Fi", content="SuperSecret123"))
        db.session.add(SecretFile(title="Домашка по ИИ", content="Сделать сайт с ИИ"))
    if not Guestbook.query.first():
        db.session.add(Guestbook(message="System initialized. Waiting for connections..."))
    db.session.commit()

def get_state(): return GameState.query.first()

def format_log_console(attacker, attack_type, payload, success, details):
    time_str = datetime.utcnow().strftime('%H:%M:%S')
    status = "✅ BLOCKED" if not success else "❌ BREACHED"
    return f"[{time_str}] root@server:~# detect_attack --type={attack_type.upper()} --user='{attacker}' --payload='{payload}' [{status}] -> {details}"

def check_sql_injection(user_input, attacker):
    state = get_state()
    if state.current_level >= 3 or state.waf_active:
        query = "SELECT * FROM secret_file WHERE title = :input"
        result = db.session.execute(query, {"input": user_input}).fetchall()
        if len(result) > 0:
            return True, "Легальный запрос разрешен", format_log_console(attacker, 'SQLi', user_input, True, "Allowed")
        return False, "WAF blocked SQL injection", format_log_console(attacker, 'SQLi', user_input, False, "WAF BLOCKED")
    else:
        query = f"SELECT * FROM secret_file WHERE title = '{user_input}'"
        try:
            result = db.session.execute(query).fetchall()
            return True, f"Found {len(result)} records", format_log_console(attacker, 'SQLi', user_input, True, "SUCCESS")
        except Exception as e:
            return False, "DB Error", format_log_console(attacker, 'SQLi', user_input, False, "DB ERROR")

def check_xss(user_input, attacker):
    state = get_state()
    if state.current_level >= 3 or state.waf_active:
        clean_input = user_input.replace('<', '&lt;').replace('>', '&gt;')
        new_msg = Guestbook(message=clean_input)
        db.session.add(new_msg)
        db.session.commit()
        return False, "WAF sanitized input", format_log_console(attacker, 'XSS', user_input, False, "SANITIZED")
    else:
        new_msg = Guestbook(message=user_input)
        db.session.add(new_msg)
        db.session.commit()
        return True, "Payload executed", format_log_console(attacker, 'XSS', user_input, True, "EXECUTED")

def check_brute_force(session_id, password, attacker):
    state = get_state()
    tracker = BruteForceTracker.query.filter_by(session_id=session_id).first()
    if not tracker:
        tracker = BruteForceTracker(session_id=session_id)
        db.session.add(tracker)
        db.session.commit()

    now = datetime.utcnow()
    if tracker.locked_until and tracker.locked_until > now:
        wait = (tracker.locked_until - now).seconds
        return False, f"Locked. Wait {wait}s", format_log_console(attacker, 'BRUTE', '***', False, f"LOCKED ({wait}s)")

    if password == "admin123":
        tracker.failed_attempts = 0
        db.session.commit()
        return True, "Access GRANTED", format_log_console(attacker, 'BRUTE', password, True, "GRANTED")
    else:
        tracker.failed_attempts += 1
        if state.current_level >= 4 and tracker.failed_attempts >= 3:
            tracker.locked_until = now + timedelta(seconds=30)
            db.session.commit()
            return False, "Account locked (30s)", format_log_console(attacker, 'BRUTE', password, False, "LOCKED 30s")
        db.session.commit()
        return False, f"Invalid password ({tracker.failed_attempts}/3)", format_log_console(attacker, 'BRUTE', password, False, "FAILED")

@app.route('/')
def index(): return render_template('index.html')

@app.route('/game')
def game():
    if 'player_name' not in session: return render_template('login_required.html')
    messages = Guestbook.query.order_by(Guestbook.id.desc()).limit(5).all()
    return render_template('game.html', player_name=session['player_name'], team=session['team'], messages=[m.message for m in messages])

@app.route('/admin')
def admin(): return render_template('admin.html')

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    name, team = data.get('name', '').strip(), data.get('team', '').strip()
    if not name or team not in ['red', 'green']: return jsonify({'error': 'Invalid'}), 400
    db.session.add(Player(name=name, team=team))
    db.session.commit()
    session['player_name'], session['team'] = name, team
    return jsonify({'success': True, 'redirect': '/game'})

@app.route('/api/attack', methods=['POST'])
def attack():
    if 'player_name' not in session or session.get('team') != 'red': return jsonify({'error': 'Red only'}), 403
    data = request.json
    attack_type, payload = data.get('type'), data.get('payload', '')
    attacker = session['player_name']
    success, details, console_log = False, "", ""
    
    if attack_type == 'sql_injection': success, details, console_log = check_sql_injection(payload, attacker)
    elif attack_type == 'xss': success, details, console_log = check_xss(payload, attacker)
    elif attack_type == 'brute_force': success, details, console_log = check_brute_force(session['player_name'], payload, attacker)
    elif attack_type == 'ddos':
        state = get_state()
        if state.current_level >= 2 or state.ratelimit_active:
            success, details = False, "Rate limiting dropped packets"
            console_log = format_log_console(attacker, 'DDOS', 'FLOOD', False, "DROPPED")
        else:
            success, details = True, "Server overwhelmed"
            console_log = format_log_console(attacker, 'DDOS', 'FLOOD', True, "OVERWHELMED")

    log = AttackLog(attacker=attacker, attack_type=attack_type, payload=payload[:30], success=success, details=console_log)
    db.session.add(log)
    
    state = get_state()
    if success and attack_type != 'brute_force':
        state.site_health = max(0, state.site_health - 15)
    state.server_load = min(100, state.server_load + 10)
    
    if state.server_load >= 100:
        state.site_health = 0
    
    db.session.commit()
    return jsonify({'success': success, 'details': details, 'console_log': console_log, 'site_health': state.site_health, 'server_load': state.server_load})

@app.route('/api/defend', methods=['POST'])
def defend():
    if 'player_name' not in session or session.get('team') != 'green': return jsonify({'error': 'Green only'}), 403
    data = request.json
    action = data.get('action')
    state = get_state()
    now = datetime.utcnow()
    
    msg = ""
    if action == 'waf':
        state.waf_active = not state.waf_active
        msg = f"WAF {'ACTIVATED' if state.waf_active else 'DEACTIVATED'}"
    elif action == 'ratelimit':
        state.ratelimit_active = not state.ratelimit_active
        msg = f"Rate Limiting {'ACTIVATED' if state.ratelimit_active else 'DEACTIVATED'}"
    elif action == 'reboot':
        if state.reboot_cooldown and state.reboot_cooldown > now:
            wait = (state.reboot_cooldown - now).seconds
            return jsonify({'error': f"Reboot cooldown: {wait}s"}), 400
        state.site_health = 100
        state.server_load = 0
        state.reboot_cooldown = now + timedelta(seconds=30)
        msg = "SYSTEM REBOOTED. Load cleared. Health restored."
    elif action == 'clear_guestbook':
        Guestbook.query.delete()
        db.session.add(Guestbook(message="Guestbook cleared by defender"))
        msg = "Guestbook cleared. XSS payloads removed."
    
    if action != 'clear_guestbook':
        state.server_load = max(0, state.server_load - 5)
    db.session.commit()
    
    console_log = f"[{now.strftime('%H:%M:%S')}] admin@server:~# defense_protocol --action={action} [{msg}]"
    log = AttackLog(attacker="SYSTEM", attack_type="DEFENSE", payload=action, success=True, details=console_log)
    db.session.add(log)
    db.session.commit()
    
    return jsonify({'success': True, 'message': msg, 'site_health': state.site_health, 'server_load': state.server_load, 'waf': state.waf_active, 'ratelimit': state.ratelimit_active, 'reboot_cd': state.reboot_cooldown.strftime('%H:%M:%S') if state.reboot_cooldown else None})

@app.route('/api/status')
def status():
    state = get_state()
    recent = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(12).all()
    logs = [a.details for a in recent]
    
    return jsonify({
        'level': state.current_level,
        'site_health': state.site_health,
        'server_load': state.server_load,
        'waf': state.waf_active,
        'ratelimit': state.ratelimit_active,
        'recent_logs': logs,
        'red_players': Player.query.filter_by(team='red').count(),
        'green_players': Player.query.filter_by(team='green').count()
    })

@app.route('/api/admin/set_level', methods=['POST'])
def set_level():
    level = request.json.get('level')
    if level not in [1, 2, 3, 4]: return jsonify({'error': 'Invalid'}), 400
    state = get_state()
    state.current_level = level
    state.site_health = 100
    state.server_load = 0
    db.session.commit()
    return jsonify({'success': True, 'level': level})

@app.route('/api/admin/reset_db', methods=['POST'])
def reset_db():
    """Полный сброс базы данных"""
    try:
        db.session.query(AttackLog).delete()
        db.session.query(Player).delete()
        db.session.query(SecretFile).delete()
        db.session.query(Guestbook).delete()
        db.session.query(BruteForceTracker).delete()
        db.session.query(GameState).delete()
        db.session.commit()
        
        db.session.add(GameState(current_level=1, site_health=100, server_load=0))
        db.session.add(SecretFile(title="Пароль от Wi-Fi", content="SuperSecret123"))
        db.session.add(SecretFile(title="Домашка по ИИ", content="Сделать сайт с ИИ"))
        db.session.add(Guestbook(message="System reset. All data cleared."))
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'База данных полностью сброшена'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/admin/clear_guestbook', methods=['POST'])
def admin_clear_guestbook():
    """Быстрая очистка гостевой книги от XSS"""
    Guestbook.query.delete()
    db.session.add(Guestbook(message="Guestbook cleared by admin"))
    db.session.commit()
    return jsonify({'success': True, 'message': 'Гостевая книга очищена'})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
