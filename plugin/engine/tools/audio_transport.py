"""Print the transport (Bluetooth, USB, HDMI, ...) of the Mac's default audio output device, or nothing if unknown.
Usage: python3 audio_transport.py            reads `system_profiler SPAudioDataType`
       python3 audio_transport.py <file>     reads sample text from a file (for tests)"""
import re, subprocess, sys


def default_output_transport(text):
    """The `Transport:` value of the device block marked `Default Output Device: Yes`, else ''."""
    blocks = re.split(r'\n(?=\s{8}\S[^\n]*:\s*\n)', text)
    for b in blocks:
        if re.search(r'^\s*Default Output Device:\s*Yes\s*$', b, re.M):
            m = re.search(r'^\s*Transport:\s*(.+?)\s*$', b, re.M)
            return m.group(1) if m else ''
    return ''


if __name__ == '__main__':
    try:
        if len(sys.argv) > 1:
            text = open(sys.argv[1]).read()
        else:
            text = subprocess.run(['system_profiler', 'SPAudioDataType'], capture_output=True, text=True, timeout=10).stdout
        print(default_output_transport(text))
    except Exception:
        print('')
