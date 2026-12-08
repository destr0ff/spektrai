from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import time
import os

app = Flask(__name__)
app.secret_key = "super-secret-key-change-me-123"  # секретный ключ для сессий

# Настраиваем базу данных (файл database.db создастся автоматически)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# ===== ТАБЛИЦЫ БАЗЫ ДАННЫХ =====

class Player(db.Model):
    """Игрок"""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    team = db.Column(db.String(10), nullable=False)  # 'red' или 'green'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class AttackLog(db.Model):
    """Журнал всех атак"""
    id = db.Column(db.Integer, primary_key=True)
    attacker = db.Column(db.String(50))
    attack_type = db.Column(db.String(50))  # ddos, sql_injection, xss, brute_force
    success = db.Column(db.Boolean)
    blocked_by = db.Column(db.String(100))  # какая защита сработала
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class GameState(db.Model):
    """Состояние игры (текущий уровень)"""
    id = db.Column(db.Integer, primary_key=True)
    current_level = db.Column(db.Integer, default=1)
    site_health = db.Column(db.Integer, default=100)  # здоровье сайта 0-100

# Создаём таблицы при первом запуске
with app.app_context():
    db.create_all()
    # Если состояния игры ещё нет — создаём
    if not GameState.query.first():
        db.session.add(GameState(current_level=1, site_health=100))
        db.session.commit()

# ===== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ =====

def get_game_state():
    return GameState.query.first()

def check_attack(attack_type):
    """
    Проверяем, пройдёт ли атака на текущем уровне.
    Возвращает (прошла ли, какая защита сработала)
    """
    state = get_game_state()
    level = state.current_level
    
    # Уровень 1: защиты почти нет
    if level == 1:
        return True, None
    
    # Уровень 2: есть rate limiting (ограничение частоты)
    if level == 2:
        if attack_type == "ddos":
            return False, "Rate limiting заблокировал DDoS"
        return True, None
    
    # Уровень 3: защита от SQL injection и XSS
    if level == 3:
        if attack_type == "ddos":
            return False, "Rate limiting заблокировал DDoS"
        if attack_type == "sql_injection":
            return False, "WAF обнаружил SQL-инъекцию"
        if attack_type == "xss":
            return False, "WAF обнаружил XSS-атаку"
        return True, None
    
    # Уровень 4: максимальная защита
    if level == 4:
        if attack_type == "ddos":
            return False, "Rate limiting заблокировал DDoS"
        if attack_type == "sql_injection":
            return False, "WAF обнаружил SQL-инъекцию"
        if attack_type == "xss":
            return False, "WAF обнаружил XSS-атаку"
        if attack_type == "brute_force":
            return False, "Защита от перебора паролей заблокировала"
        return True, None
    
    return True, None

# ===== СТРАНИЦЫ САЙТА =====

@app.route('/')
def index():
    """Главная страница — регистрация"""
    return render_template('index.html')

@app.route('/game')
def game():
    """Игровая страница"""
    if 'player_name' not in session:
        return render_template('login_required.html')
    return render_template('game.html', 
                          player_name=session['player_name'],
                          team=session['team'])

@app.route('/admin')
def admin():
    """Страница педагога"""
    return render_template('admin.html')

# ===== API — функции, которые вызываются с кнопок =====

@app.route('/api/register', methods=['POST'])
def register():
    """Регистрация игрока"""
    data = request.json
    name = data.get('name', '').strip()
    team = data.get('team', '').strip()
    
    if not name or team not in ['red', 'green']:
        return jsonify({'error': 'Неверные данные'}), 400
    
    # Сохраняем в базу
    player = Player(name=name, team=team)
    db.session.add(player)
    db.session.commit()
    
    # Запоминаем игрока в сессии (как "пропуск")
    session['player_name'] = name
    session['team'] = team
    
    return jsonify({'success': True, 'redirect': '/game'})

@app.route('/api/attack', methods=['POST'])
def attack():
    """Атакующая команда пытается взломать"""
    if 'player_name' not in session or session.get('team') != 'red':
        return jsonify({'error': 'Только красная команда может атаковать'}), 403
    
    data = request.json
    attack_type = data.get('type')
    
    success, blocked_by = check_attack(attack_type)
    
    # Логируем атаку
    log = AttackLog(
        attacker=session['player_name'],
        attack_type=attack_type,
        success=success,
        blocked_by=blocked_by
    )
    db.session.add(log)
    
    # Если атака прошла — уменьшаем здоровье сайта
    if success:
        state = get_game_state()
        state.site_health = max(0, state.site_health - 10)
    
    db.session.commit()
    
    return jsonify({
        'success': success,
        'blocked_by': blocked_by,
        'site_health': get_game_state().site_health
    })

@app.route('/api/defend', methods=['POST'])
def defend():
    """Защищающаяся команда укрепляет защиту"""
    if 'player_name' not in session or session.get('team') != 'green':
        return jsonify({'error': 'Только зелёная команда может защищать'}), 403
    
    state = get_game_state()
    # Восстанавливаем немного здоровья сайта
    state.site_health = min(100, state.site_health + 5)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'site_health': state.site_health,
        'message': 'Защита усилена! Сайт восстановлен на 5%'
    })

@app.route('/api/status')
def status():
    """Получить текущее состояние игры"""
    state = get_game_state()
    
    # Считаем статистику
    total_attacks = AttackLog.query.count()
    blocked_attacks = AttackLog.query.filter_by(success=False).count()
    successful_attacks = AttackLog.query.filter_by(success=True).count()
    
    # Последние 10 атак
    recent = AttackLog.query.order_by(AttackLog.timestamp.desc()).limit(10).all()
    recent_logs = [{
        'attacker': a.attacker,
        'type': a.attack_type,
        'success': a.success,
        'blocked_by': a.blocked_by,
        'time': a.timestamp.strftime('%H:%M:%S')
    } for a in recent]
    
    # Игроки
    red_players = Player.query.filter_by(team='red').count()
    green_players = Player.query.filter_by(team='green').count()
    
    return jsonify({
        'level': state.current_level,
        'site_health': state.site_health,
        'total_attacks': total_attacks,
        'blocked': blocked_attacks,
        'successful': successful_attacks,
        'recent_logs': recent_logs,
        'red_players': red_players,
        'green_players': green_players
    })

@app.route('/api/admin/set_level', methods=['POST'])
def set_level():
    """Педагог меняет уровень сложности"""
    data = request.json
    level = data.get('level')
    if level not in [1, 2, 3, 4]:
        return jsonify({'error': 'Уровень должен быть 1, 2, 3 или 4'}), 400
    
    state = get_game_state()
    state.current_level = level
    # При повышении уровня — восстанавливаем здоровье сайта
    state.site_health = 100
    db.session.commit()
    
    return jsonify({'success': True, 'level': level, 'site_health': 100})

@app.route('/api/admin/reset', methods=['POST'])
def reset_game():
    """Педагог сбрасывает игру"""
    AttackLog.query.delete()
    Player.query.delete()
    state = get_game_state()
    state.current_level = 1
    state.site_health = 100
    db.session.commit()
    return jsonify({'success': True})

   if __name__ == '__main__':
       # Узнаём порт, который выдал Render (или используем 5000 для твоего компьютера)
       port = int(os.environ.get('PORT', 5000))
       
       # host='0.0.0.0' открывает доступ из интернета
       # debug=False отключает автоперезагрузку, которая ломает сервер в облаке
       app.run(host='0.0.0.0', port=port, debug=False)
