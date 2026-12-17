from flask import render_template, request, redirect, url_for, session, jsonify, Response
from functools import lru_cache
import os
import requests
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

    def after_model_change(self, form, model, is_created):
        dao.invalidate_topics_cache()

    def after_model_delete(self, model):
        dao.invalidate_topics_cache()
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
    data = dao.getList()
    rows = dao.get_all_topics_cached()
    mastered_set = set(dao.get_user_mastered(current_user.id))

    total_words = 0
    mastered_count = 0
    completed_topics = 0
    topic_summaries = []

    for tp in rows:
        words = tp["words"]
        w_len = len(words)
        known = sum(1 for w in words if f"{tp['id']}::{w['word']}" in mastered_set)
        total_words += w_len
        mastered_count += known
        if w_len > 0 and known == w_len:
            completed_topics += 1
        topic_summaries.append({
            "id": tp["id"],
            "topic_en": tp["topic_en"],
            "topic_vi": tp["topic_vi"],
            "known": known,
            "total": w_len,
            "pct": round((known / w_len) * 100) if w_len else 0,
        })

    mastered_pct = round((mastered_count / total_words) * 100) if total_words else 0
    next_topic = next((t for t in topic_summaries if t["known"] < t["total"]), topic_summaries[0] if topic_summaries else None)

    start_idx = next((i for i, t in enumerate(topic_summaries) if t["known"] < t["total"]), 0)
    featured_topics = topic_summaries[start_idx:start_idx + 4]

    daily_date, daily_words = dao.get_daily_words_vn(current_user.id, 10)
    cached_bundle = dao.get_user_daily_challenge(current_user.id, daily_date)
    cached_daily_quiz = cached_bundle["questions"] if cached_bundle else []
    cached_daily_answers = cached_bundle["answers"] if cached_bundle else {}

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
        daily_date=daily_date,
        daily_words=daily_words,
        cached_daily_quiz=cached_daily_quiz,
        cached_daily_answers=cached_daily_answers,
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
    topics_list = dao.get_all_topics_cached()
    return render_template('index.html', topics_list=topics_list)

@app.route('/thongtin')
def thongtin():
    return render_template('thongtin.html')
@app.route('/topics')
@login_required
def topics():
    topic = dao.get_all_topics_cached()
    mastered_list = dao.get_user_mastered(current_user.id)
    return render_template('topic.html', topic=topic, mastered_list=mastered_list)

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


@lru_cache(maxsize=512)
def _fetch_tts_mp3(text, lang):
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        r = requests.get(
            "https://translate.google.com/translate_tts",
            params={"ie": "UTF-8", "client": "tw-ob", "tl": lang, "q": text},
            headers=headers,
            timeout=6,
        )
        if r.status_code == 200 and len(r.content) > 200:
            return r.content
    except Exception:
        pass

    try:
        voice_type = 1 if lang == "en-GB" else 2
        r2 = requests.get(
            "https://dict.youdao.com/dictvoice",
            params={"audio": text, "type": voice_type},
            headers=headers,
            timeout=6,
        )
        if r2.status_code == 200 and len(r2.content) > 200:
            return r2.content
    except Exception:
        pass

    return None


@app.route('/api/tts')
def api_tts():
    text = (request.args.get('text') or '').strip()
    if not text:
        return ("", 400)
    text = text[:220]
    raw_lang = (request.args.get('lang') or 'en-US').strip()
    lang = 'en-GB' if raw_lang.lower() in ('uk', 'en-gb', 'gb') else 'en-US'

    audio_bytes = _fetch_tts_mp3(text, lang)
    if not audio_bytes:
        return ("TTS unavailable", 502)

    return Response(
        audio_bytes,
        mimetype='audio/mpeg',
        headers={
            'Cache-Control': 'public, max-age=86400',
            'Content-Length': str(len(audio_bytes)),
            'Accept-Ranges': 'bytes',
        },
    )


def _call_gemini_json(system_instruction, user_prompt, response_schema):
    """Gọi Gemini API từ phía server bằng GEMINI_API_KEY trong .env (không lộ key ra trình duyệt)."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None, "Chưa cấu hình GEMINI_API_KEY trong file .env (hoặc Environment Variables trên Render)."

    primary_model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
    models_to_try = [primary_model]
    for fallback in ("gemini-3.5-flash-lite", "gemini-3.8-flash"):
        if fallback not in models_to_try:
            models_to_try.append(fallback)

    payload = {
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": response_schema,
            "temperature": 0.6,
        },
    }

    last_err = "Không thể kết nối tới Gemini API."
    for model_name in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        try:
            resp = requests.post(url, params={"key": api_key}, json=payload, timeout=45)
            data = resp.json()
            if resp.status_code != 200:
                last_err = data.get("error", {}).get("message", f"HTTP {resp.status_code}")
                continue
            text_out = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
            if not text_out:
                last_err = "Gemini trả về dữ liệu trống."
                continue
            import json as _json
            return _json.loads(text_out), None
        except Exception as exc:
            last_err = str(exc)

    return None, last_err


@app.route('/api/generate-quiz', methods=['POST'])
@login_required
def api_generate_quiz():
    body = request.get_json() or {}
    vocab_list = [str(w).strip() for w in body.get("vocabList", []) if str(w).strip()]
    if len(vocab_list) < 4:
        return jsonify({"error": "Vui lòng chọn hoặc nhập ít nhất 4 từ vựng để tạo đề."}), 400

    # Giới hạn tối đa 60 từ đưa vào prompt để tạo tối đa 25 câu mượt và nhanh
    vocab_list = vocab_list[:60]

    system_instruction = (
        "You are a strict TOEIC English vocabulary tester.\n"
        "The user will provide a list of English words.\n"
        "Generate a multiple-choice TOEIC Part 5 test based ONLY on those words.\n"
        "Rules for EVERY question:\n"
        "1. Complete English sentence with a blank represented by '______'.\n"
        "2. Realistic TOEIC business context (Meetings, HR, Contracts, Finance, Travel, Office, Customer Service).\n"
        "3. Exactly 4 options chosen strictly from the provided vocabulary list.\n"
        "4. Exactly 1 logical correct answer and 3 distractors from the list.\n"
        "5. Randomize the position of the correct answer among 0, 1, 2, 3.\n"
        "6. Provide natural Vietnamese translation and clear Vietnamese explanation."
    )
    user_prompt = (
        f"Vocabulary list:\n{', '.join(vocab_list)}\n\n"
        f"Create {min(max(len(vocab_list), 5), 25)} high-quality TOEIC Part 5 questions."
    )
    schema = {
        "type": "ARRAY",
        "items": {
            "type": "OBJECT",
            "properties": {
                "question": {"type": "STRING"},
                "options": {"type": "ARRAY", "items": {"type": "STRING"}},
                "correctIndex": {"type": "INTEGER"},
                "translation": {"type": "STRING"},
                "explanation": {"type": "STRING"},
            },
            "required": ["question", "options", "correctIndex", "translation", "explanation"],
        },
    }

    questions, err = _call_gemini_json(system_instruction, user_prompt, schema)
    if err or not questions:
        return jsonify({"error": err or "Không thể tạo đề lúc này."}), 502

    return jsonify({"questions": questions})


def _build_local_wordform_fallback(daily_words):
    """Fallback an toàn khi chưa điền GEMINI_API_KEY trong .env (tạo câu hỏi từ loại từ word_family)."""
    import re
    results = []
    for idx, w in enumerate(daily_words):
        base = w["word"].strip()
        raw_fam = [x.strip() for x in re.split(r"[,;/]", w.get("word_family") or "") if x.strip()]
        forms = []
        for f in raw_fam:
            clean = re.split(r"[(:·]", f)[0].strip()
            if clean and clean.lower() not in [x.lower() for x in forms]:
                forms.append(clean)
        if base.lower() not in [x.lower() for x in forms]:
            forms.insert(0, base)

        # Bổ sung thêm biến thể hậu tố nếu gia đình từ ít hơn 4 từ loại
        stem = re.sub(r"(ing|ed|tion|ment|ly|ness|al|er|s)$", "", base.split()[0], flags=re.I) or base.split()[0]
        for cand in (base, f"{stem}ed", f"{stem}ing", f"{stem}ly", f"{stem}tion", f"{stem}ment"):
            if len(forms) >= 4:
                break
            if cand.lower() not in [x.lower() for x in forms]:
                forms.append(cand)
        forms = forms[:4]

        ex = w.get("example_en") or f"The company emphasized the importance of {base} during the quarterly meeting."
        pattern = re.compile(re.escape(base), re.IGNORECASE)
        sentence = pattern.sub("______", ex, count=1) if pattern.search(ex) else f"Our team needs to focus on ______ ({w.get('pos', 'Vocab')}) to meet the project deadline."

        correct_word = forms[0]
        rot = (idx + len(base)) % len(forms)
        shuffled = forms[rot:] + forms[:rot]
        correct_idx = shuffled.index(correct_word)

        results.append({
            "word": base,
            "question": sentence,
            "options": shuffled,
            "correctIndex": correct_idx,
            "translation": w.get("example_vi") or f"Nghĩa từ gốc: {w.get('meaning', '')}",
            "explanation": f"Cần chọn đúng dạng từ loại '{correct_word}' ({w.get('pos', 'Vocab')}: {w.get('meaning', '')}) để phù hợp ngữ pháp câu. (Thêm GEMINI_API_KEY vào .env để AI sinh đề TOEIC chuẩn hơn.)",
        })
    return results


@app.route('/api/daily-challenge')
@login_required
def api_daily_challenge():
    """Trả về 10 câu trắc nghiệm từ loại TOEIC Part 5 ĐỘC LẬP THEO TÀI KHOẢN (chỉ gọi Gemini 1 lần/ngày VN)."""
    date_key, daily_words = dao.get_daily_words_vn(current_user.id, 10)
    if not daily_words:
        return jsonify({"date": date_key, "source": "empty", "questions": [], "answers": {}})

    cached = dao.get_user_daily_challenge(current_user.id, date_key)
    if cached:
        return jsonify({
            "date": date_key,
            "source": "gemini_cached",
            "questions": cached["questions"],
            "answers": cached["answers"],
        })

    # Gọi Gemini tạo 10 câu trắc nghiệm chọn TỪ LOẠI (Word Form) chuẩn TOEIC Part 5
    word_lines = [
        f"{i+1}. word='{w['word']}', pos='{w['pos']}', meaning='{w['meaning']}', word_family='{w.get('word_family', '')}'"
        for i, w in enumerate(daily_words)
    ]
    system_instruction = (
        "You are a senior TOEIC Part 5 exam writer specializing in Word Form (Parts of Speech) questions.\n"
        "For EACH of the 10 target vocabulary words provided, write 1 realistic TOEIC Part 5 sentence with '______'.\n"
        "CRITICAL RULES:\n"
        "1. All 4 options (A, B, C, D) MUST be 4 DIFFERENT grammatical word forms (noun, verb, adjective, adverb, participle, etc.) derived from the SAME root/family of that target word (e.g. negotiate, negotiation, negotiable, negotiating).\n"
        "2. Do NOT put unrelated words as distractors — the learner already saw today's word, so testing Word Form in grammar context makes it genuinely challenging.\n"
        "3. Exactly 1 option fits the grammar of the blank.\n"
        "4. Randomize correctIndex (0, 1, 2, or 3).\n"
        "5. Write concise Vietnamese translation and grammar explanation (explaining why that part of speech is needed in the blank)."
    )
    user_prompt = "Create exactly 10 TOEIC Part 5 Word Form questions matching these 10 words in order:\n" + "\n".join(word_lines)
    schema = {
        "type": "ARRAY",
        "items": {
            "type": "OBJECT",
            "properties": {
                "word": {"type": "STRING"},
                "question": {"type": "STRING"},
                "options": {"type": "ARRAY", "items": {"type": "STRING"}},
                "correctIndex": {"type": "INTEGER"},
                "translation": {"type": "STRING"},
                "explanation": {"type": "STRING"},
            },
            "required": ["word", "question", "options", "correctIndex", "translation", "explanation"],
        },
    }

    questions, err = _call_gemini_json(system_instruction, user_prompt, schema)
    if questions and isinstance(questions, list) and len(questions) > 0:
        dao.save_user_daily_questions(current_user.id, date_key, questions)
        return jsonify({"date": date_key, "source": "gemini", "questions": questions, "answers": {}})

    # Fallback cục bộ nếu Gemini gặp lỗi hoặc chưa nhập key
    fallback_qs = _build_local_wordform_fallback(daily_words)
    return jsonify({
        "date": date_key,
        "source": "fallback",
        "notice": err,
        "questions": fallback_qs,
        "answers": {},
    })


@app.route('/api/daily-challenge/answer', methods=['POST'])
@login_required
def api_daily_challenge_answer():
    """Lưu đáp án đã làm của user cho thử thách hôm nay vào Neon DB."""
    body = request.get_json() or {}
    q_index = body.get("q_index")
    choice_index = body.get("choice_index")
    if q_index is None or choice_index is None:
        return jsonify({"status": "error"}), 400
    date_key = dao.get_vn_today_str()
    ok = dao.save_user_daily_answer(current_user.id, date_key, q_index, choice_index)
    return jsonify({"status": "ok" if ok else "not_found"})


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')
if __name__ == '__main__':
    app.run(debug=True)