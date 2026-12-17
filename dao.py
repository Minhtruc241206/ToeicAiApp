import json
import os
import random
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import joinedload
from model import Topic, Word, UserWord, UserDailyChallenge, db

_BASEDIR = os.path.abspath(os.path.dirname(__file__))
_VN_TZ = timezone(timedelta(hours=7))
_LIST_CACHE = None
_TOPICS_CACHE = None
_DAILY_QUIZ_MEM_CACHE = {}


def getList():
    global _LIST_CACHE
    if _LIST_CACHE is None:
        with open(os.path.join(_BASEDIR, "data", "data2.json"), encoding="utf-8") as f:
            _LIST_CACHE = json.load(f)
    return _LIST_CACHE


def get50topic():
    return Topic.query.options(joinedload(Topic.words)).order_by(Topic.id).all()


def get_all_topics_cached():
    """Load toàn bộ 50+ chủ đề và 600+ từ vựng bằng 1 query duy nhất (joinedload) rồi cache trên RAM."""
    global _TOPICS_CACHE
    if _TOPICS_CACHE is not None:
        return _TOPICS_CACHE

    rows = Topic.query.options(joinedload(Topic.words)).order_by(Topic.id).all()
    result = [{
        "id": t.id,
        "topic_en": t.topic_en,
        "topic_vi": t.topic_vi,
        "words": [{
            "word": w.word,
            "ipa": w.ipa or "",
            "pos": w.pos or "Vocab",
            "meaning": w.meaning or "",
            "example_en": w.example_en or "",
            "example_vi": w.example_vi or "",
            "usage": w.usage or "",
            "synonyms": w.synonyms or "",
            "word_family": w.word_family or "",
        } for w in t.words],
    } for t in rows]

    if result:
        _TOPICS_CACHE = result
    return result


def invalidate_topics_cache():
    """Xóa cache khi Admin thêm/sửa/xóa chủ đề hoặc từ vựng."""
    global _TOPICS_CACHE
    _TOPICS_CACHE = None


def get_vn_today_str():
    """Trả về ngày hiện tại theo múi giờ Việt Nam (UTC+7), reset đúng 0h00 VN."""
    return datetime.now(_VN_TZ).strftime("%Y-%m-%d")


def get_daily_vocab_pool():
    """
    Tổng hợp toàn bộ kho từ vựng để quay vòng hàng ngày.
    Tự động mở rộng khi bạn thêm 1500+ từ mới vào bảng Word hoặc nạp thêm bộ từ khác ở đây.
    """
    topics = get_all_topics_cached()
    pool = []
    for tp in topics:
        for w in tp["words"]:
            pool.append({
                "topic_id": tp["id"],
                "topic_en": tp["topic_en"],
                "topic_vi": tp["topic_vi"],
                "word": w["word"],
                "ipa": w["ipa"],
                "pos": w["pos"],
                "meaning": w["meaning"],
                "example_en": w["example_en"],
                "example_vi": w["example_vi"],
                "usage": w["usage"],
                "synonyms": w["synonyms"],
                "word_family": w["word_family"],
            })
    return pool


def get_daily_words_vn(user_id, count=10):
    """
    Lấy đúng `count` (10) từ vựng ngẫu nhiên ĐỘC LẬP THEO TỪNG TÀI KHOẢN (`user_id`), reset 0h Việt Nam.
    Quay vòng không trùng cho đến khi đi hết toàn bộ kho từ (600 từ hoặc 1500+ từ sau này) rồi tự lặp lại chu kỳ mới.
    """
    pool = get_daily_vocab_pool()
    if not pool:
        return get_vn_today_str(), []

    today_dt = datetime.now(_VN_TZ).date()
    date_key = today_dt.strftime("%Y-%m-%d")
    day_index = today_dt.toordinal()

    total = len(pool)
    batch_size = min(count, total)
    batches_per_cycle = max(1, total // batch_size)
    cycle_num = day_index // batches_per_cycle
    batch_idx = day_index % batches_per_cycle

    # Seed riêng theo từng user_id + chu kỳ để mỗi tài khoản có bộ 10 từ độc lập mỗi ngày
    indices = list(range(total))
    rng = random.Random(f"toeicai-u{user_id}-cycle-{cycle_num}-{total}")
    rng.shuffle(indices)

    start = batch_idx * batch_size
    chosen = [pool[i] for i in indices[start:start + batch_size]]
    return date_key, chosen


def get_user_daily_challenge(user_id, date_key):
    """Đọc bộ 10 câu Gemini + đáp án đã làm của riêng user_id trong ngày date_key (RAM -> DB)."""
    cache_key = (int(user_id), date_key)
    if cache_key in _DAILY_QUIZ_MEM_CACHE:
        return _DAILY_QUIZ_MEM_CACHE[cache_key]
    try:
        row = db.session.get(UserDailyChallenge, cache_key)
        if row and row.questions_json:
            questions = json.loads(row.questions_json)
            answers = json.loads(row.answers_json or "{}")
            if isinstance(questions, list) and len(questions) > 0:
                bundle = {"questions": questions, "answers": answers if isinstance(answers, dict) else {}}
                _DAILY_QUIZ_MEM_CACHE[cache_key] = bundle
                return bundle
    except Exception as exc:
        print("get_user_daily_challenge error:", exc)
    return None


def save_user_daily_questions(user_id, date_key, questions):
    """Lưu 10 câu Gemini đã tạo cho riêng user_id + ngày VN vào RAM và Neon DB."""
    cache_key = (int(user_id), date_key)
    existing = _DAILY_QUIZ_MEM_CACHE.get(cache_key)
    answers = existing["answers"] if existing else {}
    _DAILY_QUIZ_MEM_CACHE[cache_key] = {"questions": questions, "answers": answers}
    try:
        q_str = json.dumps(questions, ensure_ascii=False)
        a_str = json.dumps(answers, ensure_ascii=False)
        row = db.session.get(UserDailyChallenge, cache_key)
        if row:
            row.questions_json = q_str
        else:
            db.session.add(UserDailyChallenge(
                user_id=int(user_id),
                date_key=date_key,
                questions_json=q_str,
                answers_json=a_str,
            ))
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        print("save_user_daily_questions error:", exc)


def save_user_daily_answer(user_id, date_key, q_index, choice_index):
    """Lưu đáp án người dùng chọn cho 1 câu trong thử thách ngày vào RAM và Neon DB."""
    cache_key = (int(user_id), date_key)
    try:
        row = db.session.get(UserDailyChallenge, cache_key)
        if not row:
            return False
        answers = json.loads(row.answers_json or "{}")
        answers[str(q_index)] = int(choice_index)
        row.answers_json = json.dumps(answers, ensure_ascii=False)
        db.session.commit()
        if cache_key in _DAILY_QUIZ_MEM_CACHE:
            _DAILY_QUIZ_MEM_CACHE[cache_key]["answers"] = answers
        return True
    except Exception as exc:
        db.session.rollback()
        print("save_user_daily_answer error:", exc)
        return False


def get_user_mastered(user_id):
    """Lấy danh sách các word_key mà user đã thuộc (chỉ query đúng 1 cột word_key cho nhanh)."""
    rows = db.session.query(UserWord.word_key).filter_by(user_id=user_id).all()
    return [r[0] for r in rows]


def update_user_word(user_id, word_key, is_known):
    """Lưu hoặc xóa trạng thái Đã thuộc của 1 từ"""
    record = UserWord.query.filter_by(user_id=user_id, word_key=word_key).first()

    if is_known:
        if not record:
            new_item = UserWord(user_id=user_id, word_key=word_key)
            db.session.add(new_item)
            db.session.commit()
    else:
        if record:
            db.session.delete(record)
            db.session.commit()
