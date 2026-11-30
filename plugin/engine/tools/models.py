"""Check or explicitly fetch the exact MLX models used by the film pipeline."""
import argparse
import os

KOKORO = 'mlx-community/Kokoro-82M-bf16'
KOKORO_VOICE = 'bm_george'
MING = 'mlx-community/Ming-3.0-tts-0.5B-bf16'
WHISPER = 'mlx-community/whisper-large-v3-turbo-asr-fp16'
REQUIRED = {
    KOKORO: ('config.json', 'kokoro-v1_0.safetensors', f'voices/{KOKORO_VOICE}.safetensors'),
    MING: ('config.json', 'model.safetensors', 'campplus.safetensors', 'tokenizer.json'),
    WHISPER: ('config.json', 'model.safetensors', 'tokenizer.json', 'preprocessor_config.json'),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('check', 'fetch'))
    parser.add_argument('model', choices=('kokoro', 'ming', 'whisper'))
    args = parser.parse_args()
    repo = {'kokoro': KOKORO, 'ming': MING, 'whisper': WHISPER}[args.model]
    os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
    os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN'] = '1'
    from pathlib import Path

    from huggingface_hub import snapshot_download
    from mlx_audio.utils import DEFAULT_ALLOW_PATTERNS

    try:
        path = snapshot_download(repo, allow_patterns=DEFAULT_ALLOW_PATTERNS,
                                 local_files_only=args.action == 'check')
        missing = [file for file in REQUIRED[repo] if not (Path(path) / file).is_file()]
        if missing:
            parser.exit(1, f'{repo}: missing {", ".join(missing)}\n')
        print(repo)
    except OSError as error:
        parser.exit(1, f'{repo}: {error}\n')


if __name__ == '__main__':
    main()
