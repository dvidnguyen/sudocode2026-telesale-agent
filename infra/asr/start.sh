#!/bin/sh
set -eu
exec whisper-server -m /opt/whisper.bin -l "${ASR_LANGUAGE:-vi}" -bs 1 -bo 1 -sns --host 0.0.0.0 --port 8012
