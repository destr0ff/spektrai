import os
import re
import random
import string
from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = "cyber-siege-v4-multiserver"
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

class Server(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(20), unique=True)
    hp = db.Column(db.Integer, default=100)
    status = db.Column(db.String(20), default='online')  # online/compromised/offline
    controlled_by = db.Column(db.String(10), nullable=True)  # red/green/null
    compromised_at = db.Column(db.DateTime, nullable=True)

class ServerConnection(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    from_server = db.Column(db.String(20))
    to_server = db.Column(db.String(20))
    active = db.Column(db.Boolean, default=True)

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
    server_load = db.Column(db.Integer, default=0)
    brute_progress = db.Column(db.Integer, default=0)
    brute_target_pass = db.Column(db.String(20), default="")
    saboteur_active = db.Column(db.Boolean, default=False)
    last_sabotage_tick = db.Column(db.DateTime, nullable=True)
    reboot_cooldown = db.Column(db.DateTime, nullable=True)
    game_over = db.Column(db.Boolean, default=False)
    winner = db.Column(db.String(10), nullable=True)

class ModuleDefense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    server = db.Column(db.String(20))
    module = db.Column(db.String(20))
    integrity = db.Column(db.Integer, default=0)
    patched_by = db.Column(db.String(500), default="")

class Defacement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    server = db.Column(db.String(20))
    message = db.Column(db.String(500))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class LeakedData(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    server = db.Column(db.String(20))
    data = db.Column(db.String(500))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    text = db.Column(db.String(300))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

# === ИНИЦИАЛИЗАЦИЯ ===
with app.app_context():
    db.create_all()
    
    if not GameState.query.first():
        pw = ''.join(random.choices(string.digits, k=6))
        db.session.add(GameState(level=1, server_load=0, brute_target_pass=pw))
    
    # Создаём 5 серверов
    servers = ['web', 'db', 'backup', 'admin', 'core']
    for s in servers:
        if not Server.query.filter_by(name=s).first():
            db.session.add(Server(name=s, hp=100, status='online'))
    
    # Создаём связи между серверами
    connections = [
        ('web', 'db'), ('web', 'admin'),
        ('db', 'backup'), ('admin', 'core'),
        ('backup', 'core')
    ]
    for f, t in connections:
        if not ServerConnection.query.filter_by(from_server=f, to_server=t).first():
            db.session.add(ServerConnection(from_server=f, to_server=t, active=True))
    
    # Создаём модули защиты для каждого сервера
    for s in servers:
        for mod in ['sql', 'xss', 'auth', 'net']:
            if not ModuleDefense.query.filter_by(server=s, module=mod).first():
                db.session.add(ModuleDefense(server=s, module=mod))
    
    db.session.commit()

# === УТИЛИТЫ ===
def get_state(): return GameState.query.first()
def get_player(): return Player.query.filter_by(name=session.get('player_name')).first()
def get_server(name): return Server.query.filter_by(name=name).first()

def regen_cp(player):
    now = datetime.utcnow()
    if player.last_cp_regen:
        elapsed = (now - player.last_cp_regen).total_seconds()
        regen = int(elapsed // 10) * 10
        if regen > 0:
            player.cp = min(100, player.cp + regen)
            player.last_cp_regen = now

def parse_command(cmd_str):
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

def check_connection(from_srv, to_srv):
    """Проверяет, есть ли активная связь между серверами"""
    conn = ServerConnection.query.filter_by(from_server=from_srv, to_server=to_srv, active=True).first()
    return conn is not None

def compromise_server(server_name, team):
    """Взламывает сервер и применяет реальные эффекты"""
    srv = get_server(server_name)
    if not srv: return
    
    srv.status = 'compromised'
    srv.controlled_by = team
    srv.compromised_at = datetime.utcnow()
    db.session.commit()
    
    # Реальные эффекты в зависимости от сервера
    if server_name == 'web':
        # Дефейс главной страницы
        db.session.add(Defacement(server='web', message='🔴 HACKED BY RED TEAM 🔴'))
        db.session.commit()
    
    elif server_name == 'db':
        # Утечка данных
        secrets = ['user:admin pass:admin123', 'api_key:sk-1234567890', 'db_password:SuperSecret123']
        for s in secrets:
            db.session.add(LeakedData(server='db', data=s))
        db.session.commit()
    
    elif server_name == 'backup':
        # Защитники теряют reboot
        pass  # Проверяется в команде reboot
    
    elif server_name == 'admin':
        # Красные получают новые команды
        pass  # Проверяется в командах
    
    elif server_name == 'core':
        # Победа красных
        state = get_state()
        state.game_over = True
        state.winner = 'red'
        db.session.commit()

def sabotage_tick():
    state = get_state()
    if state.saboteur_active and state.last_sabotage_tick:
        now = datetime.utcnow()
        if (now - state.last_sabotage_tick).total_seconds() >= 30:
            # Саботажник снижает HP случайного сервера
            servers = Server.query.filter_by(status='online').all()
            if servers:
                srv = random.choice(servers)
                srv.hp = max(0, srv.hp - 10)
                if srv.hp <= 0:
                    compromise_server(srv.name, 'red')
            state.last_sabotage_tick = now
            db.session.commit()
            return True
    return False

# === КОМАНДЫ АТАКУЮЩИХ (RED TEAM) ===
def cmd_red_scan(player, flags):
    if player.cp < 10: return False, "[OVERLOAD] Not enough CP (need 10)"
    player.cp -= 10
    target = flags.get('target', 'all')
    
    if target == 'all':
        out = "[SCAN] Network topology:\n"
        for srv in Server.query.all():
            out += f"  ├─ {srv.name}: {srv.status} (HP:{srv.hp}%)\n"
        db.session.commit()
        return True, out
    
    srv = get_server(target)
    if not srv: return False, f"[ERROR] Unknown server: {target}"
    
    out = f"[SCAN] Target: {srv.name}\n"
    out += f"  ├─ Status: {srv.status}\n"
    out += f"  ├─ HP: {srv.hp}%\n"
    out += f"  └─ Controlled by: {srv.controlled_by or 'nobody'}\n"
    
    # Показываем модули
    mods = ModuleDefense.query.filter_by(server=target).all()
    for m in mods:
        out += f"  ├─ {m.module.upper()}: integrity {m.integrity}%\n"
    
    db.session.commit()
    return True, out

def cmd_red_exploit(player, flags):
    if player.cp < 30: return False, "[OVERLOAD] Not enough CP (need 30)"
    server = flags.get('server', '')
    attack_type = flags.get('type', '')
    payload = flags.get('payload', '')
    
    if not server or not attack_type:
        return False, "[ERROR] Usage: exploit --server=<name> --type=<sqli|xss> --payload=\"<code>\""
    
    player.cp -= 30
    srv = get_server(server)
    if not srv: return False, f"[ERROR] Unknown server: {server}"
    
    if srv.status == 'offline':
        db.session.commit()
        return False, f"[FAILED] {server} is offline"
    
    # Проверяем lateral movement (нужен контроль над предыдущим сервером)
    if server == 'db' and not check_connection('web', 'db'):
        db.session.commit()
        return False, "[BLOCKED] No route to db. Compromise web first."
    if server == 'admin' and not check_connection('web', 'admin'):
        db.session.commit()
        return False, "[BLOCKED] No route to admin. Compromise web first."
    if server == 'core' and not (check_connection('admin', 'core') or check_connection('backup', 'core')):
        db.session.commit()
        return False, "[BLOCKED] No route to core. Compromise admin or backup first."
    
    # Получаем модуль защиты
    mod = ModuleDefense.query.filter_by(server=server, module='sql' if attack_type == 'sqli' else 'xss').first()
    
    # Honeypot для слабых payload
    weak_payloads = ['admin', '1234', 'password', 'test']
    if payload.lower() in weak_payloads:
        player.blacklisted_until = datetime.utcnow() + timedelta(seconds=60)
        db.session.commit()
        return False, "[HONEYPOT] Weak payload. BLACKLISTED 60s"
    
    # Проверяем защиту
    if mod.integrity >= 100:
        db.session.commit()
        return False, f"[BLOCKED] {mod.module.upper()} at 100%. Attack mitigated."
    
    # Реальная атака
    if attack_type == 'sqli' and ("' OR" in payload.upper() or "1=1" in payload):
        damage = 30 - int(mod.integrity * 0.2)
        srv.hp = max(0, srv.hp - damage)
        if srv.hp <= 0:
            compromise_server(server, 'red')
            db.session.commit()
            return True, f"[BREACH] {server} COMPROMISED! HP reduced to 0%"
        db.session.commit()
        return True, f"[HIT] {server} HP -{damage}%. Current: {srv.hp}%"
    
    elif attack_type == 'xss' and '<' in payload and '>' in payload:
        damage = 20 - int(mod.integrity * 0.15)
        srv.hp = max(0, srv.hp - damage)
        if srv.hp <= 0:
            compromise_server(server, 'red')
            db.session.commit()
            return True, f"[BREACH] {server} COMPROMISED! HP reduced to 0%"
        db.session.commit()
        return True, f"[HIT] {server} HP -{damage}%. Current: {srv.hp}%"
    
    db.session.commit()
    return False, "[INVALID] Payload doesn't match attack pattern"

def cmd_red_deface(player, flags):
    if player.cp < 20: return False, "[OVERLOAD] Not enough CP (need 20)"
    server = flags.get('server', '')
    msg = flags.get('msg', '')
    
    if not server or not msg:
        return False, "[ERROR] Usage: deface --server=web --msg=\"<message>\""
    
    player.cp -= 20
    srv = get_server(server)
    if not srv or srv.controlled_by != 'red':
        db.session.commit()
        return False, f"[FAILED] You don't control {server}"
    
    db.session.add(Defacement(server=server, message=msg))
    db.session.commit()
    return True, f"[DEFACE] Message posted on {server}"

def cmd_red_exfiltrate(player, flags):
    if player.cp < 25: return False, "[OVERLOAD] Not enough CP (need 25)"
    server = flags.get('server', '')
    
    if not server:
        return False, "[ERROR] Usage: exfiltrate --server=db"
    
    player.cp -= 25
    srv = get_server(server)
    if not srv or srv.controlled_by != 'red':
        db.session.commit()
        return False, f"[FAILED] You don't control {server}"
    
    if server == 'db':
        leaked = LeakedData.query.filter_by(server='db').all()
        out = "[EXFIL] Data stolen from db:\n"
        for l in leaked:
            out += f"  └─ {l.data}\n"
        db.session.commit()
        return True, out
    
    db.session.commit()
    return False, f"[FAILED] No data to exfiltrate from {server}"

def cmd_red_brute(player, flags):
    if player.cp < 20: return False, "[OVERLOAD] Not enough CP (need 20)"
    target = flags.get('target', 'admin')
    player.cp -= 20
    state = get_state()
    
    # Брутфорс работает только если admin взломан
    admin_srv = get_server('admin')
    if admin_srv.controlled_by != 'red':
        db.session.commit()
        return False, "[BLOCKED] Compromise admin server first"
    
    auth_mod = ModuleDefense.query.filter_by(server='admin', module='auth').first()
    if auth_mod.integrity >= 100:
        db.session.commit()
        return False, "[BLOCKED] Auth module at 100%"
    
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
        return True, f"[BRUTE] Progress: {state.brute_progress}%"
    
    db.session.commit()
    return False, "[FAILED] Wrong target"

def cmd_red_flood(player, flags):
    if player.cp < 50: return False, "[OVERLOAD] Not enough CP (need 50)"
    player.cp -= 50
    state = get_state()
    
    net_mod = ModuleDefense.query.filter_by(server='web', module='net').first()
    if net_mod.integrity >= 100:
        db.session.commit()
        return False, "[BLOCKED] Network filter at 100%"
    
    load_increase = 40 - int(net_mod.integrity * 0.3)
    state.server_load = min(100, state.server_load + load_increase)
    if state.server_load >= 100:
        # Перегрузка роняет web
        web = get_server('web')
        web.hp = max(0, web.hp - 20)
        if web.hp <= 0:
            compromise_server('web', 'red')
    db.session.commit()
    return True, f"[FLOOD] Load +{load_increase}%. Web HP: {get_server('web').hp}%"

def cmd_red_insider(player, flags):
    if not player.is_saboteur: return False, "[DENIED] You are not an insider"
    sabotage = flags.get('sabotage', '')
    if sabotage == 'cooling':
        return True, "[INSIDER] Cooling sabotaged. -10 HP every 30s (hidden)"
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
    server = flags.get('server', '')
    module = flags.get('module', '')
    
    if not server or module not in ['sql', 'xss', 'auth', 'net']:
        return False, "[ERROR] Usage: patch --server=<name> --module=<sql|xss|auth|net>"
    
    player.cp -= 20
    srv = get_server(server)
    if not srv:
        db.session.commit()
        return False, f"[ERROR] Unknown server: {server}"
    
    mod = ModuleDefense.query.filter_by(server=server, module=module).first()
    patched_list = mod.patched_by.split(',') if mod.patched_by else []
    if player.name not in patched_list:
        patched_list.append(player.name)
        mod.patched_by = ','.join(patched_list)
    
    mod.integrity = min(100, len(patched_list) * 20)
    db.session.commit()
    return True, f"[PATCH] {server}/{module} integrity: {mod.integrity}% ({len(patched_list)}/5)"

def cmd_green_isolate(player, flags):
    if player.cp < 30: return False, "[OVERLOAD] Not enough CP (need 30)"
    server = flags.get('server', '')
    
    if not server:
        return False, "[ERROR] Usage: isolate --server=<name>"
    
    player.cp -= 30
    srv = get_server(server)
    if not srv:
        db.session.commit()
        return False, f"[ERROR] Unknown server: {server}"
    
    srv.status = 'offline'
    # Отключаем все связи с этим сервером
    for conn in ServerConnection.query.filter((ServerConnection.from_server == server) | (ServerConnection.to_server == server)).all():
        conn.active = False
    db.session.commit()
    return True, f"[ISOLATE] {server} disconnected from network"

def cmd_green_restore(player, flags):
    if player.cp < 40: return False, "[OVERLOAD] Not enough CP (need 40)"
    server = flags.get('server', '')
    
    if not server:
        return False, "[ERROR] Usage: restore --server=<name>"
    
    player.cp -= 40
    srv = get_server(server)
    if not srv:
        db.session.commit()
        return False, f"[ERROR] Unknown server: {server}"
    
    srv.status = 'online'
    srv.hp = 100
    srv.controlled_by = None
    # Восстанавливаем связи
    for conn in ServerConnection.query.filter((ServerConnection.from_server == server) | (ServerConnection.to_server == server)).all():
        conn.active = True
    db.session.commit()
    return True, f"[RESTORE] {server} restored. HP=100%"

def cmd_green_reboot(player, flags):
    if player.cp < 50: return False, "[OVERLOAD] Not enough CP (need 50)"
    
    # Проверяем, не взломан ли backup
    backup = get_server('backup')
    if backup.controlled_by == 'red':
        return False, "[FAILED] Backup compromised. Reboot unavailable."
    
    state = get_state()
    now = datetime.utcnow()
    if state.reboot_cooldown and state.reboot_cooldown > now:
        wait = int((state.reboot_cooldown - now).total_seconds())
        return False, f"[COOLDOWN] Reboot available in {wait}s"
    
    player.cp -= 50
    state.server_load = 0
    state.reboot_cooldown = now + timedelta(seconds=60)
    db.session.commit()
    return True, "[REBOOT] Server load cleared"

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
        db.session.commit()
        return True, f"[KICK] Saboteur {user} disconnected"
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
        return True, f"[CHANGED] Password for {user} updated"
    db.session.commit()
    return False, f"[FAILED] Unknown user {user}"

# === РОУТЫ ===
@app.route('/')
def index():
    # Проверяем дефейс
    deface = Defacement.query.filter_by(server='web').order_by(Defacement.timestamp.desc()).first()
    return render_template('index.html', defacement=deface)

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
    
    if player.blacklisted_until and player.blacklisted_until > datetime.utcnow():
        wait = int((player.blacklisted_until - datetime.utcnow()).total_seconds())
        return jsonify({'output': f"[BLACKLISTED] IP blocked for {wait}s", 'success': False, 'cp': player.cp})
    
    regen_cp(player)
    cmd_str = request.json.get('command', '').strip()
    if not cmd_str: return jsonify({'output': '[ERROR] Empty command', 'success': False, 'cp': player.cp})
    
    cmd, flags = parse_command(cmd_str)
    if not cmd: return jsonify({'output': '[ERROR] Invalid command', 'success': False, 'cp': player.cp})
    
    output, success = "", False
    team = player.team
    
    if team == 'red':
        if cmd == 'scan': success, output = cmd_red_scan(player, flags)
        elif cmd == 'exploit': success, output = cmd_red_exploit(player, flags)
        elif cmd == 'deface': success, output = cmd_red_deface(player, flags)
        elif cmd == 'exfiltrate': success, output = cmd_red_exfiltrate(player, flags)
        elif cmd == 'brute': success, output = cmd_red_brute(player, flags)
        elif cmd == 'flood': success, output = cmd_red_flood(player, flags)
        elif cmd == 'insider': success, output = cmd_red_insider(player, flags)
        else: output = f"[UNKNOWN] Command '{cmd}' not found"
    elif team == 'green':
        if cmd == 'monitor': success, output = cmd_green_monitor(player, flags)
        elif cmd == 'patch': success, output = cmd_green_patch(player, flags)
        elif cmd == 'isolate': success, output = cmd_green_isolate(player, flags)
        elif cmd == 'restore': success, output = cmd_green_restore(player, flags)
        elif cmd == 'reboot': success, output = cmd_green_reboot(player, flags)
        elif cmd == 'kick': success, output = cmd_green_kick(player, flags)
        elif cmd == 'change_pass': success, output = cmd_green_changepass(player, flags)
        else: output = f"[UNKNOWN] Command '{cmd}' not found"
    
    log_action(player.name, team, cmd_str, output, success)
    db.session.commit()
    
    return jsonify({'output': output, 'success': success, 'cp': player.cp})

@app.route('/api/status')
def status():
    state = get_state()
    sabotage_tick()
    player = get_player()
    if player: regen_cp(player); db.session.commit()
    
    servers = {s.name: {'hp': s.hp, 'status': s.status, 'controlled': s.controlled_by} for s in Server.query.all()}
    modules = {(m.server, m.module): m.integrity for m in ModuleDefense.query.all()}
    
    recent = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(15).all()
    logs = [{'time': r.timestamp.strftime('%H:%M:%S'), 'player': r.player, 'team': r.team, 'cmd': r.command, 'out': r.output, 'ok': r.success} for r in recent]
    
    events = Event.query.order_by(Event.timestamp.desc()).limit(5).all()
    events_list = [{'time': e.timestamp.strftime('%H:%M:%S'), 'text': e.text} for e in events]
    
    out = {
        'level': state.level,
        'load': state.server_load,
        'brute': state.brute_progress,
        'saboteur': state.saboteur_active,
        'servers': servers,
        'modules': modules,
        'logs': logs,
        'events': events_list,
        'cp': player.cp if player else 0,
        'is_saboteur': player.is_saboteur if player else False,
        'blacklisted': player.blacklisted_until and player.blacklisted_until > datetime.utcnow(),
        'game_over': state.game_over,
        'winner': state.winner
    }
    return jsonify(out)

@app.route('/api/admin/set_level', methods=['POST'])
def set_level():
    level = request.json.get('level')
    if level not in [1, 2, 3, 4]: return jsonify({'error': 'Invalid'}), 400
    state = get_state()
    state.level = level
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

@app.route('/api/admin/reset', methods=['POST'])
def reset_all():
    # Полный сброс игры
    for s in Server.query.all():
        s.hp = 100
        s.status = 'online'
        s.controlled_by = None
    for c in ServerConnection.query.all():
        c.active = True
    for m in ModuleDefense.query.all():
        m.integrity = 0
        m.patched_by = ""
    Defacement.query.delete()
    LeakedData.query.delete()
    AttackLog.query.delete()
    Event.query.delete()
    Player.query.delete()
    state = get_state()
    state.level = 1
    state.server_load = 0
    state.brute_progress = 0
    state.saboteur_active = False
    state.game_over = False
    state.winner = None
    db.session.commit()
    return jsonify({'success': True})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
