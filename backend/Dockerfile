# ---- Backend: Flask + gunicorn ----
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 의존성 먼저 복사 → 소스만 바뀌면 이 레이어는 캐시 재사용
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# CI에서 git 커밋 해시를 넣어줌 → /api/health 에서 버전 확인 가능
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION}

# root 가 아닌 일반 사용자로 실행
RUN useradd --create-home appuser
USER appuser

EXPOSE 5000

# --preload : 마스터에서 app 을 한 번만 로드 → init_db() 1회 실행
CMD ["gunicorn", "--preload", "--workers", "2", "--bind", "0.0.0.0:5000", \
     "--access-logfile", "-", "app:app"]
