from flask import Flask, render_template, request, redirect, session, flash, jsonify
from flask_socketio import SocketIO, send
from werkzeug.utils import secure_filename
from bson.objectid import ObjectId
from database import users, tasks, bids, ratings, messages
import datetime
import os
import sys

app = Flask(__name__)
app.secret_key = "secret123"
socketio = SocketIO(app)

UPLOAD_FOLDER = 'static/uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':

        username = request.form.get('username', '')
        email = request.form.get('email', '')
        password = request.form.get('password', '')
        role = request.form.get('role', '')
        skills = request.form.get('skills', '')

        users.insert_one({
            "username": username,
            "email": email,
            "password": password,
            "role": role,
            "skills": skills,
            "rating": 0
        })

        flash('Registration Successful')

        return redirect('/login')

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        email = request.form.get('email', '')
        password = request.form.get('password', '')

        user = users.find_one({
            "email": email,
            "password": password
        })

        if user:
            session['user_id'] = str(user['_id'])
            session['username'] = user['username']
            session['role'] = user['role']
            return redirect('/dashboard')
        else:
            flash('Invalid credentials')

    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect('/login')
    
    all_tasks = list(tasks.find({}))
    return render_template('dashboard.html', tasks=all_tasks)

@app.route('/profile')
def profile():
    if 'user_id' not in session:
        return redirect('/login')
    
    user = users.find_one({"_id": ObjectId(session['user_id'])})
    return render_template('profile.html', user=user)

@app.route('/post_task', methods=['GET', 'POST'])
def post_task():
    if 'user_id' not in session:
        return redirect('/login')
    
    if request.method == 'POST':
        title = request.form.get('title', '')
        description = request.form.get('instruction', '')
        budget = request.form.get('reward', '')
        category = request.form.get('skill_required', '')
        
        try:
            budget_float = float(budget)
            if budget_float < 100 or budget_float > 1000:
                flash('Budget must be between ₹100 to ₹1000')
                return render_template('post_task.html')
        except:
            flash('Invalid budget amount')
            return render_template('post_task.html')
        
        tasks.insert_one({
            "user_id": session['user_id'],
            "username": session['username'],
            "title": title,
            "description": description,
            "budget": budget_float,
            "category": category,
            "status": "open",
            "created_at": __import__('datetime').datetime.now()
        })
        
        flash('Task posted successfully!')
        return redirect('/dashboard')
    
    return render_template('post_task.html')

@app.route('/bids')
def bids_page():
    if 'user_id' not in session:
        return redirect('/login')
    
    user_bids = list(bids.find({"user_id": session['user_id']}))
    return render_template('bids.html', bids=user_bids)

@app.route('/chat')
def chat():
    if 'user_id' not in session:
        return redirect('/login')

    chat_messages = list(messages.find().sort('created_at', 1))
    return render_template('chat.html', chat_messages=chat_messages)

@app.route('/admin')
def admin():
    if 'user_id' not in session:
        return redirect('/login')
    
    all_users = list(users.find({}))
    all_tasks = list(tasks.find({}))
    return render_template('admin.html', all_users=all_users, all_tasks=all_tasks)

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully')
    return redirect('/')

@app.route('/bid/<task_id>', methods=['POST'])
def submit_bid(task_id):
    if 'user_id' not in session:
        return redirect('/login')
    
    proposal = request.form.get('proposal', '')
    amount = request.form.get('amount', '')
    
    try:
        bids.insert_one({
            "task_id": ObjectId(task_id),
            "user_id": session['user_id'],
            "proposal": proposal,
            "amount": float(amount),
            "status": "pending"
        })
        flash('Bid submitted successfully!')
    except Exception as e:
        flash(f'Error submitting bid: {str(e)}')
    
    return redirect('/dashboard')

@app.route('/get_matching_freelancers')
def get_matching_freelancers():
    skill = request.args.get('skill', '')
    
    matching_freelancers = list(users.find({
        "skills": {"$regex": skill, "$options": "i"},
        "role": "freelancer"
    }))
    
    result = []
    for freelancer in matching_freelancers:
        result.append({
            "username": freelancer.get('username', 'Unknown'),
            "trust_score": freelancer.get('rating', 0)
        })
    
    return jsonify(result)

@app.route('/rate/<bid_id>', methods=['GET', 'POST'])
def rate_freelancer(bid_id):
    if 'user_id' not in session:
        return redirect('/login')
    
    try:
        bid = bids.find_one({"_id": ObjectId(bid_id)})
        if not bid:
            flash('Bid not found')
            return redirect('/dashboard')
        
        if request.method == 'POST':
            rating = int(request.form.get('rating', 5))
            review = request.form.get('review', '')
            
            if rating < 1 or rating > 5:
                flash('Rating must be between 1 and 5')
                return render_template('rate.html', bid=bid)
            
            ratings.insert_one({
                "bid_id": ObjectId(bid_id),
                "from_user": session['user_id'],
                "to_user": bid['user_id'],
                "rating": rating,
                "review": review,
                "created_at": __import__('datetime').datetime.now()
            })
            
            # Update user rating
            freelancer = users.find_one({"_id": ObjectId(bid['user_id'])})
            all_ratings = list(ratings.find({"to_user": bid['user_id']}))
            avg_rating = sum([r['rating'] for r in all_ratings]) / len(all_ratings)
            users.update_one({"_id": ObjectId(bid['user_id'])}, {"$set": {"rating": avg_rating}})
            
            flash('Rating submitted successfully!')
            return redirect('/bids')
        
        return render_template('rate.html', bid=bid)
    except Exception as e:
        flash(f'Error: {str(e)}')
        return redirect('/dashboard')

@app.route('/payment/<bid_id>', methods=['GET', 'POST'])
def payment(bid_id):
    if 'user_id' not in session:
        return redirect('/login')
    
    try:
        bid = bids.find_one({"_id": ObjectId(bid_id)})
        if not bid:
            flash('Bid not found')
            return redirect('/dashboard')

        task = tasks.find_one({"_id": bid['task_id']}) if bid.get('task_id') else None
        freelancer = None
        if bid.get('user_id'):
            try:
                freelancer = users.find_one({"_id": ObjectId(bid['user_id'])})
            except Exception:
                freelancer = None
        
        if request.method == 'POST':
            if bid.get('status') == 'completed':
                flash('This bid has already been paid.')
                return redirect(f'/payment/{bid_id}')

            payment_method = request.form.get('payment_method', '')
            
            bids.update_one({"_id": ObjectId(bid_id)}, {
                "$set": {
                    "status": "completed",
                    "payment_method": payment_method,
                    "paid_at": datetime.datetime.now()
                }
            })
            
            flash('Payment completed successfully!')
            return redirect(f'/payment/{bid_id}')
        
        return render_template('payment.html', bid=bid, task=task, freelancer=freelancer)
    except Exception as e:
        flash(f'Error: {str(e)}')
        return redirect('/dashboard')

@socketio.on('message')
def handle_message(msg):
    username = session.get('username', 'Guest')
    message_text = str(msg).strip()
    if not message_text:
        return

    messages.insert_one({
        "username": username,
        "message": message_text,
        "created_at": datetime.datetime.now()
    })

    send(f"{username}: {message_text}", broadcast=True)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    for arg in sys.argv[1:]:
        if arg.startswith('--port='):
            try:
                port = int(arg.split('=', 1)[1])
            except ValueError:
                pass
    socketio.run(app, debug=True, host='127.0.0.1', port=port, use_reloader=False)
