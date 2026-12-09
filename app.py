import os
import random
import string
import base64
import time
from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = "cyber-siege-v7-no-cp-optimized"
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# === УТИЛИТЫ ===
def xor_encrypt(text, key):
    result = [chr(ord(c) ^ ord(key[i % len(key)])) for i, c in enumerate(text)]
    return base64.b64encode(''.join(result).encode('latin-1')).decode()

def xor_decrypt(encoded, key):
    try:
        decoded = base64.b64decode(encoded).decode('latin-1')
        return ''.join(chr(ord(c) ^ ord(key[i % len(key)])) for i, c in enumerate(decoded))
    except:
        return None

# === МОДЕЛИ ===
class Player(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    team = db.Column(db.String(10), nullable=False)
    score = db.Column(db.Integer, default=0)
    rank = db.Column(db.String(20), default='Script Kiddie')
    last_action = db.Column(db.Float, default=0.0)
    blacklisted_until = db.Column(db.DateTime, nullable=True)
    is_saboteur = db.Column(db.Boolean, default=False)
    impersonating = db.Column(db.String(50), nullable=True)
    impersonate_until = db.Column(db.DateTime, nullable=True)

class Server(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(20), unique=True)
    hp = db.Column(db.Integer, default=100)
    status = db.Column(db.String(20), default='online')
    controlled_by = db.Column(db.String(10), nullable=True)
    honeypot = db.Column(db.Boolean, default=False)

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
    saboteur_active = db.Column(db.Boolean, default=False)
    last_sabotage_tick = db.Column(db.DateTime, nullable=True)
    reboot_cooldown = db.Column(db.DateTime, nullable=True)
    game_over = db.Column(db.Boolean, default=False)
    winner = db.Column(db.String(10), nullable=True)
    last_event_spawn = db.Column(db.DateTime, default=datetime.utcnow)
    last_flag_spawn = db.Column(db.DateTime, default=datetime.utcnow)
    impersonate_password = db.Column(db.String(50), default="")

class ModuleDefense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    server = db.Column(db.String(20))
    module = db.Column(db.String(20))
    integrity = db.Column(db.Integer, default=0)
    patched_by = db.Column(db.String(500), default="")
    hardened_until = db.Column(db.DateTime, nullable=True)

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

class Quest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.String(500))
    answer = db.Column(db.String(100))
    reward_score = db.Column(db.Integer, default=50)
    active = db.Column(db.Boolean, default=True)
    spawned_at = db.Column(db.DateTime, default=datetime.utcnow)

class EncryptedFile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(50), unique=True)
    server = db.Column(db.String(20))
    encrypted_content = db.Column(db.String(500))
    encryption_key = db.Column(db.String(50))
    decrypted_content = db.Column(db.String(500))
    hint = db.Column(db.String(200))

class Flag(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    server = db.Column(db.String(20))
    flag_code = db.Column(db.String(50))
    captured_by = db.Column(db.String(50), nullable=True)
    active = db.Column(db.Boolean, default=True)
    spawned_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=True)

class Anomaly(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.String(300))
    hidden_in_log = db.Column(db.String(500))
    reward_score = db.Column(db.Integer, default=30)
    active = db.Column(db.Boolean, default=True)
    spawned_at = db.Column(db.DateTime, default=datetime.utcnow)

# === ИНИЦИАЛИЗАЦИЯ ===
with app.app_context():
    db.create_all()
    if not GameState.query.first():
        imp_pw = ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))
        db.session.add(GameState(level=1, server_load=0, impersonate_password=imp_pw))
    
    for s in ['web', 'db', 'backup', 'admin', 'core']:
        if not Server.query.filter_by(name=s).first():
            db.session.add(Server(name=s, hp=100, status='online'))
    
    for f, t in [('web', 'db'), ('web', 'admin'), ('db', 'backup'), ('admin', 'core'), ('backup', 'core')]:
        if not ServerConnection.query.filter_by(from_server=f, to_server=t).first():
            db.session.add(ServerConnection(from_server=f, to_server=t, active=True))
    
    for s in ['web', 'db', 'backup', 'admin', 'core']:
        for mod in ['sql', 'xss', 'auth', 'net']:
            if not ModuleDefense.query.filter_by(server=s, module=mod).first():
                db.session.add(ModuleDefense(server=s, module=mod))
    
    if not EncryptedFile.query.first():
        imp_pw_state = GameState.query.first().impersonate_password
        db.session.add(EncryptedFile(filename='admin_credentials.enc', server='admin', 
            encrypted_content=xor_encrypt(f"IMPERSONATE_ACCESS password:{imp_pw_state}", "CIPHER"), 
            encryption_key="CIPHER", decrypted_content=f"IMPERSONATE_ACCESS password:{imp_pw_state}", 
            hint="XOR cipher. Key: CIPHER"))
    db.session.commit()

# === ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ===
def get_state(): return GameState.query.first()
def get_player(): return Player.query.filter_by(name=session.get('player_name')).first()
def get_server(name): return Server.query.filter_by(name=name).first()

def check_cooldown(player):
    if time.time() - player.last_action < 1.5:
        return False
    player.last_action = time.time()
    db.session.commit()
    return True

def add_score(player, amount):
    player.score += amount
    if player.score >= 200 and player.rank == 'Script Kiddie': player.rank = 'Junior Hacker'
    elif player.score >= 500 and player.rank == 'Junior Hacker': player.rank = 'Hacker'
    elif player.score >= 1000 and player.rank == 'Hacker': player.rank = 'Elite'
    db.session.commit()

def parse_command(cmd_str):
    parts = cmd_str.strip().split()
    if not parts: return None, {}
    cmd, flags = parts[0].lower(), {}
    for p in parts[1:]:
        if p.startswith('--') and '=' in p:
            k, v = p[2:].split('=', 1)
            flags[k] = v.strip('"\'')
    return cmd, flags

def log_action(player, team, command, output, success):
    db.session.add(AttackLog(player=player, team=team, command=command, output=output[:500], success=success))
    db.session.commit()

def check_connection(from_srv, to_srv):
    return ServerConnection.query.filter_by(from_server=from_srv, to_server=to_srv, active=True).first() is not None

def compromise_server(server_name, team, player=None):
    srv = get_server(server_name)
    if not srv or srv.status == 'offline': return
    srv.status, srv.controlled_by = 'compromised', team
    db.session.commit()
    if server_name == 'web':
        db.session.add(Defacement(server='web', message='🔴 HACKED BY RED TEAM 🔴'))
    elif server_name == 'db':
        for s in ['user:admin pass:admin123', 'api_key:sk-1234567890']:
            db.session.add(LeakedData(server='db', data=s))
    elif server_name == 'core':
        state = get_state()
        state.game_over, state.winner = True, 'red'
    if player: add_score(player, 100)
    db.session.commit()

def sabotage_tick():
    state = get_state()
    if state.saboteur_active and state.last_sabotage_tick:
        if (datetime.utcnow() - state.last_sabotage_tick).total_seconds() >= 30:
            srvs = Server.query.filter_by(status='online').all()
            if srvs:
                srv = random.choice(srvs)
                srv.hp = max(0, srv.hp - 10)
                if srv.hp <= 0: compromise_server(srv.name, 'red')
            state.last_sabotage_tick = datetime.utcnow()
            db.session.commit()

def spawn_flag():
    state = get_state()
    if (datetime.utcnow() - state.last_flag_spawn).total_seconds() < 120: return
    state.last_flag_spawn = datetime.utcnow()
    srv = random.choice(['web', 'db', 'backup', 'admin'])
    db.session.add(Flag(server=srv, flag_code='FLAG{' + ''.join(random.choices(string.ascii_uppercase + string.digits, k=8)) + '}', expires_at=datetime.utcnow() + timedelta(minutes=2)))
    db.session.add(Event(text=f'🚩 FLAG SPAWNED on {srv}!'))
    db.session.commit()

def spawn_dynamic_event():
    state = get_state()
    if (datetime.utcnow() - state.last_event_spawn).total_seconds() < 300: return
    state.last_event_spawn = datetime.utcnow()
    if random.choice([True, False]):
        srv, mod = random.choice(['web', 'db', 'admin']), random.choice(['sql', 'xss', 'auth'])
        m = ModuleDefense.query.filter_by(server=srv, module=mod).first()
        if m: m.integrity = max(0, m.integrity - 30)
        db.session.add(Event(text=f'⚠ VULNERABILITY: {srv}/{mod} weakened!'))
    else:
        ans = random.choice(['HACK', 'DEFEND', 'ROOT'])
        shift = random.randint(1, 5)
        enc = ''.join(chr((ord(c) - 65 + shift) % 26 + 65) for c in ans)
        db.session.add(Quest(question=f'Decrypt Caesar (shift {shift}): {enc}', answer=ans, reward_score=50))
        db.session.add(Event(text='🔐 CRYPTO QUEST appeared!'))
        
        key_hint = random.choice(['CIPHER', 'SECRET', 'ADMIN'])
        db.session.add(Anomaly(content=f"XOR key hint: {key_hint}", hidden_in_log=f"[INFO] Routine check passed. XOR key hint: {key_hint}", reward_score=30))
    db.session.commit()

# === КОМАНДЫ RED TEAM ===
def cmd_red_scan(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    target = flags.get('target', 'all')
    if target == 'all':
        return True, "[SCAN] Network:\n" + "\n".join([f"  ├─ {s.name}: {s.status} HP:{s.hp}%" + (" [HONEYPOT?]" if s.honeypot and player.rank in ['Elite'] else "") for s in Server.query.all()])
    srv = get_server(target)
    if not srv: return False, f"[ERROR] Unknown: {target}"
    out = f"[SCAN] {srv.name}\n  ├─ Status: {srv.status}\n  ├─ HP: {srv.hp}%\n  ├─ Controlled: {srv.controlled_by or 'nobody'}\n"
    for m in ModuleDefense.query.filter_by(server=target).all(): out += f"  ├─ {m.module.upper()}: {m.integrity}%\n"
    for f in EncryptedFile.query.filter_by(server=target).all(): out += f"  ├─ FILE: {f.filename}\n"
    return True, out

def cmd_red_exploit(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    srv_name, atype, payload = flags.get('server', ''), flags.get('type', ''), flags.get('payload', '')
    if not srv_name or not atype: return False, "[ERROR] Usage: exploit --server=<name> --type=<sqli|xss> --payload=\"<code>\""
    srv = get_server(srv_name)
    if not srv: return False, f"[ERROR] Unknown: {srv_name}"
    if srv.status == 'offline': return False, f"[FAILED] {srv_name} offline"
    if srv.honeypot:
        player.blacklisted_until = datetime.utcnow() + timedelta(seconds=60)
        db.session.commit()
        return False, "[HONEYPOT TRIGGERED] BLACKLISTED 60s"
    if srv_name == 'db' and not check_connection('web', 'db'): return False, "[BLOCKED] No route to db"
    if srv_name == 'admin' and not check_connection('web', 'admin'): return False, "[BLOCKED] No route to admin"
    if srv_name == 'core' and not (check_connection('admin', 'core') or check_connection('backup', 'core')): return False, "[BLOCKED] No route to core"
    
    mod = ModuleDefense.query.filter_by(server=srv_name, module='sql' if atype == 'sqli' else 'xss').first()
    if payload.lower() in ['admin', '1234', 'password', 'test']:
        player.blacklisted_until = datetime.utcnow() + timedelta(seconds=60)
        db.session.commit()
        return False, "[HONEYPOT] Weak payload. BLACKLISTED 60s"
    
    now = datetime.utcnow()
    eff_int = min(100, mod.integrity + 50) if mod.hardened_until and mod.hardened_until > now else mod.integrity
    if eff_int >= 100: return False, f"[BLOCKED] {mod.module.upper()} at 100%"
    
    if atype == 'sqli' and ("' OR" in payload.upper() or "1=1" in payload):
        dmg = 30 - int(eff_int * 0.2)
        srv.hp = max(0, srv.hp - dmg)
        if srv.hp <= 0:
            compromise_server(srv_name, 'red', player)
            return True, f"[BREACH] {srv_name} COMPROMISED! +100 Score"
        db.session.commit()
        return True, f"[HIT] {srv_name} HP -{dmg}%. Current: {srv.hp}%"
    elif atype == 'xss' and '<' in payload and '>' in payload:
        dmg = 20 - int(eff_int * 0.15)
        srv.hp = max(0, srv.hp - dmg)
        if srv.hp <= 0:
            compromise_server(srv_name, 'red', player)
            return True, f"[BREACH] {srv_name} COMPROMISED! +100 Score"
        db.session.commit()
        return True, f"[HIT] {srv_name} HP -{dmg}%. Current: {srv.hp}%"
    return False, "[INVALID] Payload doesn't match pattern"

def cmd_red_cat(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    fname, srv_name = flags.get('file', ''), flags.get('server', '')
    if not fname or not srv_name: return False, "[ERROR] Usage: cat --server=<name> --file=<filename>"
    srv = get_server(srv_name)
    if not srv or srv.controlled_by != 'red': return False, f"[FAILED] You don't control {srv_name}"
    f = EncryptedFile.query.filter_by(filename=fname, server=srv_name).first()
    if not f: return False, f"[ERROR] File not found: {fname}"
    return True, f"[CAT] {fname} on {srv_name}:\n  HINT: {f.hint}\n  CONTENT: {f.encrypted_content[:80]}...\n  Use: decrypt --file={fname} --key=<keyword>"

def cmd_red_decrypt(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    fname, key = flags.get('file', ''), flags.get('key', '')
    if not fname or not key: return False, "[ERROR] Usage: decrypt --file=<name> --key=<keyword>"
    f = EncryptedFile.query.filter_by(filename=fname).first()
    if not f: return False, f"[ERROR] File not found: {fname}"
    dec = xor_decrypt(f.encrypted_content, key)
    if dec and dec == f.decrypted_content:
        add_score(player, 150)
        out = f"[DECRYPTED] {fname}:\n  {dec}\n  +150 Score"
        if 'IMPERSONATE' in dec: out += "\n\n[!] USE: impersonate --user=<green_name> --password=<pass>"
        return True, out
    return False, "[FAILED] Wrong key."

def cmd_red_impersonate(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    user, pwd = flags.get('user', ''), flags.get('password', '')
    if not user or not pwd: return False, "[ERROR] Usage: impersonate --user=<green_name> --password=<pass>"
    state = get_state()
    if pwd != state.impersonate_password:
        player.blacklisted_until = datetime.utcnow() + timedelta(seconds=120)
        db.session.commit()
        return False, "[FAILED] Wrong password. BLACKLISTED 120s"
    if not Player.query.filter_by(name=user, team='green').first(): return False, f"[FAILED] Green player '{user}' not found"
    player.impersonating, player.impersonate_until = user, datetime.utcnow() + timedelta(minutes=5)
    add_score(player, 300)
    db.session.commit()
    return True, f"[IMPERSONATING] You are now {user} for 5 minutes. Use green commands!"

def cmd_red_deface(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    srv_name, msg = flags.get('server', ''), flags.get('msg', '')
    if not srv_name or not msg: return False, "[ERROR] Usage: deface --server=web --msg=\"<text>\""
    srv = get_server(srv_name)
    if not srv or srv.controlled_by != 'red': return False, f"[FAILED] You don't control {srv_name}"
    db.session.add(Defacement(server=srv_name, message=msg))
    add_score(player, 30)
    db.session.commit()
    return True, f"[DEFACE] Posted on {srv_name}. +30 Score"

def cmd_red_exfiltrate(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    srv_name = flags.get('server', '')
    if not srv_name: return False, "[ERROR] Usage: exfiltrate --server=db"
    srv = get_server(srv_name)
    if not srv or srv.controlled_by != 'red': return False, f"[FAILED] You don't control {srv_name}"
    if srv_name == 'db':
        leaked = LeakedData.query.filter_by(server='db').all()
        out = "[EXFIL] Data from db:\n" + "\n".join([f"  └─ {l.data}" for l in leaked])
        add_score(player, 80)
        return True, out + "\n+80 Score"
    return False, f"[FAILED] No data on {srv_name}"

def cmd_red_brute(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    target = flags.get('target', 'admin')
    state = get_state()
    if get_server('admin').controlled_by != 'red': return False, "[BLOCKED] Compromise admin first"
    if ModuleDefense.query.filter_by(server='admin', module='auth').first().integrity >= 100: return False, "[BLOCKED] Auth at 100%"
    if target == 'sys_backup':
        state.brute_progress = min(100, state.brute_progress + 10)
        if state.brute_progress >= 100:
            state.saboteur_active, state.last_sabotage_tick = True, datetime.utcnow()
            player.is_saboteur = True
            add_score(player, 150)
            db.session.commit()
            return True, f"[CRACKED] sys_backup! +150 Score. Use: insider --sabotage=cooling"
        db.session.commit()
        return True, f"[BRUTE] Progress: {state.brute_progress}%"
    return False, "[FAILED] Wrong target"

def cmd_red_flood(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    state = get_state()
    net_mod = ModuleDefense.query.filter_by(server='web', module='net').first()
    if net_mod.integrity >= 100: return False, "[BLOCKED] Net filter at 100%"
    load_inc = 40 - int(net_mod.integrity * 0.3)
    state.server_load = min(100, state.server_load + load_inc)
    if state.server_load >= 100:
        web = get_server('web')
        web.hp = max(0, web.hp - 20)
        if web.hp <= 0: compromise_server('web', 'red', player)
    db.session.commit()
    return True, f"[FLOOD] Load +{load_inc}%"

def cmd_red_insider(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    if not player.is_saboteur: return False, "[DENIED] Not insider"
    if flags.get('sabotage', '') == 'cooling': return True, "[INSIDER] Cooling sabotaged. -10 HP every 30s"
    return False, "[ERROR] Usage: insider --sabotage=cooling"

def cmd_red_capture_flag(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    srv_name = flags.get('server', '')
    if not srv_name: return False, "[ERROR] Usage: capture_flag --server=<name>"
    srv = get_server(srv_name)
    if not srv or srv.controlled_by != 'red': return False, f"[FAILED] You must control {srv_name} first"
    flag = Flag.query.filter_by(server=srv_name, active=True).first()
    if not flag: return False, f"[NO FLAG] No active flag on {srv_name}"
    flag.captured_by, flag.active = player.name, False
    add_score(player, 200)
    db.session.add(Event(text=f'🏆 {player.name} captured flag on {srv_name}!'))
    db.session.commit()
    return True, f"[FLAG CAPTURED] {flag.flag_code}\n+200 Score"

def cmd_red_solve_quest(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    ans = flags.get('answer', '')
    if not ans: return False, "[ERROR] Usage: solve_quest --answer=<word>"
    quest = Quest.query.filter_by(active=True).order_by(Quest.spawned_at.desc()).first()
    if not quest: return False, "[NO QUEST] No active quests"
    if ans.upper() == quest.answer.upper():
        add_score(player, quest.reward_score)
        quest.active = False
        db.session.commit()
        return True, f"[QUEST DONE] +{quest.reward_score} Score"
    return False, "[WRONG] Incorrect answer"

def cmd_red_stats(player, flags):
    imp_info = f"\n  └─ IMPERSONATING: {player.impersonating}" if player.impersonating else ""
    return True, f"[STATS] {player.name}\n  ├─ Rank: {player.rank}\n  ├─ Score: {player.score}\n  ├─ Saboteur: {player.is_saboteur}{imp_info}"

# === КОМАНДЫ GREEN TEAM ===
def cmd_green_monitor(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    recent = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(8).all()
    anomalies = Anomaly.query.filter_by(active=True).all()
    out = "[MONITOR] Last actions:\n" + "\n".join([f"  {'✓' if r.success else '✗'} [{r.timestamp.strftime('%H:%M:%S')}] {r.player}: {r.command[:40]}" for r in recent])
    for a in anomalies: out += f"\n  ? [{datetime.utcnow().strftime('%H:%M:%S')}] {a.hidden_in_log[:50]} [ID:{a.id}]"
    return True, out

def cmd_green_patch(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    srv_name, mod_name = flags.get('server', ''), flags.get('module', '')
    if not srv_name or mod_name not in ['sql', 'xss', 'auth', 'net']: return False, "[ERROR] Usage: patch --server=<name> --module=<sql|xss|auth|net>"
    srv = get_server(srv_name)
    if not srv: return False, f"[ERROR] Unknown: {srv_name}"
    mod = ModuleDefense.query.filter_by(server=srv_name, module=mod_name).first()
    p_list = mod.patched_by.split(',') if mod.patched_by else []
    if player.name not in p_list: p_list.append(player.name)
    mod.patched_by, mod.integrity = ','.join(p_list), min(100, len(p_list) * 20)
    add_score(player, 20)
    db.session.commit()
    return True, f"[PATCH] {srv_name}/{mod_name}: {mod.integrity}%. +20 Score"

def cmd_green_harden(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    srv_name = flags.get('server', '')
    if not srv_name: return False, "[ERROR] Usage: harden --server=<name>"
    srv = get_server(srv_name)
    if not srv: return False, f"[ERROR] Unknown: {srv_name}"
    for m in ModuleDefense.query.filter_by(server=srv_name).all(): m.hardened_until = datetime.utcnow() + timedelta(minutes=2)
    add_score(player, 50)
    db.session.commit()
    return True, f"[HARDEN] {srv_name} fortified for 2 minutes. +50 Score"

def cmd_green_forensics(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    srv_name = flags.get('server', '')
    if not srv_name: return False, "[ERROR] Usage: forensics --server=<name>"
    logs = AttackLog.query.filter(AttackLog.command.contains(srv_name)).order_by(AttackLog.timestamp.desc()).limit(5).all()
    if not logs: logs = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(5).all()
    out = f"[FORENSICS] {srv_name} analysis:\n" + "\n".join([f"  ├─ [{r.timestamp.strftime('%H:%M:%S')}] {r.player} ({r.team}): {r.command[:40]}" for r in logs])
    for imp in Player.query.filter(Player.impersonating != None).all():
        if imp.impersonate_until and imp.impersonate_until > datetime.utcnow(): out += f"\n  └─ [!] SUSPICIOUS: {imp.name} may be impersonating!"
    add_score(player, 40)
    db.session.commit()
    return True, out + "\n+40 Score"

def cmd_green_create_honeypot(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    srv_name = flags.get('server', '')
    if not srv_name: return False, "[ERROR] Usage: create_honeypot --server=<name>"
    srv = get_server(srv_name)
    if not srv: return False, f"[ERROR] Unknown: {srv_name}"
    if srv.controlled_by == 'red': return False, "[FAILED] Server already compromised"
    srv.honeypot = True
    add_score(player, 80)
    db.session.commit()
    return True, f"[HONEYPOT] {srv_name} is now a trap. +80 Score"

def cmd_green_isolate(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    srv_name = flags.get('server', '')
    if not srv_name: return False, "[ERROR] Usage: isolate --server=<name>"
    srv = get_server(srv_name)
    if not srv: return False, f"[ERROR] Unknown: {srv_name}"
    srv.status = 'offline'
    for conn in ServerConnection.query.filter((ServerConnection.from_server == srv_name) | (ServerConnection.to_server == srv_name)).all(): conn.active = False
    add_score(player, 40)
    db.session.commit()
    return True, f"[ISOLATE] {srv_name} disconnected. +40 Score"

def cmd_green_restore(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    srv_name = flags.get('server', '')
    if not srv_name: return False, "[ERROR] Usage: restore --server=<name>"
    srv = get_server(srv_name)
    if not srv: return False, f"[ERROR] Unknown: {srv_name}"
    srv.status, srv.hp, srv.controlled_by, srv.honeypot = 'online', 100, None, False
    for conn in ServerConnection.query.filter((ServerConnection.from_server == srv_name) | (ServerConnection.to_server == srv_name)).all(): conn.active = True
    add_score(player, 60)
    db.session.commit()
    return True, f"[RESTORE] {srv_name} restored. +60 Score"

def cmd_green_reboot(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    if get_server('backup').controlled_by == 'red': return False, "[FAILED] Backup compromised"
    state = get_state()
    now = datetime.utcnow()
    if state.reboot_cooldown and state.reboot_cooldown > now: return False, f"[COOLDOWN] Wait {int((state.reboot_cooldown - now).total_seconds())}s"
    state.server_load, state.reboot_cooldown = 0, now + timedelta(seconds=60)
    add_score(player, 30)
    db.session.commit()
    return True, "[REBOOT] Load cleared. +30 Score"

def cmd_green_kick(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    user = flags.get('user', '')
    if not user: return False, "[ERROR] Usage: kick --user=<name>"
    state, target = get_state(), Player.query.filter_by(name=user).first()
    if target and target.is_saboteur:
        target.is_saboteur, state.saboteur_active, state.brute_progress = False, False, 0
        add_score(player, 100)
        db.session.commit()
        return True, f"[KICK] Saboteur {user} removed. +100 Score"
    if target and target.impersonating:
        target.impersonating, target.impersonate_until = None, None
        add_score(player, 150)
        db.session.commit()
        return True, f"[EXPOSED] Impersonator {user} revealed! +150 Score"
    return False, f"[FAILED] {user} is not a threat"

def cmd_green_changepass(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    user, new_pass = flags.get('user', ''), flags.get('new', '')
    if not user or not new_pass: return False, "[ERROR] Usage: change_pass --user=<sys_backup|impersonate> --new=<pass>"
    state = get_state()
    if user == 'sys_backup':
        state.brute_progress = 0
        add_score(player, 50)
        db.session.commit()
        return True, f"[CHANGED] Brute progress reset. +50 Score"
    elif user == 'impersonate':
        state.impersonate_password = new_pass
        add_score(player, 100)
        db.session.commit()
        return True, f"[CHANGED] Impersonate password changed! +100 Score"
    return False, f"[FAILED] Unknown user"

def cmd_green_solve_quest(player, flags):
    if not check_cooldown(player): return False, "[COOLDOWN] Wait 1.5s"
    ans = flags.get('answer', '')
    if not ans: return False, "[ERROR] Usage: solve_quest --answer=<word>"
    quest = Quest.query.filter_by(active=True).order_by(Quest.spawned_at.desc()).first()
    if not quest: return False, "[NO QUEST] No active quests"
    if ans.upper() == quest.answer.upper():
        add_score(player, quest.reward_score)
        quest.active = False
        db.session.commit()
        return True, f"[QUEST DONE] +{quest.reward_score} Score"
    return False, "[WRONG] Incorrect answer"

def cmd_green_stats(player, flags):
    return True, f"[STATS] {player.name}\n  ├─ Rank: {player.rank}\n  ├─ Score: {player.score}"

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
    db.session.add(Player(name=name, team=team, score=0, rank='Script Kiddie', last_action=0.0))
    db.session.commit()
    session['player_name'], session['team'] = name, team
    return jsonify({'success': True, 'redirect': '/game'})

@app.route('/api/command', methods=['POST'])
def command():
    if 'player_name' not in session: return jsonify({'error': 'Not logged in'}), 401
    player = get_player()
    if not player: return jsonify({'error': 'Player not found'}), 404
    eff_team = 'green' if (player.impersonating and player.impersonate_until and player.impersonate_until > datetime.utcnow()) else player.team
    if player.blacklisted_until and player.blacklisted_until > datetime.utcnow():
        return jsonify({'output': f"[BLACKLISTED] IP blocked for {int((player.blacklisted_until - datetime.utcnow()).total_seconds())}s", 'success': False, 'score': player.score})
    
    spawn_dynamic_event()
    spawn_flag()
    sabotage_tick()
    
    cmd_str = request.json.get('command', '').strip()
    if not cmd_str: return jsonify({'output': '[ERROR] Empty command', 'success': False, 'score': player.score})
    cmd, flags = parse_command(cmd_str)
    if not cmd: return jsonify({'output': '[ERROR] Invalid command', 'success': False, 'score': player.score})
    
    output, success = "", False
    cmd_map_red = {'scan': cmd_red_scan, 'exploit': cmd_red_exploit, 'cat': cmd_red_cat, 'decrypt': cmd_red_decrypt, 'impersonate': cmd_red_impersonate, 'deface': cmd_red_deface, 'exfiltrate': cmd_red_exfiltrate, 'brute': cmd_red_brute, 'flood': cmd_red_flood, 'insider': cmd_red_insider, 'capture_flag': cmd_red_capture_flag, 'solve_quest': cmd_red_solve_quest, 'stats': cmd_red_stats}
    cmd_map_green = {'monitor': cmd_green_monitor, 'patch': cmd_green_patch, 'harden': cmd_green_harden, 'forensics': cmd_green_forensics, 'create_honeypot': cmd_green_create_honeypot, 'isolate': cmd_green_isolate, 'restore': cmd_green_restore, 'reboot': cmd_green_reboot, 'kick': cmd_green_kick, 'change_pass': cmd_green_changepass, 'solve_quest': cmd_green_solve_quest, 'stats': cmd_green_stats}
    
    if eff_team == 'red' and cmd in cmd_map_red: success, output = cmd_map_red[cmd](player, flags)
    elif eff_team == 'green' and cmd in cmd_map_green: success, output = cmd_map_green[cmd](player, flags)
    else: output = f"[UNKNOWN] Command '{cmd}' not found"
    
    log_action(player.name, player.team, cmd_str, output, success)
    return jsonify({'output': output, 'success': success, 'score': player.score, 'rank': player.rank, 'impersonating': player.impersonating})

@app.route('/api/status')
def status():
    sabotage_tick()
    player = get_player()
    state = get_state()
    servers = {s.name: {'hp': s.hp, 'status': s.status, 'controlled': s.controlled_by, 'honeypot': s.honeypot} for s in Server.query.all()}
    recent = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(15).all()
    logs = [{'time': r.timestamp.strftime('%H:%M:%S'), 'player': r.player, 'team': r.team, 'cmd': r.command, 'out': r.output, 'ok': r.success} for r in recent]
    events = Event.query.order_by(Event.timestamp.desc()).limit(5).all()
    events_list = [{'time': e.timestamp.strftime('%H:%M:%S'), 'text': e.text} for e in events]
    quests = Quest.query.filter_by(active=True).all()
    quests_list = [{'question': q.question, 'reward_score': q.reward_score} for q in quests]
    flags = Flag.query.filter_by(active=True).all()
    flags_list = [{'server': f.server, 'expires': f.expires_at.strftime('%H:%M:%S') if f.expires_at else ''} for f in flags]
    
    red_score = sum(p.score for p in Player.query.filter_by(team='red').all())
    green_score = sum(p.score for p in Player.query.filter_by(team='green').all())
    
    return jsonify({
        'level': state.level, 'load': state.server_load, 'brute': state.brute_progress, 'saboteur': state.saboteur_active,
        'servers': servers, 'logs': logs, 'events': events_list, 'quests': quests_list, 'flags': flags_list,
        'score': player.score if player else 0, 'rank': player.rank if player else 'Script Kiddie',
        'is_saboteur': player.is_saboteur if player else False, 'impersonating': player.impersonating if player else None,
        'blacklisted': player.blacklisted_until and player.blacklisted_until > datetime.utcnow() if player else False,
        'game_over': state.game_over, 'winner': state.winner, 'red_score': red_score, 'green_score': green_score
    })

@app.route('/api/admin/set_level', methods=['POST'])
def set_level():
    level = request.json.get('level')
    if level not in [1, 2, 3, 4]: return jsonify({'error': 'Invalid'}), 400
    state = get_state()
    state.level, state.server_load = level, 0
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
    for s in Server.query.all(): s.hp, s.status, s.controlled_by, s.honeypot = 100, 'online', None, False
    for c in ServerConnection.query.all(): c.active = True
    for m in ModuleDefense.query.all(): m.integrity, m.patched_by, m.hardened_until = 0, "", None
    Defacement.query.delete(); LeakedData.query.delete(); AttackLog.query.delete(); Event.query.delete()
    Player.query.delete(); Quest.query.delete(); Flag.query.delete(); Anomaly.query.delete()
    state = get_state()
    state.level, state.server_load, state.brute_progress, state.saboteur_active, state.game_over, state.winner = 1, 0, 0, False, False, None
    state.impersonate_password = ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))
    db.session.commit()
    return jsonify({'success': True})
@app.route('/api/admin/stats')
def admin_stats():
    """Детальная статистика для графиков"""
    state = get_state()
    
    # Данные по серверам
    servers_data = []
    for s in Server.query.all():
        mods = ModuleDefense.query.filter_by(server=s.name).all()
        avg_integrity = sum(m.integrity for m in mods) / len(mods) if mods else 0
        servers_data.append({
            'name': s.name,
            'hp': s.hp,
            'status': s.status,
            'controlled': s.controlled_by or 'none',
            'avg_integrity': int(avg_integrity),
            'honeypot': s.honeypot
        })
    
    # Статистика атак по типам
    attack_types = {}
    for log in AttackLog.query.all():
        cmd = log.command.split()[0] if log.command else 'unknown'
        attack_types[cmd] = attack_types.get(cmd, 0) + 1
    
    # История здоровья (последние 20 записей)
    hp_history = []
    for log in AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(20).all():
        hp_history.append({
            'time': log.timestamp.strftime('%H:%M:%S'),
            'event': 'BREACH' if log.success and log.command.startswith('exploit') else 'BLOCK'
        })
    hp_history.reverse()
    
    # Игроки по рангам
    ranks = {}
    for p in Player.query.all():
        ranks[p.rank] = ranks.get(p.rank, 0) + 1
    
    # Активные квесты и флаги
    active_quests = Quest.query.filter_by(active=True).count()
    active_flags = Flag.query.filter_by(active=True).count()
    
    # Время игры
    first_log = AttackLog.query.order_by(AttackLog.timestamp.asc()).first()
    game_duration = int((datetime.utcnow() - first_log.timestamp).total_seconds() / 60) if first_log else 0
    
    return jsonify({
        'servers': servers_data,
        'attack_types': attack_types,
        'hp_history': hp_history,
        'ranks': ranks,
        'active_quests': active_quests,
        'active_flags': active_flags,
        'game_duration': game_duration,
        'total_logs': AttackLog.query.count(),
        'total_players': Player.query.count(),
        'level': state.level,
        'load': state.server_load,
        'saboteur': state.saboteur_active,
        'brute_progress': state.brute_progress
    })
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
