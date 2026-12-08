import os
import re
import random
import string
import base64
from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = "cyber-siege-v5-quests"
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# === МОДЕЛИ ===
class Player(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    team = db.Column(db.String(10), nullable=False)
    cp = db.Column(db.Integer, default=100)
    credits = db.Column(db.Integer, default=0)
    rank = db.Column(db.String(20), default='Script Kiddie')
    xp = db.Column(db.Integer, default=0)
    last_cp_regen = db.Column(db.DateTime, default=datetime.utcnow)
    blacklisted_until = db.Column(db.DateTime, nullable=True)
    is_saboteur = db.Column(db.Boolean, default=False)

class Achievement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    player = db.Column(db.String(50))
    achievement = db.Column(db.String(50))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class Server(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(20), unique=True)
    hp = db.Column(db.Integer, default=100)
    status = db.Column(db.String(20), default='online')
    controlled_by = db.Column(db.String(10), nullable=True)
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
    last_event_spawn = db.Column(db.DateTime, default=datetime.utcnow)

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

class DynamicEvent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    event_type = db.Column(db.String(20))  # vuln, quest, boss
    server = db.Column(db.String(20), nullable=True)
    data = db.Column(db.String(500))
    active = db.Column(db.Boolean, default=True)
    spawned_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=True)

class Quest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    quest_type = db.Column(db.String(20))  # crypto, stego, analyze
    question = db.Column(db.String(500))
    answer = db.Column(db.String(100))
    reward_cp = db.Column(db.Integer, default=50)
    reward_credits = db.Column(db.Integer, default=100)
    active = db.Column(db.Boolean, default=True)
    spawned_at = db.Column(db.DateTime, default=datetime.utcnow)

# === ИНИЦИАЛИЗАЦИЯ ===
with app.app_context():
    db.create_all()
    
    if not GameState.query.first():
        pw = ''.join(random.choices(string.digits, k=6))
        db.session.add(GameState(level=1, server_load=0, brute_target_pass=pw))
    
    servers = ['web', 'db', 'backup', 'admin', 'core']
    for s in servers:
        if not Server.query.filter_by(name=s).first():
            db.session.add(Server(name=s, hp=100, status='online'))
    
    connections = [('web', 'db'), ('web', 'admin'), ('db', 'backup'), ('admin', 'core'), ('backup', 'core')]
    for f, t in connections:
        if not ServerConnection.query.filter_by(from_server=f, to_server=t).first():
            db.session.add(ServerConnection(from_server=f, to_server=t, active=True))
    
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

def add_xp(player, amount):
    player.xp += amount
    # Повышение ранга
    if player.xp >= 500 and player.rank == 'Script Kiddie':
        player.rank = 'Junior Hacker'
    elif player.xp >= 1500 and player.rank == 'Junior Hacker':
        player.rank = 'Hacker'
    elif player.xp >= 3000 and player.rank == 'Hacker':
        player.rank = 'Elite'
    elif player.xp >= 5000 and player.rank == 'Elite':
        player.rank = 'Legend'

def give_achievement(player, achievement):
    if not Achievement.query.filter_by(player=player.name, achievement=achievement).first():
        db.session.add(Achievement(player=player.name, achievement=achievement))
        db.session.commit()
        return True
    return False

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
    conn = ServerConnection.query.filter_by(from_server=from_srv, to_server=to_srv, active=True).first()
    return conn is not None

def compromise_server(server_name, team):
    srv = get_server(server_name)
    if not srv: return
    
    srv.status = 'compromised'
    srv.controlled_by = team
    srv.compromised_at = datetime.utcnow()
    db.session.commit()
    
    if server_name == 'web':
        db.session.add(Defacement(server='web', message='🔴 HACKED BY RED TEAM 🔴'))
        db.session.commit()
    elif server_name == 'db':
        secrets = ['user:admin pass:admin123', 'api_key:sk-1234567890', 'db_password:SuperSecret123']
        for s in secrets:
            db.session.add(LeakedData(server='db', data=s))
        db.session.commit()
    elif server_name == 'core':
        state = get_state()
        state.game_over = True
        state.winner = 'red'
        db.session.commit()

def sabotage_tick():
    state = get_state()
    if state.saboteur_active and state.last_sabotage_tick:
        now = datetime.utcnow()
        if (now - state.last_sabotage_tick).total_seconds() >= 30:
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

def spawn_dynamic_event():
    """Спавнит случайное событие каждые 10 минут"""
    state = get_state()
    now = datetime.utcnow()
    
    if (now - state.last_event_spawn).total_seconds() < 600:  # 10 минут
        return
    
    state.last_event_spawn = now
    
    event_type = random.choice(['vuln', 'quest_crypto', 'quest_stego', 'quest_analyze'])
    
    if event_type == 'vuln':
        server = random.choice(['web', 'db', 'admin'])
        module = random.choice(['sql', 'xss', 'auth'])
        mod = ModuleDefense.query.filter_by(server=server, module=module).first()
        if mod:
            mod.integrity = max(0, mod.integrity - 30)
            db.session.add(DynamicEvent(event_type='vuln', server=server, data=f'{module} integrity reduced'))
            db.session.add(Event(text=f'⚠ VULNERABILITY: {server}/{module} weakened!'))
    
    elif event_type == 'quest_crypto':
        # Шифр Цезаря
        original = random.choice(['HACK', 'DEFEND', 'ATTACK', 'BREACH'])
        shift = random.randint(1, 5)
        encrypted = ''.join(chr((ord(c) - 65 + shift) % 26 + 65) for c in original)
        quest = Quest(
            quest_type='crypto',
            question=f'Decrypt this Caesar cipher (shift {shift}): {encrypted}',
            answer=original,
            reward_cp=50,
            reward_credits=100
        )
        db.session.add(quest)
        db.session.add(Event(text=f'🔐 CRYPTO QUEST: Decrypt the message! Use: solve_quest --answer=<word>'))
    
    elif event_type == 'quest_stego':
        # Base64
        secret = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
        encoded = base64.b64encode(secret.encode()).decode()
        quest = Quest(
            quest_type='stego',
            question=f'Decode this Base64: {encoded}',
            answer=secret,
            reward_cp=60,
            reward_credits=120
        )
        db.session.add(quest)
        db.session.add(Event(text=f'🕵 STEGO QUEST: Decode the hidden message!'))
    
    elif event_type == 'quest_analyze':
        # Анализ логов
        quest = Quest(
            quest_type='analyze',
            question='Find the IP address that attacked most frequently in last 10 logs',
            answer='analyze',  # Специальный ответ
            reward_cp=70,
            reward_credits=150
        )
        db.session.add(quest)
        db.session.add(Event(text=f'📊 ANALYSIS QUEST: Find patterns in attack logs!'))
    
    db.session.commit()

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
    
    if server == 'db' and not check_connection('web', 'db'):
        db.session.commit()
        return False, "[BLOCKED] No route to db"
    if server == 'admin' and not check_connection('web', 'admin'):
        db.session.commit()
        return False, "[BLOCKED] No route to admin"
    if server == 'core' and not (check_connection('admin', 'core') or check_connection('backup', 'core')):
        db.session.commit()
        return False, "[BLOCKED] No route to core"
    
    mod = ModuleDefense.query.filter_by(server=server, module='sql' if attack_type == 'sqli' else 'xss').first()
    
    weak_payloads = ['admin', '1234', 'password', 'test']
    if payload.lower() in weak_payloads:
        player.blacklisted_until = datetime.utcnow() + timedelta(seconds=60)
        db.session.commit()
        return False, "[HONEYPOT] Weak payload. BLACKLISTED 60s"
    
    if mod.integrity >= 100:
        db.session.commit()
        return False, f"[BLOCKED] {mod.module.upper()} at 100%"
    
    if attack_type == 'sqli' and ("' OR" in payload.upper() or "1=1" in payload):
        damage = 30 - int(mod.integrity * 0.2)
        srv.hp = max(0, srv.hp - damage)
        if srv.hp <= 0:
            compromise_server(server, 'red')
            add_xp(player, 100)
            give_achievement(player, 'First Blood')
            db.session.commit()
            return True, f"[BREACH] {server} COMPROMISED! +100 XP"
        db.session.commit()
        return True, f"[HIT] {server} HP -{damage}%. Current: {srv.hp}%"
    
    elif attack_type == 'xss' and '<' in payload and '>' in payload:
        damage = 20 - int(mod.integrity * 0.15)
        srv.hp = max(0, srv.hp - damage)
        if srv.hp <= 0:
            compromise_server(server, 'red')
            add_xp(player, 100)
            db.session.commit()
            return True, f"[BREACH] {server} COMPROMISED! +100 XP"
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
    add_xp(player, 30)
    give_achievement(player, 'Vandal')
    db.session.commit()
    return True, f"[DEFACE] Message posted on {server}. +30 XP"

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
        player.credits += 200
        add_xp(player, 80)
        give_achievement(player, 'Data Thief')
        db.session.commit()
        return True, out + f"\n+200 credits, +80 XP"
    
    db.session.commit()
    return False, f"[FAILED] No data to exfiltrate from {server}"

def cmd_red_brute(player, flags):
    if player.cp < 20: return False, "[OVERLOAD] Not enough CP (need 20)"
    target = flags.get('target', 'admin')
    player.cp -= 20
    state = get_state()
    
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
            add_xp(player, 150)
            give_achievement(player, 'Insider')
            db.session.commit()
            return True, f"[CRACKED] sys_backup breached! +150 XP. Use: insider --sabotage=cooling"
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
        web = get_server('web')
        web.hp = max(0, web.hp - 20)
        if web.hp <= 0:
            compromise_server('web', 'red')
            add_xp(player, 100)
    db.session.commit()
    return True, f"[FLOOD] Load +{load_increase}%"

def cmd_red_insider(player, flags):
    if not player.is_saboteur: return False, "[DENIED] You are not an insider"
    sabotage = flags.get('sabotage', '')
    if sabotage == 'cooling':
        return True, "[INSIDER] Cooling sabotaged. -10 HP every 30s"
    return False, "[ERROR] Usage: insider --sabotage=cooling"

def cmd_red_solve_quest(player, flags):
    answer = flags.get('answer', '')
    if not answer:
        return False, "[ERROR] Usage: solve_quest --answer=<word>"
    
    quest = Quest.query.filter_by(active=True).order_by(Quest.spawned_at.desc()).first()
    if not quest:
        return False, "[NO QUEST] No active quests"
    
    if answer.upper() == quest.answer.upper() or (quest.quest_type == 'analyze' and answer == 'analyze'):
        player.cp = min(100, player.cp + quest.reward_cp)
        player.credits += quest.reward_credits
        add_xp(player, 50)
        quest.active = False
        give_achievement(player, 'Quest Solver')
        db.session.commit()
        return True, f"[QUEST COMPLETE] +{quest.reward_cp} CP, +{quest.reward_credits} credits, +50 XP"
    
    return False, "[WRONG] Incorrect answer"

def cmd_red_stats(player, flags):
    achs = Achievement.query.filter_by(player=player.name).all()
    ach_list = ', '.join([a.achievement for a in achs]) if achs else 'None'
    out = f"[STATS] Player: {player.name}\n"
    out += f"  ├─ Rank: {player.rank}\n"
    out += f"  ├─ XP: {player.xp}\n"
    out += f"  ├─ Credits: {player.credits}\n"
    out += f"  └─ Achievements: {ach_list}"
    return True, out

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
    add_xp(player, 20)
    if mod.integrity == 100:
        give_achievement(player, 'Shield Bearer')
    db.session.commit()
    return True, f"[PATCH] {server}/{module} integrity: {mod.integrity}%. +20 XP"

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
    for conn in ServerConnection.query.filter((ServerConnection.from_server == server) | (ServerConnection.to_server == server)).all():
        conn.active = False
    add_xp(player, 40)
    db.session.commit()
    return True, f"[ISOLATE] {server} disconnected. +40 XP"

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
    for conn in ServerConnection.query.filter((ServerConnection.from_server == server) | (ServerConnection.to_server == server)).all():
        conn.active = True
    add_xp(player, 60)
    give_achievement(player, 'Restorer')
    db.session.commit()
    return True, f"[RESTORE] {server} restored. +60 XP"

def cmd_green_reboot(player, flags):
    if player.cp < 50: return False, "[OVERLOAD] Not enough CP (need 50)"
    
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
    add_xp(player, 30)
    db.session.commit()
    return True, "[REBOOT] Server load cleared. +30 XP"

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
        add_xp(player, 100)
        give_achievement(player, 'Spy Hunter')
        db.session.commit()
        return True, f"[KICK] Saboteur {user} disconnected. +100 XP"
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
        add_xp(player, 50)
        db.session.commit()
        return True, f"[CHANGED] Password updated. +50 XP"
    db.session.commit()
    return False, f"[FAILED] Unknown user {user}"

def cmd_green_solve_quest(player, flags):
    answer = flags.get('answer', '')
    if not answer:
        return False, "[ERROR] Usage: solve_quest --answer=<word>"
    
    quest = Quest.query.filter_by(active=True).order_by(Quest.spawned_at.desc()).first()
    if not quest:
        return False, "[NO QUEST] No active quests"
    
    if answer.upper() == quest.answer.upper() or (quest.quest_type == 'analyze' and answer == 'analyze'):
        player.cp = min(100, player.cp + quest.reward_cp)
        player.credits += quest.reward_credits
        add_xp(player, 50)
        quest.active = False
        give_achievement(player, 'Quest Solver')
        db.session.commit()
        return True, f"[QUEST COMPLETE] +{quest.reward_cp} CP, +{quest.reward_credits} credits, +50 XP"
    
    return False, "[WRONG] Incorrect answer"

def cmd_green_stats(player, flags):
    achs = Achievement.query.filter_by(player=player.name).all()
    ach_list = ', '.join([a.achievement for a in achs]) if achs else 'None'
    out = f"[STATS] Player: {player.name}\n"
    out += f"  ├─ Rank: {player.rank}\n"
    out += f"  ├─ XP: {player.xp}\n"
    out += f"  ├─ Credits: {player.credits}\n"
    out += f"  └─ Achievements: {ach_list}"
    return True, out

# === РОУТЫ ===
@app.route('/')
def index():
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
    p = Player(name=name, team=team, cp=100, credits=0, rank='Script Kiddie', xp=0, last_cp_regen=datetime.utcnow())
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
    spawn_dynamic_event()
    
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
        elif cmd == 'solve_quest': success, output = cmd_red_solve_quest(player, flags)
        elif cmd == 'stats': success, output = cmd_red_stats(player, flags)
        else: output = f"[UNKNOWN] Command '{cmd}' not found"
    elif team == 'green':
        if cmd == 'monitor': success, output = cmd_green_monitor(player, flags)
        elif cmd == 'patch': success, output = cmd_green_patch(player, flags)
        elif cmd == 'isolate': success, output = cmd_green_isolate(player, flags)
        elif cmd == 'restore': success, output = cmd_green_restore(player, flags)
        elif cmd == 'reboot': success, output = cmd_green_reboot(player, flags)
        elif cmd == 'kick': success, output = cmd_green_kick(player, flags)
        elif cmd == 'change_pass': success, output = cmd_green_changepass(player, flags)
        elif cmd == 'solve_quest': success, output = cmd_green_solve_quest(player, flags)
        elif cmd == 'stats': success, output = cmd_green_stats(player, flags)
        else: output = f"[UNKNOWN] Command '{cmd}' not found"
    
    log_action(player.name, team, cmd_str, output, success)
    db.session.commit()
    
    return jsonify({'output': output, 'success': success, 'cp': player.cp, 'rank': player.rank, 'xp': player.xp})

@app.route('/api/status')
def status():
    state = get_state()
    sabotage_tick()
    player = get_player()
    if player: regen_cp(player); db.session.commit()
    
    servers = {s.name: {'hp': s.hp, 'status': s.status, 'controlled': s.controlled_by} for s in Server.query.all()}
    
    recent = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(15).all()
    logs = [{'time': r.timestamp.strftime('%H:%M:%S'), 'player': r.player, 'team': r.team, 'cmd': r.command, 'out': r.output, 'ok': r.success} for r in recent]
    
    events = Event.query.order_by(Event.timestamp.desc()).limit(5).all()
    events_list = [{'time': e.timestamp.strftime('%H:%M:%S'), 'text': e.text} for e in events]
    
    quests = Quest.query.filter_by(active=True).all()
    quests_list = [{'type': q.quest_type, 'question': q.question, 'reward_cp': q.reward_cp, 'reward_credits': q.reward_credits} for q in quests]
    
    out = {
        'level': state.level,
        'load': state.server_load,
        'brute': state.brute_progress,
        'saboteur': state.saboteur_active,
        'servers': servers,
        'logs': logs,
        'events': events_list,
        'quests': quests_list,
        'cp': player.cp if player else 0,
        'credits': player.credits if player else 0,
        'rank': player.rank if player else 'Script Kiddie',
        'xp': player.xp if player else 0,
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
    Achievement.query.delete()
    Quest.query.delete()
    DynamicEvent.query.delete()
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
