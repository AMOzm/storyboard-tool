import json
import copy
from pathlib import Path
from typing import Dict, Any

WORKFLOW_TEMPLATE_PATH = Path(__file__).parent.parent / "workflows" / "cinematic_storyboard_ipa.json"

# Dynamically scale IP-Adapter identity weight based on shot framing distance.
# Close-ups require stronger facial lock; wide shots loosen weight so pose/environment breathe.
FRAMING_IPA_MULTIPLIERS = {
    "WS": 0.72,   # Wide Establishing Shot: prioritize environment & composition
    "OTS": 0.85,  # Over-the-Shoulder: balance foreground silhouette & scene depth
    "MS": 0.95,   # Medium Shot: standard character & wardrobe consistency
    "MCU": 1.05,  # Medium Close-Up: maximum facial identity lock
}

def load_base_comfy_template() -> Dict[str, Any]:
    """Loads the vetted ComfyUI IP-Adapter workflow template from disk."""
    if WORKFLOW_TEMPLATE_PATH.exists():
        with open(WORKFLOW_TEMPLATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    # Fallback minimal structure if run outside repo root
    return {
        "11": {"class_type": "LoadImage", "inputs": {"image": ""}},
        "12": {"class_type": "IPAdapterApply", "inputs": {"weight": 0.78, "noise": 0.15}},
        "15": {"class_type": "CLIPTextEncode", "inputs": {"text": ""}},
        "20": {"class_type": "KSampler", "inputs": {"seed": 774102}},
        "21": {"class_type": "EmptyLatentImage", "inputs": {"width": 1344, "height": 560}},
    }

def inject_shot_into_comfy_graph(
    character_ref_filename: str,
    base_ipa_weight: float,
    shot_type: str,
    compiled_prompt: str,
    seed: int,
    width: int,
    height: int,
) -> Dict[str, Any]:
    """
    Clones the approved ComfyUI template and injects shot-specific parameters
    while enforcing sequence-level character identity guardrails.
    """
    graph = copy.deepcopy(load_base_comfy_template())

    # Calculate framing-adjusted IP-Adapter weight (clamped to safe diffusion bounds)
    multiplier = FRAMING_IPA_MULTIPLIERS.get(shot_type, 1.0)
    adjusted_weight = round(min(0.95, max(0.45, base_ipa_weight * multiplier)), 2)

    if "11" in graph:
        graph["11"]["inputs"]["image"] = character_ref_filename
    if "12" in graph:
        graph["12"]["inputs"]["weight"] = adjusted_weight
    if "15" in graph:
        graph["15"]["inputs"]["text"] = compiled_prompt
    if "20" in graph:
        graph["20"]["inputs"]["seed"] = seed
    if "21" in graph:
        graph["21"]["inputs"]["width"] = width
        graph["21"]["inputs"]["height"] = height

    return graph

def build_nle_timeline_manifest(sequence_title: str, compiled_shots: list) -> Dict[str, Any]:
    """
    Generates an OpenTimelineIO-inspired JSON manifest for post-production editors
    (Premiere Pro / DaVinci Resolve / Frame.io) with sequential timecode offsets.
    """
    cursor_sec = 0.0
    clips = []

    for shot in compiled_shots:
        dur = shot["duration_sec"]
        clips.append({
            "clip_name": shot["shot_id"],
            "timeline_in_sec": round(cursor_sec, 2),
            "timeline_out_sec": round(cursor_sec + dur, 2),
            "duration_sec": dur,
            "camera_motion": shot["video_motion_node"]["camera_control"],
            "dialogue_subtitle": shot["audio_tts_node"]["transcript"],
        })
        cursor_sec += dur

    return {
        "schema": "StoryCanvas.NLE.Timeline.v1",
        "sequence_title": sequence_title,
        "total_duration_sec": round(cursor_sec, 2),
        "video_track_1": clips,
    }