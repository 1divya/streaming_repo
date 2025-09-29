from fastapi import HTTPException, UploadFile, File, Depends, BackgroundTasks
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from fastapi import APIRouter
from typing import List
import os
import shutil
import models
import schemas
import uuid
import tempfile
import subprocess
from transcoder import transcode_to_hls_and_upload
from sqlalchemy.orm import Session
from s3_utils import (
    create_multipart_key,
    initiate_multipart_upload,
    generate_presigned_part_urls,
    complete_multipart_upload,
    abort_multipart_upload,
    presign_get_object,
    S3_BUCKET
)
from database import get_db


router = APIRouter()

@router.get("/health")
def get_health():
    return {'status':1,'message':'video streaming server health is fine'}

@router.post("/upload/create-multipart", response_model=schemas.CreateMultipartResponse)
def create_multipart(filename: str, parts: int = 4, content_type: str = "video/mp4", title: str = None, db: Session = Depends(get_db)):
    """
    Create a multipart upload and generate presigned URLs for the client to upload parts directly to S3.
    The client should PUT each part to the provided presigned URL and return the ETags when completing.
    """
    key = create_multipart_key("uploads", filename)
    upload_id = initiate_multipart_upload(key, content_type=content_type)
    presigned_urls = generate_presigned_part_urls(key, upload_id, parts)

    # store a video record (partial). full_url empty until complete
    video = models.Video(key=key, bucket=S3_BUCKET, title=title)
    db.add(video)
    db.commit()
    db.refresh(video)

    # store chunk entries with presigned urls
    chunk_objs = []
    for idx, url in enumerate(presigned_urls, start=1):
        c = models.VideoChunk(video_id=video.id, part_number=idx, presigned_url=url)
        db.add(c)
        chunk_objs.append(c)
    db.commit()

    return {"upload_id": upload_id, "key": key, "part_presigned_urls": presigned_urls}


@router.post("/upload/complete")
def complete_multipart(req: schemas.CompleteMultipartRequest, db: Session = Depends(get_db)):
    """
    Client calls this after uploading each part using the presigned part URLs. The client must send the list
    of parts with their ETags in order to assemble the file in S3.
    Example parts: [{"PartNumber":1, "ETag":"\"etagvalue\""}, ...]
    """
    try:
        resp = complete_multipart_upload(req.key, req.upload_id, req.parts)
    except Exception as e:
        # attempt abort
        try:
            abort_multipart_upload(req.key, req.upload_id)
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=f"Failed to complete multipart upload: {e}")

    # update DB: find video by key
    video = db.query(models.Video).filter(models.Video.key == req.key).first()
    if not video:
        raise HTTPException(status_code=404, detail="video record not found")

    # populate etags into chunks table
    for p in req.parts:
        partnum = p.get("PartNumber")
        etag = p.get("ETag")
        chunk = db.query(models.VideoChunk).filter(models.VideoChunk.video_id == video.id, models.VideoChunk.part_number == partnum).first()
        if chunk:
            chunk.etag = etag
    # store final full url (presigned get)
    video.full_url = presign_get_object(video.key)
    if req.title:
        video.title = req.title
    db.commit()

    return {"message": "completed", "s3_location": resp.get("Location"), "full_url": video.full_url}


@router.get("/videos/{video_id}", response_model=schemas.VideoOut)
def get_video(video_id: int, db: Session = Depends(get_db)):
    video = db.query(models.Video).get(video_id)
    if not video:
        raise HTTPException(status_code=404, detail="video not found")
    return video


@router.get("/videos/{video_id}/clip")
def get_clip(video_id: int, start: float = 0.0, duration: float = 5.0, db: Session = Depends(get_db)):
    """
    Generate a short clip from stored video and stream it back. This implementation downloads the
    uploaded video to a temporary file, runs ffmpeg to cut the clip, then streams it.
    Note: for very large scale, producing clips on-demand is expensive; a better approach is to pre-generate
    thumbnails/short clips or use a transcoding service.
    """
    video = db.query(models.Video).get(video_id)
    if not video:
        raise HTTPException(status_code=404, detail="video not found")

    # create temp files
    tmp_dir = tempfile.mkdtemp(prefix="clip-")
    input_path = os.path.join(tmp_dir, os.path.basename(video.key))
    clip_path = os.path.join(tmp_dir, f"clip-{start}-{duration}.mp4")

    # download object
    try:
        with open(input_path, "wb") as f:
            from .s3_utils import AWS_CLIENT, S3_BUCKET
            AWS_CLIENT.download_fileobj(S3_BUCKET, video.key, f)

        # run ffmpeg to cut the clip
        cmd = [
            "ffmpeg",
            "-ss",
            str(start),
            "-i",
            input_path,
            "-t",
            str(duration),
            "-c",
            "copy",
            "-y",
            clip_path,
        ]
        subprocess.run(cmd, check=True)

        # stream file back. using FileResponse is simplest but consider StreamingResponse for big files
        return FileResponse(clip_path, media_type="video/mp4", filename=os.path.basename(clip_path))
    except subprocess.CalledProcessError as e:
        raise HTTPException(status_code=500, detail=f"ffmpeg error: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"error generating clip: {e}")
    finally:
        # cleanup temp files asynchronously or let OS clean up; keep simple here
        try:
            shutil.rmtree(tmp_dir)
        except Exception:
            pass


@router.post("/videos/{video_id}/transcode")
def transcode_video(video_id: int, s3_output_prefix: str = None, background_tasks: BackgroundTasks = None, db: Session = Depends(get_db)):
    """
    Create HLS adaptive-bitrate outputs using ffmpeg and upload to S3. This triggers a blocking transcode
    in this implementation; in production you should dispatch to a background worker.
    Returns the S3 key to the master playlist for HLS.
    """
    video = db.query(models.Video).get(video_id)
    if not video:
        raise HTTPException(status_code=404, detail="video not found")

    if not s3_output_prefix:
        s3_output_prefix = f"hls/{video_id}/{uuid.uuid4()}"

    # For demo we run transcode synchronously. In production, use a queue system.
    try:
        master_key, uploaded_keys = transcode_to_hls_and_upload(video.key, s3_output_prefix)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"transcode failed: {e}")

    # update DB with master playlist url
    video.hls_master_playlist = presign_get_object(master_key)
    db.commit()

    return {"master_playlist_s3_key": master_key, "master_playlist_url": video.hls_master_playlist}

