#!/bin/bash
# encode.sh <папка кадров 120 к/с> <выход.mp4> [60|30] — склейка чистовика (размытие = среднее 2 из 4 подкадров)
#   третий аргумент 60 — кадры сняты 60 к/с (WebGL-стиль): размытие — среднее 2 соседних подкадров, каждый 2-й
FPS="${3:-120}"; STEP=$((FPS / 30))
if [ "$FPS" = 30 ]; then   # 🧊 Blender: кадры уже со смазом движения — без смешивания соседних
  exec ffmpeg -v error -y -framerate 30 -i "$1/%05d.jpg" -c:v libx264 -preset slow -profile:v high -pix_fmt yuv420p -crf 14 -an -movflags +faststart "$2"
fi
ffmpeg -v error -y -framerate "$FPS" -i "$1/%05d.jpg" -filter_complex "[0:v]tmix=frames=2,framestep=$STEP,setpts=N/30/TB[v]" -map "[v]" -r 30 \
  -c:v libx264 -preset slow -profile:v high -pix_fmt yuv420p -crf 14 -an -movflags +faststart "$2"
