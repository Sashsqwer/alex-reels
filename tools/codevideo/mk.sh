#!/bin/bash
# mk.sh <scene.html> <имя> <секунды> [draft]
#   чистовик: 120 к/с, 1080×1920, размытие в движении (2 из 4 подкадров) — как сейчас
#   draft:    30 к/с, 540×960, без размытия — превью за ~30–40 с, чтобы одобрить до чистовика
cd "$(dirname "$0")"; D=$PWD; N=$2; T=$3
if [ "$4" = "draft" ]; then
  SCENE=$1 FR=fr_$N T=$T DSF=0.75 node rec.js $D 30 || exit 1
  ffmpeg -v error -y -framerate 30 -i fr_$N/%05d.jpg -c:v libx264 -preset veryfast -pix_fmt yuv420p -crf 26 -an -movflags +faststart "$N-черновик.mp4"
else
  SCENE=$1 FR=fr_$N T=$T node rec.js $D 120 || exit 1
  bash encode.sh fr_$N "$N-БЕЗ-ЗВУКА.mp4"
fi
echo done $N
