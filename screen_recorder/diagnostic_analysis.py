"""Extracted implementation; public mixin facade keeps the existing signature."""
import json
from pathlib import Path
import statistics
import queue
import threading
import time
from .frame_analysis import percentile, find_static_candidates, summarize_cadence_windows
from .diagnostic_reports import write_post_diagnostic_text
import subprocess
import tempfile
from .shared import NUMPY_AVAILABLE, np

VISUAL_DECODE_IDLE_TIMEOUT_SECONDS = 30.0


def _low_cadence_window(item, fps):
    # A continuous window has >= 75% updates, so the former <55% check
    # alone could never identify repeated pictures during continuous motion.
    motion = float(item.get("motion_transition_fraction") or 0)
    if motion < 0.50:
        return False
    observed = float(item.get("visual_update_fps_estimated") or 0)
    repeats = float(item.get("exact_duplicate_like_ratio") or 0)
    return observed < fps * 0.55 or (
        motion >= 0.65 and repeats >= 0.03 and repeats * fps >= 1.99
        and item.get("motion_pattern_classification") != "bursty_or_interrupted_motion"
    )

VISUAL_DECODE_EXIT_TIMEOUT_SECONDS = 30.0
VISUAL_POLL_SECONDS = 0.1


class _VisualCancelled(Exception):
    pass


class _VisualDecodeTimeout(Exception):
    pass


def _check_visual_cancel(event):
    if event is not None and event.is_set():
        raise _VisualCancelled()


class _RawFrameReader:
    # Only the reader owns the blocking pipe read/close. Bounded queue avoids
    # accumulating decoded frames; the consumer never waits inside read().
    def __init__(self, stream, frame_size):
        self.stream = stream
        self.frame_size = frame_size
        self.items = queue.Queue(maxsize=4)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name="visual_rawvideo_reader", daemon=True)
        self.started = False
        self.close_error = None

    def start(self):
        self.thread.start()
        self.started = True

    def _publish(self, item):
        while not self.stop.is_set():
            try:
                self.items.put(item, timeout=VISUAL_POLL_SECONDS)
                return True
            except queue.Full:
                continue
        return False

    def _run(self):
        try:
            while not self.stop.is_set():
                raw = self.stream.read(self.frame_size)
                if not self._publish((raw, None)) or len(raw) < self.frame_size:
                    break
        except Exception as exc:
            self._publish((None, exc))
        finally:
            try:
                self.stream.close()
            except Exception as exc:
                self.close_error = repr(exc)

    def read(self, cancel_event):
        deadline = time.monotonic() + VISUAL_DECODE_IDLE_TIMEOUT_SECONDS
        while True:
            _check_visual_cancel(cancel_event)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise _VisualDecodeTimeout("no complete rawvideo frame within idle timeout")
            try:
                raw, error = self.items.get(timeout=min(VISUAL_POLL_SECONDS, remaining))
            except queue.Empty:
                continue
            _check_visual_cancel(cancel_event)
            if error is not None:
                raise error
            return raw

    def finish(self):
        self.stop.set()
        if self.started:
            self.thread.join(timeout=0.5)
            return not self.thread.is_alive()
        self.stream.close()
        return True


def _wait_visual_process(process, cancel_event):
    deadline = time.monotonic() + VISUAL_DECODE_EXIT_TIMEOUT_SECONDS
    while True:
        _check_visual_cancel(cancel_event)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise _VisualDecodeTimeout("decoder did not exit after rawvideo EOF")
        try:
            returncode = process.wait(timeout=min(VISUAL_POLL_SECONDS, remaining))
        except subprocess.TimeoutExpired:
            continue
        _check_visual_cancel(cancel_event)
        return returncode


def analyze_visual_frame_cadence(
    self,
    path,
    max_frames=30000,
    cancel_event=None,
    frame_content_path=None,
    auto_stutter_path=None,
    effective_fps=None,
    timing_summary=None,
    update_shared_state=True,
):
    """Ищет визуальные замирания по разнице соседних декодированных кадров.

        Контейнер может иметь идеальные PTS, а изображение — повторяться. Поэтому
        после сохранения FFmpeg декодирует видео в очень маленькие grayscale-кадры
        160x90, а Python считает среднюю абсолютную разницу пикселей. Анализ запускается
        только после сохранения файла, в фоне, и отменяется при старте новой записи.
        """
    result = {
        "status": "not_run",
        "path": str(path),
        "method": "decoded 160x90 grayscale frame-to-frame mean absolute difference",
        "max_frames": int(max_frames),
        "thresholds": {
            "exact_duplicate_mean_abs_diff_luma": 0.02,
            "near_duplicate_mean_abs_diff_luma": 0.75,
            "long_run_min_duration_seconds": 0.25,
        },
        "important_limitation": (
            "Почти одинаковые кадры нормальны на статичном экране, при паузе пользователя и при "
            "контенте с FPS ниже частоты записи. Даже серия между участками движения считается "
            "только статичным интервалом для ручной проверки, а не доказанным рывком. Технической "
            "аномалией она становится лишь при совпадении с dup/drop, progress stall, ошибкой PTS "
            "или подтверждённой перегрузкой системы."
        ),
    }
    process = None
    stderr_file = None
    reader = None
    frame_count = 0
    cmd = None
    try:
        if cancel_event is not None and cancel_event.is_set():
            result.update({
                "status": "cancelled",
                "cancel_reason": "new_recording_or_application_exit",
                "analyzed_frame_count": 0,
            })
            return result
        path = Path(path)
        if not path.exists():
            result.update({"status": "file_missing"})
            return result

        width, height = 160, 90
        frame_size = width * height
        cmd = [
            self.ffmpeg_path,
            "-hide_banner",
            "-loglevel", "error",
            "-i", str(path),
            "-map", "0:v:0",
            "-vf", f"scale={width}:{height}:flags=fast_bilinear,format=gray",
            "-frames:v", str(int(max_frames)),
            "-fps_mode", "passthrough",
            "-f", "rawvideo",
            "pipe:1",
        ]
        # Do not let a full stderr pipe block decoding of stdout frames.
        stderr_file = tempfile.TemporaryFile(mode="w+b")
        process = self.start_managed_process(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=stderr_file,
            creationflags=self.creation_flags(),
        )

        reader = _RawFrameReader(process.stdout, frame_size)
        reader.start()
        # A detached worker must use its frozen session context, not a newer recording.
        target_fps = float(effective_fps or (self.recording_effective_fps if update_shared_state else 0) or 0) or None
        if not target_fps:
            try:
                source_timing = timing_summary
                if update_shared_state and not source_timing:
                    source_timing = self.last_video_timing_summary
                target_fps = float((source_timing or {}).get("reported_avg_frame_rate") or 0) or None
            except (TypeError, ValueError, AttributeError):
                target_fps = None
        fps_for_time = target_fps or 60.0
        exact_threshold = 0.02
        near_threshold = 0.75
        long_run_min_frames = max(6, int(round(fps_for_time * 0.25)))

        frame_count = 0
        partial_frame_bytes = 0
        previous = None
        difference_values = []
        exact_transition_count = 0
        near_transition_count = 0
        runs = []
        current_run_start = None
        current_run_diffs = []
        timeline = []

        while frame_count < int(max_frames):
            if cancel_event is not None and cancel_event.is_set():
                result.update({
                    "status": "cancelled",
                    "cancel_reason": "new_recording_or_application_exit",
                    "analyzed_frame_count": frame_count,
                })
                break
            raw = reader.read(cancel_event)
            if not raw:
                break
            if len(raw) < frame_size:
                # Неполный хвост rawvideo не является кадром и не доказывает успешный decode.
                partial_frame_bytes = len(raw)
                break
            if previous is not None:
                if NUMPY_AVAILABLE and np is not None:
                    prev_arr = np.frombuffer(previous, dtype=np.uint8).astype(np.int16)
                    cur_arr = np.frombuffer(raw, dtype=np.uint8).astype(np.int16)
                    diff_arr = np.abs(cur_arr - prev_arr)
                    mean_abs_diff = float(diff_arr.mean())
                    max_abs_diff = int(diff_arr.max())
                    changed_pixel_percent = float((diff_arr >= 3).mean() * 100.0)
                else:
                    total = 0
                    max_abs_diff = 0
                    changed = 0
                    for left, right in zip(previous, raw):
                        delta = abs(left - right)
                        total += delta
                        if delta > max_abs_diff:
                            max_abs_diff = delta
                        if delta >= 3:
                            changed += 1
                    mean_abs_diff = total / float(frame_size)
                    changed_pixel_percent = changed / float(frame_size) * 100.0

                difference_values.append(mean_abs_diff)
                is_exact = mean_abs_diff <= exact_threshold
                is_near = mean_abs_diff <= near_threshold
                if is_exact:
                    exact_transition_count += 1
                if is_near:
                    near_transition_count += 1
                    if current_run_start is None:
                        # Серия включает предыдущий кадр и текущий.
                        current_run_start = frame_count - 1
                        current_run_diffs = []
                    current_run_diffs.append(mean_abs_diff)
                elif current_run_start is not None:
                    run_end = frame_count - 1
                    run_frames = run_end - current_run_start + 1
                    runs.append({
                        "start_frame_index": current_run_start,
                        "end_frame_index": run_end,
                        "run_frame_count": run_frames,
                        "near_duplicate_transitions": run_frames - 1,
                        "start_seconds_estimated": round(current_run_start / fps_for_time, 6),
                        "end_seconds_estimated": round((run_end + 1) / fps_for_time, 6),
                        "duration_seconds_estimated": round(run_frames / fps_for_time, 6),
                        "mean_abs_diff_luma_mean": round(statistics.fmean(current_run_diffs), 6)
                        if current_run_diffs else None,
                        "mean_abs_diff_luma_max": round(max(current_run_diffs), 6)
                        if current_run_diffs else None,
                        "exact_duplicate_like_transitions": sum(
                            1 for value in current_run_diffs if value <= exact_threshold
                        ),
                        "exact_duplicate_like_ratio": round(
                            sum(1 for value in current_run_diffs if value <= exact_threshold)
                            / max(1, len(current_run_diffs)),
                            6,
                        ),
                    })
                    current_run_start = None
                    current_run_diffs = []

                # Сохраняем компактный временной ряд. Раньше в лог попадал почти каждый
                # похожий кадр, поэтому файлы разрастались на сотни килобайт и дублировали
                # списки серий. Теперь близкие кадры семплируются примерно 5 раз/сек.
                near_sample_step = max(1, int(round(fps_for_time / 5.0)))
                if (
                    frame_count <= 120
                    or frame_count % max(1, int(fps_for_time)) == 0
                    or (is_near and frame_count % near_sample_step == 0)
                ):
                    if len(timeline) < 800:
                        timeline.append({
                            "frame_index": frame_count,
                            "time_seconds_estimated": round(frame_count / fps_for_time, 6),
                            "mean_abs_diff_luma": round(mean_abs_diff, 6),
                            "max_abs_diff_luma": max_abs_diff,
                            "changed_pixel_percent_ge_3": round(changed_pixel_percent, 6),
                            "exact_duplicate_like": is_exact,
                            "near_duplicate_like": is_near,
                        })
            previous = raw
            frame_count += 1

        if current_run_start is not None and frame_count > current_run_start:
            run_end = frame_count - 1
            run_frames = run_end - current_run_start + 1
            runs.append({
                "start_frame_index": current_run_start,
                "end_frame_index": run_end,
                "run_frame_count": run_frames,
                "near_duplicate_transitions": run_frames - 1,
                "start_seconds_estimated": round(current_run_start / fps_for_time, 6),
                "end_seconds_estimated": round((run_end + 1) / fps_for_time, 6),
                "duration_seconds_estimated": round(run_frames / fps_for_time, 6),
                "mean_abs_diff_luma_mean": round(statistics.fmean(current_run_diffs), 6)
                if current_run_diffs else None,
                "mean_abs_diff_luma_max": round(max(current_run_diffs), 6)
                if current_run_diffs else None,
                "exact_duplicate_like_transitions": sum(
                    1 for value in current_run_diffs if value <= exact_threshold
                ),
                "exact_duplicate_like_ratio": round(
                    sum(1 for value in current_run_diffs if value <= exact_threshold)
                    / max(1, len(current_run_diffs)),
                    6,
                ),
            })

        if result.get("status") == "cancelled":
            return result

        returncode = _wait_visual_process(process, cancel_event)
        if returncode is not None:
            self.unregister_child_process(process)
            process = None
        # Preserve the diagnostic tail without reading an unlimited file into RAM.
        stderr_file.seek(0, 2)
        stderr_file.seek(max(0, stderr_file.tell() - 65536))
        stderr_text = stderr_file.read().decode("utf-8", errors="replace")
        if update_shared_state:
            try:
                self.append_ffmpeg_problem_log(
                    "visual frame cadence analysis",
                    command=cmd,
                    stderr=stderr_text,
                    extra={
                        "returncode": returncode,
                        "frame_count": frame_count,
                        "frame_size": f"{width}x{height}",
                        "near_threshold": near_threshold,
                    },
                )
            except Exception as exc:
                # Optional logging must not mask decoder success or its original failure.
                result['ffmpeg_log_error'] = repr(exc)
        if returncode != 0:
            result.update({
                "status": "ffmpeg_error",
                "returncode": returncode,
                "stderr": stderr_text[-4000:],
            })
            return result

        if partial_frame_bytes or frame_count == 0:
            result.update({
                "status": "incomplete_rawvideo" if partial_frame_bytes else "no_decoded_frames",
                "returncode": returncode,
                "analyzed_frame_count": frame_count,
                "partial_frame_bytes": partial_frame_bytes,
            })
            return result

        long_runs = [run for run in runs if run["run_frame_count"] >= long_run_min_frames]

        automatic_candidates, motion_threshold, motion_window_frames, freeze_min_frames = find_static_candidates(runs, difference_values, fps_for_time)
        cadence_windows, cadence_window_frames, cadence_step, cadence_motion_threshold = summarize_cadence_windows(
            difference_values, fps_for_time, exact_threshold, near_threshold,
            self.classify_visual_motion_window,
        )
        moving_windows = len(cadence_windows)
        low_cadence_windows = [
            item for item in cadence_windows
            if _low_cadence_window(item, fps_for_time)
        ]
        strong_continuous_low_cadence_windows = [
            item for item in low_cadence_windows
            if item.get("strong_continuous_motion_context") is True
        ]
        bursty_or_stepwise_low_cadence_windows = [
            item for item in low_cadence_windows
            if item.get("strong_continuous_motion_context") is not True
        ]

        result.update({
            "status": "ok",
            "analysis_resolution": f"{width}x{height} grayscale",
            "fps_used_for_estimated_timestamps": fps_for_time,
            "analyzed_frame_count": frame_count,
            "analyzed_transition_count": max(0, frame_count - 1),
            "analysis_was_truncated": frame_count >= int(max_frames),
            "exact_duplicate_like_transition_count": exact_transition_count,
            "exact_duplicate_like_percent": round(
                exact_transition_count / max(1, frame_count - 1) * 100.0, 4
            ),
            "near_duplicate_like_transition_count": near_transition_count,
            "near_duplicate_like_percent": round(
                near_transition_count / max(1, frame_count - 1) * 100.0, 4
            ),
            "near_duplicate_run_count": len(runs),
            "long_run_min_frames": long_run_min_frames,
            "long_run_min_duration_seconds": round(long_run_min_frames / fps_for_time, 6),
            "long_near_duplicate_run_count": len(long_runs),
            "automatic_motion_qualified_analysis": {
                "status": (
                    "candidates_found" if automatic_candidates
                    else "no_motion_qualified_freezes_detected"
                ),
                "motion_threshold_mean_abs_diff_luma": round(motion_threshold, 6),
                "motion_window_frames": motion_window_frames,
                "minimum_freeze_frames": freeze_min_frames,
                "minimum_freeze_duration_seconds": round(freeze_min_frames / fps_for_time, 6),
                "candidate_count": len(automatic_candidates),
                "candidate_rule": (
                    "exact-like ratio >= 0.95, длительность >= 0.25 сек, "
                    "до и после серии присутствует заметное движение; результат информационный"
                ),
            },
            "suspected_freeze_candidates": automatic_candidates[:30],
            "moving_content_cadence_analysis": {
                "status": (
                    "continuous_low_cadence_candidates_detected"
                    if strong_continuous_low_cadence_windows else
                    "bursty_or_stepwise_low_cadence_observed"
                    if bursty_or_stepwise_low_cadence_windows else
                    "no_low_cadence_moving_windows_detected"
                ),
                "analysis_window_seconds": round(cadence_window_frames / fps_for_time, 6),
                "window_step_seconds": round(cadence_step / fps_for_time, 6),
                "motion_threshold_mean_abs_diff_luma": round(cadence_motion_threshold, 6),
                "moving_window_count": moving_windows,
                "low_cadence_window_count": len(low_cadence_windows),
                "strong_continuous_low_cadence_window_count": len(strong_continuous_low_cadence_windows),
                "bursty_or_stepwise_low_cadence_window_count": len(bursty_or_stepwise_low_cadence_windows),
                "diagnostic_severity": (
                    "candidate_requires_technical_correlation"
                    if strong_continuous_low_cadence_windows else
                    "observation_source_motion_is_bursty_or_stepwise"
                ),
                "rule": (
                    "низкий visual update FPS сначала классифицируется как continuous, stepwise или bursty; "
                    "ошибка записи не подтверждается без непрерывного движения и технической корреляции"
                ),
                "highest_motion_windows": cadence_windows[:20],
                "lowest_cadence_moving_windows": sorted(
                    low_cadence_windows,
                    key=lambda item: float(item.get("visual_update_fps_estimated") or 0.0),
                )[:20],
                "strong_continuous_low_cadence_windows": sorted(
                    strong_continuous_low_cadence_windows,
                    key=lambda item: float(item.get("visual_update_fps_estimated") or 0.0),
                )[:20],
                "bursty_or_stepwise_low_cadence_windows": sorted(
                    bursty_or_stepwise_low_cadence_windows,
                    key=lambda item: float(item.get("visual_update_fps_estimated") or 0.0),
                )[:20],
                "important_limitation": (
                    "Низкая частота визуальных обновлений может принадлежать исходному видео, "
                    "анимации, браузерной прокрутке порциями или приложению. Bursty/stepwise окна "
                    "не понижают общий статус без совпадения с drop/stall/drift/перегрузкой. Даже continuous "
                    "окно остаётся кандидатом, пока нет технической корреляции или ручного просмотра."
                ),
            },
            "frame_difference_statistics": {
                "min": round(min(difference_values), 6) if difference_values else None,
                "max": round(max(difference_values), 6) if difference_values else None,
                "mean": round(statistics.fmean(difference_values), 6) if difference_values else None,
                "median": round(statistics.median(difference_values), 6) if difference_values else None,
                "p01": round(percentile(difference_values, 0.01), 6) if difference_values else None,
                "p05": round(percentile(difference_values, 0.05), 6) if difference_values else None,
                "p95": round(percentile(difference_values, 0.95), 6) if difference_values else None,
                "p99": round(percentile(difference_values, 0.99), 6) if difference_values else None,
            },
            "longest_near_duplicate_runs": sorted(
                runs,
                key=lambda item: item["run_frame_count"],
                reverse=True,
            )[:50],
            "all_long_near_duplicate_runs": long_runs[:120],
            "difference_timeline_samples": timeline,
        })
        return result
    except _VisualCancelled:
        result.update({"status": "cancelled", "cancel_reason": "new_recording_or_application_exit",
                       "analyzed_frame_count": frame_count})
        return result
    except _VisualDecodeTimeout as exc:
        result.update({"status": "ffmpeg_timeout", "error": str(exc),
                       "analyzed_frame_count": frame_count})
        return result
    except Exception as exc:
        result.update({"status": "exception", "error": repr(exc)})
        if update_shared_state:
            try:
                self.log_exception("analyze_visual_frame_cadence", exc)
            except Exception as log_exc:
                result["diagnostic_log_error"] = repr(log_exc)
        return result
    finally:
        if reader is not None:
            reader.stop.set()
        if process is not None:
            try:
                self.terminate_process_tree(process, timeout=1.0, name="visual_cadence_analysis_cleanup")
            except Exception as exc:
                result["cleanup_error"] = repr(exc)
            try:
                result["cleanup_pending"] = process.poll() is None
            except Exception as exc:
                result["cleanup_pending"] = True
                result["cleanup_poll_error"] = repr(exc)
        try:
            if reader is not None:
                # A failed termination must not lead to an unbounded pipe.close().
                if not reader.finish():
                    result["reader_cleanup_pending"] = True
                if reader.close_error:
                    result["reader_close_error"] = reader.close_error
            elif process is not None and process.stdout is not None:
                process.stdout.close()
        except Exception as exc:
            result["reader_cleanup_error"] = repr(exc)
        if stderr_file is not None:
            try:
                if not update_shared_state and cmd is not None:
                    result["ffmpeg_command"] = [str(part) for part in cmd]
                    stderr_file.seek(0, 2)
                    stderr_file.seek(max(0, stderr_file.tell() - 65536))
                    result["ffmpeg_stderr_tail"] = stderr_file.read().decode("utf-8", errors="replace")[-4000:]
            except Exception as exc:
                result["stderr_read_error"] = repr(exc)
            finally:
                try:
                    stderr_file.close()
                except Exception as exc:
                    result["stderr_close_error"] = repr(exc)
        if update_shared_state:
            self.last_frame_content_analysis = result
        target_frame_path = frame_content_path
        target_auto_path = auto_stutter_path
        if update_shared_state:
            target_frame_path = target_frame_path or getattr(self, "session_frame_content_path", None)
            target_auto_path = target_auto_path or getattr(self, "session_auto_stutter_path", None)
        def save_sidecar(target, payload, field):
            if not target:
                return
            try:
                write_post_diagnostic_text(target, json.dumps(payload, ensure_ascii=False, indent=2))
            except Exception as exc:
                result.setdefault("report_write_errors", []).append({"target": field, "error": repr(exc)})
                if update_shared_state:
                    try:
                        self.log_exception("visual_cadence_report_write", exc)
                    except Exception as log_exc:
                        result["report_log_error"] = repr(log_exc)
        save_sidecar(target_frame_path, result, "frame_content_path")
        save_sidecar(target_auto_path, {
            "status": result.get("status"),
            "purpose": (
                "Статичные интервалы для ручной проверки в уже сохранённом видео. "
                "Они не считаются техническими рывками без дополнительных подтверждений."
            ),
            "analysis": result.get("automatic_motion_qualified_analysis") or {},
            "candidates": result.get("suspected_freeze_candidates") or [],
            "important_limitation": result.get("important_limitation"),
        }, "auto_stutter_path")


def build_automatic_smoothness_verdict(
    self,
    timing_summary,
    frame_content_analysis,
    progress_summary,
    performance_summary,
    clock_alignment=None,
    candidate_evidence=None,
):
    """Короткий машинный вывод с разделением фактов и наблюдений."""
    positives = []
    observations = []
    warnings = []
    problems = []

    health = (timing_summary or {}).get("timing_health") or {}
    health_status = health.get("status")
    if health_status == "error":
        problems.append(
            "Проверка тайминга контейнера обнаружила реальную ошибку PTS/DTS, FPS или большие разрывы."
        )
    elif health_status == "warning":
        warnings.append(
            "Контейнер читается, но FFmpeg сообщил диагностические предупреждения; проверить timing_health."
        )
    elif health_status == "ok":
        positives.append("PTS/DTS, средний FPS и интервалы кадров контейнера в норме.")
    else:
        observations.append("Проверка тайминга контейнера недоступна; нормальные PTS/DTS не подтверждены.")

    dup_count = int((progress_summary or {}).get("total_dup_frames_across_segments") or 0)
    drop_count = int((progress_summary or {}).get("total_drop_frames_across_segments") or 0)
    if dup_count == 0 and drop_count == 0:
        if all((progress_summary or {}).get(key) is not None for key in
               ("total_dup_frames_across_segments", "total_drop_frames_across_segments")):
            positives.append("FFmpeg не сообщил выходных dup/drop кадров.")
        else:
            observations.append("Данные счётчиков FFmpeg dup/drop недоступны.")
    else:
        warnings.append(f"FFmpeg сообщил dup={dup_count}, drop={drop_count}; проверить моменты изменений счётчиков.")

    stall_count = int((progress_summary or {}).get("possible_progress_stalls_count") or 0)
    advancing = int((progress_summary or {}).get("slower_but_advancing_intervals") or 0)
    if advancing:
        observations.append(
            f"На {advancing} интервалах FFmpeg замедлялся, но счётчик кадров рос. "
            "Потерю кадров по этим замерам установить нельзя."
        )
    if stall_count > advancing:
        warnings.append(f"Интервалов без подтверждённого продвижения видео — {stall_count - advancing}.")
    elif (progress_summary or {}).get("possible_progress_stalls_count") is None:
        observations.append("Нет данных FFmpeg progress для проверки остановок медиатаймлайна.")
    elif not stall_count:
        positives.append("FFmpeg progress не показал остановок медиатаймлайна.")

    steady_min = (progress_summary or {}).get("steady_speed_min_after_3s")
    steady_median = (progress_summary or {}).get("steady_speed_median_after_3s")
    try:
        steady_min = float(steady_min) if steady_min is not None else None
    except Exception:
        steady_min = None
    try:
        steady_median = float(steady_median) if steady_median is not None else None
    except Exception:
        steady_median = None
    if steady_median is not None:
        if steady_median < 0.90:
            problems.append(f"Устойчивая медианная скорость FFmpeg {steady_median:.3f}x заметно ниже реального времени.")
        elif steady_median < 0.97:
            warnings.append(f"Устойчивая медианная скорость FFmpeg {steady_median:.3f}x ниже желательной.")
        elif steady_median < 0.99:
            observations.append(
                f"Устойчивая медианная скорость FFmpeg {steady_median:.3f}x немного ниже 1.0x; "
                "при отсутствии stalls и dup/drop это ещё не доказательство рывков."
            )
        else:
            positives.append(f"FFmpeg удерживал реальное время; устойчивая медиана {steady_median:.3f}x.")
    if steady_min is not None and steady_min < 0.90 and stall_count == 0:
        observations.append(
            f"Был краткий минимум speed={steady_min:.3f}x, но progress не зафиксировал остановку таймлайна."
        )

    clock_alignment = clock_alignment or {}
    alignment_status = clock_alignment.get("status")
    alignment_aggregate = clock_alignment.get("aggregate") or {}
    drift_percent = alignment_aggregate.get("timeline_lag_vs_wall_percent")
    try:
        drift_value = float(drift_percent) if drift_percent is not None else None
    except Exception:
        drift_value = None
    if alignment_status == "clocks_aligned":
        positives.append("Медиатаймлайн FFmpeg согласован с монотонными часами ПК.")
    elif alignment_status in {"persistent_timeline_lag_detected", "persistent_timeline_lead_detected"}:
        message = (
            f"Найден устойчивый дрейф медиатаймлайна относительно часов: {drift_value:.3f}%"
            if drift_value is not None else
            "Найден устойчивый дрейф медиатаймлайна относительно часов."
        )
        if drift_value is not None and abs(drift_value) >= 5.0:
            problems.append(
                message + ". Временная шкала заметно меняет реальную длительность; проверить секундомер и аудиосинхронизацию."
            )
        elif drift_value is not None and abs(drift_value) >= 1.5:
            warnings.append(
                message + ". Это уже значимое сжатие/растяжение времени, даже если PTS контейнера формально ровные."
            )
        else:
            observations.append(
                message + ". Небольшое отличие ещё может быть погрешностью старта/остановки сегмента."
            )

    memory_max = self._summary_stat_max(performance_summary, "memory_percent")
    swap_max = self._summary_stat_max(performance_summary, "swap_percent")
    swap_in_delta = int((performance_summary or {}).get("swap_in_bytes_during_recording") or 0)
    swap_out_delta = int((performance_summary or {}).get("swap_out_bytes_during_recording") or 0)
    cpu_max = self._summary_stat_max(performance_summary, "system_cpu_percent")
    cpu_pressure = (performance_summary or {}).get("system_cpu_pressure") or {}
    gpu_max = self._summary_stat_max(performance_summary, "nvidia_gpu_util_percent")
    encoder_max = self._summary_stat_max(performance_summary, "nvidia_encoder_util_percent")

    cadence_analysis = (
        (frame_content_analysis or {}).get("moving_content_cadence_analysis") or {}
    )
    visual_coverage = self.summarize_visual_diagnostic_coverage(frame_content_analysis)
    low_cadence_count = int(cadence_analysis.get("low_cadence_window_count") or 0)
    strong_low_cadence_count = int(
        cadence_analysis.get("strong_continuous_low_cadence_window_count") or 0
    )
    bursty_low_cadence_count = int(
        cadence_analysis.get("bursty_or_stepwise_low_cadence_window_count") or 0
    )
    cadence_technical_correlations = []
    for evidence_item in candidate_evidence or []:
        candidate = evidence_item.get("candidate") or {}
        if candidate.get("candidate_kind") == "continuous_low_cadence":
            cadence_technical_correlations.extend(
                list(evidence_item.get("technical_correlation_signals") or [])
            )
    cadence_technical_correlations = sorted(set(cadence_technical_correlations))
    # Для старых отчётов без временной корреляции оставляем только глобальные
    # признаки. В новом формате приоритет имеют сигналы рядом с конкретным окном.
    use_global_correlation_fallback = candidate_evidence is None
    if use_global_correlation_fallback and drop_count > 0:
        cadence_technical_correlations.append("ffmpeg_drop")
    if use_global_correlation_fallback and stall_count > 0:
        cadence_technical_correlations.append("progress_stall")
    if use_global_correlation_fallback and health_status in {"warning", "error"}:
        cadence_technical_correlations.append("container_timing")
    if use_global_correlation_fallback and alignment_status in {"persistent_timeline_lag_detected", "persistent_timeline_lead_detected"}:
        cadence_technical_correlations.append("clock_drift")
    if use_global_correlation_fallback and (swap_in_delta > 0 or swap_out_delta > 0):
        cadence_technical_correlations.append("active_swap_io")
    if use_global_correlation_fallback and cpu_max is not None and cpu_max >= 95:
        cadence_technical_correlations.append("cpu_overload")
    if use_global_correlation_fallback and gpu_max is not None and gpu_max >= 95:
        cadence_technical_correlations.append("gpu_overload")
    if use_global_correlation_fallback and encoder_max is not None and encoder_max >= 95:
        cadence_technical_correlations.append("nvenc_overload")
    if strong_low_cadence_count > 0 and cadence_technical_correlations:
        warnings.append(
            f"Найдено {strong_low_cadence_count} непрерывно движущихся окон с низкой частотой "
            "визуальных обновлений и техническим совпадением: "
            + ", ".join(cadence_technical_correlations)
            + ". Это обоснованный кандидат на проблему записи, но всё ещё требует просмотра файла."
        )
    elif strong_low_cadence_count > 0:
        observations.append(
            f"Найдено {strong_low_cadence_count} непрерывно движущихся окон с низким visual update FPS, "
            "но drop/stall/timing/drift их не подтверждают. Возможен FPS исходного приложения."
        )
    if bursty_low_cadence_count > 0:
        observations.append(
            f"Ещё {bursty_low_cadence_count} low-cadence окон классифицированы как прокрутка/движение "
            "порциями или неизвестный FPS приложения; они не понижают здоровье записи."
        )
    elif low_cadence_count > 0 and strong_low_cadence_count == 0:
        observations.append(
            f"Найдено {low_cadence_count} low-cadence окон старого/неполного формата; "
            "без классификации движения они не считаются подтверждённым рывком."
        )

    exact_duplicate_percent = (frame_content_analysis or {}).get(
        "exact_duplicate_like_percent"
    )
    try:
        exact_duplicate_percent = float(exact_duplicate_percent)
    except Exception:
        exact_duplicate_percent = None
    if exact_duplicate_percent is not None and exact_duplicate_percent >= 85:
        observations.append(
            f"Доля почти одинаковых соседних кадров очень высокая: "
            f"{exact_duplicate_percent:.1f}%. На статичном экране это нормально, "
            "но при тесте с непрерывным движением подтверждает проблему cadence."
        )

    candidates = list((frame_content_analysis or {}).get("suspected_freeze_candidates") or [])
    if candidates:
        observations.append(
            f"В содержимом кадров найдено {len(candidates)} статичных интервал(ов) между движением. "
            "Они не считаются ошибкой без технического совпадения или просмотра видео."
        )
    elif not visual_coverage.get("can_assess_visual_smoothness"):
        observations.append(
            "Visual-анализ не получил достаточно непрерывного движения для проверки плавности. "
            + str(visual_coverage.get("recommendation") or "Нужен ручной тест движения.")
        )
    else:
        positives.append("Анализ содержимого не нашёл статичных интервалов, окружённых движением.")

    if memory_max is not None:
        if memory_max >= 95 and (swap_in_delta > 0 or swap_out_delta > 0):
            warnings.append(
                f"Оперативная память была занята до {memory_max:.1f}% и одновременно работал файл подкачки."
            )
        elif memory_max >= 95:
            observations.append(
                f"Оперативная память была занята до {memory_max:.1f}%, но активный swap I/O не обнаружен."
            )
        elif memory_max >= 85:
            observations.append(
                f"Оперативная память была занята до {memory_max:.1f}%; без swap I/O это запас ресурсов, "
                "а не подтверждённая причина рывков."
            )
        elif memory_max >= 80:
            observations.append(f"Оперативная память была занята до {memory_max:.1f}%, но критического дефицита не видно.")
    if swap_in_delta > 0 or swap_out_delta > 0:
        warnings.append(
            "Во время записи была активность файла подкачки: "
            f"read={swap_in_delta} bytes, write={swap_out_delta} bytes. При совпадении по времени это может давать рывки."
        )
    elif swap_max is not None and swap_max > 0:
        observations.append(
            f"Файл подкачки занят максимум на {swap_max:.1f}%, но движения данных подкачки во время записи не зафиксировано."
        )
    cpu_pressure_status = str(cpu_pressure.get("status") or "")
    if cpu_pressure_status == "sustained_saturation":
        cpu_median = cpu_pressure.get("median_percent")
        high_samples = cpu_pressure.get("samples_at_or_above_threshold")
        total_samples = cpu_pressure.get("sample_count")
        attribution_count = len(list(
            (performance_summary or {}).get("high_cpu_process_attribution_snapshots") or []
        ))
        warnings.append(
            "CPU был устойчиво перегружен: "
            f"median={float(cpu_median):.1f}%, samples>=95%={high_samples}/{total_samples}. "
            f"Снимков top-process: {attribution_count}; искать источник в performance.high_cpu_process_attribution_snapshots."
        )
    elif cpu_max is not None and cpu_max >= 95:
        warnings.append(f"Зафиксирован краткий или прерывистый пик CPU до {cpu_max:.1f}%.")
    if gpu_max is not None and gpu_max >= 95:
        warnings.append(f"Пиковая загрузка GPU достигала {gpu_max:.1f}%.")
    if encoder_max is not None and encoder_max >= 95:
        warnings.append(f"Пиковая загрузка NVENC достигала {encoder_max:.1f}%.")

    if problems:
        status = "problem_detected"
    elif warnings:
        status = "healthy_with_warnings"
    elif observations:
        status = "healthy_with_observations"
    else:
        status = "healthy"
    return {
        "status": status,
        "positives": positives,
        "observations_not_proven_problems": observations,
        "warnings": warnings,
        "problems": problems,
        "diagnostic_coverage": {
            "visual_motion_test": visual_coverage,
            "system_cpu_pressure": cpu_pressure,
        },
        "recording_pipeline_changed_by_this_diagnostics_update": False,
        "recording_pipeline_change": (
            "Нет. В этой версии изменены только диагностика, фоновые служебные процессы "
            "и пост-анализ; стабильный ddagrab/NVENC pipeline не менялся."
        ),
        "interpretation": (
            "Автоматический вывод разделяет подтверждённые технические ошибки, предупреждения "
            "и обычные наблюдения. Статичный контент сам по себе не понижает статус записи."
        ),
    }
