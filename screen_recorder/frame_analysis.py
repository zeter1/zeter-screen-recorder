"""Pure frame-difference analysis helpers; no file/GUI/process access."""
import statistics


def percentile(values, q):
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower = int(position)
    upper = min(len(ordered) - 1, lower + 1)
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


def find_static_candidates(runs, difference_values, fps_for_time):
    # Ручная кнопка метки убрана: рывок виден только при просмотре готового файла.
    # Поэтому ищем автоматически наиболее полезный тип аномалии: почти неизменный
    # участок, который с обеих сторон окружён заметным движением. Такая схема сильно
    # уменьшает ложные срабатывания на обычном статичном рабочем столе.
    p75_diff = percentile(difference_values, 0.75) or 0.0
    p90_diff = percentile(difference_values, 0.90) or 0.0
    motion_threshold = max(1.0, min(8.0, max(p75_diff * 0.45, p90_diff * 0.12)))
    motion_window_frames = max(6, int(round(fps_for_time * 0.35)))
    freeze_min_frames = max(8, int(round(fps_for_time * 0.25)))
    automatic_candidates = []

    for run in runs:
        run_frames = int(run.get("run_frame_count") or 0)
        exact_ratio = float(run.get("exact_duplicate_like_ratio") or 0.0)
        if run_frames < freeze_min_frames or exact_ratio < 0.95:
            continue
        start_frame = int(run.get("start_frame_index") or 0)
        end_frame = int(run.get("end_frame_index") or start_frame)
        # difference_values[i] — переход кадр i -> i+1.
        before = difference_values[max(0, start_frame - motion_window_frames):start_frame]
        after = difference_values[end_frame:min(len(difference_values), end_frame + motion_window_frames)]
        if len(before) < 3 or len(after) < 3:
            continue
        before_p75 = percentile(before, 0.75) or 0.0
        after_p75 = percentile(after, 0.75) or 0.0
        before_motion_fraction = sum(1 for value in before if value >= motion_threshold) / len(before)
        after_motion_fraction = sum(1 for value in after if value >= motion_threshold) / len(after)
        if not (
            before_p75 >= motion_threshold
            and after_p75 >= motion_threshold
            and before_motion_fraction >= 0.35
            and after_motion_fraction >= 0.35
        ):
            continue

        duration = float(run.get("duration_seconds_estimated") or 0.0)
        if duration >= 1.00:
            severity = "high_review_priority"
        elif duration >= 0.50:
            severity = "medium_review_priority"
        else:
            severity = "low_review_priority"
        candidate = dict(run)
        candidate.update({
            "candidate_type": "static_interval_between_motion_needs_review",
            "severity": severity,
            "center_seconds_estimated": round(
                (float(run.get("start_seconds_estimated") or 0.0)
                 + float(run.get("end_seconds_estimated") or 0.0)) / 2.0,
                6,
            ),
            "motion_threshold_mean_abs_diff_luma": round(motion_threshold, 6),
            "surrounding_window_frames": motion_window_frames,
            "before_motion_p75": round(before_p75, 6),
            "after_motion_p75": round(after_p75, 6),
            "before_motion_fraction": round(before_motion_fraction, 6),
            "after_motion_fraction": round(after_motion_fraction, 6),
            "candidate_score": round(
                duration
                * min(before_p75, after_p75)
                * min(before_motion_fraction, after_motion_fraction),
                6,
            ),
            "interpretation": (
                "Автоматически найден статичный интервал между участками движения. Это может "
                "быть обычная остановка прокрутки или статичная сцена. Не считать техническим "
                "рывком без совпадения с progress/PTS/dup/drop/нагрузкой либо без просмотра."
            ),
        })
        automatic_candidates.append(candidate)

    automatic_candidates.sort(
        key=lambda item: (
            float(item.get("candidate_score") or 0.0),
            float(item.get("duration_seconds_estimated") or 0.0),
        ),
        reverse=True,
    )

    return automatic_candidates, motion_threshold, motion_window_frames, freeze_min_frames


def summarize_cadence_windows(difference_values, fps_for_time, exact_threshold, near_threshold, classify):
    # Старый детектор искал только длинную непрерывную "заморозку".
    # Он пропускал cadence-рывки вида: новый кадр -> повтор -> новый кадр.
    # Анализируем движущиеся окна по одной секунде и считаем частоту
    # реальных визуальных обновлений внутри них.
    cadence_window_frames = max(12, int(round(fps_for_time)))
    cadence_step = max(6, cadence_window_frames // 2)
    cadence_motion_threshold = max(
        0.10,
        min(4.0, max(
            (percentile(difference_values, 0.90) or 0.0) * 0.08,
            (percentile(difference_values, 0.99) or 0.0) * 0.01,
        )),
    )
    cadence_windows = []
    for start_index in range(0, max(0, len(difference_values) - cadence_window_frames + 1), cadence_step):
        window_values = difference_values[start_index:start_index + cadence_window_frames]
        if not window_values:
            continue
        update_indexes = [
            index for index, value in enumerate(window_values)
            if value >= cadence_motion_threshold
        ]
        motion_fraction = len(update_indexes) / len(window_values)
        # Сохраняем только окна, где действительно было заметное движение.
        if motion_fraction < 0.08:
            continue
        update_gaps = [
            right - left
            for left, right in zip(update_indexes, update_indexes[1:])
        ]
        motion_pattern = classify(
            update_indexes,
            len(window_values),
            fps_for_time,
        )
        exact_ratio = (
            sum(1 for value in window_values if value <= exact_threshold)
            / len(window_values)
        )
        near_ratio = (
            sum(1 for value in window_values if value <= near_threshold)
            / len(window_values)
        )
        duration_seconds = len(window_values) / fps_for_time
        cadence_window = {
            "start_frame_index": start_index,
            "end_frame_index": start_index + len(window_values),
            "start_seconds_estimated": round(start_index / fps_for_time, 6),
            "end_seconds_estimated": round(
                (start_index + len(window_values)) / fps_for_time, 6
            ),
            "motion_threshold_mean_abs_diff_luma": round(cadence_motion_threshold, 6),
            "motion_transition_fraction": round(motion_fraction, 6),
            "visual_update_count": len(update_indexes),
            "visual_update_fps_estimated": round(
                len(update_indexes) / max(0.001, duration_seconds), 6
            ),
            "exact_duplicate_like_ratio": round(exact_ratio, 6),
            "near_duplicate_like_ratio": round(near_ratio, 6),
            "median_gap_between_visual_updates_frames": (
                round(statistics.median(update_gaps), 6) if update_gaps else None
            ),
            "max_gap_between_visual_updates_frames": max(update_gaps) if update_gaps else None,
        }
        cadence_window.update(motion_pattern)
        cadence_windows.append(cadence_window)

    cadence_windows.sort(
        key=lambda item: (
            float(item.get("motion_transition_fraction") or 0.0),
            float(item.get("visual_update_fps_estimated") or 0.0),
        ),
        reverse=True,
    )
    return cadence_windows, cadence_window_frames, cadence_step, cadence_motion_threshold
