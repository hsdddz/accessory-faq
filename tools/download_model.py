"""Restore the exact pretrained baseline, using the checksummed release bundle."""
from model_assets import ROOT, MODELS, MANIFEST, install
import json

if __name__ == '__main__':
    install(ROOT, json.loads(MANIFEST.read_text()), [MODELS[0]])
