# Prompt rules digest (for automatic pipelines such as shorts-pilot)

This file is read at run time by other projects that write prompts for this studio (shorts-pilot injects it into its script-writing prompt).
It is the compact, always-current version of image-prompts.md, video.md and prompt-recipes.md.
**When a training session changes a recipe, update this digest in the same commit** (training-method.md step 6).
Last updated: 2026-12-31.

## Image prompts (Z-Image-Turbo, field `visual`)
- Never write what you do not want. "no text", "no letters", "no logo", "no watermark" make text MORE likely. Just leave out anything that invites text (signs, books, screens, labels).
- Describe the looks: shape, colour, material, on the subject ("an orange tabby with a white chest, white paws and green eyes"), not just a name.
- Control the layout with position and size ("the head fills the upper half of the frame", "the cat fills the lower half"), not only "close-up" or "low angle".
- Two subjects: write them separately with positions ("a cat on the left, a separate dog in the upper right"). "A and B together" fuses them.
- Write visible style features, not style names. No camera-gear words ("shot on a full-frame camera" draws a camera); write "50mm lens look, shallow depth of field".
- Freeze the subject in the middle of the action the clip will continue, state the pose of every part that will move, and name ONE light source and its direction.
- **Photoreal shots that will be animated must start crisp and true-to-life.** Use the prefix "photorealistic cinematic photograph, true-to-life colors, subtle film grain", end with "sharp focus on <subject>", and keep normal contrast. Do NOT use hazy, soft, low-contrast or "rich color" looks such as "cinematic soft lighting", "dreamy" or "soft haze". The video model redraws them crisp and high-contrast within 6 frames, and the light and colour then no longer match the start image. color_lock fixes brightness and saturation but not this look change. (Tested 2026-12-17 on shorts-pilot whiskers b00.)
- Animals: the species' own features; mouth closed must be written as "mouth closed".

## Motion prompts (FastWan 5B image-to-video, field `motion_prompt`)
Order: subject → one specific action → what stays fixed → camera/light/colour lock.
- Continue exactly the moment shown in the image. Never contradict the pose in the image (upright tail in the image, so never "tail swaying low"). An action that has not started in the image cannot be done (the cat opens its mouth instead).
- One action per shot, small amplitude, moving parts follow the body naturally ("swaying gently like a soft rope").
- Say what stays fixed. This is the biggest quality lever:
  - the pose or facing ("stays in side profile facing right");
  - action in place ("gently bobs up and down in place", not "swims across");
  - looks unchanged ("its eyes, face, stripes and white paws stay the same").
- Faces of animals: "its mouth stays closed" unless the beat is about meowing or yawning.
- Always end with: "Fixed camera, <the light source> stays soft and steady, colors remain stable."
- Don't write camera moves (pans are ignored; arcs and crane-ups barely move and end in a ghosted double image), scene changes, new characters, text, "in slow motion", "purr", "sound waves". Speed words are ignored; slow it down in post (1.5x).
- Hand stroking an animal: the hand already rests on the body in the image, then one short smooth stroke with fur-contact detail.
- Animals: walk across the frame or take only a few steps; walking straight at the camera fills the frame and goes soft.
- A lone floating object gets a hand or drips added: end with "It floats alone in empty dark space and nothing else enters the frame."
- Fog, shooting stars, holographic or X-ray overlays and see-through animals are erased within 1–3 s: set `"i2v": false` for that shot (slow push on the still) and add fog or meteors in post.
- Whole worlds and scenes no AI model can hold steady (temples, fantasy landscapes, many small moving things): build them with code in Blender (`tools/3d/world_temple_dusk.py`, see blender.md "程式生成整個世界").
- Machines and "how it works" shots: show the mechanism actually working, one cause and effect at a time, with the label on the part that is moving. A pretty exploded view without the working motion was judged incomplete (user, 2026-12-19).
- High-speed chase, first-person rides, dives and jumps (bikes, cars, skis, flight): do not ask FastWan for them. Build them in Blender (blender.md "高速追車短片", `tools/3d/ridge_chase/`). Speed comes from a low wide camera, grass, rocks or posts passing right beside the lens, a sharp subject over a motion-blurred background, and switching between real speed and slow motion. The user compared both finished versions and chose the plain 3D one over the AI-realism pass (2026-12-31), so do not add that pass by default. Borrow the technique, not the same bike film.
- "Built layer by layer" explainers (flat colour → materials → reflection → motion → mist → light → lens): build them in Blender (blender.md "一層一層加上去的風景短片", `tools/3d/dawn_lake/`). Open on the finished shot, wipe to flat colour, then add exactly one thing per sentence with the camera and objects perfectly aligned, and end on two or three new camera angles. The user judged this one better than the reference it was based on (2027-01-01). Borrow the technique with a new place and subject, not the same lake.
- Living details the user praised, use them when the scene allows: butterflies, white smoke, fireflies, rain with puddle reflections, lightning, waves; every sound effect lands on the frame of its action.
- Big actions (fights, flips, a face being hit) deform in FastWan: do them in Blender instead (`tools/3d/fight/run.sh` with CC0 VRoid characters, see video.md §6); in FastWan keep motion small.
- Stylised 3D cartoon faces that talk or blink: never FastWan (it swaps the face). Use `tools/video/talkface/` (video.md §3g).
- Paper-like stylised art (watercolour, gouache) gets redrawn as cartoon by FastWan: use code animation instead. 3D clay or toy looks work.

## Background music (ACE-Step `tags`)
- Calm and steady: lo-fi, downtempo, ambient or folk. Always end with: "steady even groove, consistent volume, smooth mellow mix, no breakdown, instrumental".
- Never write: building up, epic, trailer, heavy drums, taiko, driving percussion, rising tension, cinematic build-up. They cause gaps and sudden drum jumps (user complaint, 2026-12-19). `tools/audio/music_qc.py` rejects takes that jump.

## Post rules (the pipeline must apply them)
- Run `tools/video/color_lock.py in out --ref start.png` on every clip before judging or using it. The raw clip's first ~6 frames jump in contrast and saturation.
- Judge drift with `tools/video/i2v_drift.py` after the colour lock. Raw numbers look much worse than the clip really is.
- Cut warm-up frames and keep the best 2–3 s per shot.
