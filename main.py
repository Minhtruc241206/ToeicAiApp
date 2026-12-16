from flask import render_template, request, redirect, url_for, session, jsonify
import os
from dotenv import load_dotenv
from flask_login import LoginManager, login_user, current_user, login_required
from authlib.integrations.flask_client import OAuth
from werkzeug.middleware.proxy_fix import ProxyFix
from model import User, db, app, Word, Topic, UserWord, init_and_seed_db
import dao
from flask_admin import Admin
from flask_admin.contrib.sqla import ModelView


load_dotenv()
# Hỗ trợ HTTPS đúng chuẩn cho Google OAuth khi chạy sau reverse proxy (Render/Railway)
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
login_manager = LoginManager(app)
login_manager.login_view = 'hellomain'
oauth = OAuth(app)
app.secret_key = os.getenv("SECRET_KEY", "NMT241206")
# -------------# quan tri admin
admin = Admin(app, name="Quản trị TOEIC AI")
class AuthenticatedView(ModelView):
    def is_accessible(self):
        return current_user.is_authenticated and current_user.active == True
admin.add_view(AuthenticatedView(User, db.session))
admin.add_view(AuthenticatedView(Topic, db.session))
admin.add_view(AuthenticatedView(Word, db.session))
admin.add_view(AuthenticatedView(UserWord, db.session))

google = oauth.register(
    name='google',
    client_id=os.getenv('GOOGLE_CLIENT_ID'),
    client_secret=os.getenv('GOOGLE_CLIENT_SECRET'),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={'scope': 'openid email profile'}
)

@app.route('/')
def hellomain():
    return render_template('main.html')

@app.route('/dashboard')
@login_required
def dashboard():
    from datetime import date
    data = dao.getList()
    rows = Topic.query.order_by(Topic.id).all()
    mastered_set = set(dao.get_user_mastered(current_user.id))

    total_words = 0
    mastered_count = 0
    completed_topics = 0
    topic_summaries = []
    all_words = []

    for tp in rows:
        words = tp.words or []
        w_len = len(words)
        known = sum(1 for w in words if f"{tp.id}::{w.word}" in mastered_set)
        total_words += w_len
        mastered_count += known
        if w_len > 0 and known == w_len:
            completed_topics += 1
        topic_summaries.append({
            "id": tp.id,
            "topic_en": tp.topic_en,
            "topic_vi": tp.topic_vi,
            "known": known,
            "total": w_len,
            "pct": round((known / w_len) * 100) if w_len else 0,
        })
        for w in words:
            all_words.append({
                "topic_id": tp.id,
                "topic_en": tp.topic_en,
                "word": w.word,
                "ipa": w.ipa or "",
                "pos": w.pos or "Vocab",
                "meaning": w.meaning or "",
                "example_en": w.example_en or "",
                "example_vi": w.example_vi or "",
            })

    mastered_pct = round((mastered_count / total_words) * 100) if total_words else 0
    next_topic = next((t for t in topic_summaries if t["known"] < t["total"]), topic_summaries[0] if topic_summaries else None)

    # 4 chủ đề gợi ý bắt đầu từ chủ đề tiếp theo chưa hoàn thành
    start_idx = next((i for i, t in enumerate(topic_summaries) if t["known"] < t["total"]), 0)
    featured_topics = topic_summaries[start_idx:start_idx + 4]

    # Từ vựng hôm nay + 3 đáp án nhiễu cho Mini Challenge trên Dashboard
    word_of_day = None
    mini_quiz_options = []
    if all_words:
        day_seed = date.today().toordinal()
        wod_idx = day_seed % len(all_words)
        word_of_day = all_words[wod_idx]
        distractors = [w["meaning"] for i, w in enumerate(all_words) if i != wod_idx and w["meaning"] and w["meaning"] != word_of_day["meaning"]]
        step = max(1, len(distractors) // 3) if distractors else 1
        picked = [distractors[(day_seed + k * step) % len(distractors)] for k in range(min(3, len(distractors)))]
        mini_quiz_options = [{"text": word_of_day["meaning"], "correct": True}] + [{"text": m, "correct": False} for m in picked]
        # Đảo vị trí deterministic theo ngày
        rot = day_seed % len(mini_quiz_options)
        mini_quiz_options = mini_quiz_options[rot:] + mini_quiz_options[:rot]

    if mastered_count >= 450:
        level_label = "Bậc thầy 850+"
    elif mastered_count >= 250:
        level_label = "Nâng cao 750+"
    elif mastered_count >= 100:
        level_label = "Trung cấp 600+"
    elif mastered_count >= 25:
        level_label = "Cơ bản 450+"
    else:
        level_label = "Khởi đầu"

    stats = {
        "total_words": total_words or 600,
        "mastered_count": mastered_count,
        "mastered_pct": mastered_pct,
        "completed_topics": completed_topics,
        "total_topics": len(rows) or 50,
        "level_label": level_label,
    }

    return render_template(
        'dashboard.html',
        data=data,
        stats=stats,
        next_topic=next_topic,
        featured_topics=featured_topics,
        word_of_day=word_of_day,
        mini_quiz_options=mini_quiz_options,
    )

@app.route('/login/google')
def login_google():
    # Tạo đường link bến đỗ để Google biết đường trả người dùng về
    redirect_uri = url_for('authorize', _external=True)
    return google.authorize_redirect(redirect_uri)

@app.route('/authorize')
def authorize():
    # 1. Nhận dữ liệu (Tờ giấy chứng nhận) từ Google gửi về
    token = google.authorize_access_token()
    user_info = token.get('userinfo')

    # Lấy email của người dùng
    email_nhan_duoc = user_info['email']
    name = user_info['name']
    picture = user_info['picture']

    # 2. Kiểm tra xem email này đã có trong Database của bạn chưa
    user = User.query.filter_by(username=email_nhan_duoc).first()

    if not user:
        # 3. NẾU LÀ NGƯỜI MỚI: Tự động tạo tài khoản luôn cho họ
        # Gán username chính là email, mật khẩu sinh ngẫu nhiên vì không cần xài
        import uuid
        user = User(username=email_nhan_duoc, password=str(uuid.uuid4()),name = name,picture = picture,mota="asd")
        db.session.add(user)
        db.session.commit()


    # 4. KẾT NỐI VỚI FLASK-LOGIN (Phép thuật nằm ở đây)
    # Bất kể là user cũ hay user vừa tạo mới, chỉ cần ném vào hàm này là có Session!
    login_user(user)

    # Đăng nhập xong thì đưa về trang chủ
    return redirect('/dashboard')


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/policy')
def policy():
    # data=dao.get50topic()
    # for i in data:
    #     print(i.id)
    #     for x in i.words:
    #         print(x.word)
    return render_template('policy.html')
@app.route('/ai-quiz')
@login_required
def ToeicTesterAI():
    return render_template('index.html')

@app.route('/thongtin')
def thongtin():
    return render_template('thongtin.html')
@app.route('/topics')
@login_required
def topics():

    rows = Topic.query.order_by(Topic.id).all()  # đổi tên model cho đúng với bạn
    topic = [{
        "id": t.id,
        "topic_en": t.topic_en,
        "topic_vi": t.topic_vi,
        "words": [{
            "word": w.word, "ipa": w.ipa, "pos": w.pos,
            "meaning": w.meaning,
            "example_en": w.example_en, "example_vi": w.example_vi,
            "usage": w.usage,
            "synonyms": w.synonyms, "word_family": w.word_family,
        } for w in t.words],
    } for t in rows]
    mastered_list = []
    if current_user.is_authenticated:
        mastered_list = dao.get_user_mastered(current_user.id)

    return render_template('topic.html',topic = topic,mastered_list=mastered_list)

@app.route('/api/progress', methods=['POST'])
def save_vocab_progress():
    # Nếu chưa đăng nhập thì báo cho trình duyệt biết để lưu tạm vào localStorage
    if not current_user.is_authenticated:
        return jsonify({"status": "guest"}), 200

    data = request.get_json() or {}
    word_key = data.get('word_key')
    is_known = bool(data.get('is_known'))

    if word_key:
        dao.update_user_word(current_user.id, word_key, is_known)

    return jsonify({"status": "ok"})


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')
if __name__ == '__main__':
    app.run(debug=True)