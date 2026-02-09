import os
import shutil
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from concurrent.futures import ThreadPoolExecutor, as_completed
import configparser

CHUNK_SIZE = 4 * 1024 * 1024  # 4 MB
MAX_THREADS = min(32, (os.cpu_count() or 1) * 2)
CONFIG_FILE = "config.ini"  # plik do zapamiętania ścieżek

class FileCopierGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Fast File Copier (Persistent GUI)")

        # SOURCE folder
        tk.Label(root, text="Source folder:").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        self.src_entry = tk.Entry(root, width=50)
        self.src_entry.grid(row=0, column=1, padx=5, pady=5)
        tk.Button(root, text="Browse", command=self.browse_src).grid(row=0, column=2, padx=5, pady=5)

        # DEST folder
        tk.Label(root, text="Destination folder:").grid(row=1, column=0, sticky="w", padx=5, pady=5)
        self.dst_entry = tk.Entry(root, width=50)
        self.dst_entry.grid(row=1, column=1, padx=5, pady=5)
        tk.Button(root, text="Browse", command=self.browse_dst).grid(row=1, column=2, padx=5, pady=5)

        # Progress bar
        self.progress = ttk.Progressbar(root, length=400)
        self.progress.grid(row=2, column=0, columnspan=3, padx=5, pady=15)

        # Status label
        self.status_label = tk.Label(root, text="Idle")
        self.status_label.grid(row=3, column=0, columnspan=3, padx=5, pady=5)

        # Start button
        self.start_btn = tk.Button(root, text="Start Copy", command=self.start_copy_thread)
        self.start_btn.grid(row=4, column=0, columnspan=3, pady=10)

        # Thread-safe counters
        self.total_files = 0
        self.processed_files = 0
        self.copied_files = 0
        self.lock = threading.Lock()

        # Wczytaj zapisane ścieżki
        self.load_config()

    # ----------------- CONFIG -----------------
    def load_config(self):
        self.config = configparser.ConfigParser()
        if os.path.exists(CONFIG_FILE):
            self.config.read(CONFIG_FILE)
            src = self.config.get("Paths", "source", fallback="")
            dst = self.config.get("Paths", "destination", fallback="")
            self.src_entry.insert(0, src)
            self.dst_entry.insert(0, dst)

    def save_config(self):
        if "Paths" not in self.config:
            self.config["Paths"] = {}
        self.config["Paths"]["source"] = self.src_entry.get()
        self.config["Paths"]["destination"] = self.dst_entry.get()
        with open(CONFIG_FILE, "w") as f:
            self.config.write(f)

    # ----------------- BROWSE -----------------
    def browse_src(self):
        folder = filedialog.askdirectory()
        if folder:
            self.src_entry.delete(0, tk.END)
            self.src_entry.insert(0, folder)
            self.save_config()

    def browse_dst(self):
        folder = filedialog.askdirectory()
        if folder:
            self.dst_entry.delete(0, tk.END)
            self.dst_entry.insert(0, folder)
            self.save_config()

    # ----------------- COPY -----------------
    def start_copy_thread(self):
        src = self.src_entry.get()
        dst = self.dst_entry.get()
        if not src or not dst:
            messagebox.showerror("Error", "Please select both source and destination folders.")
            return
        self.start_btn.config(state="disabled")
        self.save_config()  # zapisz ścieżki przy starcie
        threading.Thread(target=self.copy_files_multithreaded, args=(src, dst), daemon=True).start()

    def get_all_files(self, directory):
        files = []
        for root, _, filenames in os.walk(directory):
            for name in filenames:
                files.append(os.path.join(root, name))
        return files

    def should_copy(self, src_file, dst_file):
        if not os.path.exists(dst_file):
            return True
        if os.path.getsize(src_file) != os.path.getsize(dst_file):
            return True
        if int(os.path.getmtime(src_file)) != int(os.path.getmtime(dst_file)):
            return True
        return False

    def copy_file_chunked(self, src_file, dst_file):
        os.makedirs(os.path.dirname(dst_file), exist_ok=True)
        with open(src_file, "rb") as fsrc, open(dst_file, "wb") as fdst:
            while True:
                buf = fsrc.read(CHUNK_SIZE)
                if not buf:
                    break
                fdst.write(buf)
        shutil.copystat(src_file, dst_file)

    def process_file(self, src_file, dst_root, src_root):
        rel_path = os.path.relpath(src_file, src_root)
        dst_file = os.path.join(dst_root, rel_path)

        if self.should_copy(src_file, dst_file):
            self.copy_file_chunked(src_file, dst_file)
            status = f"Copied: {rel_path}"
            with self.lock:
                self.copied_files += 1
        else:
            status = f"Skipped: {rel_path}"

        with self.lock:
            self.processed_files += 1
            progress_percent = int((self.processed_files / self.total_files) * 100)
        self.root.after(0, self.update_progress, progress_percent, status)

    def update_progress(self, percent, status):
        self.progress['value'] = percent
        self.status_label.config(text=status)

    def copy_files_multithreaded(self, src, dst):
        files = self.get_all_files(src)
        self.total_files = len(files)
        if self.total_files == 0:
            messagebox.showinfo("Info", "No files found in source folder.")
            self.start_btn.config(state="normal")
            return

        self.processed_files = 0
        self.copied_files = 0

        with ThreadPoolExecutor(max_workers=MAX_THREADS) as executor:
            futures = [executor.submit(self.process_file, f, dst, src) for f in files]
            for _ in as_completed(futures):
                pass

        self.root.after(0, self.finish_copy)

    def finish_copy(self):
        self.status_label.config(text=f"Finished! {self.copied_files} files copied/updated.")
        messagebox.showinfo("Done", f"Copy finished!\nFiles copied/updated: {self.copied_files}")
        self.start_btn.config(state="normal")


if __name__ == "__main__":
    root = tk.Tk()
    app = FileCopierGUI(root)
    root.mainloop()
