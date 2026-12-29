#!/usr/bin/env bash
# Ставит всё для мини-завода: Blender как библиотеку Python, Pillow, numpy, запасной ffmpeg. 1-2 минуты.
# Браузер, видеокарта и ноутбук не нужны. В конце печатает, чем запускать.
set -e
V="${ZAVOD_VENV:-$HOME/.zavod-3d}"
if [ ! -x "$V/bin/python" ]; then
  command -v uv >/dev/null || python3 -m pip install -q uv 2>/dev/null || python3 -m pip install -q --break-system-packages uv
  UV=$(command -v uv || echo "python3 -m uv")
  $UV venv -q -p 3.13 "$V"
  VIRTUAL_ENV="$V" $UV pip install -q "bpy>=5.3,<5.4" "pillow>=11" "numpy>=2" imageio-ffmpeg
fi
"$V/bin/python" -c "import bpy; print('Blender', bpy.app.version_string, 'готов')" 2>/dev/null | tail -1
echo "запускать так: $V/bin/python"
