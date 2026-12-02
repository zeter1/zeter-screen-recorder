"""Extracted implementation; public mixin facade keeps the existing signature."""
from datetime import datetime
import json
import os
import tempfile
from pathlib import Path
from .shared import APP_BUILD, APP_TITLE, DIAGNOSTIC_SCHEMA


def write_post_diagnostic_text(path, text):
    # Stage in the same directory; do not recreate a removed session directory.
    # An fsync or replace failure must leave the previous report intact.
    path = Path(path)
    staging = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                         dir=path.parent, prefix=".post-diagnostic-",
                                         suffix=".tmp", delete=False) as file:
            staging = Path(file.name)
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(staging, path)
        staging = None
    finally:
        if staging is not None:
            try:
                staging.unlink(missing_ok=True)
            except OSError:
                # A failed staging-file cleanup must not replace the original write error.
                pass


def _write_completed_post_diagnostics(self, context, frame_content_analysis):
    progress_summary = context.get("progress_summary") or {}
    performance_summary = context.get("performance_summary") or {}
    timing_summary = context.get("timing_summary") or {}
    clock_alignment = context.get("clock_alignment") or {}
    evidence = self._automatic_evidence_from_log_files(
        frame_content_analysis,
        context.get("progress_path"),
        context.get("performance_path"),
    )
    automatic_verdict = self.build_automatic_smoothness_verdict(
        timing_summary,
        frame_content_analysis,
        progress_summary,
        performance_summary,
        clock_alignment=clock_alignment,
        candidate_evidence=evidence,
    )

    cadence = (frame_content_analysis or {}).get("moving_content_cadence_analysis") or {}
    visual_coverage = self.summarize_visual_diagnostic_coverage(frame_content_analysis)
    frame_brief = {
        "status": (frame_content_analysis or {}).get("status"),
        "analyzed_frame_count": (frame_content_analysis or {}).get("analyzed_frame_count"),
        "error": (frame_content_analysis or {}).get("error"),
        "returncode": (frame_content_analysis or {}).get("returncode"),
        "cleanup_pending": (frame_content_analysis or {}).get("cleanup_pending"),
        "analysis_was_truncated": (frame_content_analysis or {}).get("analysis_was_truncated"),
        "exact_duplicate_like_percent": (frame_content_analysis or {}).get("exact_duplicate_like_percent"),
        "near_duplicate_like_percent": (frame_content_analysis or {}).get("near_duplicate_like_percent"),
        "candidate_count": len(list((frame_content_analysis or {}).get("suspected_freeze_candidates") or [])),
        "moving_content_cadence": {
            "status": cadence.get("status"),
            "moving_window_count": cadence.get("moving_window_count"),
            "low_cadence_window_count": cadence.get("low_cadence_window_count"),
            "strong_continuous_low_cadence_window_count": cadence.get("strong_continuous_low_cadence_window_count"),
            "bursty_or_stepwise_low_cadence_window_count": cadence.get("bursty_or_stepwise_low_cadence_window_count"),
            "diagnostic_severity": cadence.get("diagnostic_severity"),
            "diagnostic_coverage": visual_coverage,
            "rule": cadence.get("rule"),
            "lowest_cadence_moving_windows": list(cadence.get("lowest_cadence_moving_windows") or [])[:10],
        },
    }
    report = {
        "schema": DIAGNOSTIC_SCHEMA,
        "app_build": APP_BUILD,
        "status": ("post_visual_analysis_completed" if frame_brief["status"] == "ok" else
                   "post_visual_analysis_cancelled" if frame_brief["status"] == "cancelled" else
                   "post_visual_analysis_failed"),
        "generated_at": datetime.now().isoformat(timespec="milliseconds"),
        "session": {
            "recording_session_id": context.get("recording_session_id"),
            "output_path": context.get("output_path"),
            "capture_backend": context.get("capture_backend"),
            "requested_fps": context.get("requested_fps"),
            "effective_fps": context.get("effective_fps"),
            "monitor_refresh_hz": context.get("monitor_refresh_hz"),
            "recorded_media_seconds": context.get("recorded_media_seconds"),
            "recorded_wall_seconds": context.get("recorded_wall_seconds"),
        },
        "automatic_smoothness_verdict": automatic_verdict,
        "diagnostic_coverage": automatic_verdict.get("diagnostic_coverage"),
        "timing": self._compact_timing_summary(timing_summary),
        "clock_alignment": {
            "status": clock_alignment.get("status"),
            "aggregate": clock_alignment.get("aggregate"),
        },
        "ffmpeg_progress": self._compact_progress_summary(progress_summary),
        "performance": self._compact_performance_summary(performance_summary),
        "system_audio_sync": context.get("audio_sync") or {"status": "not_used"},
        "visual_frame_content": frame_brief,
        "candidate_evidence_nearby": evidence[:12],
        "raw_log_files": {
            "progress": context.get("progress_path"),
            "performance": context.get("performance_path"),
            "frame_content": context.get("frame_content_path"),
            "candidates": context.get("auto_stutter_path"),
            "clock_alignment": context.get("clock_alignment_path"),
            "timing_detail": context.get("timing_detail_path"),
            "audio_sync": context.get("audio_sync_path"),
            "source_manifest": context.get("source_manifest_path"),
        },
        "ai_rules": [
            "Не считать статичную сцену техническим рывком без движения и корреляции.",
            "Low cadence понижает статус только при непрерывном движении и технической корреляции.",
            "Сопоставлять кандидаты с 07/08 и техническими счетчиками до вывода о причине.",
            "Если visual_motion_test.status недостаточен, плавность по содержимому NOT VERIFIED.",
            "Устойчивую CPU-перегрузку связывать с bounded top-process snapshots, а не только с одним peak.",
        ],
    }
    write_errors = list((frame_content_analysis or {}).get("report_write_errors") or [])
    try:
        if context.get("auto_stutter_path"):
            write_post_diagnostic_text(context["auto_stutter_path"],
                json.dumps({
                    "status": (frame_content_analysis or {}).get("status"),
                    "automatic_verdict": automatic_verdict,
                    "analysis": (frame_content_analysis or {}).get("automatic_motion_qualified_analysis"),
                    "moving_content_cadence_summary": frame_brief["moving_content_cadence"],
                    "candidates": list((frame_content_analysis or {}).get("suspected_freeze_candidates") or [])[:50],
                    "evidence_near_candidates": evidence[:20],
                    "important_limitation": (frame_content_analysis or {}).get("important_limitation"),
                }, ensure_ascii=False, indent=2),
            )
    except Exception as exc:
        write_errors.append({"target": "auto_stutter_path", "error": repr(exc)})
    try:
        summary_path = context.get("summary_path")
        if summary_path:
            compact_summary = {
                "recording_session_id": context.get("recording_session_id"),
                "app_build": APP_BUILD,
                "outcome": context.get("outcome"),
                "output_path": context.get("output_path"),
                "requested_fps": context.get("requested_fps"),
                "target_fps": context.get("effective_fps"),
                "automatic_status": automatic_verdict.get("status"),
                "visual_motion_test_status": visual_coverage.get("status"),
                "system_cpu_pressure_status": (
                    ((automatic_verdict.get("diagnostic_coverage") or {}).get("system_cpu_pressure") or {}).get("status")
                ),
                "timing_status": ((timing_summary.get("timing_health") or {}).get("status")),
                "clock_alignment_status": clock_alignment.get("status"),
                "ffmpeg_dup": progress_summary.get("total_dup_frames_across_segments"),
                "ffmpeg_drop": progress_summary.get("total_drop_frames_across_segments"),
                "progress_stalls": progress_summary.get("possible_progress_stalls_count"),
                "steady_speed_median": progress_summary.get("steady_speed_median_after_3s"),
                "visual_candidate_count": frame_brief.get("candidate_count"),
                "low_cadence_window_count": frame_brief["moving_content_cadence"].get("low_cadence_window_count"),
                "strong_continuous_low_cadence_window_count": frame_brief["moving_content_cadence"].get("strong_continuous_low_cadence_window_count"),
                "bursty_or_stepwise_low_cadence_window_count": frame_brief["moving_content_cadence"].get("bursty_or_stepwise_low_cadence_window_count"),
                "system_audio_sync_status": (context.get("audio_sync") or {}).get("status"),
                "source_manifest": context.get("source_manifest_path"),
            }
            text = (
                f"AI-ДИАГНОСТИКА {APP_TITLE} — КОРОТКАЯ КАРТА СЕССИИ\n\n"
                "Порядок чтения: 04 ошибки → 01 timeline → 05 окружение; для видео 06/13 → 07/08 → 09/10.\n"
                + json.dumps(compact_summary, ensure_ascii=False, indent=2)
                + "\n\nДля ChatGPT: отделяй факты от гипотез; не считай статичный контент рывком; "
                  "предлагай минимальную правку и способ проверки.\n"
            )
            write_post_diagnostic_text(summary_path, text)
    except Exception as exc:
        write_errors.append({"target": "summary_path", "error": repr(exc)})
    # Publish the primary report last so failures of related reports are visible.
    if write_errors:
        report["status"] = "post_visual_analysis_failed"
        report["report_write_errors"] = write_errors
    try:
        if context.get("ai_report_path"):
            write_post_diagnostic_text(context["ai_report_path"], json.dumps(report, ensure_ascii=False, indent=2))
    except Exception as exc:
        write_errors.append({"target": "ai_report_path", "error": repr(exc)})
        report["status"] = "post_visual_analysis_failed"
        report["report_write_errors"] = write_errors
    return report


def write_ai_smoothness_report(

    self,
    timing_summary=None,
    frame_content_analysis=None,
    outcome=None,
    error_text=None,
):
    """Пишет единый JSON, рассчитанный на прямой разбор ChatGPT 5.6 SOL."""
    try:
        if not self.session_ai_smoothness_path:
            return None
        progress_summary = self.summarize_ffmpeg_progress()
        performance_summary = self.summarize_performance_samples()
        timing_summary = timing_summary or self.last_video_timing_summary
        frame_content_analysis = frame_content_analysis or self.last_frame_content_analysis
        first_frame_delay = None
        try:
            if self.recording_first_frame_perf is not None and self.recording_start_requested_perf is not None:
                first_frame_delay = float(self.recording_first_frame_perf) - float(self.recording_start_requested_perf)
        except Exception:
            pass
        clock_alignment = self.summarize_capture_clock_alignment()
        automatic_evidence = self._automatic_evidence_around_candidates(frame_content_analysis)
        automatic_verdict = self.build_automatic_smoothness_verdict(
            timing_summary,
            frame_content_analysis,
            progress_summary,
            performance_summary,
            clock_alignment=clock_alignment,
            candidate_evidence=automatic_evidence,
        )
        report = {
            "schema": DIAGNOSTIC_SCHEMA,
            "schema_purpose": (
                "Автоматически сопоставить тайминг, содержимое готовых кадров, "
                "FFmpeg progress и нагрузку системы без ручной кнопки метки."
            ),
            "ai_target": "ChatGPT 5.6 Thinking / SOL",
            "app_build": APP_BUILD,
            "video_timing_strategy": {
                "ddagrab": (
                    "poll at up to 2x output FPS + arrival-wallclock setpts + "
                    "single fps filter + finite offline stop-frame on proven access loss + "
                    "fps_mode=passthrough"
                ),
                "gdigrab": "single fps filter using source PTS + settb + setpts=PTS-STARTPTS + fps_mode=passthrough",
                "goal": "preserve real wall-clock duration while producing one monotonic CFR timeline",
                "forbidden_regression": "setpts=N*ticks without a preceding source-clock fps normalizer",
            },
            "generated_at": datetime.now().isoformat(timespec="milliseconds"),
            "outcome": outcome,
            "error_text": error_text,
            "analysis_rules_for_ai": [
                "Не считать ровные PTS доказательством плавного изображения.",
                "Отделять стартовую задержку от потери кадров в середине записи.",
                "Не считать статичный интервал техническим рывком без совпадения с progress/PTS/dup/drop/нагрузкой или без просмотра файла.",
                "Сопоставлять все аномалии по video_time/perf_counter/wall_time.",
                "Считать устойчивый абсолютный дрейф media_to_wall более 1.5% проблемой временной шкалы, даже при ровных PTS.",
                "Для каждой причины указывать доказательства, контраргументы и уверенность в процентах.",
            ],
            "session": {
                "recording_session_id": self.recording_session_id,
                "capture_backend": self.recording_capture_backend,
                "requested_fps": self.recording_requested_fps,
                "effective_fps": self.recording_effective_fps,
                "monitor_refresh_hz": self.recording_refresh_hz,
                "ddagrab_poll_fps": self.recording_ddagrab_poll_fps,
                "capture_region": self.capture_region,
                "ffmpeg_pid": self.recording_ffmpeg_pid,
                "ffmpeg_command": self.recording_ffmpeg_command,
                "record_button_to_first_frame_seconds": round(first_frame_delay, 6)
                if first_frame_delay is not None else None,
                "active_media_seconds_counter": self.recorded_seconds,
                "active_capture_wall_seconds_counter": self.recorded_wall_seconds,
                "output_path": str(self.output_path) if self.output_path else None,
                "settings": self.recording_settings_snapshot or {},
                "runtime": self.collect_basic_runtime_info(),
            },
            "timing_and_container_analysis": timing_summary,
            "visual_frame_content_analysis": frame_content_analysis,
            "ffmpeg_progress_summary": progress_summary,
            "system_performance_summary": performance_summary,
            "system_audio_sync": self.summarize_python_loopback_audio_sync(),
            "ffmpeg_progress_clock_alignment": clock_alignment,
            "timing_strategy_validation": {
                "expected_media_to_wall_ratio": 1.0,
                "acceptable_absolute_drift_percent": 1.5,
                "status": clock_alignment.get("status"),
                "actual_media_to_wall_ratio": (clock_alignment.get("aggregate") or {}).get("media_to_wall_ratio"),
                "actual_timeline_lag_vs_wall_percent": (clock_alignment.get("aggregate") or {}).get("timeline_lag_vs_wall_percent"),
                "passes_source_clock_preservation_check": clock_alignment.get("status") == "clocks_aligned",
            },
            "automatic_smoothness_verdict": automatic_verdict,
            "automatic_stutter_candidate_evidence": automatic_evidence,
            "raw_log_files": {
                "ffmpeg_progress_jsonl": str(self.session_ffmpeg_progress_path),
                "system_performance_jsonl": str(self.session_performance_path),
                "automatic_stutter_candidates_json": str(self.session_auto_stutter_path),
                "frame_content_json": str(self.session_frame_content_path),
                "source_manifest": str(getattr(self, "session_source_manifest_path", None)),
                "source_code_snapshot_on_error": str(self.session_source_snapshot_path),
                "ready_ai_prompt": str(self.session_ai_prompt_path),
                "clock_alignment_json": str(self.session_clock_alignment_path),
                "ffmpeg_command_and_stderr": str(self.session_ffmpeg_path),
                "recording_text_log": str(self.current_log_path),
                "coreaudio_sync_json": str(getattr(self, "session_audio_sync_path", None)),
            },
            "known_limits": [
                "Даже motion-qualified кандидат не является абсолютным доказательством: приложение или видео могли законно остановить движение.",
                "nvidia-smi is sampled only every 15 seconds to avoid adding recording load.",
                "If psutil is unavailable, CPU/process/disk metrics are less detailed.",
                "Player/display judder can exist even when the encoded file cadence is correct; compare in multiple players.",
                "CoreAudio recovery считается проверенным только когда recovery_path_exercised=true в файле 15.",
            ],
        }
        self.last_ai_smoothness_report = report
        self.session_ai_smoothness_path.write_text(
            json.dumps(self._safe_log_value(report, max_text=50000), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        if self.session_clock_alignment_path:
            self.session_clock_alignment_path.write_text(
                json.dumps(clock_alignment, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        if self.session_auto_stutter_path:
            self.session_auto_stutter_path.write_text(
                json.dumps({
                    "status": "ok",
                    "automatic_verdict": automatic_verdict,
                    "analysis": (frame_content_analysis or {}).get(
                        "automatic_motion_qualified_analysis"
                    ),
                    "moving_content_cadence_analysis": (
                        frame_content_analysis or {}
                    ).get("moving_content_cadence_analysis"),
                    "candidates": (frame_content_analysis or {}).get(
                        "suspected_freeze_candidates"
                    ) or [],
                    "evidence_near_candidates": automatic_evidence,
                    "important_limitation": (frame_content_analysis or {}).get(
                        "important_limitation"
                    ),
                }, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        self.problem_log_event("ai_smoothness_report_written", {
            "path": self.session_ai_smoothness_path,
            "outcome": outcome,
            "automatic_candidate_count": len(
                list((frame_content_analysis or {}).get("suspected_freeze_candidates") or [])
            ),
            "progress_sample_count": progress_summary.get("sample_count"),
            "performance_sample_count": performance_summary.get("sample_count"),
            "clock_alignment_status": clock_alignment.get("status"),
        })
        return report
    except Exception as exc:
        self.log_exception("write_ai_smoothness_report", exc)
        return None


def write_ai_problem_summary(self, outcome=None, error_text=None):
    """Пишет короткую AI-карту сессии без копирования больших отчётов."""
    try:
        path = getattr(self, "session_summary_path", None)
        if not path:
            return

        output = getattr(self, "output_path", None)
        output_exists = bool(output and Path(output).exists())
        try:
            output_size = Path(output).stat().st_size if output_exists else None
        except Exception:
            output_size = None

        timing = getattr(self, "last_video_timing_summary", None) or {}
        clock_alignment = self.summarize_capture_clock_alignment() or {}
        progress = self.summarize_ffmpeg_progress() or {}
        performance = self.summarize_performance_samples() or {}
        frame_content = getattr(self, "last_frame_content_analysis", None) or {}
        ai_report = getattr(self, "last_ai_smoothness_report", None) or {}
        verdict = ai_report.get("automatic_smoothness_verdict") or {}

        # Считаем реальные записи из 04, а не повторяем весь файл в сводке.
        error_sections = 0
        try:
            error_path = getattr(self, "session_errors_path", None)
            if error_path and Path(error_path).exists():
                error_text_file = Path(error_path).read_text(encoding="utf-8", errors="ignore")
                error_sections = error_text_file.count("context=")
        except Exception:
            error_sections = 0

        # Последние ключевые события дают нейросети быстрый timeline без копии 01.
        recent_events = []
        try:
            events_path = getattr(self, "session_events_path", None)
            if events_path and Path(events_path).exists():
                lines = Path(events_path).read_text(encoding="utf-8", errors="ignore").splitlines()[-80:]
                important_tokens = (
                    "record", "ffmpeg", "save", "stop", "error", "exception", "hotkey",
                    "screenshot", "audio", "timing", "final", "process", "startup",
                )
                for line in lines:
                    try:
                        item = json.loads(line)
                    except Exception:
                        continue
                    event = str(item.get("event") or "")
                    level = str(item.get("level") or "INFO").upper()
                    if level in {"WARN", "ERROR", "CRITICAL"} or any(token in event.lower() for token in important_tokens):
                        recent_events.append({
                            "time": item.get("time"),
                            "level": level,
                            "event": event,
                        })
                recent_events = recent_events[-16:]
        except Exception:
            recent_events = []

        def stat_max(key):
            try:
                return self._summary_stat_max(performance, key)
            except Exception:
                return None

        candidate_count = len(list(frame_content.get("suspected_freeze_candidates") or []))
        low_cadence_count = int(
            ((frame_content.get("moving_content_cadence_analysis") or {}).get("low_cadence_window_count")) or 0
        )
        strong_low_cadence_count = int(
            ((frame_content.get("moving_content_cadence_analysis") or {}).get(
                "strong_continuous_low_cadence_window_count"
            )) or 0
        )
        bursty_low_cadence_count = int(
            ((frame_content.get("moving_content_cadence_analysis") or {}).get(
                "bursty_or_stepwise_low_cadence_window_count"
            )) or 0
        )
        try:
            audio_sync = self.summarize_python_loopback_audio_sync()
        except Exception:
            audio_sync = {"status": "unavailable"}
        snapshot_exists = bool(
            getattr(self, "session_source_snapshot_path", None)
            and Path(self.session_source_snapshot_path).exists()
        )

        summary = {
            "session": {
                "recording_session_id": getattr(self, "recording_session_id", None),
                "updated_at": datetime.now().isoformat(timespec="seconds"),
                "outcome": outcome or "pending",
                "error_text": error_text or "",
                "app_build": APP_BUILD,
                "diagnostic_schema": DIAGNOSTIC_SCHEMA,
                "capture_backend": getattr(self, "recording_capture_backend", None),
                "requested_fps": getattr(self, "recording_requested_fps", None),
                "target_fps": getattr(self, "recording_effective_fps", None),
                "monitor_refresh_hz": getattr(self, "recording_refresh_hz", None),
            },
            "result": {
                "output_path": str(output) if output else None,
                "output_exists": output_exists,
                "output_size_bytes": output_size,
                "recorded_media_seconds": getattr(self, "recorded_seconds", None),
                "recorded_wall_seconds": getattr(self, "recorded_wall_seconds", None),
            },
            "health": {
                "error_or_warning_sections_in_04": error_sections,
                "automatic_status": verdict.get("status") or ai_report.get("outcome"),
                "timing_status": (timing.get("timing_health") or {}).get("status"),
                "clock_alignment_status": clock_alignment.get("status"),
                "effective_fps": timing.get("reported_avg_frame_rate"),
                "ffmpeg_dup": progress.get("total_dup_frames_across_segments"),
                "ffmpeg_drop": progress.get("total_drop_frames_across_segments"),
                "progress_stalls": progress.get("possible_progress_stalls_count"),
                "steady_speed_median": progress.get("steady_speed_median_after_3s"),
                "cpu_max_percent": stat_max("system_cpu_percent"),
                "ram_max_percent": stat_max("memory_percent"),
                "gpu_max_percent": stat_max("nvidia_gpu_util_percent"),
                "nvenc_max_percent": stat_max("nvidia_encoder_util_percent"),
                "visual_freeze_candidate_count": candidate_count,
                "low_cadence_window_count": low_cadence_count,
                "strong_continuous_low_cadence_window_count": strong_low_cadence_count,
                "bursty_or_stepwise_low_cadence_window_count": bursty_low_cadence_count,
                "post_visual_analysis_status": frame_content.get("status") or "pending",
                "system_audio_sync_status": audio_sync.get("status"),
                "system_audio_corrected_segment_count": audio_sync.get("corrected_segment_count"),
                "coreaudio_endpoint_invalidation_observed": audio_sync.get("endpoint_invalidation_observed"),
                "coreaudio_recovery_path_exercised": audio_sync.get("recovery_path_exercised"),
            },
            "system_audio_sync": audio_sync,
            "important_recent_events": recent_events,
            "source_version": {
                "manifest": str(getattr(self, "session_source_manifest_path", None) or ""),
                "full_snapshot_created_because_of_error": snapshot_exists,
                "error_snapshot": str(getattr(self, "session_source_snapshot_path", None) or "") if snapshot_exists else None,
            },
        }

        text = (
            f"AI-ДИАГНОСТИКА {APP_TITLE} — КОРОТКАЯ КАРТА СЕССИИ\n\n"
            "Эта сводка специально маленькая. Не ищи здесь все подробности: она показывает, куда смотреть.\n"
            "Порядок: 04 ошибки → 01 timeline → 05 окружение. Для видео: 06/13 → 07/08 → 09/10; для системного звука: 15.\n"
            "11_версия_исходников.json содержит SHA-256 файлов; полный код в 11_*_только_при_ошибке.py появляется только при ERROR.\n\n"
            + json.dumps(summary, ensure_ascii=False, indent=2)
            + "\n\nПРАВИЛА ДЛЯ CHATGPT:\n"
            "- Отделяй подтверждённый факт от гипотезы и указывай уверенность.\n"
            "- Не считай статичный экран рывком без движения/технического совпадения.\n"
            "- low cadence без непрерывного движения и технической корреляции является наблюдением, а не доказанным рывком.\n"
            "- В 15 проверяй применённый trim/delay и recovery_path_exercised.\n"
            "- Если нужен код, сверяй APP_BUILD/SHA-256 с архивом программы; не предполагай, что manifest содержит сам код.\n"
            "- Предлагай минимальную правку и конкретный способ проверки.\n"
        )
        Path(path).write_text(text, encoding="utf-8", errors="ignore")
    except Exception:
        pass
