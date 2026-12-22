"""Extracted implementation; public mixin facade keeps the existing signature."""


def _visual_diagnostic_targets(frame_content_analysis, max_items=30):
    frame_content_analysis = frame_content_analysis or {}
    targets = []
    for candidate in list(frame_content_analysis.get("suspected_freeze_candidates") or []):
        item = dict(candidate)
        item["candidate_kind"] = "motion_qualified_freeze"
        targets.append(item)
    cadence = frame_content_analysis.get("moving_content_cadence_analysis") or {}
    for candidate in list(cadence.get("lowest_cadence_moving_windows") or []):
        item = dict(candidate)
        if item.get("center_seconds_estimated") is None:
            try:
                item["center_seconds_estimated"] = round(
                    (float(item.get("start_seconds_estimated")) + float(item.get("end_seconds_estimated"))) / 2.0,
                    6,
                )
            except Exception:
                continue
        item["candidate_kind"] = (
            "continuous_low_cadence"
            if item.get("strong_continuous_motion_context") is True else
            "bursty_or_stepwise_low_cadence"
        )
        targets.append(item)
    return targets[: max(1, int(max_items))]


def _candidate_technical_correlation_signals(progress_near, performance_near, target_fps=None):
    signals = set()
    try:
        target_fps = float(target_fps) if target_fps is not None else None
    except Exception:
        target_fps = None
    for sample in progress_near or []:
        try:
            steady_sample = float(sample.get("elapsed_from_ffmpeg_launch_seconds")) >= 3.0
        except Exception:
            steady_sample = False
        try:
            if int(sample.get("drop_frames") or 0) > 0:
                signals.add("ffmpeg_drop_counter_nonzero")
        except Exception:
            pass
        try:
            if steady_sample and float(sample.get("speed")) < 0.90:
                signals.add("ffmpeg_speed_below_0_90")
        except Exception:
            pass
        try:
            if steady_sample and target_fps and float(sample.get("fps")) < target_fps * 0.80:
                signals.add("ffmpeg_fps_below_80_percent")
        except Exception:
            pass
    swap_in = []
    swap_out = []
    for sample in performance_near or []:
        try:
            if float(sample.get("system_cpu_percent")) >= 95.0:
                signals.add("system_cpu_overload")
        except Exception:
            pass
        try:
            ffmpeg_cpu = sample.get("ffmpeg_cpu_percent")
            if ffmpeg_cpu is None:
                ffmpeg_cpu = (sample.get("ffmpeg_process") or {}).get("cpu_percent")
            if float(ffmpeg_cpu) >= 95.0:
                signals.add("ffmpeg_cpu_overload")
        except Exception:
            pass
        try:
            gpu_util = sample.get("gpu_util_percent")
            if gpu_util is None:
                gpu_util = max(
                    [float(gpu.get("gpu_util_percent") or 0.0) for gpu in ((sample.get("nvidia_gpu") or {}).get("gpus") or [])]
                    or [0.0]
                )
            if float(gpu_util) >= 95.0:
                signals.add("gpu_overload")
        except Exception:
            pass
        try:
            encoder_util = sample.get("encoder_util_percent")
            if encoder_util is None:
                encoder_util = max(
                    [float(gpu.get("encoder_util_percent") or 0.0) for gpu in ((sample.get("nvidia_gpu") or {}).get("gpus") or [])]
                    or [0.0]
                )
            if float(encoder_util) >= 95.0:
                signals.add("nvenc_overload")
        except Exception:
            pass
        try:
            swap_data = sample.get("swap") or {}
            swap_in_value = sample.get("swap_in_bytes_total")
            swap_out_value = sample.get("swap_out_bytes_total")
            if swap_in_value is None:
                swap_in_value = swap_data.get("sin_bytes_total")
            if swap_out_value is None:
                swap_out_value = swap_data.get("sout_bytes_total")
            swap_in.append(int(swap_in_value))
            swap_out.append(int(swap_out_value))
        except Exception:
            pass
    if len(swap_in) >= 2 and max(swap_in) > min(swap_in):
        signals.add("swap_in_activity")
    if len(swap_out) >= 2 and max(swap_out) > min(swap_out):
        signals.add("swap_out_activity")
    return sorted(signals)


def _summary_stat_max(summary, key):
    try:
        value = ((summary or {}).get(key) or {}).get("max")
        return float(value) if value is not None else None
    except Exception:
        return None


def _compact_progress_summary(summary):
    summary = summary or {}
    keys = (
        "sample_count", "process_count", "fps_min", "fps_max", "fps_mean", "fps_median",
        "speed_min", "speed_max", "speed_mean", "speed_median",
        "steady_speed_min_after_3s", "steady_speed_mean_after_3s", "steady_speed_median_after_3s",
        "last_frame_value_seen", "last_out_time_value_seen_seconds",
        "total_dup_frames_across_segments", "total_drop_frames_across_segments",
        "cadence_counter_change_events_count", "possible_progress_stalls_count",
        "unchanged_frame_intervals", "slower_but_advancing_intervals",
        "speed_below_0_95_count", "fps_below_90_percent_of_target_count",
    )
    return {key: summary.get(key) for key in keys if key in summary}


def _compact_performance_summary(summary):
    summary = summary or {}
    keys = (
        "sample_count", "sampling_interval_strategy", "sampling_interval_target_seconds",
        "cpu_measurement_warmup_samples_excluded", "system_cpu_percent", "system_cpu_pressure",
        "system_cpu_per_core_peak_percent", "high_cpu_process_attribution_snapshots",
        "memory_percent", "swap_percent", "swap_used_bytes",
        "swap_in_bytes_during_recording", "swap_out_bytes_during_recording",
        "python_cpu_percent", "ffmpeg_cpu_percent", "ffmpeg_rss_bytes",
        "nvidia_gpu_util_percent", "nvidia_encoder_util_percent", "nvidia_memory_used_mb",
        "minimum_output_disk_free_bytes", "system_disk_read_bytes_per_second",
        "system_disk_write_bytes_per_second", "ffmpeg_write_bytes_per_second",
    )
    return {key: summary.get(key) for key in keys if key in summary}


def _compact_timing_summary(summary):
    summary = summary or {}
    result = {
        "timing_health": summary.get("timing_health"),
    }
    preferred = (
        "label", "path", "duration_seconds", "reported_duration_seconds",
        "reported_avg_frame_rate", "reported_r_frame_rate", "frame_count",
        "packet_count", "packet_gap_count", "max_packet_gap_seconds",
        "effective_fps", "expected_media_seconds", "expected_wall_seconds",
        "requested_wall_seconds",
    )
    for key in preferred:
        if key in summary:
            result[key] = summary.get(key)
    # Если названия в конкретной версии отличаются, оставляем полезные
    # скаляры по смысловым словам, но не копируем большие списки packets/frames.
    for key, value in summary.items():
        if key in result or isinstance(value, (dict, list, tuple)):
            continue
        low = str(key).lower()
        if any(token in low for token in ("duration", "fps", "frame", "packet", "gap", "drift")):
            result[key] = value
    return result
