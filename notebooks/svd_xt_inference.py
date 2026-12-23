"""Private Kaggle script for a single SVD-XT image-to-video job."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path


def install_runtime_dependencies() -> None:
    subprocess.check_call(
        [
            sys.executable, "-m", "pip", "install", "--quiet",
            "diffusers>=0.35,<0.44",
            "transformers>=4.41,<5",
            "accelerate>=0.31,<2",
            "safetensors>=0.4",
            "imageio[ffmpeg]>=2.34",
        ]
    )


def main() -> None:
    install_runtime_dependencies()

    import torch
    from PIL import Image, ImageOps
    from diffusers import StableVideoDiffusionPipeline
    from diffusers.utils import export_to_video
    import imageio.v2 as imageio

    input_root = Path("/kaggle/input")
    job_files = list(input_root.glob("*/job.json"))
    if len(job_files) != 1:
        raise RuntimeError(f"Expected exactly one private job.json input, found {len(job_files)}.")

    job_file = job_files[0]
    job = json.loads(job_file.read_text(encoding="utf-8"))
    job_id = str(job["job_id"])
    source_path = job_file.parent / str(job["image_file"])
    if not source_path.is_file():
        raise FileNotFoundError("The source image named in job.json is missing.")

    seed = int(job["seed"])
    motion_bucket_id = int(job["motion_bucket_id"])
    fps = int(job["fps"])
    noise_aug_strength = float(job.get("noise_aug_strength", 0.1))
    if not 1 <= motion_bucket_id <= 255 or not 1 <= fps <= 30:
        raise ValueError("Motion bucket or FPS is outside the validated API range.")

    output_dir = Path("/kaggle/working")
    output_dir.mkdir(parents=True, exist_ok=True)
    video_path = output_dir / f"{job_id}.mp4"
    result_path = output_dir / "job_result.json"

    with Image.open(source_path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        image = ImageOps.fit(image, (1024, 576), method=Image.Resampling.LANCZOS)

    if not torch.cuda.is_available():
        raise RuntimeError("Kaggle did not provide a CUDA GPU. No CPU fallback is attempted.")

    pipe = StableVideoDiffusionPipeline.from_pretrained(
        "stabilityai/stable-video-diffusion-img2vid-xt",
        torch_dtype=torch.float16,
        variant="fp16",
    )
    pipe.enable_model_cpu_offload()
    pipe.unet.enable_forward_chunking()
    generator = torch.Generator(device="cuda").manual_seed(seed)

    with torch.inference_mode():
        generated = pipe(
            image,
            num_frames=25,
            fps=fps,
            motion_bucket_id=motion_bucket_id,
            noise_aug_strength=noise_aug_strength,
            decode_chunk_size=2,
            generator=generator,
        )
    frames = generated.frames[0]
    if len(frames) != 25:
        raise RuntimeError(f"SVD-XT returned {len(frames)} frames; expected 25.")

    export_to_video(frames, str(video_path), fps=fps)
    if not video_path.is_file() or video_path.stat().st_size < 1024:
        raise RuntimeError("MP4 export did not create a valid-size output file.")

    reader = imageio.get_reader(str(video_path))
    try:
        decoded_frames = sum(1 for _ in reader)
    finally:
        reader.close()
    if decoded_frames != 25:
        raise RuntimeError(f"MP4 decode returned {decoded_frames} frames; expected 25.")

    manifest = {
        "job_id": job_id,
        "status": "succeeded",
        "model_id": "stabilityai/stable-video-diffusion-img2vid-xt",
        "num_frames": decoded_frames,
        "fps": fps,
        "width": 1024,
        "height": 576,
        "video_filename": video_path.name,
        "video_size_bytes": video_path.stat().st_size,
        "video_sha256": hashlib.sha256(video_path.read_bytes()).hexdigest(),
        "seed": seed,
        "motion_bucket_id": motion_bucket_id,
        "noise_aug_strength": noise_aug_strength,
    }
    result_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    del pipe
    torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
