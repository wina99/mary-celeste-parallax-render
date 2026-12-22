# Kapal Hantu Mary Celeste — parallax cinematic 9:16

Video vertikal 720×1280, 30fps, gaya ilustrasi painterly golden-hour dengan
parallax 3 layer per scene (background blur lambat, plate utama, foreground
ombak/kabut/burung/debu cepat), VO Bahasa Indonesia, musik ambient buatan
sendiri, subtitle Indonesia 30px outline hitam.

## Render ulang

Lokal:

```bash
sudo apt-get install -y ffmpeg python3-pil python3-numpy fonts-dejavu-core
python3 render.py --out mary-celeste-parallax-720x1280.mp4 --cover cover-mary-celeste.jpg
```

Atau jalankan workflow **Render Mary Celeste parallax video** di GitHub
Actions; hasilnya diterbitkan sebagai release `video-<run_id>` berisi video
final, versi ringan, dan cover.

## Isi

- `script.json` — naskah VO per scene + label lokasi/tanggal
- `assets/` — 4 ilustrasi painterly orisinal (kapal, pelabuhan, kabin, sekoci)
- `audio/vo-*.wav` — VO Indonesia per scene (Piper TTS `id_ID-news_tts-medium`)
- `render.py` — renderer parallax + musik synth + subtitle (Pillow/numpy/ffmpeg)
- `caption.md` — caption siap salin + hashtag + komentar sematan

Fakta mengikuti catatan sejarah Mary Celeste (1872); teori uap alkohol
disampaikan sebagai teori. Mitos makanan hangat (fiksi Conan Doyle 1884)
sengaja tidak dipakai.
