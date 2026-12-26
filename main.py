import os
import uuid
import asyncio
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
import yt_dlp

app = FastAPI(title="My Downloads API")

# ডাউনলোড করা ফাইল সংরক্ষণের ডিরেক্টরি
DOWNLOAD_DIR = Path("/tmp/my-downloads")
DOWNLOAD_DIR.mkdir(exist_ok=True)


class DownloadRequest(BaseModel):
    url: str
    format: str = "best[height<=720]/best"


class DownloadResponse(BaseModel):
    job_id: str
    status: str
    file_path: str | None = None
    title: str | None = None
    download_url: str | None = None


@app.get("/health")
def health_check():
    """হেলথ চেক এন্ডপয়েন্ট"""
    return {"status": "healthy"}


@app.post("/api/download", response_model=DownloadResponse)
async def download_video(request: DownloadRequest):
    """
    ভিডিও ডাউনলোড করুন (সার্ভারে সংরক্ষণ হবে)।
    রিটার্ন করা download_url দিয়ে ফাইলটি ডাউনলোড করা যাবে।
    """
    job_id = str(uuid.uuid4())[:8]
    output_template = str(DOWNLOAD_DIR / f"{job_id}_%(title)s.%(ext)s")

    ydl_opts = {
        "format": request.format,
        "outtmpl": output_template,
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "socket_timeout": 30,
    }

    try:
        loop = asyncio.get_event_loop()
        info = await loop.run_in_executor(
            None, lambda: _run_ytdlp(request.url, ydl_opts)
        )

        downloaded_files = list(DOWNLOAD_DIR.glob(f"{job_id}_*"))
        if not downloaded_files:
            raise HTTPException(status_code=500, detail="ডাউনলোড ব্যর্থ, ফাইল পাওয়া যায়নি")

        file_path = str(downloaded_files[0])
        return DownloadResponse(
            job_id=job_id,
            status="completed",
            file_path=file_path,
            title=info.get("title"),
            download_url=f"/api/files/{job_id}",
        )

    except yt_dlp.utils.DownloadError as e:
        raise HTTPException(status_code=400, detail=f"ডাউনলোড ব্যর্থ: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"সার্ভার ত্রুটি: {str(e)}")


def _run_ytdlp(url: str, opts: dict):
    """yt-dlp চালান এবং তথ্য রিটার্ন করুন"""
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=True)


@app.get("/api/files/{job_id}")
async def get_file(job_id: str):
    """
    ডাউনলোড করা ফাইলটি সরাসরি রিটার্ন করুন।
    ব্রাউজারে এই URL খুললেই ফাইল ডাউনলোড হবে।
    """
    files = list(DOWNLOAD_DIR.glob(f"{job_id}_*"))
    if not files:
        raise HTTPException(status_code=404, detail="ফাইল পাওয়া যায়নি")
    
    file_path = files[0]
    return FileResponse(
        path=str(file_path),
        filename=file_path.name,
        media_type="video/mp4",
    )
