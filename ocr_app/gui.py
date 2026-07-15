"""Giao diện Job Center cho OCR PDF."""

from __future__ import annotations

import os
import queue
import shutil
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .errors import AppError
from .error_reporting import build_error_report
from .formatting import format_bytes, format_duration
from .i18n import Translator
from .jobs import DATA_MARKER_NAME, JobStatus, JobStore, OCRJob
from .logging_utils import get_log_path, setup_logging
from .models import (
    OCRResult,
    ProgressPhase,
    ProgressUpdate,
    WorkerMessage,
    WorkerMessageKind,
)
from .ocr_service import OCRProcessor
from .page_ranges import parse_page_range
from .paths import build_output_paths
from .power import prevent_sleep
from .runtime import application_directory
from .settings import AppSettings
from .worker import OCRWorker, StopMode


class ChoiceDialog(tk.Toplevel):
    """Dialog có 2–3 nút với nhãn đúng ngữ cảnh."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        message: str,
        choices: list[tuple[str, str]],
    ) -> None:
        super().__init__(parent)
        self.result: str | None = None
        self.title(title)
        self.resizable(False, False)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        frame = ttk.Frame(self, padding=20)
        frame.grid(sticky="nsew")
        ttk.Label(frame, text=message, justify="left", wraplength=520).grid(
            row=0, column=0, columnspan=len(choices), sticky="w", pady=(0, 20)
        )
        for column, (value, label) in enumerate(choices):
            ttk.Button(
                frame,
                text=label,
                command=lambda selected=value: self._choose(selected),
            ).grid(row=1, column=column, padx=(8 if column else 0, 0))

        self.grab_set()
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def _choose(self, value: str) -> None:
        self.result = value
        self.destroy()


class ErrorDialog(tk.Toplevel):
    """Hộp lỗi gọn, có nút sao chép đầy đủ thông tin chẩn đoán."""

    def __init__(
        self,
        parent: tk.Misc,
        translator: Translator,
        message: str,
        report: str,
        log_path: Path,
    ) -> None:
        super().__init__(parent)
        self.report = report
        self.title(translator("error.generic.title"))
        self.resizable(False, False)
        self.transient(parent)
        frame = ttk.Frame(self, padding=20)
        frame.grid(sticky="nsew")
        ttk.Label(frame, text=message, wraplength=520, justify="left").grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(
            frame,
            text=translator("error.details", path=log_path),
            wraplength=520,
            foreground="#666666",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(12, 18))
        ttk.Button(
            frame,
            text=translator("action.copy_details"),
            command=self._copy,
        ).grid(row=2, column=0, sticky="w")
        ttk.Button(frame, text=translator("action.close"), command=self.destroy).grid(
            row=2, column=1, sticky="e", padx=(24, 0)
        )
        self.grab_set()
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def _copy(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.report)
        self.update()


class SetupDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, settings: AppSettings) -> None:
        super().__init__(parent)
        self.withdraw()
        self.settings = settings
        self.result = False
        self.translator = Translator(settings.language)
        self.language_var = tk.StringVar(
            value="Tiếng Việt" if settings.language == "vi" else "English"
        )
        self.data_var = tk.StringVar(value=settings.data_root)

        self.resizable(False, False)
        if parent.winfo_viewable():
            self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.frame = ttk.Frame(self, padding=24)
        self.frame.grid(sticky="nsew")
        self.frame.columnconfigure(0, weight=1)
        frame = self.frame

        self.title_label = ttk.Label(frame, font=("Segoe UI", 16, "bold"))
        self.title_label.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 20))
        self.language_label = ttk.Label(frame)
        self.language_label.grid(row=1, column=0, columnspan=2, sticky="w")
        language = ttk.Combobox(
            frame,
            textvariable=self.language_var,
            values=("Tiếng Việt", "English"),
            state="readonly",
            width=24,
        )
        language.grid(row=2, column=0, columnspan=2, sticky="w", pady=(5, 16))
        language.bind("<<ComboboxSelected>>", lambda event: self._language_changed())

        self.data_label = ttk.Label(frame)
        self.data_label.grid(row=3, column=0, columnspan=2, sticky="w")
        ttk.Entry(frame, textvariable=self.data_var, width=58).grid(
            row=4, column=0, sticky="ew", pady=(5, 0)
        )
        self.choose_button = ttk.Button(frame, command=self._choose_data_root)
        self.choose_button.grid(row=4, column=1, padx=(10, 0), pady=(5, 0))
        self.help_label = ttk.Label(frame, wraplength=540, foreground="#555555")
        self.help_label.grid(row=5, column=0, columnspan=2, sticky="w", pady=(8, 20))
        self.continue_button = ttk.Button(frame, command=self._save)
        self.continue_button.grid(row=6, column=1, sticky="e")
        self._apply_texts()
        self.after_idle(self._present)

    def _present(self) -> None:
        """Hiện dialog độc lập khi root first-run đang bị withdraw."""
        self.update_idletasks()
        parent = self.master
        if parent is not None and parent.winfo_viewable():
            x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
            y = (
                parent.winfo_rooty()
                + (parent.winfo_height() - self.winfo_height()) // 2
            )
        else:
            x = (self.winfo_screenwidth() - self.winfo_width()) // 2
            y = (self.winfo_screenheight() - self.winfo_height()) // 2
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.deiconify()
        self.lift()
        self.focus_force()
        self.grab_set()

    def _language_changed(self) -> None:
        self.translator.set_language(
            "vi" if self.language_var.get() == "Tiếng Việt" else "en"
        )
        self._apply_texts()

    def _apply_texts(self) -> None:
        tr = self.translator
        self.title(tr("setup.title"))
        self.title_label.configure(text=tr("setup.title"))
        self.language_label.configure(text=tr("settings.language"))
        self.data_label.configure(text=tr("settings.data_root"))
        self.choose_button.configure(text=tr("output.choose"))
        self.help_label.configure(text=tr("setup.data_help"))
        self.continue_button.configure(text=tr("action.continue"))

    def _choose_data_root(self) -> None:
        selected = filedialog.askdirectory(
            title=self.translator("settings.data_root"), parent=self
        )
        if selected:
            self.data_var.set(selected)

    def _save(self) -> None:
        value = self.data_var.get().strip()
        if not value:
            messagebox.showerror(
                self.translator("settings.data_root"),
                self.translator("setup.data_help"),
                parent=self,
            )
            return
        try:
            root = Path(value).expanduser().resolve()
            root.mkdir(parents=True, exist_ok=True)
            probe = root / ".ocr-write-test"
            probe.write_bytes(b"")
            probe.unlink()
        except OSError as exc:
            messagebox.showerror(
                self.translator("settings.data_root"), str(exc), parent=self
            )
            return
        self.settings.language = self.translator.language
        self.settings.data_root = str(root)
        try:
            self.settings.save()
        except AppError as exc:
            messagebox.showerror(
                self.translator("error.generic.title"),
                exc.localized(self.translator.language),
                parent=self,
            )
            return
        self.result = True
        self.destroy()


class SettingsDialog(SetupDialog):
    def __init__(self, parent: tk.Misc, settings: AppSettings, store: JobStore) -> None:
        self.store = store
        self.data_size = store.data_size()
        self.reclaimable_size = store.reclaimable_size()
        self._original_prevent_sleep = settings.prevent_sleep
        self._original_notifications = settings.show_notifications
        self.prevent_sleep_var = tk.BooleanVar(
            master=parent, value=settings.prevent_sleep
        )
        self.notifications_var = tk.BooleanVar(
            master=parent, value=settings.show_notifications
        )
        super().__init__(parent, settings)
        self.prevent_sleep_check = ttk.Checkbutton(
            self.frame, variable=self.prevent_sleep_var
        )
        self.prevent_sleep_check.grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(0, 8)
        )
        self.notifications_check = ttk.Checkbutton(
            self.frame, variable=self.notifications_var
        )
        self.notifications_check.grid(row=7, column=0, columnspan=2, sticky="w")
        self.clean_button = ttk.Button(self.frame, command=self._clean_data)
        self.clean_button.grid(row=8, column=0, sticky="w", pady=(18, 0))
        self.continue_button.grid_configure(row=8, pady=(18, 0))
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self._apply_texts()

    def _apply_texts(self) -> None:
        super()._apply_texts()
        tr = self.translator
        self.title(tr("settings.title"))
        self.title_label.configure(text=tr("settings.title"))
        self.help_label.configure(
            text=(
                f"{tr('settings.data_help')}\n"
                f"{tr('settings.data_used', size=format_bytes(self.data_size))}\n"
                f"{tr('settings.data_reclaimable', size=format_bytes(self.reclaimable_size))}"
            )
        )
        self.continue_button.configure(text=tr("action.save"))
        if hasattr(self, "prevent_sleep_check"):
            self.prevent_sleep_check.configure(text=tr("settings.prevent_sleep"))
            self.notifications_check.configure(text=tr("settings.notifications"))
            self.clean_button.configure(
                text=tr("action.clean_data"),
                state="normal" if self.reclaimable_size else "disabled",
            )

    def _clean_data(self) -> None:
        if not self.reclaimable_size:
            return
        if not messagebox.askyesno(
            self.translator("settings.clean.title"),
            self.translator("settings.clean.message"),
            parent=self,
        ):
            return
        try:
            freed = self.store.cleanup_reclaimable()
        except AppError as exc:
            messagebox.showerror(
                self.translator("error.generic.title"),
                exc.localized(self.translator.language),
                parent=self,
            )
            return
        self.data_size = self.store.data_size()
        self.reclaimable_size = self.store.reclaimable_size()
        self._apply_texts()
        messagebox.showinfo(
            self.translator("settings.title"),
            self.translator("settings.clean.done", size=format_bytes(freed)),
            parent=self,
        )

    def _save(self) -> None:
        self.settings.prevent_sleep = self.prevent_sleep_var.get()
        self.settings.show_notifications = self.notifications_var.get()
        super()._save()

    def _cancel(self) -> None:
        self.settings.prevent_sleep = self._original_prevent_sleep
        self.settings.show_notifications = self._original_notifications
        self.destroy()


class HelpDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, translator: Translator) -> None:
        super().__init__(parent)
        self.title(translator("help.title"))
        self.geometry("620x430")
        self.minsize(520, 360)
        self.transient(parent)
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame, text=translator("help.title"), font=("Segoe UI", 16, "bold")
        ).pack(anchor="w", pady=(0, 16))
        text = tk.Text(frame, wrap="word", font=("Segoe UI", 10), padx=10, pady=10)
        text.pack(fill="both", expand=True)
        text.insert("1.0", translator("help.content"))
        text.configure(state="disabled")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(
            buttons,
            text=translator("help.sample"),
            command=lambda: self._open_sample(translator),
        ).pack(side="left")
        ttk.Button(buttons, text=translator("action.close"), command=self.destroy).pack(
            side="right"
        )
        ttk.Label(
            buttons,
            text=translator("help.version", version=__version__),
            foreground="#666666",
        ).pack(side="right", padx=(0, 14))

    def _open_sample(self, translator: Translator) -> None:
        base_dir = application_directory()
        candidates = (
            base_dir / "samples" / "OCR-PDF-Sample.pdf",
            base_dir / "output" / "pdf" / "OCR-PDF-Sample.pdf",
        )
        sample = next((path for path in candidates if path.is_file()), None)
        try:
            if sample is None:
                raise FileNotFoundError("OCR-PDF-Sample.pdf")
            os.startfile(sample)  # type: ignore[attr-defined]
        except OSError:
            messagebox.showerror(
                translator("error.generic.title"),
                translator("error.sample_missing"),
                parent=self,
            )


class OCRApplication:
    POLL_INTERVAL_MS = 100

    def __init__(self, root: tk.Tk, settings: AppSettings) -> None:
        self.root = root
        self.settings = settings
        self.translator = Translator(settings.language)
        self.store = JobStore(Path(settings.data_root))
        setup_logging(Path(settings.data_root), force=True)
        self.processor = OCRProcessor(base_dir=application_directory())
        self.message_queue: queue.Queue[WorkerMessage] = queue.Queue()
        self.worker: OCRWorker | None = None
        self.active_job: OCRJob | None = None
        self.pending_start_job_id: str | None = None
        self.close_when_finished = False
        self.jobs: dict[str, OCRJob] = {
            job.id: job for job in self.store.load_all(recover_interrupted=True)
        }

        self.source_var = tk.StringVar()
        self.page_mode_var = tk.StringVar(value="all")
        self.page_range_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.ocr_language_var = tk.StringVar()
        self.status_var = tk.StringVar()
        self.eta_var = tk.StringVar()
        self._active_display_count: int | None = None

        self.root.geometry("940x720")
        self.root.minsize(820, 620)
        self._build_ui()
        self._apply_texts()
        self._refresh_jobs()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(self.POLL_INTERVAL_MS, self._poll_worker_messages)

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=18)
        container.grid(row=0, column=0, sticky="nsew")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(3, weight=1)

        header = ttk.Frame(container)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        self.title_label = ttk.Label(header, font=("Segoe UI", 19, "bold"))
        self.title_label.grid(row=0, column=0, sticky="w")
        self.help_button = ttk.Button(header, command=self._show_help)
        self.help_button.grid(row=0, column=1, padx=(8, 0))
        self.settings_button = ttk.Button(header, command=self._show_settings)
        self.settings_button.grid(row=0, column=2, padx=(8, 0))

        self.new_frame = ttk.LabelFrame(container, padding=12)
        self.new_frame.grid(row=1, column=0, sticky="ew", pady=(16, 0))
        self.new_frame.columnconfigure(1, weight=1)
        self.source_label = ttk.Label(self.new_frame)
        self.source_label.grid(row=0, column=0, sticky="w")
        self.source_entry = ttk.Entry(
            self.new_frame, textvariable=self.source_var, state="readonly"
        )
        self.source_entry.grid(row=0, column=1, sticky="ew", padx=(10, 8))
        self.source_button = ttk.Button(self.new_frame, command=self._choose_source)
        self.source_button.grid(row=0, column=2)

        self.ocr_language_label = ttk.Label(self.new_frame)
        self.ocr_language_label.grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.ocr_language_combo = ttk.Combobox(
            self.new_frame,
            textvariable=self.ocr_language_var,
            state="readonly",
            width=28,
        )
        self.ocr_language_combo.grid(
            row=1, column=1, sticky="w", padx=(10, 8), pady=(10, 0)
        )

        self.pages_label = ttk.Label(self.new_frame)
        self.pages_label.grid(row=2, column=0, sticky="w", pady=(10, 0))
        pages_frame = ttk.Frame(self.new_frame)
        pages_frame.grid(row=2, column=1, columnspan=2, sticky="ew", pady=(10, 0))
        self.all_pages_radio = ttk.Radiobutton(
            pages_frame,
            variable=self.page_mode_var,
            value="all",
            command=self._update_page_entry,
        )
        self.all_pages_radio.grid(row=0, column=0, sticky="w")
        self.custom_pages_radio = ttk.Radiobutton(
            pages_frame,
            variable=self.page_mode_var,
            value="custom",
            command=self._update_page_entry,
        )
        self.custom_pages_radio.grid(row=0, column=1, sticky="w", padx=(18, 8))
        self.page_entry = ttk.Entry(pages_frame, textvariable=self.page_range_var)
        self.page_entry.grid(row=0, column=2, sticky="ew")
        pages_frame.columnconfigure(2, weight=1)

        self.output_label = ttk.Label(self.new_frame)
        self.output_label.grid(row=3, column=0, sticky="w", pady=(10, 0))
        self.output_entry = ttk.Entry(
            self.new_frame, textvariable=self.output_var, state="readonly"
        )
        self.output_entry.grid(row=3, column=1, sticky="ew", padx=(10, 8), pady=(10, 0))
        self.output_button = ttk.Button(self.new_frame, command=self._choose_output)
        self.output_button.grid(row=3, column=2, pady=(10, 0))
        self.start_button = ttk.Button(self.new_frame, command=self._create_job)
        self.start_button.grid(row=4, column=2, sticky="e", pady=(12, 0))

        progress_frame = ttk.Frame(container)
        progress_frame.grid(row=2, column=0, sticky="ew", pady=(14, 0))
        progress_frame.columnconfigure(0, weight=1)
        ttk.Label(progress_frame, textvariable=self.status_var).grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(progress_frame, textvariable=self.eta_var).grid(
            row=0, column=1, sticky="e"
        )
        self.progress_bar = ttk.Progressbar(
            progress_frame, maximum=1, value=0, mode="determinate"
        )
        self.progress_bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        controls = ttk.Frame(progress_frame)
        controls.grid(row=2, column=0, columnspan=2, sticky="e", pady=(8, 0))
        self.pause_button = ttk.Button(
            controls, command=self._pause_active, state="disabled"
        )
        self.pause_button.grid(row=0, column=0, padx=(0, 8))
        self.cancel_button = ttk.Button(
            controls, command=self._cancel_active, state="disabled"
        )
        self.cancel_button.grid(row=0, column=1)

        jobs_frame = ttk.Frame(container)
        jobs_frame.grid(row=3, column=0, sticky="nsew", pady=(16, 0))
        jobs_frame.columnconfigure(0, weight=1)
        jobs_frame.rowconfigure(1, weight=1)
        self.jobs_label = ttk.Label(jobs_frame, font=("Segoe UI", 12, "bold"))
        self.jobs_label.grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.jobs_tree = ttk.Treeview(
            jobs_frame,
            columns=("status", "language", "progress", "updated"),
            show="tree headings",
            selectmode="browse",
        )
        self.jobs_tree.grid(row=1, column=0, sticky="nsew")
        self.jobs_tree.column("#0", width=290, minwidth=190)
        self.jobs_tree.column("status", width=115, anchor="center")
        self.jobs_tree.column("language", width=130, anchor="center")
        self.jobs_tree.column("progress", width=110, anchor="center")
        self.jobs_tree.column("updated", width=145, anchor="center")
        scrollbar = ttk.Scrollbar(
            jobs_frame, orient="vertical", command=self.jobs_tree.yview
        )
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.jobs_tree.configure(yscrollcommand=scrollbar.set)
        self.jobs_tree.bind("<<TreeviewSelect>>", lambda event: self._job_selected())

        job_controls = ttk.Frame(jobs_frame)
        job_controls.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        job_controls.columnconfigure(0, weight=1)
        self.open_button = ttk.Button(
            job_controls, command=self._open_selected_output, state="disabled"
        )
        self.open_button.grid(row=0, column=0, sticky="w")
        self.resume_button = ttk.Button(
            job_controls, command=self._resume_selected, state="disabled"
        )
        self.resume_button.grid(row=0, column=1, padx=(0, 8))
        self.delete_button = ttk.Button(
            job_controls, command=self._delete_selected, state="disabled"
        )
        self.delete_button.grid(row=0, column=2)
        self._update_page_entry()

    def _apply_texts(self) -> None:
        tr = self.translator
        self.root.title(tr("app.title"))
        self.title_label.configure(text=tr("app.title"))
        self.help_button.configure(text=tr("nav.help"))
        self.settings_button.configure(text=tr("nav.settings"))
        self.new_frame.configure(text=tr("action.new_job"))
        self.source_label.configure(text=tr("source.label"))
        self.source_button.configure(text=tr("source.choose"))
        self.ocr_language_label.configure(text=tr("ocr_language.label"))
        self.ocr_language_combo.configure(
            values=(
                tr("ocr_language.eng"),
                tr("ocr_language.vie"),
                tr("ocr_language.eng_vie"),
            )
        )
        self.ocr_language_var.set(self._ocr_language_text(self.settings.ocr_language))
        self.pages_label.configure(text=tr("pages.label"))
        self.all_pages_radio.configure(text=tr("pages.all"))
        self.custom_pages_radio.configure(text=tr("pages.custom"))
        self.output_label.configure(text=tr("output.label"))
        self.output_button.configure(text=tr("output.choose"))
        self.start_button.configure(text=tr("action.start"))
        self.pause_button.configure(text=tr("action.pause"))
        self.cancel_button.configure(text=tr("action.cancel"))
        self.jobs_label.configure(text=tr("nav.jobs"))
        self.jobs_tree.heading("#0", text=tr("source.label"))
        self.jobs_tree.heading("status", text=tr("jobs.status"))
        self.jobs_tree.heading("language", text=tr("jobs.language"))
        self.jobs_tree.heading("progress", text=tr("pages.label"))
        self.jobs_tree.heading("updated", text=tr("status.recent"))
        self.open_button.configure(text=tr("action.open_output"))
        self.resume_button.configure(text=tr("action.resume"))
        self.delete_button.configure(text=tr("action.delete"))
        range_examples = {
            Translator("vi")("pages.example"),
            Translator("en")("pages.example"),
        }
        if (
            self.page_mode_var.get() == "custom"
            and self.page_range_var.get() in range_examples
        ):
            self.page_range_var.set(tr("pages.example"))
        if self.worker is None:
            self.status_var.set(tr("status.ready"))
            self.eta_var.set("")

    def _choose_source(self) -> None:
        selected = filedialog.askopenfilename(
            title=self.translator("source.choose"),
            filetypes=(("PDF", "*.pdf"), ("All files", "*.*")),
            parent=self.root,
        )
        if selected:
            source = Path(selected)
            self.source_var.set(str(source))
            remembered_text = self.settings.last_output_directory.strip()
            remembered = Path(remembered_text) if remembered_text else None
            output = remembered if remembered and remembered.is_dir() else source.parent
            self.output_var.set(str(output))

    def _ocr_language_text(self, code: str) -> str:
        key = {
            "eng": "ocr_language.eng",
            "vie": "ocr_language.vie",
            "eng+vie": "ocr_language.eng_vie",
        }.get(code, "ocr_language.eng")
        return self.translator(key)

    def _selected_ocr_language(self) -> str:
        selected = self.ocr_language_var.get()
        for code in ("eng", "vie", "eng+vie"):
            if selected == self._ocr_language_text(code):
                return code
        return "eng"

    def _choose_output(self) -> None:
        selected = filedialog.askdirectory(
            title=self.translator("output.label"), parent=self.root
        )
        if selected:
            self.output_var.set(selected)
            self.settings.last_output_directory = selected
            try:
                self.settings.save()
            except AppError as exc:
                self._show_error(exc)

    def _update_page_entry(self) -> None:
        self.page_entry.configure(
            state="normal" if self.page_mode_var.get() == "custom" else "disabled"
        )
        if self.page_mode_var.get() == "custom" and not self.page_range_var.get():
            self.page_range_var.set(self.translator("pages.example"))

    def _create_job(self) -> None:
        if not self.source_var.get().strip():
            messagebox.showerror(
                self.translator("error.no_source.title"),
                self.translator("error.no_source.message"),
                parent=self.root,
            )
            return
        try:
            source, total_pages = self.processor.inspect(Path(self.source_var.get()))
            range_text = (
                self.page_range_var.get().strip()
                if self.page_mode_var.get() == "custom"
                else ""
            )
            if range_text == self.translator("pages.example"):
                range_text = ""
            selected_pages = parse_page_range(range_text, total_pages)
            output_root = Path(self.output_var.get() or source.parent)
            output_path = build_output_paths(source, output_root).searchable_pdf
            ocr_language = self._selected_ocr_language()
            job = self.store.create(
                source,
                total_pages,
                selected_pages,
                output_path,
                ocr_language=ocr_language,
            )
            self.settings.ocr_language = ocr_language
            self.settings.save()
        except AppError as exc:
            self._show_error(exc)
            return
        self.jobs[job.id] = job
        self._refresh_jobs(select_id=job.id)

        if self.worker and self.worker.is_alive() and self.active_job:
            choice = self._ask_running_job(self.active_job, job)
            if choice == "queue":
                job.status = JobStatus.QUEUED
                self.store.save(job)
            elif choice == "pause_start":
                self.pending_start_job_id = job.id
                self._pause_active()
            else:
                self.store.delete(job.id)
                self.jobs.pop(job.id, None)
            self._refresh_jobs()
            return
        self._start_job(job)

    def _ask_running_job(self, active: OCRJob, new: OCRJob) -> str | None:
        dialog = ChoiceDialog(
            self.root,
            self.translator("dialog.running.title"),
            self.translator(
                "dialog.running.message",
                active=active.source.name,
                new=new.source.name,
            ),
            [
                ("back", self.translator("action.back")),
                ("queue", self.translator("action.queue")),
                ("pause_start", self.translator("action.pause_start")),
            ],
        )
        self.root.wait_window(dialog)
        return dialog.result

    def _start_job(self, job: OCRJob) -> None:
        if self.worker and self.worker.is_alive():
            return
        try:
            job = self.store.load(job.id)
        except AppError as exc:
            self._show_error(exc)
            return
        self.jobs[job.id] = job
        self.active_job = job
        self._active_display_count = job.progress_count
        self.worker = OCRWorker(self.processor, self.store, job, self.message_queue)
        self._set_running(True)
        if self.settings.prevent_sleep:
            prevent_sleep(True)
        self.progress_bar.configure(
            maximum=len(job.selected_pages), value=job.progress_count
        )
        self.status_var.set(
            self.translator(
                "status.processing",
                done=max(job.progress_count, 0),
                total=len(job.selected_pages),
            )
        )
        self.worker.start()
        self._refresh_jobs(select_id=job.id)

    def _pause_active(self) -> None:
        if self.worker and self.worker.is_alive():
            self.worker.request_stop(StopMode.PAUSE)
            self.pause_button.configure(state="disabled")
            self.status_var.set(self.translator("status.pausing"))

    def _cancel_active(self) -> bool:
        if not self.worker or not self.active_job:
            return False
        if not messagebox.askyesno(
            self.translator("dialog.cancel.title"),
            self.translator(
                "dialog.cancel.message", filename=self.active_job.source.name
            ),
            parent=self.root,
        ):
            return False
        self.worker.request_stop(StopMode.CANCEL)
        self.pause_button.configure(state="disabled")
        self.cancel_button.configure(state="disabled")
        return True

    def _resume_selected(self) -> None:
        job = self._selected_job()
        if job is None or job.status is JobStatus.COMPLETED:
            return
        if self.worker and self.worker.is_alive() and self.active_job:
            choice = self._ask_running_job(self.active_job, job)
            if choice == "queue":
                job.status = JobStatus.QUEUED
                self.store.save(job)
            elif choice == "pause_start":
                self.pending_start_job_id = job.id
                self._pause_active()
            self._refresh_jobs(select_id=job.id)
            return
        self._start_job(job)

    def _delete_selected(self) -> None:
        job = self._selected_job()
        if job is None:
            return
        if self.active_job and job.id == self.active_job.id and self.worker:
            self._cancel_active()
            return
        size = self.store.data_size(job.id)
        if not messagebox.askyesno(
            self.translator("dialog.delete.title"),
            self.translator(
                "dialog.delete.message",
                filename=job.source.name,
                done=job.progress_count,
                total=len(job.selected_pages),
                size=format_bytes(size),
            ),
            parent=self.root,
        ):
            return
        try:
            self.store.delete(job.id)
        except AppError as exc:
            self._show_error(exc)
            return
        self.jobs.pop(job.id, None)
        self._refresh_jobs()

    def _selected_job(self) -> OCRJob | None:
        selection = self.jobs_tree.selection()
        if not selection:
            return None
        return self.jobs.get(selection[0])

    def _job_selected(self) -> None:
        job = self._selected_job()
        if job is None:
            self.resume_button.configure(state="disabled")
            self.delete_button.configure(state="disabled")
            self.open_button.configure(state="disabled")
            return
        resumable = job.status in {
            JobStatus.QUEUED,
            JobStatus.PAUSED,
            JobStatus.INTERRUPTED,
            JobStatus.NEEDS_ATTENTION,
        }
        self.resume_button.configure(state="normal" if resumable else "disabled")
        self.delete_button.configure(state="normal")
        self.open_button.configure(
            state="normal" if job.output.is_file() else "disabled"
        )

    def _status_text(self, status: JobStatus) -> str:
        key = {
            JobStatus.QUEUED: "status.queued",
            JobStatus.RUNNING: "status.running",
            JobStatus.PAUSED: "status.paused",
            JobStatus.INTERRUPTED: "status.interrupted",
            JobStatus.FINALIZING: "status.finalizing",
            JobStatus.COMPLETED: "status.completed",
            JobStatus.NEEDS_ATTENTION: "status.needs_attention",
        }[status]
        if status is JobStatus.PAUSED:
            return (
                self.translator("status.paused", done="", total="")
                .split("·")[0]
                .strip()
            )
        return self.translator(key)

    def _refresh_jobs(self, select_id: str | None = None) -> None:
        current = select_id
        if current is None and self.jobs_tree.selection():
            current = self.jobs_tree.selection()[0]
        for item in self.jobs_tree.get_children():
            self.jobs_tree.delete(item)
        ordered = sorted(
            self.jobs.values(), key=lambda value: value.updated_at, reverse=True
        )
        for job in ordered:
            try:
                updated = datetime.fromisoformat(job.updated_at)
                updated_text = updated.strftime(
                    "%d/%m/%Y %H:%M"
                    if self.settings.language == "vi"
                    else "%Y-%m-%d %H:%M"
                )
            except ValueError:
                updated_text = job.updated_at
            self.jobs_tree.insert(
                "",
                "end",
                iid=job.id,
                text=job.source.name,
                values=(
                    self._status_text(job.status),
                    self._ocr_language_text(job.ocr_language),
                    self.translator(
                        "jobs.progress",
                        done=(
                            self._active_display_count
                            if self.active_job
                            and job.id == self.active_job.id
                            and self._active_display_count is not None
                            else job.progress_count
                        ),
                        total=len(job.selected_pages),
                    ),
                    updated_text,
                ),
            )
        if current and self.jobs_tree.exists(current):
            self.jobs_tree.selection_set(current)
            self.jobs_tree.see(current)
        self._job_selected()

    def _set_running(self, running: bool) -> None:
        state = "disabled" if running else "normal"
        # Vẫn cho tạo job mới để user có thể thêm vào hàng chờ hoặc tạm dừng
        # job hiện tại và chuyển sang file vừa chọn.
        self.start_button.configure(state="normal")
        self.settings_button.configure(state=state)
        self.pause_button.configure(state="normal" if running else "disabled")
        self.cancel_button.configure(state="normal" if running else "disabled")

    def _poll_worker_messages(self) -> None:
        try:
            while True:
                self._handle_worker_message(self.message_queue.get_nowait())
        except queue.Empty:
            pass
        try:
            exists = bool(self.root.winfo_exists())
        except tk.TclError:
            exists = False
        if exists:
            self.root.after(self.POLL_INTERVAL_MS, self._poll_worker_messages)

    def _handle_worker_message(self, message: WorkerMessage) -> None:
        if message.kind is WorkerMessageKind.PROGRESS:
            self._update_progress(message.payload)  # type: ignore[arg-type]
            return

        worker = self.worker
        finished_job = worker.job if worker else self.active_job
        self.worker = None
        self.active_job = None
        self._active_display_count = None
        self._set_running(False)
        prevent_sleep(False)

        if finished_job is not None and finished_job.id in self.jobs:
            try:
                self.jobs[finished_job.id] = self.store.load(finished_job.id)
            except AppError:
                self.jobs.pop(finished_job.id, None)

        if message.kind is WorkerMessageKind.SUCCESS and isinstance(
            message.payload, OCRResult
        ):
            result = message.payload
            self.status_var.set(self.translator("status.completed"))
            self.progress_bar.configure(
                maximum=len(result.selected_pages), value=len(result.selected_pages)
            )
            has_queued_job = any(
                job.status is JobStatus.QUEUED for job in self.jobs.values()
            )
            if (
                self.settings.show_notifications
                and not has_queued_job
                and not self.close_when_finished
            ):
                messagebox.showinfo(
                    self.translator("dialog.completed.title"),
                    self.translator(
                        "dialog.completed.message", path=result.outputs.searchable_pdf
                    ),
                    parent=self.root,
                )
        elif message.kind is WorkerMessageKind.PAUSED and isinstance(
            message.payload, OCRJob
        ):
            job = message.payload
            self.status_var.set(
                self.translator(
                    "status.paused",
                    done=job.progress_count,
                    total=len(job.selected_pages),
                )
            )
            if not self.close_when_finished and self.pending_start_job_id is None:
                messagebox.showinfo(
                    self.translator("dialog.paused.title"),
                    self.translator(
                        "dialog.paused.message",
                        filename=job.source.name,
                        done=job.progress_count,
                        total=len(job.selected_pages),
                    ),
                    parent=self.root,
                )
        elif message.kind is WorkerMessageKind.CANCELLED:
            if finished_job:
                self.jobs.pop(finished_job.id, None)
            self.status_var.set(self.translator("status.ready"))
        elif message.kind is WorkerMessageKind.ERROR:
            payload = message.payload
            exc = payload[1] if isinstance(payload, tuple) else payload
            self.status_var.set(self.translator("status.failed"))
            self._show_error(exc if isinstance(exc, AppError) else AppError(str(exc)))

        self.eta_var.set("")
        self._refresh_jobs()
        if self.close_when_finished:
            self.root.destroy()
            return
        if self.pending_start_job_id:
            job_id = self.pending_start_job_id
            self.pending_start_job_id = None
            if job_id in self.jobs:
                self.root.after(100, lambda: self._start_job(self.jobs[job_id]))
            return
        if message.kind in {WorkerMessageKind.SUCCESS, WorkerMessageKind.CANCELLED}:
            self.root.after(200, self._start_next_queued)

    def _update_progress(self, update: ProgressUpdate) -> None:
        total = max(update.total_pages, 1)
        if update.phase is ProgressPhase.VALIDATING:
            self.status_var.set(self.translator("status.preparing"))
        elif update.phase is ProgressPhase.MERGING:
            self.status_var.set(self.translator("status.finalizing"))
        else:
            display = (
                update.completed_pages
                if update.phase is ProgressPhase.PAGE_COMPLETE
                else min(update.completed_pages + 1, total)
            )
            self.status_var.set(
                self.translator("status.processing", done=display, total=total)
            )
            self._active_display_count = display
        self.progress_bar.configure(maximum=total, value=update.completed_pages)
        if self.active_job:
            remaining = self.active_job.estimated_remaining_seconds
            if remaining is not None:
                self.eta_var.set(
                    self.translator(
                        "status.remaining",
                        value=format_duration(remaining, self.settings.language),
                    )
                )
            self.jobs[self.active_job.id] = self.active_job
            self._refresh_jobs(select_id=self.active_job.id)

    def _start_next_queued(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        queued = sorted(
            (job for job in self.jobs.values() if job.status is JobStatus.QUEUED),
            key=lambda job: job.created_at,
        )
        if queued:
            self._start_job(queued[0])

    def _open_selected_output(self) -> None:
        job = self._selected_job()
        if job is None or not job.output.is_file():
            return
        try:
            os.startfile(job.output.parent)  # type: ignore[attr-defined]
        except OSError as exc:
            self._show_error(AppError("Không thể mở thư mục kết quả.", str(exc)))

    def _show_help(self) -> None:
        HelpDialog(self.root, self.translator)

    def _show_settings(self) -> None:
        old_root = Path(self.settings.data_root).resolve()
        dialog = SettingsDialog(self.root, self.settings, self.store)
        self.root.wait_window(dialog)
        if not dialog.result:
            return
        new_root = Path(self.settings.data_root).resolve()
        if new_root != old_root:
            if new_root.is_relative_to(old_root):
                self.settings.data_root = str(old_root)
                self.settings.save()
                messagebox.showerror(
                    self.translator("settings.data_root"),
                    self.translator("settings.data_nested"),
                    parent=self.root,
                )
                return
            try:
                # Copy trước, chỉ xóa bản cũ sau khi store và logging ở vị trí
                # mới đã hoạt động. Nhờ vậy lỗi giữa chừng không làm mất job/log.
                for name in ("jobs", "logs"):
                    source_directory = old_root / name
                    if source_directory.is_dir():
                        shutil.copytree(
                            source_directory,
                            new_root / name,
                            dirs_exist_ok=True,
                        )
            except OSError as exc:
                self.settings.data_root = str(old_root)
                self.settings.save()
                self._show_error(
                    AppError("Không thể di chuyển dữ liệu OCR.", str(exc))
                )
                return
            self.store = JobStore(new_root)
            setup_logging(new_root, force=True)
            if (old_root / DATA_MARKER_NAME).is_file():
                old_data_remains = False
                for name in ("jobs", "logs"):
                    old_directory = old_root / name
                    try:
                        if old_directory.is_dir():
                            shutil.rmtree(old_directory)
                    except OSError:
                        # Dữ liệu đã copy an toàn; lần dọn sau hoặc uninstall vẫn
                        # có thể xử lý phần cũ nếu Windows còn giữ file log.
                        old_data_remains = True
                if not old_data_remains:
                    try:
                        (old_root / DATA_MARKER_NAME).unlink(missing_ok=True)
                        old_root.rmdir()
                    except OSError:
                        pass
        self.translator.set_language(self.settings.language)
        self._apply_texts()
        self.jobs = {job.id: job for job in self.store.load_all()}
        self._refresh_jobs()

    def _show_error(self, exc: AppError) -> None:
        message = exc.localized(self.settings.language)
        log_path = get_log_path(Path(self.settings.data_root))
        dialog = ErrorDialog(
            self.root,
            self.translator,
            message,
            build_error_report(exc, message, log_path, __version__),
            log_path,
        )
        self.root.wait_window(dialog)

    def _on_close(self) -> None:
        if self.worker and self.worker.is_alive() and self.active_job:
            dialog = ChoiceDialog(
                self.root,
                self.translator("dialog.running.title"),
                self.translator(
                    "dialog.close.message", filename=self.active_job.source.name
                ),
                [
                    ("continue", self.translator("action.continue")),
                    ("pause", self.translator("dialog.pause_exit")),
                    ("cancel", self.translator("action.cancel")),
                ],
            )
            self.root.wait_window(dialog)
            if dialog.result == "pause":
                self.close_when_finished = True
                self._pause_active()
            elif dialog.result == "cancel":
                if self._cancel_active():
                    self.close_when_finished = True
            return
        self.root.destroy()


def run_gui() -> None:
    root = tk.Tk()
    try:
        style = ttk.Style(root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except tk.TclError:
        pass

    settings = AppSettings.load()
    if not settings.configured:
        root.withdraw()
        setup = SetupDialog(root, settings)
        root.wait_window(setup)
        if not setup.result:
            root.destroy()
            return
        root.deiconify()
    OCRApplication(root, settings)
    root.mainloop()
