"""Double-click on Windows to open the dashboard without a command window. On macOS use Start_Assistant.command."""
import os
import runpy
import sys
import traceback
from pathlib import Path

root = Path(__file__).resolve().parent
os.chdir(root)
sys.path.insert(0, str(root))
try:
    runpy.run_path(str(root / 'app.py'), run_name='__main__')
except Exception:
    details = traceback.format_exc()
    try:
        import tkinter as tk
        from tkinter import messagebox
        window = tk.Tk()
        window.withdraw()
        messagebox.showerror('Voice Desk could not start',
            'Check that the ZIP is fully extracted and you are using the Python installation '
            'where the project packages are installed.\n\n' + details[-2500:])
        window.destroy()
    except Exception:
        # A last-resort local diagnostic if even Tk cannot initialize.
        (root / 'startup_error.txt').write_text(details, encoding='utf-8')
