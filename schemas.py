from pydantic import BaseModel
from typing import List, Optional


class CreateMultipartResponse(BaseModel):
    upload_id: str
    key: str
    part_presigned_urls: List[str]


class CompleteMultipartRequest(BaseModel):
    key: str
    upload_id: str
    parts: List[dict]  # list of {"PartNumber": int, "ETag": str}
    title: Optional[str] = None


class VideoOut(BaseModel):
    id: int
    key: str
    bucket: str
    full_url: Optional[str]
    title: Optional[str]

    class Config:
        orm_mode = True

