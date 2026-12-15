#!/bin/bash
# 🎛 Стили для живых превью Mini App «🎵 Ролик под песню» → <папка> (при выкладке: out/public/reel/st, локально: public/reel/st).
#   bash tools/codevideo/miniapp-build.sh public/reel/st
# Копирует стили (html, common.js, clips.js, mixfx.js — переходы 🧪 микса; three.min.js, opentype.min.js, plexmono-bold.js — 3D 🧊 Объёма), кладёт song.js превью (песню берёт у страницы — parent.REEL_SONG, 🎛 настройки — из #o=… в адресе),
# заглушку домашнего экрана для «Телефона» (личный home.png владельца на сайт НЕ кладём!) и лёгкие кадры клипов:
# 360×640, 15 к/с, номера через один (0001, 0003, …) — clips.js при CLIP_FPS=15 берёт только их. ~5 МБ, ~460 файлов.
# Постеры галереи — poster/<стиль>.jpg (270×480): node posters.js, если есть Playwright, иначе готовые из miniapp/posters (обновлять: node posters.js <папка> miniapp/posters).
# Клипы: берёт styles/clips/<id>.mp4, если есть, иначе качает с Mixkit (как song-reel.yml). Нужен ffmpeg.
set -euo pipefail
OUT="${1:?папка, куда собрать}"
mkdir -p "$OUT/assets" "$OUT/clips"
OUT=$(cd "$OUT" && pwd)
cd "$(dirname "$0")"
cp styles/*.html styles/common.js styles/clips.js styles/mixfx.js "$OUT/"
cp styles/three.min.js styles/opentype.min.js styles/plexmono-bold.js "$OUT/"   # 🧊 Объём (20): Three.js, opentype.js и шрифт — свои копии, без CDN
cp miniapp/home-stub.png "$OUT/assets/home.png"
cp tracks.js "$OUT/clips/tracks.js"
cat > "$OUT/song.js" <<'EOF'
// Превью в Mini App: песня — от страницы (public/reel/app.js), кадры клипов — лёгкие, 15 к/с.
try { if (parent !== window && parent.REEL_SONG) window.SONG = JSON.parse(JSON.stringify(parent.REEL_SONG)); } catch (e) {}
// 🧪 свой стиль — в песочнице (ust.php: CSP sandbox), страницу ему не видно — песня едет в адресе: #s={…}
try { if (!window.SONG) { const m = location.hash.match(/[#&]s=([^&]*)/); if (m) window.SONG = JSON.parse(decodeURIComponent(m[1])); } } catch (e) {}
// 🎛 настройки стиля — в адресе кадра: st/<стиль>.html#o={"fx":"fire","seed":123} (у каждого превью свои)
try { const m = location.hash.match(/[#&]o=([^&]*)/); if (m && window.SONG) window.SONG.opts = JSON.parse(decodeURIComponent(m[1])); } catch (e) {}
window.CLIP_FPS = 15;
// превью маленькое (~200 px) — canvas без лишней чёткости, иначе iPhone закрывает студию от нехватки памяти (common.js: U.DPR)
window.DPR_MAX = 1;
EOF
command -v ffmpeg >/dev/null || { echo "нет ffmpeg — кадры клипов не собраны"; exit 1; }
TMP=$(mktemp -d)
while read -r n c s d; do
  [ -n "$n" ] || continue
  src="styles/clips/$c.mp4"
  if [ ! -f "$src" ]; then src="$TMP/$c.mp4"; [ -f "$src" ] || curl -sfL -o "$src" "https://assets.mixkit.co/videos/$c/$c-720.mp4"; fi
  rm -rf "$OUT/clips/$n" "$TMP/f"; mkdir -p "$OUT/clips/$n" "$TMP/f"
  ffmpeg -nostdin -v error -y -ss "$s" -t "$d" -i "$src" -vf "fps=15,scale=360:640:force_original_aspect_ratio=increase,crop=360:640" -q:v 7 "$TMP/f/%04d.jpg"
  for f in "$TMP"/f/*.jpg; do k=$((10#$(basename "$f" .jpg))); mv "$f" "$OUT/clips/$n/$(printf %04d $((2 * k - 1))).jpg"; done
done < clips-shots.txt
rm -rf "$TMP"
# 🖼 постеры для галереи студии (живой iframe — только большое превью): снять заново, если есть Playwright, иначе — готовые из miniapp/posters
mkdir -p "$OUT/poster"
if node -e "require('playwright')" >/dev/null 2>&1 && node posters.js "$OUT" "$OUT/poster"; then :; else cp miniapp/posters/*.jpg "$OUT/poster/"; echo "постеры — готовые (miniapp/posters)"; fi
echo "стили для превью: $OUT ($(du -sh "$OUT" | cut -f1))"
