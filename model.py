import os
from datetime import datetime
from flask import Flask, json
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import Column, Integer, String, ForeignKey, Boolean
from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(basedir, ".env"), override=True)

app = Flask(__name__)

# Ưu tiên đọc DATABASE_URL (Neon PostgreSQL / Cloud DB); fallback về MySQL local khi dev offline
raw_db_url = (os.getenv("DATABASE_URL") or "").strip()
if raw_db_url:
    if raw_db_url.startswith("postgres://"):
        raw_db_url = "postgresql+psycopg://" + raw_db_url[len("postgres://"):]
    elif raw_db_url.startswith("postgresql://"):
        raw_db_url = "postgresql+psycopg://" + raw_db_url[len("postgresql://"):]
    app.config["SQLALCHEMY_DATABASE_URI"] = raw_db_url
else:
    app.config["SQLALCHEMY_DATABASE_URI"] = "mysql+pymysql://root:root@localhost/toeic?charset=utf8mb4"

app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True, "pool_recycle": 280}
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


class User(db.Model, UserMixin):
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(120), nullable=True)
    password = Column(String(100), nullable=True)
    name = Column(String(100), nullable=True)
    picture = Column(String(500), nullable=True)
    mota = Column(String(255), nullable=True)
    active = Column(Boolean, default=False)

    def __str__(self):
        return self.username or ""


class Topic(db.Model):
    __tablename__ = 'topics'
    id = db.Column(db.Integer, primary_key=True)
    topic_en = db.Column(db.String(150), nullable=False)
    topic_vi = db.Column(db.String(150), nullable=False)

    words = db.relationship('Word', backref='topic', lazy=True, cascade="all, delete-orphan")


class Word(db.Model):
    __tablename__ = 'words'
    id = db.Column(db.Integer, primary_key=True)
    topic_id = db.Column(db.Integer, db.ForeignKey('topics.id'), nullable=False)

    word = db.Column(db.String(100), nullable=False)
    pos = db.Column(db.String(50))
    ipa = db.Column(db.String(100))
    meaning = db.Column(db.String(255), nullable=False)
    example_en = db.Column(db.Text)
    example_vi = db.Column(db.Text)
    usage = db.Column(db.Text)

    synonyms = db.Column(db.Text)
    word_family = db.Column(db.Text)


class UserWord(db.Model):
    __tablename__ = 'user_word'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    word_key = db.Column(db.String(150), nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)


class UserDailyChallenge(db.Model):
    """Lưu riêng theo từng tài khoản & ngày VN (YYYY-MM-DD): 10 câu Gemini tạo + đáp án user đã chọn."""
    __tablename__ = 'user_daily_challenge'
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
    date_key = db.Column(db.String(20), primary_key=True)
    questions_json = db.Column(db.Text, nullable=False)
    answers_json = db.Column(db.Text, nullable=False, default='{}')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


def init_and_seed_db():
    """Tạo bảng nếu chưa có và tự nạp 50 chủ đề + 600 từ vựng khi DB còn trống (không ghi đè dữ liệu user)."""
    db.create_all()
    if Topic.query.first() is not None:
        return

    data_path = os.path.join(basedir, "data", "data.json")
    if not os.path.exists(data_path):
        return

    with open(data_path, encoding="utf-8") as file:
        data = json.load(file)

    for topic_data in data:
        topic = Topic.query.get(topic_data["topic_id"])
        if not topic:
            topic = Topic(
                id=topic_data["topic_id"],
                topic_en=topic_data["topic_en"],
                topic_vi=topic_data["topic_vi"],
            )
            db.session.add(topic)

        for word_data in topic_data.get("words", []):
            word = Word.query.get(word_data["id"])
            if not word:
                synonyms_str = ", ".join(word_data.get("synonyms", []))
                family_str = ", ".join(word_data.get("word_family", []))
                word = Word(
                    id=word_data["id"],
                    topic_id=topic_data["topic_id"],
                    word=word_data["word"],
                    pos=word_data.get("pos"),
                    ipa=word_data.get("ipa"),
                    meaning=word_data["meaning"],
                    example_en=word_data.get("example_en"),
                    example_vi=word_data.get("example_vi"),
                    usage=word_data.get("usage"),
                    synonyms=synonyms_str,
                    word_family=family_str,
                )
                db.session.add(word)

    db.session.commit()


if __name__ == '__main__':
    with app.app_context():
        init_and_seed_db()
        print(f"DB ready: {Topic.query.count()} topics, {Word.query.count()} words, {User.query.count()} users.")
