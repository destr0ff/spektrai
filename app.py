import os
import re
import random
import string
import base64
from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = "cyber-siege-v6-crypto"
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
    impersonating = db.Column(db.String(50), nullable=True)  # Кого имитирует
    impersonate_until = db.Column(db.DateTime, nullable=True)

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
    encrypted = db.Column(db.Boolean, default=False)  # Зашифрован ransomware
    encrypted_until = db.Column(db.DateTime, nullable=True)
    honeypot = db.Column(db.Boolean, default=False)  # Ловушка защитников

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
    last_flag_spawn = db.Column(db.DateTime, default=datetime.utcnow)
    last_anomaly_spawn = db.Column(db.DateTime, default=datetime.utcnow)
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
    quest_type = db.Column(db.String(20))
    question = db.Column(db.String(500))
    answer = db.Column(db.String(100))
    reward_cp = db.Column(db.Integer, default=50)
    reward_credits = db.Column(db.Integer, default=100)
    active = db.Column(db.Boolean, default=True)
    spawned_at = db.Column(db.DateTime, default=datetime.utcnow)

class EncryptedFile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(50), unique=True)
    server = db.Column(db.String(20))
    encrypted_content = db.Column(db.String(500))
    encryption_key = db.Column(db.String(50))  # XOR ключ
    decrypted_content = db.Column(db.String(500))
    hint = db.Column(db.String(200))  # Подсказка для взлома

class Flag(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    server = db.Column(db.String(20))
    flag_code = db.Column(db.String(50))
    captured_by = db.Column(db.String(50), nullable=True)
    active = db.Column(db.Boolean, default=True)
    spawned_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=True)

class PlayerMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender = db.Column(db.String(50))
    receiver = db.Column(db.String(50))
    encrypted_msg = db.Column(db.String(500))
    encryption_key = db.Column(db.String(50))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    read = db.Column(db.Boolean, default=False)

class Anomaly(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    anomaly_type = db.Column(db.String(20))  # hint, trap, clue
    content = db.Column(db.String(300))
    hidden_in_log = db.Column(db.String(500))  # Маскируется под лог
    reward_cp = db.Column(db.Integer, default=30)
    active = db.Column(db.Boolean, default=True)
    spawned_at = db.Column(db.DateTime, default=datetime.utcnow)

# === ИНИЦИАЛИЗАЦИЯ ===
with app.app_context():
    db.create_all()
    
    if not GameState.query.first():
        pw = ''.join(random.choices(string.digits, k=6))
        imp_pw = ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))
        db.session.add(GameState(level=1, server_load=0, brute_target_pass=pw, impersonate_password=imp_pw))
    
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
    
    # Создаём зашифрованный файл на admin сервере
    if not EncryptedFile.query.first():
        secret_msg = f"IMPERSONATE_ACCESS_GRANTED password:{imp_pw}"
        key = "CIPHER"
        encrypted = xor_encrypt(secret_msg, key)
        db.session.add(EncryptedFile(
            filename='admin_credentials.enc',
            server='admin',
            encrypted_content=encrypted,
            encryption_key=key,
            decrypted_content=secret_msg,
            hint='XOR cipher with keyword. Look for patterns in admin logs.'
        ))
        # Второй файл на db
        secret_msg2 = "BACKDOOR_PORT:8888 access:root"
        key2 = "SECRET"
        encrypted2 = xor_encrypt(secret_msg2, key2)
        db.session.add(EncryptedFile(
            filename='backdoor.enc',
            server='db',
            encrypted_content=encrypted2,
            encryption_key=key2,
            decrypted_content=secret_msg2,
            hint='Another XOR. Key hidden in leaked data.'
        ))
    
    db.session.commit()

# === УТИЛИТЫ ===
def xor_encrypt(text, key):
    """Простое XOR шифрование"""
    result = []
    for i, c in enumerate(text):
        k = key[i % len(key)]
        result.append(chr(ord(c) ^ ord(k)))
    return base64.b64encode(''.join(result).encode('latin-1')).decode()

def xor_decrypt(encoded, key):
    """Расшифровка XOR"""
    try:
        decoded = base64.b64decode(encoded).decode('latin-1')
        result = []
        for i, c in enumerate(decoded):
            k = key[i % len(key)]
            result.append(chr(ord(c) ^ ord(k)))
        return ''.join(result)
    except:
        return None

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

def spawn_flag():
    """Спавнит CTF-флаг каждые 3 минуты"""
    state = get_state()
    now = datetime.utcnow()
    if (now - state.last_flag_spawn).total_seconds() < 180:
        return
    state.last_flag_spawn = now
    server = random.choice(['web', 'db', 'backup', 'admin'])
    flag_code = 'FLAG{' + ''.join(random.choices(string.ascii_uppercase + string.digits, k=8)) + '}'
    expires = now + timedelta(minutes=2)
    db.session.add(Flag(server=server, flag_code=flag_code, expires_at=expires))
    db.session.add(Event(text=f'🚩 FLAG SPAWNED on {server}! First to capture gets rewards!'))
    db.session.commit()

def spawn_anomaly():
    """Спавнит аномалию каждые 5 минут"""
    state = get_state()
    now = datetime.utcnow()
    if (now - state.last_anomaly_spawn).total_seconds() < 300:
        return
    state.last_anomaly_spawn = now
    anomaly_type = random.choice(['hint', 'clue'])
    if anomaly_type == 'hint':
        content = f"XOR key hint: {random.choice(['CIPHER', 'SECRET', 'KEY', 'ADMIN'])}"
        hidden = f"[INFO] Routine check passed. {content}"
    else:
        content = f"Backdoor detected on port {random.randint(1000, 9999)}"
        hidden = f"[DEBUG] Port scan completed. {content}"
    db.session.add(Anomaly(anomaly_type=anomaly_type, content=content, hidden_in_log=hidden, reward_cp=30))
    db.session.commit()

def spawn_dynamic_event():
    state = get_state()
    now = datetime.utcnow()
    if (now - state.last_event_spawn).total_seconds() < 600:
        return
    state.last_event_spawn = now
    event_type = random.choice(['vuln', 'quest_crypto', 'quest_stego'])
    if event_type == 'vuln':
        server = random.choice(['web', 'db', 'admin'])
        module = random.choice(['sql', 'xss', 'auth'])
        mod = ModuleDefense.query.filter_by(server=server, module=module).first()
        if mod:
            mod.integrity = max(0, mod.integrity - 30)
            db.session.add(Event(text=f'⚠ VULNERABILITY: {server}/{module} weakened!'))
    elif event_type == 'quest_crypto':
        original = random.choice(['HACK', 'DEFEND', 'ATTACK', 'BREACH'])
        shift = random.randint(1, 5)
        encrypted = ''.join(chr((ord(c) - 65 + shift) % 26 + 65) for c in original)
        db.session.add(Quest(quest_type='crypto', question=f'Decrypt Caesar (shift {shift}): {encrypted}', answer=original, reward_cp=50, reward_credits=100))
        db.session.add(Event(text=f'🔐 CRYPTO QUEST appeared!'))
    elif event_type == 'quest_stego':
        secret = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
        encoded = base64.b64encode(secret.encode()).decode()
        db.session.add(Quest(quest_type='stego', question=f'Decode Base64: {encoded}', answer=secret, reward_cp=60, reward_credits=120))
        db.session.add(Event(text=f'🕵 STEGO QUEST appeared!'))
    db.session.commit()

# === КОМАНДЫ КРАСНЫХ ===
def cmd_red_scan(player, flags):
    if player.cp < 10: return False, "[OVERLOAD] Need 10 CP"
    player.cp -= 10
    target = flags.get('target', 'all')
    if target == 'all':
        out = "[SCAN] Network:\n"
        for srv in Server.query.all():
            honeypot_mark = " [HONEYPOT?]" if srv.honeypot and player.rank in ['Elite', 'Legend'] else ""
            out += f"  ├─ {srv.name}: {srv.status} HP:{srv.hp}%{honeypot_mark}\n"
        db.session.commit()
        return True, out
    srv = get_server(target)
    if not srv: return False, f"[ERROR] Unknown: {target}"
    out = f"[SCAN] {srv.name}\n"
    out += f"  ├─ Status: {srv.status}\n"
    out += f"  ├─ HP: {srv.hp}%\n"
    out += f"  ├─ Controlled: {srv.controlled_by or 'nobody'}\n"
    out += f"  ├─ Encrypted: {srv.encrypted}\n"
    if srv.honeypot and player.rank in ['Elite', 'Legend']:
        out += f"  └─ [!] SUSPICIOUS: May be honeypot\n"
    mods = ModuleDefense.query.filter_by(server=target).all()
    for m in mods:
        out += f"  ├─ {m.module.upper()}: {m.integrity}%\n"
    # Показываем файлы
    files = EncryptedFile.query.filter_by(server=target).all()
    for f in files:
        out += f"  ├─ FILE: {f.filename} ({len(f.encrypted_content)} bytes)\n"
    db.session.commit()
    return True, out

def cmd_red_exploit(player, flags):
    if player.cp < 30: return False, "[OVERLOAD] Need 30 CP"
    server = flags.get('server', '')
    attack_type = flags.get('type', '')
    payload = flags.get('payload', '')
    if not server or not attack_type:
        return False, "[ERROR] Usage: exploit --server=<name> --type=<sqli|xss> --payload=\"<code>\""
    player.cp -= 30
    srv = get_server(server)
    if not srv: return False, f"[ERROR] Unknown: {server}"
    if srv.status == 'offline': return False, f"[FAILED] {server} offline"
    if srv.honeypot:
        player.blacklisted_until = datetime.utcnow() + timedelta(seconds=90)
        db.session.commit()
        return False, "[HONEYPOT TRIGGERED] You walked into a trap! BLACKLISTED 90s"
    if server == 'db' and not check_connection('web', 'db'): return False, "[BLOCKED] No route to db"
    if server == 'admin' and not check_connection('web', 'admin'): return False, "[BLOCKED] No route to admin"
    if server == 'core' and not (check_connection('admin', 'core') or check_connection('backup', 'core')): return False, "[BLOCKED] No route to core"
    mod = ModuleDefense.query.filter_by(server=server, module='sql' if attack_type == 'sqli' else 'xss').first()
    weak_payloads = ['admin', '1234', 'password', 'test']
    if payload.lower() in weak_payloads:
        player.blacklisted_until = datetime.utcnow() + timedelta(seconds=60)
        db.session.commit()
        return False, "[HONEYPOT] Weak payload. BLACKLISTED 60s"
    # Проверяем hardened
    now = datetime.utcnow()
    effective_integrity = mod.integrity
    if mod.hardened_until and mod.hardened_until > now:
        effective_integrity = min(100, mod.integrity + 50)
    if effective_integrity >= 100:
        db.session.commit()
        return False, f"[BLOCKED] {mod.module.upper()} at 100%"
    if attack_type == 'sqli' and ("' OR" in payload.upper() or "1=1" in payload):
        damage = 30 - int(effective_integrity * 0.2)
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
        damage = 20 - int(effective_integrity * 0.15)
        srv.hp = max(0, srv.hp - damage)
        if srv.hp <= 0:
            compromise_server(server, 'red')
            add_xp(player, 100)
            db.session.commit()
            return True, f"[BREACH] {server} COMPROMISED! +100 XP"
        db.session.commit()
        return True, f"[HIT] {server} HP -{damage}%. Current: {srv.hp}%"
    db.session.commit()
    return False, "[INVALID] Payload doesn't match pattern"

def cmd_red_cat(player, flags):
    """Просмотр файла на взломанном сервере"""
    filename = flags.get('file', '')
    server = flags.get('server', '')
    if not filename or not server:
        return False, "[ERROR] Usage: cat --server=<name> --file=<filename>"
    srv = get_server(server)
    if not srv or srv.controlled_by != 'red':
        return False, f"[FAILED] You don't control {server}"
    f = EncryptedFile.query.filter_by(filename=filename, server=server).first()
    if not f:
        return False, f"[ERROR] File not found: {filename}"
    # Показываем зашифрованное содержимое (кракозябры)
    out = f"[CAT] {filename} on {server}:\n"
    out += f"  HINT: {f.hint}\n"
    out += f"  CONTENT (encrypted):\n  {f.encrypted_content[:100]}...\n"
    out += f"  Use: decrypt --file={filename} --key=<keyword>"
    return True, out

def cmd_red_decrypt(player, flags):
    """Расшифровка файла"""
    filename = flags.get('file', '')
    key = flags.get('key', '')
    if not filename or not key:
        return False, "[ERROR] Usage: decrypt --file=<name> --key=<keyword>"
    f = EncryptedFile.query.filter_by(filename=filename).first()
    if not f:
        return False, f"[ERROR] File not found: {filename}"
    decrypted = xor_decrypt(f.encrypted_content, key)
    if decrypted and decrypted == f.decrypted_content:
        add_xp(player, 150)
        player.credits += 200
        give_achievement(player, 'Crypto Master')
        db.session.commit()
        out = f"[DECRYPTED] {filename}:\n  {decrypted}\n  +150 XP, +200 credits"
        # Если это файл с паролем для impersonate
        if 'IMPERSONATE' in decrypted:
            out += "\n\n[!] IMPERSONATE PASSWORD FOUND! Use: impersonate --user=<green_name> --password=<pass>"
        db.session.commit()
        return True, out
    else:
        return False, "[FAILED] Wrong key. Decryption produced garbage."

def cmd_red_impersonate(player, flags):
    """Войти под видом защитника"""
    user = flags.get('user', '')
    password = flags.get('password', '')
    if not user or not password:
        return False, "[ERROR] Usage: impersonate --user=<green_name> --password=<pass>"
    state = get_state()
    if password != state.impersonate_password:
        player.blacklisted_until = datetime.utcnow() + timedelta(seconds=120)
        db.session.commit()
        return False, "[FAILED] Wrong password. BLACKLISTED 120s"
    target = Player.query.filter_by(name=user, team='green').first()
    if not target:
        return False, f"[FAILED] Green player '{user}' not found"
    player.impersonating = user
    player.impersonate_until = datetime.utcnow() + timedelta(minutes=5)
    add_xp(player, 300)
    give_achievement(player, 'Social Engineer')
    db.session.commit()
    return True, f"[IMPERSONATING] You are now {user} for 5 minutes. Use green commands!"

def cmd_red_deface(player, flags):
    if player.cp < 20: return False, "[OVERLOAD] Need 20 CP"
    server = flags.get('server', '')
    msg = flags.get('msg', '')
    if not server or not msg: return False, "[ERROR] Usage: deface --server=web --msg=\"<text>\""
    player.cp -= 20
    srv = get_server(server)
    if not srv or srv.controlled_by != 'red': return False, f"[FAILED] You don't control {server}"
    db.session.add(Defacement(server=server, message=msg))
    add_xp(player, 30)
    give_achievement(player, 'Vandal')
    db.session.commit()
    return True, f"[DEFACE] Posted on {server}. +30 XP"

def cmd_red_exfiltrate(player, flags):
    if player.cp < 25: return False, "[OVERLOAD] Need 25 CP"
    server = flags.get('server', '')
    if not server: return False, "[ERROR] Usage: exfiltrate --server=db"
    player.cp -= 25
    srv = get_server(server)
    if not srv or srv.controlled_by != 'red': return False, f"[FAILED] You don't control {server}"
    if server == 'db':
        leaked = LeakedData.query.filter_by(server='db').all()
        out = "[EXFIL] Data from db:\n"
        for l in leaked: out += f"  └─ {l.data}\n"
        player.credits += 200
        add_xp(player, 80)
        give_achievement(player, 'Data Thief')
        db.session.commit()
        return True, out + f"\n+200 credits, +80 XP"
    return False, f"[FAILED] No data on {server}"

def cmd_red_brute(player, flags):
    if player.cp < 20: return False, "[OVERLOAD] Need 20 CP"
    target = flags.get('target', 'admin')
    player.cp -= 20
    state = get_state()
    admin_srv = get_server('admin')
    if admin_srv.controlled_by != 'red': return False, "[BLOCKED] Compromise admin first"
    auth_mod = ModuleDefense.query.filter_by(server='admin', module='auth').first()
    if auth_mod.integrity >= 100: return False, "[BLOCKED] Auth at 100%"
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
            return True, f"[CRACKED] sys_backup! +150 XP. Use: insider --sabotage=cooling"
        db.session.commit()
        return True, f"[BRUTE] Progress: {state.brute_progress}%"
    return False, "[FAILED] Wrong target"

def cmd_red_flood(player, flags):
    if player.cp < 50: return False, "[OVERLOAD] Need 50 CP"
    player.cp -= 50
    state = get_state()
    net_mod = ModuleDefense.query.filter_by(server='web', module='net').first()
    if net_mod.integrity >= 100: return False, "[BLOCKED] Net filter at 100%"
    load_increase = 40 - int(net_mod.integrity * 0.3)
    state.server_load = min(100, state.server_load + load_increase)
    if state.server_load >= 100:
        web = get_server('web')
        web.hp = max(0, web.hp - 20)
        if web.hp <= 0: compromise_server('web', 'red')
    db.session.commit()
    return True, f"[FLOOD] Load +{load_increase}%"

def cmd_red_insider(player, flags):
    if not player.is_saboteur: return False, "[DENIED] Not insider"
    sabotage = flags.get('sabotage', '')
    if sabotage == 'cooling':
        return True, "[INSIDER] Cooling sabotaged. -10 HP every 30s"
    return False, "[ERROR] Usage: insider --sabotage=cooling"

def cmd_red_capture_flag(player, flags):
    """Захват CTF-флага"""
    server = flags.get('server', '')
    if not server: return False, "[ERROR] Usage: capture_flag --server=<name>"
    srv = get_server(server)
    if not srv or srv.controlled_by != 'red':
        return False, f"[FAILED] You must control {server} first"
    flag = Flag.query.filter_by(server=server, active=True).first()
    if not flag:
        return False, f"[NO FLAG] No active flag on {server}"
    flag.captured_by = player.name
    flag.active = False
    player.credits += 300
    player.cp = min(100, player.cp + 50)
    add_xp(player, 200)
    give_achievement(player, 'Flag Hunter')
    db.session.add(Event(text=f'🏆 {player.name} captured flag on {server}!'))
    db.session.commit()
    return True, f"[FLAG CAPTURED] {flag.flag_code}\n+300 credits, +50 CP, +200 XP"

def cmd_red_send_msg(player, flags):
    """Шифрованное сообщение"""
    to = flags.get('to', '')
    msg = flags.get('msg', '')
    key = flags.get('key', '')
    if not to or not msg or not key:
        return False, "[ERROR] Usage: send_msg --to=<user> --msg=\"<text>\" --key=<key>"
    target = Player.query.filter_by(name=to).first()
    if not target:
        return False, f"[FAILED] User '{to}' not found"
    encrypted = xor_encrypt(msg, key)
    db.session.add(PlayerMessage(sender=player.name, receiver=to, encrypted_msg=encrypted, encryption_key=key))
    db.session.commit()
    return True, f"[MSG SENT] Encrypted message to {to}"

def cmd_red_analyze_anomaly(player, flags):
    """Анализ аномалии"""
    anomaly_id = flags.get('id', '')
    if not anomaly_id: return False, "[ERROR] Usage: analyze_anomaly --id=<number>"
    try:
        aid = int(anomaly_id)
    except:
        return False, "[ERROR] Invalid ID"
    anomaly = Anomaly.query.filter_by(id=aid, active=True).first()
    if not anomaly:
        return False, "[NOT FOUND] Anomaly not found or already analyzed"
    anomaly.active = False
    player.cp = min(100, player.cp + anomaly.reward_cp)
    add_xp(player, 30)
    db.session.commit()
    return True, f"[ANALYZED] {anomaly.content}\n+{anomaly.reward_cp} CP"

def cmd_red_stats(player, flags):
    achs = Achievement.query.filter_by(player=player.name).all()
    ach_list = ', '.join([a.achievement for a in achs]) if achs else 'None'
    impersonate_info = ""
    if player.impersonating:
        impersonate_info = f"\n  └─ IMPERSONATING: {player.impersonating}"
    out = f"[STATS] {player.name}\n"
    out += f"  ├─ Rank: {player.rank}\n"
    out += f"  ├─ XP: {player.xp}\n"
    out += f"  ├─ Credits: ${player.credits}\n"
    out += f"  ├─ Saboteur: {player.is_saboteur}{impersonate_info}\n"
    out += f"  └─ Achievements: {ach_list}"
    return True, out

def cmd_red_solve_quest(player, flags):
    answer = flags.get('answer', '')
    if not answer: return False, "[ERROR] Usage: solve_quest --answer=<word>"
    quest = Quest.query.filter_by(active=True).order_by(Quest.spawned_at.desc()).first()
    if not quest: return False, "[NO QUEST] No active quests"
    if answer.upper() == quest.answer.upper():
        player.cp = min(100, player.cp + quest.reward_cp)
        player.credits += quest.reward_credits
        add_xp(player, 50)
        quest.active = False
        give_achievement(player, 'Quest Solver')
        db.session.commit()
        return True, f"[QUEST DONE] +{quest.reward_cp} CP, +${quest.reward_credits}"
    return False, "[WRONG] Incorrect answer"

# === КОМАНДЫ ЗЕЛЁНЫХ ===
def cmd_green_monitor(player, flags):
    if player.cp < 10: return False, "[OVERLOAD] Need 10 CP"
    player.cp -= 10
    recent = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(8).all()
    anomalies = Anomaly.query.filter_by(active=True).all()
    out = "[MONITOR] Last actions:\n"
    for r in recent:
        status = "✓" if r.success else "✗"
        out += f"  {status} [{r.timestamp.strftime('%H:%M:%S')}] {r.player}: {r.command[:40]}\n"
    # Вставляем аномалии в логи
    for a in anomalies:
        out += f"  ? [{datetime.utcnow().strftime('%H:%M:%S')}] {a.hidden_in_log[:50]} [ID:{a.id}]\n"
    db.session.commit()
    return True, out

def cmd_green_patch(player, flags):
    if player.cp < 20: return False, "[OVERLOAD] Need 20 CP"
    server = flags.get('server', '')
    module = flags.get('module', '')
    if not server or module not in ['sql', 'xss', 'auth', 'net']:
        return False, "[ERROR] Usage: patch --server=<name> --module=<sql|xss|auth|net>"
    player.cp -= 20
    srv = get_server(server)
    if not srv: return False, f"[ERROR] Unknown: {server}"
    mod = ModuleDefense.query.filter_by(server=server, module=module).first()
    patched_list = mod.patched_by.split(',') if mod.patched_by else []
    if player.name not in patched_list:
        patched_list.append(player.name)
        mod.patched_by = ','.join(patched_list)
    mod.integrity = min(100, len(patched_list) * 20)
    add_xp(player, 20)
    if mod.integrity == 100: give_achievement(player, 'Shield Bearer')
    db.session.commit()
    return True, f"[PATCH] {server}/{module}: {mod.integrity}%. +20 XP"

def cmd_green_harden(player, flags):
    """Временное усиление защиты"""
    if player.cp < 40: return False, "[OVERLOAD] Need 40 CP"
    server = flags.get('server', '')
    if not server: return False, "[ERROR] Usage: harden --server=<name>"
    player.cp -= 40
    srv = get_server(server)
    if not srv: return False, f"[ERROR] Unknown: {server}"
    mods = ModuleDefense.query.filter_by(server=server).all()
    for m in mods:
        m.hardened_until = datetime.utcnow() + timedelta(minutes=2)
    add_xp(player, 50)
    give_achievement(player, 'Fortifier')
    db.session.commit()
    return True, f"[HARDEN] {server} fortified for 2 minutes. +50 XP"

def cmd_green_forensics(player, flags):
    """Расследование следов взлома"""
    if player.cp < 30: return False, "[OVERLOAD] Need 30 CP"
    server = flags.get('server', '')
    if not server: return False, "[ERROR] Usage: forensics --server=<name>"
    player.cp -= 30
    logs = AttackLog.query.filter_by(command__contains=server).order_by(AttackLog.timestamp.desc()).limit(5).all()
    if not logs:
        logs = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(5).all()
    out = f"[FORENSICS] {server} analysis:\n"
    for r in logs:
        out += f"  ├─ [{r.timestamp.strftime('%H:%M:%S')}] {r.player} ({r.team}): {r.command[:40]}\n"
    # Показываем подозрительных игроков
    impersonators = Player.query.filter(Player.impersonating != None).all()
    for imp in impersonators:
        if imp.impersonate_until and imp.impersonate_until > datetime.utcnow():
            out += f"  └─ [!] SUSPICIOUS: {imp.name} may be impersonating someone!\n"
    add_xp(player, 40)
    db.session.commit()
    return True, out + "\n+40 XP"

def cmd_green_create_honeypot(player, flags):
    """Создание ловушки"""
    if player.cp < 60: return False, "[OVERLOAD] Need 60 CP"
    server = flags.get('server', '')
    if not server: return False, "[ERROR] Usage: create_honeypot --server=<name>"
    player.cp -= 60
    srv = get_server(server)
    if not srv: return False, f"[ERROR] Unknown: {server}"
    if srv.controlled_by == 'red': return False, "[FAILED] Server already compromised"
    srv.honeypot = True
    add_xp(player, 80)
    give_achievement(player, 'Trap Master')
    db.session.commit()
    return True, f"[HONEYPOT] {server} is now a trap. Next attacker will be caught! +80 XP"

def cmd_green_isolate(player, flags):
    if player.cp < 30: return False, "[OVERLOAD] Need 30 CP"
    server = flags.get('server', '')
    if not server: return False, "[ERROR] Usage: isolate --server=<name>"
    player.cp -= 30
    srv = get_server(server)
    if not srv: return False, f"[ERROR] Unknown: {server}"
    srv.status = 'offline'
    for conn in ServerConnection.query.filter((ServerConnection.from_server == server) | (ServerConnection.to_server == server)).all():
        conn.active = False
    add_xp(player, 40)
    db.session.commit()
    return True, f"[ISOLATE] {server} disconnected. +40 XP"

def cmd_green_restore(player, flags):
    if player.cp < 40: return False, "[OVERLOAD] Need 40 CP"
    server = flags.get('server', '')
    if not server: return False, "[ERROR] Usage: restore --server=<name>"
    player.cp -= 40
    srv = get_server(server)
    if not srv: return False, f"[ERROR] Unknown: {server}"
    srv.status = 'online'
    srv.hp = 100
    srv.controlled_by = None
    srv.encrypted = False
    srv.honeypot = False
    for conn in ServerConnection.query.filter((ServerConnection.from_server == server) | (ServerConnection.to_server == server)).all():
        conn.active = True
    add_xp(player, 60)
    give_achievement(player, 'Restorer')
    db.session.commit()
    return True, f"[RESTORE] {server} restored. +60 XP"

def cmd_green_reboot(player, flags):
    if player.cp < 50: return False, "[OVERLOAD] Need 50 CP"
    backup = get_server('backup')
    if backup.controlled_by == 'red': return False, "[FAILED] Backup compromised"
    state = get_state()
    now = datetime.utcnow()
    if state.reboot_cooldown and state.reboot_cooldown > now:
        wait = int((state.reboot_cooldown - now).total_seconds())
        return False, f"[COOLDOWN] Wait {wait}s"
    player.cp -= 50
    state.server_load = 0
    state.reboot_cooldown = now + timedelta(seconds=60)
    add_xp(player, 30)
    db.session.commit()
    return True, "[REBOOT] Load cleared. +30 XP"

def cmd_green_kick(player, flags):
    if player.cp < 40: return False, "[OVERLOAD] Need 40 CP"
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
        return True, f"[KICK] Saboteur {user} removed. +100 XP"
    if target and target.impersonating:
        target.impersonating = None
        target.impersonate_until = None
        add_xp(player, 150)
        give_achievement(player, 'Counter-Intelligence')
        db.session.commit()
        return True, f"[EXPOSED] Impersonator {user} revealed! +150 XP"
    db.session.commit()
    return False, f"[FAILED] {user} is not a threat"

def cmd_green_changepass(player, flags):
    if player.cp < 30: return False, "[OVERLOAD] Need 30 CP"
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
    elif user == 'impersonate':
        state.impersonate_password = new_pass
        add_xp(player, 100)
        db.session.commit()
        return True, f"[CHANGED] Impersonate password changed! +100 XP"
    return False, f"[FAILED] Unknown user"

def cmd_green_read_msg(player, flags):
    """Чтение шифрованных сообщений"""
    key = flags.get('key', '')
    if not key: return False, "[ERROR] Usage: read_msg --key=<key>"
    msgs = PlayerMessage.query.filter_by(receiver=player.name, read=False).all()
    if not msgs: return False, "[NO MSG] No new messages"
    out = "[MESSAGES]:\n"
    for m in msgs:
        decrypted = xor_decrypt(m.encrypted_msg, key)
        if decrypted:
            out += f"  ├─ From {m.sender}: {decrypted}\n"
            m.read = True
        else:
            out += f"  ├─ From {m.sender}: [WRONG KEY] {m.encrypted_msg[:30]}...\n"
    db.session.commit()
    return True, out

def cmd_green_stats(player, flags):
    achs = Achievement.query.filter_by(player=player.name).all()
    ach_list = ', '.join([a.achievement for a in achs]) if achs else 'None'
    out = f"[STATS] {player.name}\n"
    out += f"  ├─ Rank: {player.rank}\n"
    out += f"  ├─ XP: {player.xp}\n"
    out += f"  ├─ Credits: ${player.credits}\n"
    out += f"  └─ Achievements: {ach_list}"
    return True, out

def cmd_green_solve_quest(player, flags):
    answer = flags.get('answer', '')
    if not answer: return False, "[ERROR] Usage: solve_quest --answer=<word>"
    quest = Quest.query.filter_by(active=True).order_by(Quest.spawned_at.desc()).first()
    if not quest: return False, "[NO QUEST] No active quests"
    if answer.upper() == quest.answer.upper():
        player.cp = min(100, player.cp + quest.reward_cp)
        player.credits += quest.reward_credits
        add_xp(player, 50)
        quest.active = False
        give_achievement(player, 'Quest Solver')
        db.session.commit()
        return True, f"[QUEST DONE] +{quest.reward_cp} CP, +${quest.reward_credits}"
    return False, "[WRONG] Incorrect answer"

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
    
    # Проверка impersonation
    effective_team = player.team
    if player.impersonating and player.impersonate_until and player.impersonate_until > datetime.utcnow():
        effective_team = 'green'  # Может использовать команды зелёных
    
    if player.blacklisted_until and player.blacklisted_until > datetime.utcnow():
        wait = int((player.blacklisted_until - datetime.utcnow()).total_seconds())
        return jsonify({'output': f"[BLACKLISTED] IP blocked for {wait}s", 'success': False, 'cp': player.cp})
    
    regen_cp(player)
    spawn_dynamic_event()
    spawn_flag()
    spawn_anomaly()
    
    cmd_str = request.json.get('command', '').strip()
    if not cmd_str: return jsonify({'output': '[ERROR] Empty command', 'success': False, 'cp': player.cp})
    
    cmd, flags = parse_command(cmd_str)
    if not cmd: return jsonify({'output': '[ERROR] Invalid command', 'success': False, 'cp': player.cp})
    
    output, success = "", False
    
    # Маршрутизация команд
    if effective_team == 'red':
        if cmd == 'scan': success, output = cmd_red_scan(player, flags)
        elif cmd == 'exploit': success, output = cmd_red_exploit(player, flags)
        elif cmd == 'cat': success, output = cmd_red_cat(player, flags)
        elif cmd == 'decrypt': success, output = cmd_red_decrypt(player, flags)
        elif cmd == 'impersonate': success, output = cmd_red_impersonate(player, flags)
        elif cmd == 'deface': success, output = cmd_red_deface(player, flags)
        elif cmd == 'exfiltrate': success, output = cmd_red_exfiltrate(player, flags)
        elif cmd == 'brute': success, output = cmd_red_brute(player, flags)
        elif cmd == 'flood': success, output = cmd_red_flood(player, flags)
        elif cmd == 'insider': success, output = cmd_red_insider(player, flags)
        elif cmd == 'capture_flag': success, output = cmd_red_capture_flag(player, flags)
        elif cmd == 'send_msg': success, output = cmd_red_send_msg(player, flags)
        elif cmd == 'analyze_anomaly': success, output = cmd_red_analyze_anomaly(player, flags)
        elif cmd == 'solve_quest': success, output = cmd_red_solve_quest(player, flags)
        elif cmd == 'stats': success, output = cmd_red_stats(player, flags)
        else: output = f"[UNKNOWN] Command '{cmd}' not found"
    elif effective_team == 'green':
        if cmd == 'monitor': success, output = cmd_green_monitor(player, flags)
        elif cmd == 'patch': success, output = cmd_green_patch(player, flags)
        elif cmd == 'harden': success, output = cmd_green_harden(player, flags)
        elif cmd == 'forensics': success, output = cmd_green_forensics(player, flags)
        elif cmd == 'create_honeypot': success, output = cmd_green_create_honeypot(player, flags)
        elif cmd == 'isolate': success, output = cmd_green_isolate(player, flags)
        elif cmd == 'restore': success, output = cmd_green_restore(player, flags)
        elif cmd == 'reboot': success, output = cmd_green_reboot(player, flags)
        elif cmd == 'kick': success, output = cmd_green_kick(player, flags)
        elif cmd == 'change_pass': success, output = cmd_green_changepass(player, flags)
        elif cmd == 'read_msg': success, output = cmd_green_read_msg(player, flags)
        elif cmd == 'solve_quest': success, output = cmd_green_solve_quest(player, flags)
        elif cmd == 'stats': success, output = cmd_green_stats(player, flags)
        else: output = f"[UNKNOWN] Command '{cmd}' not found"
    
    log_action(player.name, player.team, cmd_str, output, success)
    db.session.commit()
    
    return jsonify({
        'output': output, 
        'success': success, 
        'cp': player.cp, 
        'rank': player.rank, 
        'xp': player.xp,
        'impersonating': player.impersonating
    })

@app.route('/api/status')
def status():
    state = get_state()
    sabotage_tick()
    player = get_player()
    if player: regen_cp(player); db.session.commit()
    
    servers = {s.name: {'hp': s.hp, 'status': s.status, 'controlled': s.controlled_by, 'honeypot': s.honeypot} for s in Server.query.all()}
    
    recent = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(15).all()
    logs = [{'time': r.timestamp.strftime('%H:%M:%S'), 'player': r.player, 'team': r.team, 'cmd': r.command, 'out': r.output, 'ok': r.success} for r in recent]
    
    events = Event.query.order_by(Event.timestamp.desc()).limit(5).all()
    events_list = [{'time': e.timestamp.strftime('%H:%M:%S'), 'text': e.text} for e in events]
    
    quests = Quest.query.filter_by(active=True).all()
    quests_list = [{'type': q.quest_type, 'question': q.question, 'reward_cp': q.reward_cp, 'reward_credits': q.reward_credits} for q in quests]
    
    flags = Flag.query.filter_by(active=True).all()
    flags_list = [{'server': f.server, 'expires': f.expires_at.strftime('%H:%M:%S') if f.expires_at else ''} for f in flags]
    
    out = {
        'level': state.level,
        'load': state.server_load,
        'brute': state.brute_progress,
        'saboteur': state.saboteur_active,
        'servers': servers,
        'logs': logs,
        'events': events_list,
        'quests': quests_list,
        'flags': flags_list,
        'cp': player.cp if player else 0,
        'credits': player.credits if player else 0,
        'rank': player.rank if player else 'Script Kiddie',
        'xp': player.xp if player else 0,
        'is_saboteur': player.is_saboteur if player else False,
        'impersonating': player.impersonating if player else None,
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
        s.encrypted = False
        s.honeypot = False
    for c in ServerConnection.query.all():
        c.active = True
    for m in ModuleDefense.query.all():
        m.integrity = 0
        m.patched_by = ""
        m.hardened_until = None
    Defacement.query.delete()
    LeakedData.query.delete()
    AttackLog.query.delete()
    Event.query.delete()
    Player.query.delete()
    Achievement.query.delete()
    Quest.query.delete()
    Flag.query.delete()
    PlayerMessage.query.delete()
    Anomaly.query.delete()
    state = get_state()
    state.level = 1
    state.server_load = 0
    state.brute_progress = 0
    state.saboteur_active = False
    state.game_over = False
    state.winner = None
    state.impersonate_password = ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))
    db.session.commit()
    return jsonify({'success': True})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
