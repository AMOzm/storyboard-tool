import os
import uuid
import copy
import boto3
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional

app = FastAPI(title="StoryCanvas AI — Narrative & Animatic Pipeline", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

S3_BUCKET = os.getenv("S3_ASSET_BUCKET", "studio-storyboards-prod")
s3_client = boto3.client("s3") if os.getenv("AWS_ACCESS_KEY_ID") else None

# --- 1. Production Visual Lookbooks (Locked Style & Consistency Presets) ---
VISUAL_LOOKBOOKS = {
    "neo_noir_cinematic": {
        "name": "Neo-Noir Anamorphic (2.39:1)",
        "style_suffix": ", 35mm anamorphic lens, moody chiaroscuro lighting, wet asphalt reflections, film grain, color graded",
        "ip_adapter_weight": 0.78,
        "base_checkpoint": "juggernautXL_v9Rundiffusion.safetensors",
        "aspect_ratio": (1344, 560)
    },
    "editorial_animatic": {
        "name": "Graphic Novel / Color Script (16:9)",
        "style_suffix": ", expressive ink linework, gouache color wash, dynamic lighting, storyboard keyframe style",
        "ip_adapter_weight": 0.85,
        "base_checkpoint": "sd_xl_base_1.0.safetensors",
        "aspect_ratio": (1344, 768)
    },
    "commercial_live_action": {
        "name": "Commercial Pre-Viz / Clean Natural (16:9)",
        "style_suffix": ", natural diffused daylight, ARRI Alexa look, shallow depth of field, clean production design",
        "ip_adapter_weight": 0.75,
        "base_checkpoint": "flux1-dev-fp8.safetensors",
        "aspect_ratio": (1280, 720)
    }
}

# --- 2. Cinematography Framing & Motion Directives ---
SHOT_DIRECTIVES = {
    "WS": "Wide establishing shot, full environment visible, deep perspective",
    "MS": "Medium shot from waist up, balanced composition, clear body language",
    "MCU": "Medium close-up, chest and face, emotional focus, soft background bokeh",
    "OTS": "Over-the-shoulder shot, foreground silhouette framing the subject"
}

class ShotInput(BaseModel):
    shot_number: int
    shot_type: str = "MS"  # WS, MS, MCU, OTS
    action_description: str = Field(..., min_length=3)
    dialogue: Optional[str] = ""
    camera_motion: str = "Static"  # Static, Dolly In, Pan Left, Tilt Up

class SequenceRequest(BaseModel):
    sequence_title: str = "SEQ_01_OPENING"
    lookbook_id: str
    character_ref_uri: str = "s3://studio-cast-refs/protagonist_maya_v2.png"
    master_seed: int = 774102
    shots: List[ShotInput]

# --- 3. Multi-Modal Graph Compiler (Image + Video + Audio Timing) ---
def compile_shot_pipeline(lookbook: dict, shot: ShotInput, req: SequenceRequest) -> dict:
    """
    Compiles a multi-modal ComfyUI/FAL pipeline per shot:
    1. Locks Character IP-Adapter reference across the entire sequence.
    2. Injects cinematographic framing rules + lookbook aesthetics.
    3. Appends Image-to-Video camera motion parameters & TTS duration timing.
    """
    framing_prompt = SHOT_DIRECTIVES.get(shot.shot_type, SHOT_DIRECTIVES["MS"])
    full_prompt = f"{framing_prompt}. {shot.action_description}{lookbook['style_suffix']}"
    width, height = lookbook["aspect_ratio"]

    # Estimate scratch voiceover duration (~2.5 words/sec, minimum 2.5s hold)
    word_count = len(shot.dialogue.strip().split()) if shot.dialogue else 0
    estimated_duration_sec = max(2.5, round(word_count / 2.5, 1))

    return {
        "shot_id": f"{req.sequence_title}_SH{shot.shot_number:02d}",
        "duration_sec": estimated_duration_sec,
        "image_node_graph": {
            "10_Checkpoint": {"ckpt_name": lookbook["base_checkpoint"]},
            "12_IPAdapterCharacterLock": {
                "reference_image": req.character_ref_uri,
                "weight": lookbook["ip_adapter_weight"],
                "noise": 0.15
            },
            "15_CLIPPositive": {"text": full_prompt},
            "20_KSampler": {
                "seed": req.master_seed + shot.shot_number,
                "width": width,
                "height": height
            }
        },
        "video_motion_node": {
            "provider": "fal-ai/kling-video/v1.6/standard/image-to-video",
            "camera_control": shot.camera_motion,
            "duration": 5 if estimated_duration_sec > 3.5 else 3
        },
        "audio_tts_node": {
            "enabled": bool(shot.dialogue.strip()),
            "transcript": shot.dialogue,
            "estimated_runtime_sec": estimated_duration_sec
        }
    }

# --- 4. API Endpoints ---
@app.get("/api/lookbooks")
def list_lookbooks():
    return VISUAL_LOOKBOOKS

@app.post("/api/compile-storyboard")
async def compile_storyboard(req: SequenceRequest):
    if req.lookbook_id not in VISUAL_LOOKBOOKS:
        raise HTTPException(status_code=404, detail="Visual lookbook preset not found")

    lookbook = VISUAL_LOOKBOOKS[req.lookbook_id]
    compiled_shots = [compile_shot_pipeline(lookbook, s, req) for s in req.shots]
    total_runtime = round(sum(s["duration_sec"] for s in compiled_shots), 1)

    manifest = {
        "sequence_title": req.sequence_title,
        "lookbook": req.lookbook_id,
        "character_lock_uri": req.character_ref_uri,
        "total_shots": len(compiled_shots),
        "total_animatic_runtime_sec": total_runtime,
        "s3_manifest_uri": f"s3://{S3_BUCKET}/{req.sequence_title}/animatic_manifest_{uuid.uuid4().hex[:6]}.json",
        "timeline": compiled_shots
    }
    return manifest