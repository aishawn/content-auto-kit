"""Pipeline orchestration: manifest in, reviewed rows out.

Failure policy: a missing provider or missing footage aborts before anything is
written; a single failed image/copy call does not, because partial results are
still reviewable and re-runnable.
"""

from __future__ import annotations

from pathlib import Path

from pipelines import store
from pipelines.client_context import load_client_context
from pipelines.config import KitError, Settings, ensure_dirs, settings as load_settings
from pipelines.manifest import SkuManifest, load_manifest, missing_assets
from pipelines.providers import build_copy_provider, build_image_provider, resolve_mode
from pipelines.services.backend_media import BackendMediaClient, Voiceover
from pipelines.steps.copy import generate_copy_items
from pipelines.steps.scenes import generate_scene_items
from pipelines.steps.video_plan import plan_videos
from pipelines.steps.video_render import render_edl


def _csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip().lower() for part in value.split(",") if part.strip()]


def run_pipeline(
    manifest_path: str | Path,
    *,
    mode: str | None = None,
    skip: str | None = None,
    render_video: bool = False,
    voiceover: bool = False,
    s: Settings | None = None,
) -> dict:
    settings = s or load_settings()
    ensure_dirs(settings)
    store.init_db(settings)

    manifest: SkuManifest = load_manifest(manifest_path)
    skips = set(_csv(skip))

    missing = missing_assets(manifest)
    if missing:
        preview = "\n".join(f"  - {item}" for item in missing[:8])
        raise KitError(
            f"{len(missing)} asset(s) referenced by the manifest do not exist:\n{preview}\n"
            "Fix the manifest paths or drop the file into the example folder."
        )

    context = load_client_context(manifest.client)
    # Build providers before creating a run so a missing key fails cleanly.
    image_provider = None if "scenes" in skips else build_image_provider(settings, mode)
    copy_provider = None if "copy" in skips else build_copy_provider(settings, mode)

    resolved_mode = resolve_mode(settings, mode)
    run_id = store.create_run(
        settings, client=manifest.client, sku=manifest.sku,
        product=manifest.product.name, mode=resolved_mode,
    )

    items: list[store.ContentItem] = []
    warnings: list[str] = []
    stats: dict = {"mode": resolved_mode, "skipped": sorted(skips)}

    if image_provider is not None:
        try:
            scene_items = generate_scene_items(manifest, context, image_provider, settings, run_id)
            items.extend(scene_items)
            stats["images"] = len(scene_items)
        except KitError as exc:
            warnings.append(f"scenes failed: {exc}")
            stats["images"] = 0

    if copy_provider is not None:
        try:
            copy_items = generate_copy_items(manifest, context, copy_provider, settings, run_id)
            items.extend(copy_items)
            stats["copy"] = len(copy_items)
        except KitError as exc:
            warnings.append(f"copy failed: {exc}")
            stats["copy"] = 0

    video_stats = {"planned": 0, "rendered": 0}
    voice: Voiceover | None = None
    if voiceover and "video" not in skips:
        # Reuse: backend_media already owns TTS + subtitle timing. Asking it for
        # the voiceover first also means the voice pace drives the cut length,
        # instead of guessing a duration and hoping the audio fits.
        if not settings.has_backend_media:
            raise KitError(
                "--voiceover needs BACKEND_MEDIA_BASE_URL (the AdVidAI FastAPI service). "
                "Start it and set the env var, or drop the flag to use shot captions only."
            )
        if not manifest.voiceover_text:
            raise KitError("--voiceover needs 'voiceover_text' in the manifest (English, ~45 words for 18s).")
        try:
            voice = BackendMediaClient(settings.backend_media_base_url).tts(
                manifest.voiceover_text,
                voice=manifest.voiceover_voice or None,
                language=manifest.voiceover_language,
                out_dir=settings.assets_dir / manifest.client / manifest.sku / run_id / "audio",
            )
            if voice.duration > 0:
                manifest.target_video_seconds = voice.duration
            video_stats["voiceover"] = {
                "duration": round(voice.duration, 2),
                "voice": voice.voice,
                "provider": voice.provider,
            }
        except KitError as exc:
            warnings.append(f"voiceover failed, falling back to shot captions: {exc}")

    if "video" not in skips:
        try:
            edls = plan_videos(manifest, settings, run_id)
            video_stats["planned"] = len(edls)
            out_dir = settings.assets_dir / manifest.client / manifest.sku / run_id / "video"

            for edl in edls:
                media_path = out_dir / f"edl-v{edl.index}.json"
                note = "plan only"
                if render_video:
                    try:
                        rendered = render_edl(
                            edl,
                            output_path=out_dir / f"{manifest.sku}-v{edl.index}.mp4",
                            settings=settings,
                            voiceover=voice,
                        )
                        media_path = rendered
                        note = "rendered + voiceover" if (voice and voice.audio_path) else "rendered"
                        video_stats["rendered"] += 1
                    except KitError as exc:
                        warnings.append(f"video {edl.index} render failed: {exc}")

                items.append(
                    store.ContentItem(
                        client=manifest.client,
                        sku=manifest.sku,
                        product=manifest.product.name,
                        platform="shared",
                        kind=store.KIND_VIDEO,
                        title=f"{manifest.product.name} — video {edl.index}",
                        body=f"shots={len(edl.shots)} total={edl.total_seconds:g}s ({note})",
                        media_path=str(media_path),
                        source_asset="; ".join(dict.fromkeys(shot.asset_path for shot in edl.shots)),
                        provider="ffmpeg" if render_video else "edl",
                        model="ffmpeg" if render_video else "plan",
                        status=store.STATUS_DRAFT,
                        run_id=run_id,
                    )
                )
        except KitError as exc:
            warnings.append(f"video failed: {exc}")
            video_stats["planned"] = 0

    stats["video"] = video_stats
    stats["warnings"] = warnings
    inserted = store.insert_items(settings, items)
    store.set_ready_for_review(settings, run_id)
    store.finish_run(settings, run_id, "done" if inserted else "empty", stats)

    return {
        "run_id": run_id,
        "client": manifest.client,
        "sku": manifest.sku,
        "mode": resolved_mode,
        "inserted": inserted,
        "stats": stats,
        "warnings": warnings,
    }
