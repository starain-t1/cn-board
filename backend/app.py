"""
CN Board - Backend API (Flask + PostgreSQL)

REST API
  GET    /api/health          : 상태 확인 (버전, DB 연결)
  GET    /api/posts           : 게시글 목록
  GET    /api/posts/<id>      : 게시글 상세
  POST   /api/posts           : 게시글 작성
  PUT    /api/posts/<id>      : 게시글 수정
  DELETE /api/posts/<id>      : 게시글 삭제
"""
import os
import time
from contextlib import contextmanager

import psycopg2
import psycopg2.extras
from flask import Flask, jsonify, request

app = Flask(__name__)
app.json.ensure_ascii = False  # 한글 그대로 응답

APP_VERSION = os.getenv("APP_VERSION", "dev")

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "postgres-svc"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "board"),
    "user": os.getenv("DB_USER", "board"),
    "password": os.getenv("DB_PASSWORD", "board"),
}


@contextmanager
def db_cursor():
    """요청마다 커넥션을 열고, 끝나면 commit/rollback 후 반드시 닫는다."""
    conn = psycopg2.connect(connect_timeout=3, **DB_CONFIG)
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(retries=30, delay=2):
    """DB 파드가 늦게 뜰 수 있으므로 재시도하며 테이블을 만든다."""
    for i in range(1, retries + 1):
        try:
            with db_cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS posts (
                        id         SERIAL PRIMARY KEY,
                        title      VARCHAR(200) NOT NULL,
                        content    TEXT         NOT NULL,
                        author     VARCHAR(50)  NOT NULL DEFAULT '익명',
                        created_at TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMPTZ  NOT NULL DEFAULT NOW()
                    )
                    """
                )
            print(f"[init_db] ready (attempt {i})", flush=True)
            return
        except psycopg2.OperationalError as e:
            print(f"[init_db] DB not ready ({i}/{retries}): {e}", flush=True)
            time.sleep(delay)
    raise RuntimeError("DB 연결 실패 - postgres 파드/서비스 상태를 확인하세요.")


def serialize(row):
    row = dict(row)
    for key in ("created_at", "updated_at"):
        if row.get(key) is not None:
            row[key] = row[key].isoformat()
    return row


def validate(data, partial=False):
    """입력값 검사. 오류 메시지(str) 또는 None 반환"""
    if not isinstance(data, dict):
        return "JSON 본문이 필요합니다."
    title = (data.get("title") or "").strip()
    content = (data.get("content") or "").strip()
    if not partial or "title" in data:
        if not title:
            return "제목을 입력하세요."
        if len(title) > 200:
            return "제목은 200자 이하여야 합니다."
    if not partial or "content" in data:
        if not content:
            return "내용을 입력하세요."
    if len((data.get("author") or "")) > 50:
        return "작성자는 50자 이하여야 합니다."
    return None


# ---------------------------------------------------------------- health
@app.get("/api/health")
def health():
    """readinessProbe 용: DB까지 연결되어야 200"""
    try:
        with db_cursor() as cur:
            cur.execute("SELECT 1")
        db = "ok"
        code = 200
    except Exception as e:  # noqa: BLE001
        db = f"error: {e.__class__.__name__}"
        code = 503
    return jsonify(status="ok" if code == 200 else "degraded",
                   version=APP_VERSION, db=db), code


@app.get("/api/health/live")
def live():
    """livenessProbe 용: 프로세스만 살아 있으면 200"""
    return jsonify(status="alive", version=APP_VERSION)


# ---------------------------------------------------------------- CRUD
@app.get("/api/posts")
def list_posts():
    with db_cursor() as cur:
        cur.execute(
            "SELECT id, title, author, created_at, updated_at "
            "FROM posts ORDER BY id DESC"
        )
        rows = cur.fetchall()
    return jsonify([serialize(r) for r in rows])


@app.get("/api/posts/<int:post_id>")
def get_post(post_id):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM posts WHERE id = %s", (post_id,))
        row = cur.fetchone()
    if row is None:
        return jsonify(error="게시글을 찾을 수 없습니다."), 404
    return jsonify(serialize(row))


@app.post("/api/posts")
def create_post():
    data = request.get_json(silent=True)
    err = validate(data)
    if err:
        return jsonify(error=err), 400
    author = (data.get("author") or "").strip() or "익명"
    with db_cursor() as cur:
        cur.execute(
            "INSERT INTO posts (title, content, author) VALUES (%s, %s, %s) "
            "RETURNING *",
            (data["title"].strip(), data["content"].strip(), author),
        )
        row = cur.fetchone()
    return jsonify(serialize(row)), 201


@app.put("/api/posts/<int:post_id>")
def update_post(post_id):
    data = request.get_json(silent=True)
    err = validate(data)
    if err:
        return jsonify(error=err), 400
    with db_cursor() as cur:
        cur.execute(
            "UPDATE posts SET title = %s, content = %s, updated_at = NOW() "
            "WHERE id = %s RETURNING *",
            (data["title"].strip(), data["content"].strip(), post_id),
        )
        row = cur.fetchone()
    if row is None:
        return jsonify(error="게시글을 찾을 수 없습니다."), 404
    return jsonify(serialize(row))


@app.delete("/api/posts/<int:post_id>")
def delete_post(post_id):
    with db_cursor() as cur:
        cur.execute("DELETE FROM posts WHERE id = %s RETURNING id", (post_id,))
        row = cur.fetchone()
    if row is None:
        return jsonify(error="게시글을 찾을 수 없습니다."), 404
    return jsonify(deleted=row["id"])


# gunicorn --preload 로 실행하면 마스터 프로세스에서 1번만 실행됨
if os.getenv("SKIP_INIT_DB") != "1":
    init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
