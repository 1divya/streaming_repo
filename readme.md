# =========================
# README.md
# =========================
# Quick start
# 1. Install requirements: pip install -r requirements.txt
# 2. Ensure ffmpeg is installed and available on PATH (ffmpeg binary).
# 3. Set environment variables (example .env):
#    AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION, S3_BUCKET
#    DATABASE_URL (e.g. mysql+pymysql://user:pass@host:3306/dbname)
#    TEMP_DIR (optional; default /tmp)
# 4. Run:
#    uvicorn app.main:app --host 0.0.0.0 --port 8000
#
# API overview
# - POST /upload/create-multipart -> start multipart upload, returns upload_id and presigned URLs for parts
# - POST /upload/complete -> complete multipart (send parts ETags), records metadata in DB
# - GET /videos/{video_id}/clip?start=0&duration=5 -> streams a clipped 5-second chunk
# - POST /videos/{video_id}/transcode -> create HLS adaptive bitrates and upload to S3
