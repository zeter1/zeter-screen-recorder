from ..shared import *


class TimerStateMixin:
    def set_rec_state(self, state):
        # Состояние записи видно по таймеру и подписи хода записи в главном окне,
        # а на плавающей панели — по индикатору. Отдельного бейджа в шапке нет.
        if state == "recording":
            self.rec_indicator_var.set("● Запись")
        elif state == "paused":
            self.rec_indicator_var.set("⏸ Пауза")
        elif state == "saving":
            self.rec_indicator_var.set("Сохраняю видео")
        else:
            self.rec_indicator_var.set("● Готово к записи")

        if vars(self).get("_trial_session"):
            self._sync_trial_timer(state)

    def update_timer(self):
        # До первого подтверждённого progress не подставляем wall clock:
        # при задержке запуска FFmpeg это приводило к скачку таймера назад.
        active = self.is_recording or getattr(self, "is_finalizing", False)
        seconds = float(self.recorded_seconds or 0.0) if active else 0.0
        if self.is_recording and not self.is_paused and self.segment_started_at is not None:
            try:
                seconds += max(0.0, float(self.current_segment_media_seconds or 0.0))
            except (TypeError, ValueError):
                pass

        total = int(seconds)
        hours = total // 3600
        minutes = (total % 3600) // 60
        secs = total % 60
        display = f"{hours:02d}:{minutes:02d}:{secs:02d}"
        if self.timer_var.get() != display:
            self.timer_var.set(display)

        if self.running:
            self.root.after(300, self.update_timer)
