import os
import sys

base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tts_dir = os.path.join(base_dir, "models", "voice", "VieNeu-TTS")
src_dir = os.path.join(tts_dir, "src")

os.environ["PORT"] = "8011"
os.environ["HOST"] = "127.0.0.1"
os.environ["VIENEU_BACKEND"] = "onnx"
os.environ["VIENEU_DEVICE"] = "cpu"
os.environ["VIENEU_PRECISION"] = "fp32"

sys.path.insert(0, tts_dir)
sys.path.insert(0, src_dir)

import uvicorn
from apps.openai_speech import app

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8011)
