from ..shared import *
from ..gui_dispatch import report_error
from ..components.annotation_overlay import AnnotationOverlay
from ..components.webcam_preview import WebcamPreviewWindow


class OverlayControlsMixin:
    def start_minimal_panel_mode(self):
        """Готовит плавающую панель и выбирает режим показа окна."""
        try:
            if not self.draw_enabled_var.get():
                self.draw_enabled_var.set(True)
        except Exception:
            pass

        panel_ok = False
        try:
            panel_ok = bool(self.show_annotation_overlay(open_toolbar=False))
        except Exception as exc:
            self.log_exception("start_minimal_panel_mode.show_annotation_overlay", exc)

        try:
            tray_ready = self.ensure_tray_icon()
        except Exception as exc:
            tray_ready = False
            self.log_exception("start_minimal_panel_mode.ensure_tray_icon", exc)

        if self.started_from_windows_startup and not panel_ok:
            self.show_recorder_window()
        if tray_ready is False:
            self.apply_tray_visibility(False)
        elif panel_ok:
            self.status_var.set("Выберите экран и звук для записи.")
        self.diagnostic_log("minimal_panel_mode_started", {
            "started_from_windows_startup": self.started_from_windows_startup,
            "floating_button_ready": panel_ok,
            "tray_icon_ready": tray_ready is True,
            "tray_setup_pending": tray_ready is None,
        }, level="INFO" if panel_ok else "WARN")

    def show_annotation_overlay(self, open_toolbar=True):
        if getattr(self, "_exiting", False):
            return False
        owner = self.annotation_overlay
        try:
            if owner is not None and getattr(owner, "_destroyed", False) is True:
                if not self.close_annotation_overlay():
                    self.status_var.set("Предыдущая плавающая панель ещё не освобождена. Повтори попытку позже.")
                    return False
                owner = self.annotation_overlay
            if owner is None:
                owner = AnnotationOverlay(self, initialize=False)
                self.annotation_overlay = owner
                owner.initialize_ui()
            owner.show_bubble_only()
            owner.update_record_controls()
            if open_toolbar:
                # При включении/старте один раз показываем панель, затем она сама свернётся.
                owner.show_toolbar()
                owner.schedule_toolbar_hide()
            self.status_var.set("Плавающая панель включена: наведи на индикатор ●, чтобы открыть кнопки записи и карандаши.")
            return True
        except Exception as exc:
            if owner is not None and self.annotation_overlay is owner:
                self.close_annotation_overlay()
            report_error(self, "show_annotation_overlay", exc)
            try:
                self.status_var.set(f"Не удалось открыть плавающую панель: {exc}")
            except Exception as status_exc:
                report_error(self, "show_annotation_overlay.status", status_exc)
            return False

    def close_annotation_overlay(self):
        owner = self.annotation_overlay
        if owner is None:
            return True
        try:
            released = owner.destroy()
        except Exception as exc:
            report_error(self, "close_annotation_overlay", exc)
            return False
        if released is True:
            if self.annotation_overlay is owner:
                self.annotation_overlay = None
            return True
        # Preserve the invalid owner for retry; never open a second owner.
        return False

    def toggle_webcam_preview(self):
        if getattr(self, "_exiting", False):
            return
        preview = getattr(self, "webcam_preview", None)
        if preview is not None:
            if preview.is_open():
                preview.close()
                return
            if preview.has_pending_resources():
                self.status_var.set("Предыдущая вебкамера ещё освобождается. Повтори попытку позже; при зависшем драйвере перезапусти приложение.")
                return

        try:
            preview = WebcamPreviewWindow(self)
            self.webcam_preview = preview
            if preview.is_open():
                preview.lift()
                self.status_var.set("Предпросмотр вебкамеры открыт.")
            else:
                self.webcam_preview = None
        except Exception as exc:
            self.status_var.set(f"Не удалось открыть вебкамеру: {exc}")
            try:
                messagebox.showerror("Вебкамера", f"Не удалось открыть вебкамеру:\n{exc}")
            except Exception:
                pass
        finally:
            try:
                if self.annotation_overlay is not None:
                    self.annotation_overlay.update_record_controls()
            except Exception:
                pass

    def close_webcam_preview(self):
        preview = getattr(self, "webcam_preview", None)
        if preview is not None:
            try:
                preview.close()
            except Exception:
                pass
        try:
            if self.annotation_overlay is not None:
                self.annotation_overlay.update_record_controls()
        except Exception:
            pass

    def on_webcam_preview_closed(self, preview=None):
        try:
            if preview is not None and self.webcam_preview is not preview:
                return
            if preview is not None and preview.has_pending_resources():
                # Keep the closed owner until the next open attempt.
                pass
            else:
                self.webcam_preview = None
            if hasattr(self, "status_var"):
                self.status_var.set("Предпросмотр вебкамеры закрыт.")
            if self.annotation_overlay is not None:
                self.annotation_overlay.update_record_controls()
        except Exception:
            pass
