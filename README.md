# Astral Age — One Minute of Star Magic

[![make.fun · u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/giber76/astral-age-sprint-entry/rank.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/giber76/astral-age-sprint-entry/reward.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)

A 60-second vertical pilot for an 80s New Age space-magic fantasy series,
made entirely by code: procedural nebula skies, chrome geometry, glowing
sigils, a hooded traveller who opens the film and returns for the final shot,
and a synthesized ambient soundtrack (sine-based synth pads — no borrowed
music, footage, art, or characters).

## Files

- `video.mp4` — the pilot: 720x1280 vertical, 60 s, H.264 + AAC.
- `keyframes.jpg` — the sheet of 8 stills the judge sees, made from
  `video.mp4` with the kit's exact ffmpeg commands.
- `render.py` — the program that made the video. Run it and it renders all
  1,440 frames (Pillow + numpy), synthesizes the audio, and encodes the MP4
  with ffmpeg. It prints the video's path when done.
- `main.py` — the entrypoint make.fun runs (standard library only): it copies
  `keyframes.jpg` to `/output/entry.png` and prints that path.

## The film

Eight shots, 7.5 s each:

1. **The Arrival** — the hooded traveller under a glowing sigil; "ASTRAL AGE".
2. **Chrome Spires** — chrome pyramids over a retro synthwave grid.
3. **The Nebula Sea** — a ringed planet; the traveller small on a ridge.
4. **The Sigil Wakens** — the sigil flares as the traveller raises the staff.
5. **Crystal City** — aurora bands over crystal spires.
6. **The Star-Being** — a radiant orb entity meets the traveller.
7. **The Gate** — a portal of light; the traveller steps through.
8. **Remembered** — the traveller back under the nebula; "ASTRAL AGE — The
   Pilot · Coming Soon".

## Build

```sh
python3 render.py   # writes video.mp4 (needs ffmpeg, Pillow, numpy)
```

Then the sheet, exactly as the kit prescribes:

```sh
D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 video.mp4)
for i in 0 1 2 3 4 5 6 7; do
  T=$(awk -v i=$i -v d="$D" 'BEGIN { printf "%.3f", (i + 0.5) * d / 8 }')
  ffmpeg -v error -y -ss "$T" -i video.mp4 -frames:v 1 \
    -vf "scale=248:441:force_original_aspect_ratio=decrease,pad=248:441:(ow-iw)/2:(oh-ih)/2:black" still-$i.png
done
ffmpeg -v error -y -i still-%d.png -vf "tile=4x2:padding=4:color=black" -frames:v 1 -q:v 3 keyframes.jpg
```

## License

MIT — see `LICENSE`.
