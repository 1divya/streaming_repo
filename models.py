from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base


class Video(Base):
    __tablename__ = "videos"
    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(512), nullable=False, unique=True)  # S3 key for final assembled video
    title = Column(String(256), nullable=True)
    bucket = Column(String(256), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    full_url = Column(String(1024), nullable=True)  # presigned url or public url
    # relationship
    chunks = relationship("VideoChunk", back_populates="video", cascade="all, delete-orphan")
    hls_master_playlist = Column(String(1024), nullable=True)


class VideoChunk(Base):
    __tablename__ = "video_chunks"
    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    part_number = Column(Integer, nullable=False)
    presigned_url = Column(Text, nullable=False)
    etag = Column(String(128), nullable=True)
    size = Column(Integer, nullable=True)

    video = relationship("Video", back_populates="chunks")
