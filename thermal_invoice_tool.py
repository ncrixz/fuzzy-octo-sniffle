#!/usr/bin/env python3
"""Thermal invoice enhancer and lossless-ish JPEG compressor.

Requires: pillow
"""
from __future__ import annotations

import os
import threading
import tkinter as tk
from dataclasses import dataclass
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageEnhance, ImageOps

SUPPORTED_EXTS = {".jpg", ".jpeg"}


@dataclass
class JobConfig:
    files: list[str]
    output_dir: str
    contrast: float
    apply_autocontrast: bool


def normalize_files(paths: list[str]) -> list[str]:
    normalized: list[str] = []
    for path in paths:
        if os.path.isdir(path):
            for entry in os.scandir(path):
                if entry.is_file() and os.path.splitext(entry.name.lower())[1] in SUPPORTED_EXTS:
                    normalized.append(entry.path)
        else:
            ext = os.path.splitext(path.lower())[1]
            if ext in SUPPORTED_EXTS:
                normalized.append(path)
    return sorted(set(normalized))


def enhance_image(image: Image.Image, contrast: float, apply_autocontrast: bool) -> Image.Image:
    processed = image.convert("L")
    if apply_autocontrast:
        processed = ImageOps.autocontrast(processed)
    enhancer = ImageEnhance.Contrast(processed)
    processed = enhancer.enhance(contrast)
    return processed.convert("RGB")


def save_lossless_jpeg(image: Image.Image, output_path: str) -> None:
    image.save(
        output_path,
        format="JPEG",
        optimize=True,
        quality=100,
        subsampling=0,
        progressive=True,
    )


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Thermal Invoice Enhancer")
        self.geometry("720x520")
        self.resizable(False, False)

        self.selected_paths: list[str] = []
        self.output_dir = tk.StringVar()
        self.contrast_value = tk.DoubleVar(value=1.8)
        self.autocontrast_value = tk.BooleanVar(value=True)

        self._build_ui()

    def _build_ui(self) -> None:
        header = ttk.Label(
            self,
            text="Enhance thermal invoice JPGs and recompress",
            font=("Arial", 16, "bold"),
        )
        header.pack(pady=(16, 8))

        actions_frame = ttk.Frame(self)
        actions_frame.pack(padx=16, pady=8, fill="x")

        ttk.Button(actions_frame, text="Select Files", command=self.select_files).pack(
            side="left",
            padx=4,
        )
        ttk.Button(actions_frame, text="Select Folder", command=self.select_folder).pack(
            side="left",
            padx=4,
        )
        ttk.Button(actions_frame, text="Clear", command=self.clear_selection).pack(
            side="left",
            padx=4,
        )

        output_frame = ttk.Frame(self)
        output_frame.pack(padx=16, pady=8, fill="x")

        ttk.Label(output_frame, text="Output folder:").pack(side="left")
        output_entry = ttk.Entry(output_frame, textvariable=self.output_dir, width=50)
        output_entry.pack(side="left", padx=6)
        ttk.Button(output_frame, text="Browse", command=self.select_output_folder).pack(
            side="left",
            padx=4,
        )

        options_frame = ttk.LabelFrame(self, text="Enhancement options")
        options_frame.pack(padx=16, pady=8, fill="x")

        ttk.Label(options_frame, text="Contrast:").grid(row=0, column=0, sticky="w", padx=6, pady=6)
        contrast_slider = ttk.Scale(
            options_frame,
            from_=1.0,
            to=3.0,
            variable=self.contrast_value,
            orient="horizontal",
            length=220,
        )
        contrast_slider.grid(row=0, column=1, sticky="w", padx=6, pady=6)
        contrast_label = ttk.Label(options_frame, textvariable=self.contrast_value)
        contrast_label.grid(row=0, column=2, sticky="w", padx=6)

        autocontrast_checkbox = ttk.Checkbutton(
            options_frame,
            text="Auto contrast first (recommended for faded receipts)",
            variable=self.autocontrast_value,
        )
        autocontrast_checkbox.grid(row=1, column=0, columnspan=3, sticky="w", padx=6, pady=6)

        list_frame = ttk.LabelFrame(self, text="Selected images")
        list_frame.pack(padx=16, pady=8, fill="both", expand=True)

        self.listbox = tk.Listbox(list_frame, height=10)
        self.listbox.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=6)

        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        scrollbar.pack(side="left", fill="y", pady=6)
        self.listbox.configure(yscrollcommand=scrollbar.set)

        self.status_label = ttk.Label(self, text="Select files or a folder to begin.")
        self.status_label.pack(pady=(4, 8))

        process_button = ttk.Button(self, text="Process Images", command=self.start_processing)
        process_button.pack(pady=(0, 16))

    def select_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Select JPG files",
            filetypes=[("JPEG files", "*.jpg *.jpeg")],
        )
        self._update_selection(list(paths))

    def select_folder(self) -> None:
        path = filedialog.askdirectory(title="Select folder with JPG files")
        if path:
            self._update_selection([path])

    def select_output_folder(self) -> None:
        path = filedialog.askdirectory(title="Select output folder")
        if path:
            self.output_dir.set(path)

    def clear_selection(self) -> None:
        self.selected_paths = []
        self.listbox.delete(0, tk.END)
        self.status_label.config(text="Selection cleared.")

    def _update_selection(self, paths: list[str]) -> None:
        normalized = normalize_files(paths)
        if not normalized:
            messagebox.showinfo("No images", "No JPG/JPEG images found in the selection.")
            return
        self.selected_paths = normalized
        self.listbox.delete(0, tk.END)
        for item in normalized:
            self.listbox.insert(tk.END, item)
        self.status_label.config(text=f"{len(normalized)} image(s) selected.")

    def start_processing(self) -> None:
        if not self.selected_paths:
            messagebox.showwarning("Missing input", "Please select at least one JPG file or folder.")
            return
        output_dir = self.output_dir.get().strip()
        if not output_dir:
            messagebox.showwarning("Missing output", "Please choose an output folder.")
            return
        if not os.path.isdir(output_dir):
            messagebox.showwarning("Invalid output", "Output folder does not exist.")
            return

        config = JobConfig(
            files=self.selected_paths,
            output_dir=output_dir,
            contrast=self.contrast_value.get(),
            apply_autocontrast=self.autocontrast_value.get(),
        )
        self.status_label.config(text="Processing images...")
        threading.Thread(target=self._process_job, args=(config,), daemon=True).start()

    def _process_job(self, config: JobConfig) -> None:
        successes = 0
        failures: list[str] = []
        for path in config.files:
            try:
                with Image.open(path) as img:
                    enhanced = enhance_image(img, config.contrast, config.apply_autocontrast)
                    base_name = os.path.splitext(os.path.basename(path))[0]
                    output_path = os.path.join(config.output_dir, f"{base_name}_enhanced.jpg")
                    save_lossless_jpeg(enhanced, output_path)
                successes += 1
            except Exception as exc:  # noqa: BLE001 - show error to user
                failures.append(f"{path}: {exc}")

        self.after(0, self._report_results, successes, failures)

    def _report_results(self, successes: int, failures: list[str]) -> None:
        if failures:
            messagebox.showwarning(
                "Completed with errors",
                f"Processed {successes} image(s).\n\nErrors:\n" + "\n".join(failures),
            )
            self.status_label.config(text=f"Completed with {len(failures)} error(s).")
        else:
            messagebox.showinfo("Success", f"Processed {successes} image(s) successfully.")
            self.status_label.config(text="Done.")


if __name__ == "__main__":
    app = App()
    app.mainloop()
