import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from audio_transport import default_output_transport

SAMPLE = """Audio:

    Devices:

        LG ULTRAGEAR:

          Output Channels: 2
          Transport: HDMI
          Output Source: Default

        DJI MIC MINI:

          Default Input Device: Yes
          Transport: USB
          Input Source: Default

        Reno's AirPods:

          Default Output Device: Yes
          Output Channels: 2
          Transport: Bluetooth
          Output Source: Default
"""


def test_bluetooth_default_output():
    assert default_output_transport(SAMPLE) == 'Bluetooth'


def test_other_default_output_is_not_bluetooth():
    assert default_output_transport(SAMPLE.replace('Default Output Device: Yes', 'Output Source: x')
                                    .replace('Transport: HDMI', 'Transport: HDMI\n          Default Output Device: Yes')) == 'HDMI'


def test_no_default_output_or_empty_text():
    assert default_output_transport('') == ''
    assert default_output_transport(SAMPLE.replace('Default Output Device: Yes', 'x: No')) == ''
