"""Pure diagnostic classification rules; extracted without behavior changes."""
import statistics


def summarize_resource_pressure(values, threshold=95.0):
    """Отличает единичный пик от устойчивой перегрузки по последовательным samples."""
    numeric_values = []
    for value in values or []:
        try:
            numeric_values.append(float(value))
        except Exception:
            continue
    if not numeric_values:
        return {"status": "no_samples", "threshold_percent": float(threshold), "sample_count": 0}
    high_flags = [value >= float(threshold) for value in numeric_values]
    high_count = sum(1 for flag in high_flags if flag)
    longest_run = 0
    current_run = 0
    for flag in high_flags:
        if flag:
            current_run += 1
            longest_run = max(longest_run, current_run)
        else:
            current_run = 0
    high_percent = 100.0 * high_count / len(numeric_values)
    if high_count >= 3 and (high_percent >= 50.0 or longest_run >= 5):
        status = "sustained_saturation"
    elif high_count:
        status = "brief_or_intermittent_peak"
    else:
        status = "normal"
    return {
        "status": status,
        "threshold_percent": float(threshold),
        "sample_count": len(numeric_values),
        "samples_at_or_above_threshold": high_count,
        "sample_percent_at_or_above_threshold": round(high_percent, 3),
        "longest_consecutive_run_samples": longest_run,
        "minimum_percent": min(numeric_values),
        "maximum_percent": max(numeric_values),
        "median_percent": statistics.median(numeric_values),
    }


def summarize_visual_diagnostic_coverage(frame_content_analysis):
    """Показывает, достаточно ли движения в тесте для вывода о визуальной плавности."""
    analysis = frame_content_analysis or {}
    cadence = analysis.get("moving_content_cadence_analysis") or {}
    analysis_status = str(analysis.get("status") or "unknown")
    try:
        analyzed_frames = int(analysis.get("analyzed_frame_count") or 0)
    except Exception:
        analyzed_frames = 0
    try:
        moving_windows = int(cadence.get("moving_window_count") or 0)
    except Exception:
        moving_windows = 0
    if analysis_status != "ok":
        status = "visual_analysis_unavailable"
        recommendation = "Проверить status/error анализа 09 и повторить тест после устранения причины."
        can_assess = False
    elif analyzed_frames < 2:
        status = "insufficient_frames"
        recommendation = "Записать более длинный ролик, чтобы анализ получил достаточно кадров."
        can_assess = False
    elif moving_windows == 0:
        status = "insufficient_continuous_motion"
        recommendation = (
            "Для проверки плавности записать 30–60 секунд непрерывной прокрутки или движения, "
            "не закрывая и не останавливая движение порциями."
        )
        can_assess = False
    elif moving_windows < 3:
        status = "limited_motion_evidence"
        recommendation = "Повторить тест с более длинным непрерывным движением для уверенного вывода."
        can_assess = False
    else:
        status = "motion_evidence_available"
        recommendation = "Сопоставить moving windows с 07/08 и ручным просмотром файла."
        can_assess = True
    return {
        "status": status,
        "analysis_status": analysis_status,
        "analyzed_frame_count": analyzed_frames,
        "moving_window_count": moving_windows,
        "can_assess_visual_smoothness": can_assess,
        "manual_motion_test_recommended": not can_assess,
        "recommendation": recommendation,
    }


def classify_visual_motion_window(update_indexes, transition_count, fps):
    """Отделяет непрерывное движение от прокрутки/анимации отдельными порциями."""
    try:
        count = max(1, int(transition_count))
        fps_value = max(1.0, float(fps))
        indexes = sorted({int(value) for value in (update_indexes or []) if 0 <= int(value) < count})
    except (TypeError, ValueError):
        indexes = []
        count = max(1, int(transition_count or 1))
        fps_value = 60.0
    motion_fraction = len(indexes) / count
    update_gaps = [right - left for left, right in zip(indexes, indexes[1:])]
    max_gap = max(update_gaps) if update_gaps else None
    pause_threshold = max(4, int(round(fps_value * 0.08)))
    if motion_fraction < 0.08:
        classification = "mostly_static"
    elif max_gap is not None and max_gap >= pause_threshold:
        classification = "bursty_or_interrupted_motion"
    elif motion_fraction >= 0.75:
        classification = "continuous_motion"
    else:
        classification = "stepwise_motion_source_fps_unknown"
    return {
        "motion_pattern_classification": classification,
        "motion_transition_fraction": round(motion_fraction, 6),
        "max_gap_between_visual_updates_frames": max_gap,
        "burst_pause_threshold_frames": pause_threshold,
        "strong_continuous_motion_context": classification == "continuous_motion",
        "requires_technical_correlation_for_recording_fault": classification != "continuous_motion",
    }


