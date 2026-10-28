"""text2video - local text-to-video generation (LLM planner + 2D animation engine + TTS)."""
from .pipeline import run, Settings

__version__ = "1.0.0"
__all__ = ["run", "Settings"]
