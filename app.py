import os
import re
import random
import string
from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = "cyber-siege-2026-ultra"
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# === МОДЕЛИ ===
class Player(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    team = db.Column(db.String(10), nullable=False)
    cp = db.Column(db.Integer, default=100)
    last_cp_regen = db.Column(db.DateTime, default=datetime.utcnow)
    blacklisted_until = db.Column(db.DateTime, nullable=True)
    is_saboteur = db.Column(db.Boolean, default=False)

class AttackLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    player = db.Column(db.String(50))
    team = db.Column(db.String(10))
    command = db.Column(db.String(300))
    output = db.Column(db.String(500))
    success = db.Column(db.Boolean)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class GameState(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    level = db.Column(db.Integer, default=1)
    site_health = db.Column(db.Integer, default=100)
    server_load = db.Column(db.Integer, default=0)
    brute_progress = db.Column(db.Integer, default=0)
    brute_target_pass = db.Column(db.String(20), default="")
    brute_cracked_by = db.Column(db.String(50), nullable=True)
    saboteur_active = db.Column(db.Boolean, default=False)
    last_sabotage_tick = db.Column(db.DateTime, nullable=True)
    reboot_cooldown = db.Column(db.DateTime, nullable=True)

class ModuleDefense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    module = db.Column(db.String(20), unique=True)
    integrity = db.Column(db.Integer, default=0)
    patched_by = db.Column(db.String(500), default="")

class SecretFile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100))
    content = db.Column(db.String(200))

class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    text = db.Column(db.String(300))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

with app.app_context():
    db.create_all()
    if not GameState.query.first():
        pw = ''.join(random.choices(string.digits, k=6))
        db.session.add(GameState(level=1, site_health=100, server_load=0, brute_target_pass=pw))
    for mod in ['sql', 'xss', 'auth', 'net']:
        if not ModuleDefense.query.filter_by(module=mod).first():
            db.session.add(ModuleDefense(module=mod))
    if not SecretFile.query.first():
        db.session.add(SecretFile(title="admin_creds", content="user:admin pass:admin123"))
    db.session.commit()

# === УТИЛИТЫ ===
def get_state(): return GameState.query.first()
def get_player(): return Player.query.filter_by(name=session.get('player_name')).first()

def regen_cp(player):
    now = datetime.utcnow()
    if player.last_cp_regen:
        elapsed = (now - player.last_cp_regen).total_seconds()
        regen = int(elapsed // 10) * 10
        if regen > 0:
            player.cp = min(100, player.cp + regen)
            player.last_cp_regen = now

def parse_command(cmd_str):
    """Парсит команду вида 'scan --target=db --level=high'"""
    parts = cmd_str.strip().split()
    if not parts: return None, {}
    cmd = parts[0].lower()
    flags = {}
    for p in parts[1:]:
        if p.startswith('--'):
            if '=' in p:
                k, v = p[2:].split('=', 1)
                flags[k] = v.strip('"\'')
            else:
                flags[p[2:]] = True
    return cmd, flags

def log_action(player, team, command, output, success):
    entry = AttackLog(player=player, team=team, command=command, output=output[:500], success=success)
    db.session.add(entry)
    db.session.commit()

def sabotage_tick():
    """Проверяет и применяет урон от саботажника"""
    state = get_state()
    if state.saboteur_active and state.last_sabotage_tick:
        now = datetime.utcnow()
        if (now - state.last_sabotage_tick).total_seconds() >= 30:
            state.site_health = max(0, state.site_health - 5)
            state.last_sabotage_tick = now
            db.session.commit()
            return True
    return False

# === КОМАНДЫ АТАКУЮЩИХ (RED TEAM) ===
def cmd_red_scan(player, flags):
    if player.cp < 10: return False, "[OVERLOAD] Not enough CP (need 10)"
    player.cp -= 10
    target = flags.get('target', 'all')
    state = get_state()
    sql_mod = ModuleDefense.query.filter_by(module='sql').first()
    xss_mod = ModuleDefense.query.filter_by(module='xss').first()
    auth_mod = ModuleDefense.query.filter_by(module='auth').first()
    
    out = f"[SCAN] Target: {target}\n"
    if target in ['db', 'all']:
        out += f"  ├─ SQL module: integrity {sql_mod.integrity}%\n"
        if sql_mod.integrity < 60: out += "  └─ [VULN] Weak parameterization detected\n"
    if target in ['web', 'all']:
        out += f"  ├─ XSS module: integrity {xss_mod.integrity}%\n"
        if xss_mod.integrity < 60: out += "  └─ [VULN] Unsanitized input fields\n"
    if target in ['auth', 'all']:
        out += f"  ├─ AUTH module: integrity {auth_mod.integrity}%\n"
        if auth_mod.integrity < 60: out += "  └─ [VULN] No rate limit on login\n"
    if target == 'sys_backup':
        out += "  └─ [FOUND] Hidden account 'sys_backup' detected (password in green logs)\n"
    return True, out

def cmd_red_inject(player, flags):
    if player.cp < 30: return False, "[OVERLOAD] Not enough CP (need 30)"
    payload = flags.get('payload', '')
    if not payload: return False, "[ERROR] Usage: inject --payload=\"<code>\""
    player.cp -= 30
    state = get_state()
    sql_mod = ModuleDefense.query.filter_by(module='sql').first()
    
    # Honeypot: слабые payload
    weak_payloads = ['admin', '1234', 'password', 'test', 'hello']
    if payload.lower() in weak_payloads:
        player.blacklisted_until = datetime.utcnow() + timedelta(seconds=60)
        db.session.commit()
        log_action(player.name, 'red', f"inject --payload={payload}", "[HONEYPOT] Weak payload detected. IP blacklisted 60s", False)
        return False, "[HONEYPOT] Your payload was too weak. Traffic routed to honeypot. BLACKLISTED 60s"
    
    if sql_mod.integrity >= 100:
        db.session.commit()
        return False, f"[BLOCKED] WAF at 100% integrity. Payload sanitized: {payload[:20]}"
    
    # Реальная SQLi
    if "' OR" in payload.upper() or "1=1" in payload or "UNION" in payload.upper():
        if sql_mod.integrity < 80:
            state.site_health = max(0, state.site_health - 15)
            state.server_load = min(100, state.server_load + 15)
            db.session.commit()
            return True, f"[BREACH] SQL injection successful! Found records. Site HP -15%"
        else:
            db.session.commit()
            return False, f"[PARTIAL] WAF mitigated {sql_mod.integrity}% of payload"
    else:
        db.session.commit()
        return False, "[INVALID] Payload doesn't match SQL injection pattern"

def cmd_red_xss(player, flags):
    if player.cp < 30: return False, "[OVERLOAD] Not enough CP (need 30)"
    payload = flags.get('payload', '')
    if not payload: return False, "[ERROR] Usage: xss --payload=\"<script>...\""
    player.cp -= 30
    xss_mod = ModuleDefense.query.filter_by(module='xss').first()
    state = get_state()
    
    if '<' not in payload or '>' not in payload:
        db.session.commit()
        return False, "[INVALID] XSS payload must contain < > tags"
    
    if xss_mod.integrity >= 100:
        db.session.commit()
        return False, f"[BLOCKED] XSS sanitized. Integrity: {xss_mod.integrity}%"
    
    if xss_mod.integrity < 80:
        state.site_health = max(0, state.site_health - 10)
        state.server_load = min(100, state.server_load + 10)
        db.session.commit()
        return True, f"[BREACH] XSS executed in browser! Site HP -10%"
    else:
        db.session.commit()
        return False, f"[PARTIAL] WAF mitigated {xss_mod.integrity}%"

def cmd_red_brute(player, flags):
    if player.cp < 20: return False, "[OVERLOAD] Not enough CP (need 20)"
    target = flags.get('target', 'admin')
    player.cp -= 20
    state = get_state()
    auth_mod = ModuleDefense.query.filter_by(module='auth').first()
    
    if auth_mod.integrity >= 100:
        db.session.commit()
        return False, "[BLOCKED] Auth module at 100%. Brute force impossible."
    
    if target == 'sys_backup':
        state.brute_progress = min(100, state.brute_progress + 10)
        if state.brute_progress >= 100:
            state.brute_cracked_by = player.name
            state.saboteur_active = True
            state.last_sabotage_tick = datetime.utcnow()
            player.is_saboteur = True
            db.session.commit()
            return True, f"[CRACKED] sys_backup breached! Use: insider --sabotage=cooling"
        db.session.commit()
        return True, f"[BRUTE] Progress: {state.brute_progress}%. Keep going..."
    else:
        db.session.commit()
        return False, "[FAILED] Wrong target. Try: brute --target=sys_backup"

def cmd_red_flood(player, flags):
    if player.cp < 50: return False, "[OVERLOAD] Not enough CP (need 50)"
    player.cp -= 50
    state = get_state()
    net_mod = ModuleDefense.query.filter_by(module='net').first()
    
    if net_mod.integrity >= 100:
        db.session.commit()
        return False, "[BLOCKED] Network filter at 100%. Flood dropped."
    
    load_increase = 40 - int(net_mod.integrity * 0.3)
    state.server_load = min(100, state.server_load + load_increase)
    if state.server_load >= 100:
        state.site_health = 0
    db.session.commit()
    return True, f"[FLOOD] Server load +{load_increase}%. Current: {state.server_load}%"

def cmd_red_insider(player, flags):
    if not player.is_saboteur: return False, "[DENIED] You are not an insider"
    sabotage = flags.get('sabotage', '')
    if sabotage == 'cooling':
        return True, "[INSIDER] Cooling system sabotaged. -5 HP every 30s (hidden)"
    return False, "[ERROR] Usage: insider --sabotage=cooling"

# === КОМАНДЫ ЗАЩИТНИКОВ (GREEN TEAM) ===
def cmd_green_monitor(player, flags):
    if player.cp < 10: return False, "[OVERLOAD] Not enough CP (need 10)"
    player.cp -= 10
    recent = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(5).all()
    out = "[MONITOR] Last 5 actions:\n"
    for r in recent:
        status = "✓" if r.success else "✗"
        out += f"  {status} [{r.timestamp.strftime('%H:%M:%S')}] {r.player}: {r.command[:40]}\n"
    db.session.commit()
    return True, out

def cmd_green_patch(player, flags):
    if player.cp < 20: return False, "[OVERLOAD] Not enough CP (need 20)"
    module = flags.get('module', '')
    if module not in ['sql', 'xss', 'auth', 'net']:
        return False, "[ERROR] Usage: patch --module=<sql|xss|auth|net>"
    player.cp -= 20
    mod = ModuleDefense.query.filter_by(module=module).first()
    
    # Добавляем игрока в список патчивших
    patched_list = mod.patched_by.split(',') if mod.patched_by else []
    if player.name not in patched_list:
        patched_list.append(player.name)
        mod.patched_by = ','.join(patched_list)
    
    # Каждый уникальный игрок даёт +20%, максимум 100%
    mod.integrity = min(100, len(patched_list) * 20)
    db.session.commit()
    return True, f"[PATCH] {module.upper()} integrity: {mod.integrity}% ({len(patched_list)}/5 defenders)"

def cmd_green_ratelimit(player, flags):
    if player.cp < 30: return False, "[OVERLOAD] Not enough CP (need 30)"
    player.cp -= 30
    state = get_state()
    state.server_load = max(0, state.server_load - 20)
    db.session.commit()
    return True, f"[RATE LIMIT] Server load reduced. Current: {state.server_load}%"

def cmd_green_reboot(player, flags):
    if player.cp < 50: return False, "[OVERLOAD] Not enough CP (need 50)"
    state = get_state()
    now = datetime.utcnow()
    if state.reboot_cooldown and state.reboot_cooldown > now:
        wait = int((state.reboot_cooldown - now).total_seconds())
        return False, f"[COOLDOWN] Reboot available in {wait}s"
    player.cp -= 50
    state.site_health = 100
    state.server_load = 0
    state.reboot_cooldown = now + timedelta(seconds=60)
    db.session.commit()
    return True, "[REBOOT] System restored. HP=100%, Load=0%"

def cmd_green_kick(player, flags):
    if player.cp < 40: return False, "[OVERLOAD] Not enough CP (need 40)"
    user = flags.get('user', '')
    if not user: return False, "[ERROR] Usage: kick --user=<name>"
    player.cp -= 40
    state = get_state()
    target = Player.query.filter_by(name=user).first()
    if target and target.is_saboteur:
        target.is_saboteur = False
        state.saboteur_active = False
        state.brute_progress = 0
        state.brute_cracked_by = None
        db.session.commit()
        return True, f"[KICK] Saboteur {user} disconnected. Sabotage stopped."
    db.session.commit()
    return False, f"[FAILED] {user} is not a saboteur"

def cmd_green_changepass(player, flags):
    if player.cp < 30: return False, "[OVERLOAD] Not enough CP (need 30)"
    user = flags.get('user', '')
    new_pass = flags.get('new', '')
    if not user or not new_pass: return False, "[ERROR] Usage: change_pass --user=sys_backup --new=<pass>"
    player.cp -= 30
    state = get_state()
    if user == 'sys_backup':
        state.brute_target_pass = new_pass
        state.brute_progress = 0
        db.session.commit()
        return True, f"[CHANGED] Password for {user} updated. Brute progress reset."
    db.session.commit()
    return False, f"[FAILED] Unknown user {user}"

# === РОУТЫ ===
@app.route('/')
def index(): return render_template('index.html')

@app.route('/game')
def game():
    if 'player_name' not in session: return render_template('login_required.html')
    return render_template('game.html', player_name=session['player_name'], team=session['team'])

@app.route('/admin')
def admin(): return render_template('admin.html')

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    name, team = data.get('name', '').strip(), data.get('team', '').strip()
    if not name or team not in ['red', 'green']: return jsonify({'error': 'Invalid'}), 400
    if Player.query.filter_by(name=name).first(): return jsonify({'error': 'Name taken'}), 400
    p = Player(name=name, team=team, cp=100, last_cp_regen=datetime.utcnow())
    db.session.add(p)
    db.session.commit()
    session['player_name'], session['team'] = name, team
    return jsonify({'success': True, 'redirect': '/game'})

@app.route('/api/command', methods=['POST'])
def command():
    if 'player_name' not in session: return jsonify({'error': 'Not logged in'}), 401
    player = get_player()
    if not player: return jsonify({'error': 'Player not found'}), 404
    
    # Проверка blacklist
    if player.blacklisted_until and player.blacklisted_until > datetime.utcnow():
        wait = int((player.blacklisted_until - datetime.utcnow()).total_seconds())
        return jsonify({'output': f"[BLACKLISTED] IP blocked for {wait}s", 'success': False, 'cp': player.cp})
    
    regen_cp(player)
    
    cmd_str = request.json.get('command', '').strip()
    if not cmd_str: return jsonify({'output': '[ERROR] Empty command', 'success': False, 'cp': player.cp})
    
    cmd, flags = parse_command(cmd_str)
    if not cmd: return jsonify({'output': '[ERROR] Invalid command', 'success': False, 'cp': player.cp})
    
    # Маршрутизация команд
    output, success = "", False
    team = player.team
    
    if team == 'red':
        if cmd == 'scan': success, output = cmd_red_scan(player, flags)
        elif cmd == 'inject': success, output = cmd_red_inject(player, flags)
        elif cmd == 'xss': success, output = cmd_red_xss(player, flags)
        elif cmd == 'brute': success, output = cmd_red_brute(player, flags)
        elif cmd == 'flood': success, output = cmd_red_flood(player, flags)
        elif cmd == 'insider': success, output = cmd_red_insider(player, flags)
        else: output = f"[UNKNOWN] Command '{cmd}' not found. Type 'help'"
    elif team == 'green':
        if cmd == 'monitor': success, output = cmd_green_monitor(player, flags)
        elif cmd == 'patch': success, output = cmd_green_patch(player, flags)
        elif cmd == 'rate_limit': success, output = cmd_green_ratelimit(player, flags)
        elif cmd == 'reboot': success, output = cmd_green_reboot(player, flags)
        elif cmd == 'kick': success, output = cmd_green_kick(player, flags)
        elif cmd == 'change_pass': success, output = cmd_green_changepass(player, flags)
        else: output = f"[UNKNOWN] Command '{cmd}' not found. Type 'help'"
    
    log_action(player.name, team, cmd_str, output, success)
    db.session.commit()
    
    return jsonify({'output': output, 'success': success, 'cp': player.cp})

@app.route('/api/status')
def status():
    state = get_state()
    sabotage_tick()
    player = get_player()
    if player: regen_cp(player); db.session.commit()
    
    recent = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(15).all()
    logs = [{'time': r.timestamp.strftime('%H:%M:%S'), 'player': r.player, 'team': r.team, 'cmd': r.command, 'out': r.output, 'ok': r.success} for r in recent]
    
    modules = {m.module: m.integrity for m in ModuleDefense.query.all()}
    
    events = Event.query.order_by(Event.timestamp.desc()).limit(5).all()
    events_list = [{'time': e.timestamp.strftime('%H:%M:%S'), 'text': e.text} for e in events]
    
    out = {
        'level': state.level,
        'hp': state.site_health,
        'load': state.server_load,
        'brute': state.brute_progress,
        'saboteur': state.saboteur_active,
        'modules': modules,
        'logs': logs,
        'events': events_list,
        'cp': player.cp if player else 0,
        'is_saboteur': player.is_saboteur if player else False,
        'blacklisted': player.blacklisted_until and player.blacklisted_until > datetime.utcnow()
    }
    return jsonify(out)

@app.route('/api/admin/set_level', methods=['POST'])
def set_level():
    level = request.json.get('level')
    if level not in [1, 2, 3, 4]: return jsonify({'error': 'Invalid'}), 400
    state = get_state()
    state.level = level
    state.site_health = 100
    state.server_load = 0
    db.session.commit()
    return jsonify({'success': True})

@app.route('/api/admin/event', methods=['POST'])
def add_event():
    text = request.json.get('text', '')
    if not text: return jsonify({'error': 'Empty'}), 400
    db.session.add(Event(text=text))
    db.session.commit()
    return jsonify({'success': True})

@app.route('/api/admin/reset_modules', methods=['POST'])
def reset_modules():
    for m in ModuleDefense.query.all():
        m.integrity = 0
        m.patched_by = ""
    state = get_state()
    state.brute_progress = 0
    state.brute_cracked_by = None
    state.saboteur_active = False
    db.session.commit()
    return jsonify({'success': True})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
