# Colab GPU and AI media in plain words

By Nick (nickdidit).

A plain-English cheat sheet for choosing Google Colab GPUs, running headless jobs through `google-colab-cli`, and separating commercial-safe open media models from non-commercial (`NC`) weights.

Verify current compute-unit rates and model licenses before commercial production: unit burn rates are community-observed estimates because Google does not publish a fixed rate card.

## 1. Colab GPUs and runtime basics

| Plain words | Term | What it means | CLI flag / command | Notes |
|---|---|---|---|---|
| "Spin up a cloud GPU" | Colab runtime (VM) | A Linux VM with an attached GPU (up to 24 h max lifetime) | `colab new --gpu <type> -s <job>` | Burns compute units while allocated, even when idle |
| "Small / cheap GPU" | **T4** | 16 GB VRAM, RT cores, slowest | `--gpu T4` | Good for upscalers, audio separation, ASR, light inference |
| "Default value GPU" | **L4** | 24 GB VRAM, RT cores, Ada | `--gpu L4` | Best value for FLUX, Wan 5B, and Blender OptiX |
| "High-VRAM RT GPU" | **G4** (RTX PRO 6000 Blackwell) | 96 GB VRAM, RT cores | `--gpu G4` | Strongest Colab card for Cycles OptiX and large video models; dynamic pool |
| "Big compute GPU" | **A100** (40/80 GB) | High memory bandwidth, **no RT cores** | `--gpu A100` | Blender OptiX gains nothing over CUDA here |
| "Fastest training GPU" | **H100** | 80 GB VRAM, **no RT cores** | `--gpu H100` | Highest compute-unit burn; check balance first |
| "Video memory" | **VRAM** | GPU memory; model + frames must fit or it OOMs | Match card VRAM to model | Offload or quantize (fp8/GGUF) when close to the limit |
| "Session expired" | Idle timeout / 24 h cap | `/content` is wiped when the runtime ends | Download outputs before stopping | Never treat `/content` as durable storage |
| "Shut it down" | Stop runtime | Ends compute-unit burn | `colab stop -s <job>`, verify `colab sessions` | Avoid `stop --all` if parallel jobs run |

## 2. `google-colab-cli` commands and gotchas

| Plain words | Command | What it does | Gotcha to know |
|---|---|---|---|
| "Start a named GPU" | `colab new -s NAME --gpu L4` | Allocates a named runtime | Use a separate `--config /tmp/colab-<job>.json` per concurrent worker, placed **before** the subcommand |
| "Run a script on it" | `colab exec -s NAME -f job.py --timeout 0` | Runs a `.py`/`.ipynb` on the runtime | The default 30 s no-output timeout kills quiet renders; always pass `--timeout 0` |
| "One-shot run" | `colab run --gpu T4 script.py` | Allocates, runs, and tears down | Wipes `/content` on exit unless `--keep` is passed |
| "Upload / download files" | `colab upload` / `colab download` | Moves files in and out of `/content` | Always download before `colab stop` |
| "Check active VMs" | `colab sessions` / `colab status` | Lists running runtimes | Run after every job to catch leaks |
| "Check remaining units" | `colab usage` | Shows compute-unit balance | Check before multi-hour A100/H100 runs |
| "Clear Python RAM" | `colab restart-kernel` | Resets Python state while keeping the VM | Faster than reallocating |

## 3. Image models and ComfyUI

| Plain words | Term | Meaning | Typical GPU | License note |
|---|---|---|---|---|
| "Node-based image studio" | **ComfyUI** | Graph runner for image/video models (export Workflow API JSON, POST to `/prompt`) | L4 | GPL-3; avoid public tunnels on Colab |
| "Base model file" | **Checkpoint** | Main `.safetensors` weights | Per model | Inherits model license |
| "Style / character add-on" | **LoRA** | Small adapter trained on 15–40 images | Train on L4/A100 | Inherits base model license |
| "Same pose / follow sketch" | **ControlNet** | Locks layout to pose, depth, edge, or sketch maps | L4 | Per-model |
| "Make it sharper" | **Real-ESRGAN / 4x-UltraSharp** | Image upscaling | T4 | Real-ESRGAN: BSD-3 (commercial OK); 4x-UltraSharp: **CC BY-NC-SA** (non-commercial) |
| "Fast commercial FLUX" | **FLUX.1-schnell** | 4-step image generation | T4 / L4 (fp8) | Apache 2.0 (commercial OK) |
| "Compact commercial FLUX" | **FLUX.2 klein 4B** | ~8 GB, strong quality | T4 / L4 | Apache 2.0 (commercial OK) |
| "Dev FLUX weights" | **FLUX.1-dev / FLUX.2-dev / Kontext-dev** | Higher quality | L4 / G4 | **NC (non-commercial)** — private tests only |
| "SDXL" | **SDXL** | Large LoRA ecosystem | T4 | OpenRAIL++ (commercial OK) |

## 4. Video, Blender, and audio ML

| Plain words | Term | How it runs | License note |
|---|---|---|---|
| "Image to video" | **I2V** (e.g. **Wan 2.2** TI2V-5B / A14B, **LTX-2**) | Wan 5B on L4 (24 GB); 14B on G4/A100-80 or fp8/GGUF | Wan 2.2: Apache 2.0; LTX-2: free under revenue cap |
| "Double frame rate" | **Frame interpolation** (RIFE, FILM) | Smooths slow motion or flicker | RIFE: MIT |
| "Headless Cycles render" | `blender -b scene.blend -E CYCLES -o //out/f_#### -s 1 -e 250 -a -- --cycles-device OPTIX` | Use `OPTIX` on RT cards (T4/L4/G4); `CUDA` on A100/H100 | Match the Linux Blender build version to your `.blend` |
| "Split a long render" | Frame-range split | One named runtime + `--config` file per frame range (`-s`/`-e`), download each chunk before stopping | Verify first/last frame seam before joining |
| "Image to 3D" | **TRELLIS.2** | Generates GLB with PBR textures (24 GB+ VRAM) | MIT |
| "Split audio stems" | **Source separation** (`audio-separator` BS-RoFormer / Demucs `htdemucs_ft`) | Runs cleanly on T4 | MIT (keep private recordings local) |
| "Word-timed transcription" | **ASR** (`faster-whisper`, `WhisperX`) | T4 or local Apple Silicon | MIT / BSD-2 |

## 5. Privacy and licensing rules of thumb

- Never upload private client assets, credentials, or unreleased personal recordings to cloud notebooks.
- Treat any `NC` (non-commercial) model as private-experiment only; verify the exact license card before shipping client deliverables.
- Always pair every cloud script with a guaranteed download + `colab stop -s <name>` cleanup step so an error does not burn units overnight.
