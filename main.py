from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from database import SessionLocal, init_db
from controller import router
app = FastAPI(title="S3 multipart+presigned + transcoder")
app.add_middleware(CORSMiddleware,allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router)

# Dependency
# def get_db():
#     db = SessionLocal()
#     try:
#         yield db
#     finally:
#         db.close()


@app.on_event("startup")
def on_startup():
    init_db()
