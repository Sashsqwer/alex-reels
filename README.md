# alex-reels — сборка роликов под песню

Открытая «рисовалка» кадров: стили (`tools/codevideo/styles`), запись кадров (`rec.js`), склейка (`mix.py`, `encode.sh`),
подбор фона (`pixabay.py`), фон от нейросети (`aibg.py`). Запускается workflow `song-reel` (GitHub Actions) — для открытого
репозитория минуты бесплатные.

Секретов в коде нет. Ключи — только в Settings → Secrets and variables → Actions:
`SMM_BOT_TOKEN`, `OWNER_CHAT_ID`, `UNSPLASH_ACCESS_KEY`, `PIXABAY_API_KEY`, `PEXELS_API_KEY` (если есть), `GENAPI_KEY`.
Тексты песен в репозиторий не кладутся: песня приходит параметром запуска.
