---
name: product-motion-graphics
description: Create and review SmartTechnology product reels using layered local animation, shaped Sorani titles, verified specifications and original branding.
---

# Product motion graphics

Use workflow.json's motion_renderer with the existing photorealistic empty background, verified transparent product PNG and original logo. These layers move independently; a flattened image is not a product cut-out. This workflow uses installed FFmpeg and native macOS graphics, without video APIs, Remotion runtime or paid music/speech services. Use product-audio-selection for the normal music-scored preview; silent legacy previews remain available for compatibility.

Save a storyboard using the existing 15-second, three-scene contract: product identity, source-verified specifications, then «پەیوەندیمان پێوە بکەن». Keep model/SKU spellings and numeric capacities exact. Use a short subline rather than dense paragraphs. No prices, warranty or availability claims without the corresponding approved evidence/rules.

Run motion_renderer.command and motion_renderer.script with five arguments: BACKGROUND, PRODUCT_CUTOUT, ORIGINAL_LOGO, NEW_OUTPUT.mp4 and STORYBOARD.json, optionally followed by the licensed AUDIO_PLAN.json from product-audio-selection. The renderer supplies eased product arrival, gentle floating motion, rising/fading title layers, a decorative stage and a branded close. Never call these effects a 360-degree product view. A faithful orbit needs verified multi-angle images or an accurate licensed 3D model; do not invent unseen sides or ports.

After an actual successful render, run video_reviewer.command and video_reviewer.script with VIDEO.mp4 and a NEW_REVIEW_DIRECTORY. Use its six separately sampled frames and contact-sheet.jpg; do not assemble a multi-input FFmpeg extraction command yourself. The helper checks the MP4 format, records the video hash and extracts distinct 3/8/13-second settled frames plus arrival/transition frames. A duplicate-scene warning is a hold, not a passed review.

Open only the returned contact_sheet with native view_image in one call. This bounded 1080×1280 JPEG replaces multiple full-size PNG tool results in a single model request. Its top row shows 3/8/13 seconds left to right; bottom row shows 0.8/5.5/10.5 seconds. Do not open all individual full-size frames together. If finer detail needs a second look, inspect one returned JPEG separately after the first view completes. Never describe an image you have not actually seen.

Check that the full product remains visible, Sorani joins correctly, LTR numbers read correctly, titles do not clip and the original logo remains recognizable. Compare every scene's text against the saved storyboard and product evidence. Save visual-review.json beside review.json with the video_sha256, observations as a nonempty string array, checks as a named string map, model_review_status="completed_visual_inspection" (or "unavailable"), owner_approved=false and published=false. Write using a JSON serializer, not concatenated braces. Before reporting completion run video_reviewer.command and video_reviewer.script with `--check REVIEW_DIRECTORY`. It validates the report and actual video hash, preserves the approval hold, and normalizes accidental trailing closing braces/literal newline escapes. Other malformed content remains a failure. Metadata checks alone cannot pass the visual review. On a provider/image-view error, preserve the completed render and review assets, mark visual review unavailable, and do not render or publish again. Fix only a demonstrated composition/copy failure and use a new filename.

Report the real output path and any unverified aspect. Private media acceptance does not approve posting. Keep previews unapproved and publishing off until the owner reviews the result; no Metricool scheduling or posting during a video test.
