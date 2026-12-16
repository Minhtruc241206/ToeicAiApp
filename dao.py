import json
import os
from sqlalchemy.orm import joinedload
from model import Topic, Word, UserWord, db

_BASEDIR = os.path.abspath(os.path.dirname(__file__))
_LIST_CACHE = None
_TOPICS_CACHE = None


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
