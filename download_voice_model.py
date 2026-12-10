"""Run once with internet, before running the assistant offline."""
import json
from pathlib import Path
from faster_whisper import WhisperModel

root = Path(__file__).resolve().parent
config = json.loads((root / 'config.json').read_text(encoding='utf-8'))
print('Downloading speech recognition model:', config['whisper_model'])
WhisperModel(config['whisper_model'], device='cpu', compute_type='int8',
            download_root=str(root / 'models'))
print('Ready. You can now run app.py without internet.')
