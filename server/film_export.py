"""Encode an ordered sequence of canvas JPEGs, optionally with a PCM soundtrack."""
import io
import subprocess
import tempfile
import zipfile
from pathlib import Path

from fastapi import HTTPException, Request, Header
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool


def encode(directory, frames, count):
    import imageio_ffmpeg
    from PIL import Image
    with zipfile.ZipFile(io.BytesIO(frames)) as archive:
        args = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "rawvideo",
                "-pix_fmt", "rgb24", "-s", "960x540", "-r", "24", "-i", "pipe:0"]
        if "audio" in archive.namelist():
            if archive.getinfo("audio").file_size != count * 2000 * 2:
                raise ValueError("声音长度不匹配")
            audio = directory / "audio.pcm"
            audio.write_bytes(archive.read("audio"))
            args.extend(["-f", "s16le", "-ar", "48000", "-ac", "1", "-i", str(audio), "-c:a", "aac"])
        args.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", str(directory / "film.mp4")])
        with subprocess.Popen(args, stdin=subprocess.PIPE) as process:
            for i in range(count):
                key = str(i)
                if archive.getinfo(key).file_size > 3_000_000:
                    raise ValueError("帧数据过大")
                with Image.open(io.BytesIO(archive.read(key)), formats=["JPEG"]) as image:
                    if image.size != (960, 540):
                        raise ValueError("帧尺寸错误")
                    process.stdin.write(image.convert("RGB").tobytes())
            process.stdin.close()
            if process.wait():
                raise ValueError("编码失败")


def register_export(api, check_writer):
    @api.put("/{pid}/export/{count}")
    async def render(request: Request, pid: str, count: int, session: str = Header(), epoch: int = Header()):
        check_writer(pid, session, epoch)
        if not 1 <= count <= 2400:
            raise HTTPException(422, "单次导出上限 2400 帧")
        tmp = tempfile.TemporaryDirectory()
        try:
            frames = bytearray()
            async for part in request.stream():
                if len(frames) + len(part) > 256 * 1024 * 1024:
                    raise ValueError("导出数据超过 256 MiB")
                frames.extend(part)
            await run_in_threadpool(encode, Path(tmp.name), frames, count)
            return FileResponse(Path(tmp.name) / "film.mp4", media_type="video/mp4",
                                background=BackgroundTask(tmp.cleanup))
        except Exception as exc:
            tmp.cleanup()
            raise HTTPException(422, f"无法生成影片：{exc}") from exc
