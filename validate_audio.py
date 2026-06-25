#!/usr/bin/env python3
"""
Audio file validation script for Noctomoth Discord bot.

Checks all .wav files in voice directories for compatibility with Discord.py voice encoding.
Discord prefers 48 kHz Opus codec, but FFmpeg can auto-resample.

Usage:
    python validate_audio.py

Returns:
    0 if all files are valid
    1 if issues found
"""

import os
import json
import subprocess
import sys
from pathlib import Path

VOICE_DIRS = ["voice-start", "voice-stop", "voice-random"]
AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".flac", ".m4a"}

# Ideal for Discord: 48kHz Opus
IDEAL_SAMPLE_RATE = 48000
# Acceptable range (FFmpeg will resample, but might cause latency)
ACCEPTABLE_SAMPLE_RATE_MIN = 8000
ACCEPTABLE_SAMPLE_RATE_MAX = 96000


def get_audio_info(filepath: str) -> dict | None:
    """Use ffprobe to get audio file metadata."""
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v", "quiet",
                "-print_format", "json",
                "-show_format",
                "-show_streams",
                filepath,
            ],
            capture_output=True,
            timeout=5,
            text=True,
        )
        if result.returncode != 0:
            return None
        data = json.loads(result.stdout)
        
        # Extract audio stream info
        audio_stream = None
        for stream in data.get("streams", []):
            if stream.get("codec_type") == "audio":
                audio_stream = stream
                break
        
        if not audio_stream:
            return None
        
        return {
            "sample_rate": int(audio_stream.get("sample_rate", 0)),
            "channels": int(audio_stream.get("channels", 0)),
            "codec": audio_stream.get("codec_name", "unknown"),
            "bit_rate": int(audio_stream.get("bit_rate", 0)) if audio_stream.get("bit_rate") else None,
            "duration": float(data.get("format", {}).get("duration", 0)),
        }
    except Exception as e:
        print(f"Error probing {filepath}: {e}")
        return None


def validate_file(filepath: str) -> tuple[bool, str]:
    """Validate a single audio file. Returns (is_valid, message)."""
    if not os.path.isfile(filepath):
        return False, "File not found"
    
    info = get_audio_info(filepath)
    if not info:
        return False, "Could not read audio metadata (ffprobe failed)"
    
    issues = []
    
    # Check sample rate
    sr = info["sample_rate"]
    if sr == 0:
        issues.append("Sample rate unknown")
    elif sr < ACCEPTABLE_SAMPLE_RATE_MIN or sr > ACCEPTABLE_SAMPLE_RATE_MAX:
        issues.append(f"Sample rate {sr} Hz outside acceptable range ({ACCEPTABLE_SAMPLE_RATE_MIN}–{ACCEPTABLE_SAMPLE_RATE_MAX})")
    elif sr != IDEAL_SAMPLE_RATE:
        issues.append(f"Sample rate {sr} Hz (ideal: {IDEAL_SAMPLE_RATE} Hz, FFmpeg will resample)")
    
    # Check channels
    if info["channels"] == 0:
        issues.append("Channel count unknown")
    elif info["channels"] > 2:
        issues.append(f"Too many channels: {info['channels']} (1-2 recommended)")
    
    # Check codec
    if info["codec"] not in {"pcm_s16le", "pcm_s24le", "pcm_f32le", "flac", "aac", "mp3", "libopus"}:
        issues.append(f"Unusual codec: {info['codec']} (usually ok, but not ideal)")
    
    is_valid = len(issues) == 0
    message = "; ".join(issues) if issues else "OK"
    
    return is_valid, message


def main():
    print("=" * 80)
    print("Noctomoth Audio Validation")
    print("=" * 80)
    print()
    
    all_valid = True
    total_files = 0
    valid_files = 0
    
    for voice_dir in VOICE_DIRS:
        if not os.path.isdir(voice_dir):
            print(f"⚠️  Directory not found: {voice_dir}")
            continue
        
        files = sorted([
            os.path.join(voice_dir, f)
            for f in os.listdir(voice_dir)
            if os.path.splitext(f)[1].lower() in AUDIO_EXTENSIONS
        ])
        
        if not files:
            print(f"⚠️  {voice_dir}: No audio files found")
            continue
        
        print(f"📁 {voice_dir}/ ({len(files)} files)")
        print("-" * 80)
        
        dir_all_valid = True
        for filepath in files:
            total_files += 1
            is_valid, message = validate_file(filepath)
            
            if is_valid:
                valid_files += 1
                status = "✅"
            else:
                dir_all_valid = False
                all_valid = False
                status = "❌"
            
            filename = os.path.basename(filepath)
            print(f"  {status} {filename[:50]:<50} {message}")
        
        print()
    
    # Summary
    print("=" * 80)
    print("Summary")
    print("=" * 80)
    print(f"Total files: {total_files}")
    print(f"Valid files: {valid_files}")
    print(f"Issues: {total_files - valid_files}")
    print()
    
    if all_valid:
        print("✅ All audio files are compatible with Discord.py voice!")
    else:
        print("❌ Some files have issues. Discord.py will attempt to handle them with FFmpeg resampling,")
        print("   but this may introduce latency or quality loss. Consider resampling files to 48 kHz mono/stereo.")
        print()
        print("   To resample all files to 48 kHz, you can use:")
        print("   ffmpeg -i input.wav -acodec libopus -ar 48000 output.wav")
    
    print()
    
    return 0 if all_valid else 1


if __name__ == "__main__":
    sys.exit(main())
