from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta
import os

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///budget.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# Database Models
class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    budget = db.Column(db.Float, default=0.0)
    transactions = db.relationship('Transaction', backref='category', lazy=True)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    description = db.Column(db.String(200), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    type = db.Column(db.String(10), nullable=False)  # 'income' or 'expense'

class UserProgress(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    xp = db.Column(db.Integer, default=0)
    level = db.Column(db.Integer, default=1)
    streak_days = db.Column(db.Integer, default=0)
    last_activity = db.Column(db.DateTime, default=datetime.utcnow)
    total_saved = db.Column(db.Float, default=0.0)

class Achievement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(200), nullable=False)
    icon = db.Column(db.String(10), nullable=False)
    unlocked = db.Column(db.Boolean, default=False)
    unlocked_date = db.Column(db.DateTime)

# Gamification Helper Functions
def get_user_progress():
    progress = UserProgress.query.first()
    if not progress:
        progress = UserProgress(xp=0, level=1, streak_days=0, total_saved=0.0)
        db.session.add(progress)
        db.session.commit()
    return progress

def calculate_level(xp):
    # Level formula: level = floor(sqrt(xp / 100)) + 1
    import math
    return int(math.sqrt(xp / 100)) + 1

def xp_for_next_level(current_level):
    # XP needed for next level
    return (current_level ** 2) * 100

def award_xp(amount, action_type='transaction'):
    progress = get_user_progress()
    
    # XP rewards
    xp_rewards = {
        'transaction': 10,
        'budget_set': 25,
        'under_budget': 50,
        'streak': 20,
        'achievement': 100
    }
    
    xp_gained = xp_rewards.get(action_type, 10)
    progress.xp += xp_gained
    
    # Check for level up
    new_level = calculate_level(progress.xp)
    leveled_up = new_level > progress.level
    progress.level = new_level
    
    # Update last activity and streak
    today = datetime.utcnow().date()
    last_activity_date = progress.last_activity.date() if progress.last_activity else today
    
    if last_activity_date == today:
        pass  # Same day, no streak change
    elif last_activity_date == today - timedelta(days=1):
        progress.streak_days += 1
        if progress.streak_days % 7 == 0:  # Weekly streak bonus
            progress.xp += 50
    else:
        progress.streak_days = 1  # Reset streak
    
    progress.last_activity = datetime.utcnow()
    db.session.commit()
    
    check_achievements()
    return leveled_up, xp_gained

def check_achievements():
    progress = get_user_progress()
    transaction_count = Transaction.query.count()
    
    achievements_data = [
        {'name': 'First Steps', 'description': 'Add your first transaction', 'icon': '🎯', 'condition': transaction_count >= 1},
        {'name': 'Getting Started', 'description': 'Add 10 transactions', 'icon': '📊', 'condition': transaction_count >= 10},
        {'name': 'Budget Master', 'description': 'Set a budget for 3 categories', 'icon': '💪', 'condition': Category.query.filter(Category.budget > 0).count() >= 3},
        {'name': 'Week Warrior', 'description': 'Maintain a 7-day streak', 'icon': '🔥', 'condition': progress.streak_days >= 7},
        {'name': 'Level 5 Hero', 'description': 'Reach level 5', 'icon': '⭐', 'condition': progress.level >= 5},
        {'name': 'Savings Champion', 'description': 'Save $1000', 'icon': '🏆', 'condition': progress.total_saved >= 1000},
        {'name': 'Money Magnet', 'description': 'Earn $5000 in income', 'icon': '💎', 'condition': sum(t.amount for t in Transaction.query.filter_by(type='income').all()) >= 5000},
        {'name': 'Budget Ninja', 'description': 'Stay under budget for a month', 'icon': '🥷', 'condition': False},  # Complex logic
    ]
    
    for ach_data in achievements_data:
        achievement = Achievement.query.filter_by(name=ach_data['name']).first()
        if not achievement:
            achievement = Achievement(
                name=ach_data['name'],
                description=ach_data['description'],
                icon=ach_data['icon'],
                unlocked=False
            )
            db.session.add(achievement)
        
        if not achievement.unlocked and ach_data['condition']:
            achievement.unlocked = True
            achievement.unlocked_date = datetime.utcnow()
            award_xp(0, 'achievement')
    
    db.session.commit()

# Create database tables
with app.app_context():
    db.create_all()
    # Add default categories if they don't exist
    default_categories = ['Food', 'Transportation', 'Housing', 'Entertainment', 'Utilities', 'Income']
    for cat_name in default_categories:
        if not Category.query.filter_by(name=cat_name).first():
            db.session.add(Category(name=cat_name, budget=0.0))
    db.session.commit()
    
    # Initialize user progress
    get_user_progress()
    check_achievements()

# Routes
@app.route('/')
def index():
    transactions = Transaction.query.order_by(Transaction.date.desc()).limit(10).all()
    categories = Category.query.all()
    
    # Calculate totals
    total_income = sum(t.amount for t in Transaction.query.filter_by(type='income').all())
    total_expenses = sum(t.amount for t in Transaction.query.filter_by(type='expense').all())
    balance = total_income - total_expenses
    
    # Gamification data
    progress = get_user_progress()
    progress.total_saved = balance if balance > 0 else 0
    db.session.commit()
    
    achievements = Achievement.query.all()
    unlocked_achievements = [a for a in achievements if a.unlocked]
    locked_achievements = [a for a in achievements if not a.unlocked]
    
    current_xp = progress.xp
    current_level = progress.level
    xp_needed = xp_for_next_level(current_level)
    xp_progress = ((current_xp - ((current_level - 1) ** 2) * 100) / (xp_needed - ((current_level - 1) ** 2) * 100)) * 100
    
    # Active quests
    quests = [
        {'name': 'Daily Tracker', 'description': 'Add a transaction today', 'reward': '10 XP', 'icon': '📝', 'progress': 100 if progress.last_activity.date() == datetime.utcnow().date() else 0},
        {'name': 'Budget Setter', 'description': 'Set budgets for all categories', 'reward': '50 XP', 'icon': '🎯', 'progress': (Category.query.filter(Category.budget > 0).count() / max(len(categories), 1)) * 100},
        {'name': 'Streak Master', 'description': 'Build a 7-day streak', 'reward': '100 XP', 'icon': '🔥', 'progress': (progress.streak_days / 7) * 100 if progress.streak_days < 7 else 100},
    ]
    
    return render_template('index.html', 
                         transactions=transactions,
                         categories=categories,
                         total_income=total_income,
                         total_expenses=total_expenses,
                         balance=balance,
                         progress=progress,
                         xp_progress=xp_progress,
                         xp_needed=xp_needed,
                         unlocked_achievements=unlocked_achievements,
                         locked_achievements=locked_achievements,
                         quests=quests)

@app.route('/add_transaction', methods=['POST'])
def add_transaction():
    description = request.form.get('description')
    amount = float(request.form.get('amount'))
    category_id = int(request.form.get('category'))
    transaction_type = request.form.get('type')
    
    transaction = Transaction(
        description=description,
        amount=amount,
        category_id=category_id,
        type=transaction_type,
        date=datetime.utcnow()
    )
    
    db.session.add(transaction)
    db.session.commit()
    
    # Award XP for adding transaction
    award_xp(amount, 'transaction')
    
    return redirect(url_for('index'))

@app.route('/set_budget', methods=['POST'])
def set_budget():
    category_id = int(request.form.get('category'))
    budget = float(request.form.get('budget'))
    
    category = Category.query.get(category_id)
    if category:
        category.budget = budget
        db.session.commit()
        
        # Award XP for setting budget
        award_xp(budget, 'budget_set')
    
    return redirect(url_for('index'))

@app.route('/get_spending_data')
def get_spending_data():
    categories = Category.query.all()
    data = []
    
    for category in categories:
        total = sum(t.amount for t in category.transactions if t.type == 'expense')
        data.append({
            'category': category.name,
            'spent': total,
            'budget': category.budget
        })
    
    return jsonify(data)

if __name__ == '__main__':
    app.run(debug=True)
