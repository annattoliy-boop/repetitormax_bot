import os
import time
import httpx
import psycopg2
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "tutor_bot")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASSWORD", "postgres")

API = "https://platform-api.max.ru"
HEADERS = {"Authorization": TOKEN, "Content-Type": "application/json"}


def db_connect():
    return psycopg2.connect(host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASS)


def init_db():
    conn = db_connect()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS pairs (
            id SERIAL PRIMARY KEY,
            group_student BIGINT NOT NULL,
            group_teacher BIGINT NOT NULL,
            student_user_id BIGINT,
            teacher_user_id BIGINT,
            student_name VARCHAR(100),
            teacher_name VARCHAR(100)
        )
    """)
    conn.commit()
    cur.close()
    conn.close()


def load_pairs():
    conn = db_connect()
    cur = conn.cursor()
    cur.execute("SELECT group_student, group_teacher, student_user_id, teacher_user_id, student_name, teacher_name FROM pairs")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    
    result = []
    for r in rows:
        result.append({
            "group_student": r[0],
            "group_teacher": r[1],
            "student_user_id": r[2],
            "teacher_user_id": r[3],
            "student_name": r[4],
            "teacher_name": r[5]
        })
    return result


def get_updates(marker=None):
    params = {"timeout": 30, "limit": 100}
    if marker:
        params["marker"] = marker
    try:
        r = httpx.get(f"{API}/updates", headers=HEADERS, params=params, timeout=40)
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        print(f"Ошибка: {e}")
    return {"updates": [], "marker": marker}


def send(chat_id, text, attachments=None):
    body = {"text": text}
    if attachments:
        body["attachments"] = attachments
    try:
        r = httpx.post(f"{API}/messages", headers=HEADERS, params={"chat_id": chat_id}, json=body, timeout=30)
        print(f"-> Отправлено в {chat_id}: {r.status_code}")
        return r.status_code == 200
    except Exception as e:
        print(f"Ошибка отправки: {e}")
        return False


def get_attachments(msg):
    result = []
    for att in msg.get("body", {}).get("attachments", []):
        t = att.get("type")
        token = att.get("payload", {}).get("token")
        if token and t in ("image", "video", "audio", "file"):
            result.append({"type": t, "payload": {"token": token}})
    return result


def main():
    print("Инициализация БД...")
    init_db()
    
    pairs = load_pairs()
    print(f"Загружено пар: {len(pairs)}")
    
    if not pairs:
        print("Нет пар в БД!")
        return
    
    print("Ожидание сообщений...")
    marker = None
    
    while True:
        data = get_updates(marker)
        marker = data.get("marker")
        
        for upd in data.get("updates", []):
            if upd.get("update_type") != "message_created":
                continue
            
            msg = upd.get("message", {})
            chat_id = msg.get("recipient", {}).get("chat_id")
            sender_id = msg.get("sender", {}).get("user_id")
            sender_name = msg.get("sender", {}).get("name", "Неизвестный")
            text = msg.get("body", {}).get("text", "")
            att = get_attachments(msg)
            
            print(f"MSG: chat={chat_id}, sender={sender_id}, name={sender_name}")
            
            for p in pairs:
                if chat_id == p["group_student"]:
                    if p["student_user_id"] and sender_id == p["student_user_id"] and p["student_name"]:
                        name = p["student_name"]
                    else:
                        name = sender_name
                    content = f"[{name}]: {text}" if text else f"[{name}]: Медиа"
                    send(p["group_teacher"], content, att if att else None)
                    break
                
                elif chat_id == p["group_teacher"]:
                    if p["teacher_user_id"] and sender_id == p["teacher_user_id"] and p["teacher_name"]:
                        name = p["teacher_name"]
                    else:
                        name = sender_name
                    content = f"[{name}]: {text}" if text else f"[{name}]: Медиа"
                    send(p["group_student"], content, att if att else None)
                    break
        
        time.sleep(0.3)


if __name__ == "__main__":
    main()
