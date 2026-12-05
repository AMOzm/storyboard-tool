# StoryCanvas AI — Multi-Modal Storyboarding & Animatic Pipeline

**StoryCanvas AI** is a visual storytelling worktable and multi-modal orchestration engine built for writers, directors, art directors, and editors. It translates narrative beats and dialogue into character-consistent storyboard keyframes, camera-directed image-to-video pre-viz clips, and timed animatic timelines ready for post-production editing suites.

---

## Core Creative & Technical Challenges Solved

1. **Cross-Shot Character & Style Continuity:** Standard text-to-image workflows suffer from character drift across panels. StoryCanvas locks a sequence-level character reference (`IP-Adapter`) and dynamically scales identity weights based on shot framing (`WS`, `OTS`, `MS`, `MCU`) so wide establishing shots preserve composition while close-ups maintain facial fidelity.
2. **Multi-Modal Media Chaining (Image → Video → Audio Timing):** Each storyboard panel compiles a unified execution graph linking keyframe diffusion (`ComfyUI` / `SDXL` / `Flux`), camera motion directives (`FAL.ai` Image-to-Video), and voiceover scratch-track duration estimates.
3. **Post-Production Editor Handoff:** Automatically computes cumulative timeline offsets from dialogue word counts and exports an NLE-compatible manifest (`timeline_in_sec`, `timeline_out_sec`, camera notes, and subtitle tracks) for Premiere Pro, DaVinci Resolve, or Frame.io review.

---

## Repository Structure

```text
storycanvas-ai/
├── backend/
│   ├── main.py                        # FastAPI storyboard & animatic orchestration endpoints
│   ├── consistency_engine.py          # IP-Adapter weight scaling & NLE manifest builder
│   └── requirements.txt               # Python dependencies
├── frontend/
│   └── index.html                     # Interactive Storyboard Worktable & Animatic Player
├── workflows/
│   └── cinematic_storyboard_ipa.json  # ComfyUI API workflow with IP-Adapter + KSampler nodes
└── README.md