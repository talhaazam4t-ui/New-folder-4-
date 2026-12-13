# Coqui XTTS-v2 Optional GPU Profile (`xtts-gpu`)

## When to Enable
Default Voice OS deployments on a low-budget CPU Ubuntu VPS (`$0-$20/mo`) use **Kokoro-82M ONNX** (fast English synthesis on CPU) plus **Piper TTS** and **Edge-TTS** fallback for multilingual audio.

Enable the `xtts-server` profile ONLY when running on a GPU-equipped node and needing zero-shot custom voice cloning (`TTS_PROVIDER=xtts`).

## Usage
```bash
docker compose -f docker-compose.voice-vps.yml --profile xtts-gpu up -d xtts-server
```

Then set `TTS_PROVIDER=xtts` and `XTTS_API_URL=http://127.0.0.1:8020` in `.env.voice-os`.
