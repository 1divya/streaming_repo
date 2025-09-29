import os
import subprocess
from s3_utils import S3_BUCKET, AWS_CLIENT
from pathlib import Path
import uuid

TEMP_DIR = os.environ.get("TEMP_DIR", "/tmp")


def _run_cmd(cmd):
    proc = subprocess.run(cmd, shell=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed: {cmd}\nSTDOUT: {proc.stdout.decode()}\nSTDERR: {proc.stderr.decode()}")
    return proc.stdout


def create_hls_variants(local_input_path: str, output_dir: str):
    """
    Create adaptive HLS with multiple bitrates using ffmpeg.
    Generates variant streams (e.g., 1080p, 720p, 480p) + master.m3u8.
    output_dir is local directory where segments and playlists will be written.
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # Define variants: (name, resolution, video_bitrate_k, audio_bitrate_k)
    variants = [
        ("1080p", "1920x1080", 5000, 192),
        ("720p", "1280x720", 3000, 128),
        ("480p", "854x480", 1500, 128),
    ]

    variant_playlists = []

    for name, res, v_bitrate, a_bitrate in variants:
        playlist = f"{name}.m3u8"
        out_template = os.path.join(output_dir, f"{name}_%03d.ts")
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            local_input_path,
            "-preset",
            "veryfast",
            "-g",
            "48",
            "-sc_threshold",
            "0",
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-s",
            res,
            "-c:v",
            "libx264",
            "-b:v",
            f"{v_bitrate}k",
            "-c:a",
            "aac",
            "-b:a",
            f"{a_bitrate}k",
            "-f",
            "hls",
            "-hls_time",
            "4",
            "-hls_playlist_type",
            "vod",
            "-hls_segment_filename",
            out_template,
            os.path.join(output_dir, playlist),
        ]
        _run_cmd(cmd)
        variant_playlists.append((name, playlist, v_bitrate))

    # Create master playlist referencing variant playlists
    master_path = os.path.join(output_dir, "master.m3u8")
    with open(master_path, "w") as f:
        f.write("#EXTM3U\n#EXT-X-VERSION:3\n")
        for name, playlist, v_bitrate in variant_playlists:
            f.write(f"#EXT-X-STREAM-INF:BANDWIDTH={v_bitrate*1000},RESOLUTION={name}\n")
            f.write(f"{playlist}\n")

    return master_path


def upload_hls_to_s3(local_dir: str, s3_prefix: str):
    # Walk dir and upload files
    uploaded_keys = []
    for root, dirs, files in os.walk(local_dir):
        for fname in files:
            local_path = os.path.join(root, fname)
            rel = os.path.relpath(local_path, local_dir)
            key = f"{s3_prefix.rstrip('/')}/{rel}"
            with open(local_path, "rb") as fh:
                AWS_CLIENT.upload_fileobj(fh, S3_BUCKET, key)
            uploaded_keys.append(key)
    return uploaded_keys


def transcode_to_hls_and_upload(s3_input_key: str, s3_output_prefix: str, local_tmp_dir: str = TEMP_DIR):
    # 1. Download the object to local temp
    tmp_input = os.path.join(local_tmp_dir, f"{uuid.uuid4()}-{os.path.basename(s3_input_key)}")
    with open(tmp_input, "wb") as f:
        AWS_CLIENT.download_fileobj(S3_BUCKET, s3_input_key, f)

    # 2. Create HLS variants
    local_output_dir = os.path.join(local_tmp_dir, f"hls-{uuid.uuid4()}")
    master_playlist = create_hls_variants(tmp_input, local_output_dir)

    # 3. Upload HLS to s3_output_prefix
    uploaded_keys = upload_hls_to_s3(local_output_dir, s3_output_prefix)

    # 4. Return master playlist S3 key
    master_rel = os.path.relpath(master_playlist, local_output_dir)
    master_key = f"{s3_output_prefix.rstrip('/')}/{master_rel}"
    return master_key, uploaded_keys

