"""Run with: python app.py. Microphone audio remains in memory on this laptop."""
import json
import os
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def speak_process(text):
    import pyttsx3
    config = json.loads((ROOT / 'config.json').read_text(encoding='utf-8'))
    engine = pyttsx3.init()
    engine.setProperty('rate', config.get('speech_rate', 170))
    engine.say(text)
    engine.runAndWait()


if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] == '--speak':
    speak_process(sys.argv[2])
    sys.exit(0)

# Only the separate, explicitly run download script can download speech models.
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
import tkinter as tk
from tkinter import ttk, messagebox
from core import TaskStore, parse_command, resolve_due, run_action, ollama_api
from desktop import Desktop, Command, fast_command, wake_command, grid_cell, CONFIRM_ACTIONS, UI_ACTIONS
from voice import Voice
from online import ONLINE_ACTIONS


class Assistant:
    def __init__(self, root):
        self.root = root
        self.config = json.loads((ROOT / 'config.json').read_text(encoding='utf-8'))
        self.store = TaskStore(ROOT / 'tasks.sqlite3')
        self.events = queue.Queue()
        self.speech = queue.Queue()
        self.audio_lock = threading.Lock()
        self.stop = threading.Event()
        self.voice_stop = threading.Event()
        self.voice_stop.set()
        self.voice_thread = None
        self.cycle_done = threading.Event()
        self.cycle_done.set()
        self.speaking = threading.Event()
        self.voice = Voice(self.config, self.audio_lock)
        self.desktop = Desktop(self.config)
        self.last_target = 0
        self.pending_action = None
        self.action_cancel = threading.Event()
        self.grid_window = None
        self.grid_bounds = None
        self.grid_target = 0
        self.pending = None
        self.busy = False
        root.title('Laptop Voice Assistant · Desktop Control')
        root.geometry(f'{min(980, root.winfo_screenwidth()-40)}x{min(850, root.winfo_screenheight()-80)}')
        root.minsize(800, 650)
        root.configure(bg='#eef2f6')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background='#eef2f6')
        style.configure('TLabel', background='#eef2f6', font=('Segoe UI', 10))
        style.configure('Title.TLabel', font=('Segoe UI', 23, 'bold'), foreground='#172b4d')
        style.configure('TButton', font=('Segoe UI', 10), padding=8)
        style.configure('Treeview', rowheight=29, font=('Segoe UI', 10))
        body = ttk.Frame(root, padding=22)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='Your voice. Your laptop.', style='Title.TLabel').pack(anchor='w')
        ttk.Label(body, text='Local AI · hands-free Windows controls · reminders').pack(anchor='w', pady=(4, 14))
        mode = 'AI stays local · Online services enabled' if any(self.config.get(k) for k in ['allow_web', 'allow_youtube', 'allow_spotify']) else 'Offline mode · Online services disabled'
        ttk.Label(body, text=mode).pack(anchor='w')
        model_row = ttk.Frame(body)
        model_row.pack(fill='x', pady=(10, 0))
        ttk.Label(model_row, text='Ollama model:').pack(side='left', padx=(0, 8))
        self.model_name = tk.StringVar(value=self.config.get('ollama_model', ''))
        self.models = ttk.Combobox(model_row, textvariable=self.model_name, state='readonly', width=35)
        self.models.pack(side='left', padx=(0, 8))
        self.models.bind('<<ComboboxSelected>>', self.choose_model)
        ttk.Button(model_row, text='Refresh models', command=self.load_models).pack(side='left')
        self.status = tk.StringVar(value='Ready. Type a command or click Record.')
        ttk.Label(body, textvariable=self.status, wraplength=840).pack(anchor='w', pady=8)
        line = ttk.Frame(body)
        line.pack(fill='x', pady=8)
        self.input = ttk.Entry(line, font=('Segoe UI', 12))
        self.input.pack(side='left', fill='x', expand=True, padx=(0, 8))
        self.input.bind('<Return>', lambda e: self.submit())
        self.send = ttk.Button(line, text='Send', command=self.submit)
        self.send.pack(side='left', padx=(0, 8))
        self.record = ttk.Button(line, text='Record voice', command=self.listen)
        self.record.pack(side='left')
        handsfree_row = ttk.Frame(body)
        handsfree_row.pack(fill='x', pady=(0, 8))
        self.handsfree = ttk.Button(handsfree_row, text='Start hands-free', command=self.toggle_handsfree)
        self.handsfree.pack(side='left', padx=(0, 8))
        ttk.Button(handsfree_row, text='STOP listening', command=self.stop_handsfree).pack(side='left')
        ttk.Label(handsfree_row, text='Wake phrase: ' + self.config.get('wake_phrase', 'assistant')).pack(side='left', padx=10)
        ttk.Label(body, text='Try: “Assistant, open Notepad” · “Assistant, type hello” · “Assistant, show grid”.',
                  wraplength=840).pack(anchor='w')
        preview = ttk.Frame(body)
        preview.pack(fill='x', pady=14)
        self.preview = tk.StringVar(value='New reminders appear here for you to check before saving.')
        ttk.Label(preview, textvariable=self.preview, wraplength=650).pack(side='left', fill='x', expand=True)
        self.confirm = ttk.Button(preview, text='Save reminder', command=self.save_task, state='disabled')
        self.confirm.pack(side='right')
        self.alert = tk.StringVar(value='No reminders due.')
        ttk.Label(body, textvariable=self.alert, foreground='#933a16', wraplength=840,
                  font=('Segoe UI', 12, 'bold')).pack(anchor='w', pady=(0, 10))
        self.table = ttk.Treeview(body, columns=('task', 'due', 'state'), show='headings', height=7)
        for col, label, width in [('task', 'Task', 380), ('due', 'Due (laptop time)', 210), ('state', 'Status', 100)]:
            self.table.heading(col, text=label)
            self.table.column(col, width=width)
        self.table.pack(fill='both', expand=True)
        controls = ttk.Frame(body)
        controls.pack(fill='x', pady=8)
        ttk.Button(controls, text='Cancel selected reminder', command=self.cancel).pack(side='left')
        ttk.Button(controls, text='Test voice', command=lambda: self.say('Your offline voice is working.')).pack(side='left', padx=8)
        ttk.Label(body, text='Activity').pack(anchor='w')
        self.log = tk.Text(body, height=6, wrap='word', state='disabled', font=('Segoe UI', 10),
                           bg='#ffffff', relief='flat', padx=10, pady=8)
        self.log.pack(fill='x', pady=(5, 0))
        ttk.Label(body, text='Keep this app open and the laptop awake for on-time reminders.').pack(anchor='w', pady=(10, 0))
        self.refresh()
        threading.Thread(target=self.speaker_loop, daemon=True).start()
        self.root.after(200, self.poll)
        self.root.protocol('WM_DELETE_WINDOW', self.close)
        self.load_models()

    def load_models(self):
        def work():
            try:
                models = ollama_api('tags').get('models', [])
                names = [m['name'] for m in models if 'cloud' not in m['name'].lower()
                         and not m.get('remote_host') and not m.get('remote_model')]
                self.events.put(('models', names))
            except Exception as exc:
                self.events.put(('model_error', 'Start Ollama, then click Refresh models. ' + str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def choose_model(self, event=None):
        self.config['ollama_model'] = self.model_name.get()
        (ROOT / 'config.json').write_text(json.dumps(self.config, indent=2), encoding='utf-8')
        self.report('Selected model: ' + self.model_name.get())

    def report(self, text):
        self.log.configure(state='normal')
        self.log.insert('end', f'{datetime.now():%H:%M:%S}  {text}\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def say(self, text):
        self.speech.put(text)

    def speaker_loop(self):
        # A separate process owns the OS speech engine, avoiding GUI/thread driver conflicts.
        while not self.stop.is_set():
            try:
                text = self.speech.get(timeout=0.3)
            except queue.Empty:
                continue
            try:
                self.speaking.set()
                with self.audio_lock:
                    if self.stop.is_set():
                        return
                    result = subprocess.run([sys.executable, str(ROOT / 'app.py'), '--speak', text],
                        capture_output=True, text=True, timeout=45,
                        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
                    time.sleep(0.2)
                if result.returncode:
                    raise RuntimeError(result.stderr.strip()[-500:])
            except Exception as exc:
                self.events.put(('speech_error', str(exc)))
            finally:
                self.speaking.clear()

    def set_busy(self, value):
        self.busy = value
        self.models.configure(state='disabled' if value else 'readonly')
        for button in [self.send, self.record]:
            button.configure(state='disabled' if value else 'normal')
        if not self.voice_stop.is_set():
            self.record.configure(state='disabled')
            self.send.configure(state='disabled')

    def begin(self):
        self.action_cancel = threading.Event()
        self.pending = None
        self.pending_action = None
        self.confirm.configure(state='disabled')
        self.preview.set('Processing your next request…')
        self.set_busy(True)

    def finish(self):
        self.set_busy(False)
        self.cycle_done.set()

    def interpret(self, text, target):
        try:
            command = fast_command(text)
            if command:
                self.events.put(('control', (command, target)))
            else:
                self.events.put(('status', 'Understanding your command with local Ollama…'))
                intent = parse_command(text, self.config['ollama_model'])
                self.events.put(('intent', (intent, target)))
        except Exception as exc:
            self.events.put(('error', f'{type(exc).__name__}: {exc}'))

    def handle_intent(self, intent, target):
        if self.action_cancel.is_set():
            self.finish()
            return
        if intent['action'] == 'add_task':
            due = resolve_due(intent)
            self.events.put(('task', (intent['title'].strip(), due)))
        elif intent['action'] == 'list_tasks':
            self.events.put(('list', None))
        elif intent['action'] == 'help':
            self.events.put(('result', intent['message'] or 'Try one reminder with a clear time, or open a folder.'))
        elif intent['action'] == 'desktop':
            self.handle_control(Command(intent['query'], intent['title']), target)
        else:
            def run():
                try:
                    self.events.put(('result', run_action(intent, self.config)))
                except Exception as exc:
                    self.events.put(('error', str(exc)))
            threading.Thread(target=run, daemon=True).start()

    def record_once(self, target):
        try:
            self.events.put(('status', 'Loading cached speech model…'))
            self.voice.load()
            audio = self.voice.record(self.action_cancel, lambda s: self.events.put(('status', s)))
            self.events.put(('status', 'Transcribing locally…'))
            text = self.voice.transcribe(audio)
            if not text:
                raise ValueError('No speech detected. Check the microphone and try again.')
            self.events.put(('recorded', (text, target)))
        except Exception as exc:
            self.events.put(('error', f'{type(exc).__name__}: {exc}'))

    def target(self):
        foreground = self.desktop.foreground()
        return self.last_target if self.desktop.is_ours(foreground) else foreground

    def process_text(self, text, target):
        text = wake_command(text, self.config.get('wake_phrase', 'assistant')) or text
        self.report('You: ' + text)
        command = fast_command(text)
        # Only exact user phrases can approve pending work; never LLM-generated consent.
        if command and command.name in {'confirm_action', 'cancel_action', 'save_reminder', 'stop_listening'}:
            self.handle_control(command, target)
            return
        self.begin()
        threading.Thread(target=self.interpret, args=(text, target), daemon=True).start()

    def submit(self):
        if self.busy or not self.voice_stop.is_set():
            return
        text = self.input.get().strip()
        if not text:
            return
        try:
            self.process_text(text, self.target())
        except Exception as exc:
            self.events.put(('error', str(exc)))

    def listen(self):
        if not self.busy:
            self.action_cancel = threading.Event()
            self.set_busy(True)
            threading.Thread(target=self.record_once, args=(self.target(),), daemon=True).start()

    def toggle_handsfree(self):
        if self.voice_thread and self.voice_thread.is_alive():
            self.stop_handsfree()
            return
        if self.busy:
            self.report('Wait for the current command to finish before starting hands-free mode.')
            return
        self.voice_stop = threading.Event()
        self.handsfree.configure(text='Hands-free ON')
        self.record.configure(state='disabled')
        self.send.configure(state='disabled')
        self.voice_thread = threading.Thread(target=self.handsfree_loop, args=(self.voice_stop,), daemon=True)
        self.voice_thread.start()

    def stop_handsfree(self):
        self.voice_stop.set()
        self.action_cancel.set()
        self.cycle_done.set()
        self.pending_action = None
        self.hide_grid()
        self.handsfree.configure(text='Start hands-free')
        self.set_busy(self.busy)
        self.status.set('Listening stopped. Queued actions cancelled; an already-issued key or click cannot be undone.')

    def handsfree_loop(self, stop_event):
        try:
            self.events.put(('status', 'Loading cached speech model for hands-free control…'))
            self.voice.load()
            while not stop_event.is_set() and not self.stop.is_set():
                if self.busy or self.speaking.is_set() or not self.speech.empty():
                    stop_event.wait(0.1)
                    continue
                target = self.target()
                audio = self.voice.record(stop_event, lambda s: self.events.put(('status',
                    'Hands-free: say Assistant, followed by one command.')))
                if stop_event.is_set():
                    break
                self.events.put(('status', 'Checking speech locally…'))
                text = self.voice.transcribe(audio)
                command_text = wake_command(text, self.config.get('wake_phrase', 'assistant'))
                if not command_text or stop_event.is_set():
                    continue
                self.cycle_done.clear()
                self.events.put(('heard', (command_text, target, stop_event)))
                while not stop_event.is_set() and not self.cycle_done.wait(0.1):
                    pass
        except Exception as exc:
            self.events.put(('voice_error', str(exc)))
        finally:
            self.events.put(('voice_stopped', stop_event))

    def handle_control(self, command, target):
        name = command.name
        if self.action_cancel.is_set() and name not in {'stop_listening', 'cancel_action'}:
            self.finish()
            return
        if name == 'save_reminder':
            if self.pending:
                self.save_task()
            else:
                self.say('There is no pending reminder to save.')
            self.finish()
            return
        if name == 'cancel_action':
            self.pending_action = None
            self.pending = None
            self.confirm.configure(state='disabled')
            self.preview.set('Pending action cancelled.')
            self.finish()
            return
        if name == 'confirm_action':
            pending = self.pending_action
            self.pending_action = None
            if not pending or time.monotonic() > pending[2]:
                self.preview.set('No valid pending action. Repeat the original request.')
                self.say('No valid pending action.')
                self.finish()
                return
            self.execute_control(pending[0], pending[1], confirmed=True)
            return
        if name == 'stop_listening':
            self.stop_handsfree()
            self.finish()
            return
        if name == 'show_assistant':
            self.root.deiconify()
            self.root.lift()
            self.finish()
            return
        if name == 'show_grid':
            self.show_grid(target)
            self.finish()
            return
        if name == 'hide_grid':
            self.hide_grid()
            self.finish()
            return
        if name == 'grid':
            if not self.grid_window:
                raise ValueError('Say show grid first.')
            if min(self.grid_bounds[2]-self.grid_bounds[0], self.grid_bounds[3]-self.grid_bounds[1]) < 9:
                raise ValueError('Grid is already precise. Say click, or show grid to reset it.')
            self.grid_bounds = grid_cell(self.grid_bounds, command.value)
            self.draw_grid()
            import pyautogui as pg
            x0, y0, x1, y1 = self.grid_bounds
            pg.moveTo(int((x0+x1)/2), int((y0+y1)/2), 0.2)
            self.finish()
            return
        if name in ['click', 'double_click', 'right_click'] and self.grid_window:
            target = self.grid_target
        self.hide_grid()
        if name in CONFIRM_ACTIONS:
            self.pending_action = (command, target, time.monotonic() + 45)
            suffix = f' in {self.desktop.title(target)}' if name in ['close_tab', 'close_window'] else ''
            warning = ' Save your work first; this starts immediately after confirmation.' if name in ['shutdown', 'restart'] else ''
            message = f'Request: {name.replace("_", " ")}{suffix}.{warning} Say Assistant, confirm action, or Assistant, cancel action.'
            self.preview.set(message)
            self.report(message)
            self.say(message)
            self.finish()
        else:
            self.execute_control(command, target)

    def execute_control(self, command, target, confirmed=False):
        self.set_busy(True)
        def run():
            try:
                result = self.desktop.execute(command, target, confirmed, self.action_cancel)
                self.events.put(('result' if command.name in ONLINE_ACTIONS else 'desktop_result', result))
            except Exception as exc:
                self.events.put(('error', str(exc)))
        threading.Thread(target=run, daemon=True).start()

    def hide_grid(self):
        if self.grid_window:
            self.grid_window.destroy()
            self.grid_window = None
        self.grid_bounds = None

    def show_grid(self, target):
        self.hide_grid()
        self.grid_target = target
        width, height = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.grid_bounds = (0, 0, width, height)
        self.grid_window = tk.Toplevel(self.root)
        self.grid_window.overrideredirect(True)
        self.grid_window.geometry(f'{width}x{height}+0+0')
        self.grid_window.attributes('-topmost', True)
        self.grid_window.attributes('-alpha', 0.35)
        self.grid_canvas = tk.Canvas(self.grid_window, bg='#101722', highlightthickness=0)
        self.grid_canvas.pack(fill='both', expand=True)
        self.draw_grid()

    def draw_grid(self):
        canvas = self.grid_canvas
        canvas.delete('all')
        for number in range(1, 10):
            x0, y0, x1, y1 = grid_cell(self.grid_bounds, number)
            canvas.create_rectangle(x0, y0, x1, y1, outline='#67ffff', width=3)
            canvas.create_text((x0+x1)/2, (y0+y1)/2, text=str(number), fill='white',
                               font=('Segoe UI', max(10, min(38, int((y1-y0)/2))), 'bold'))

    def save_task(self):
        if not self.pending:
            return
        title, due = self.pending
        if due <= datetime.now():
            self.pending = None
            self.confirm.configure(state='disabled')
            self.preview.set('That time has passed. Please submit the reminder again.')
            return
        self.store.add(title, due)
        self.pending = None
        self.confirm.configure(state='disabled')
        message = f'Saved: {title}. Due {due:%A, %d %B at %I:%M %p}.'
        self.preview.set(message)
        self.report(message)
        self.say(message)
        self.refresh()

    def refresh(self):
        self.table.delete(*self.table.get_children())
        for task in self.store.all():
            self.table.insert('', 'end', iid=str(task['id']), values=(task['title'],
                datetime.fromtimestamp(task['due']).strftime('%d %b %Y %I:%M %p'), task['state']))

    def cancel(self):
        for selected in self.table.selection():
            self.store.mark(int(selected), 'cancelled')
        self.refresh()

    def handle_event(self, kind, value):
        if kind == 'models':
            self.models.configure(values=value)
            if not value:
                self.report('No local models found. Download a local model with Ollama first.')
            elif self.model_name.get() not in value:
                self.report('Select one of your installed models in the dropdown.')
        elif kind == 'model_error':
            self.report(value)
            self.status.set(value)
        elif kind == 'status':
            self.status.set(value)
        elif kind in ['heard', 'recorded']:
            if kind == 'heard' and value[2].is_set():
                self.cycle_done.set()
                return
            if kind == 'recorded' and self.action_cancel.is_set():
                self.finish()
                return
            text, target = value[:2]
            self.input.delete(0, 'end')
            self.input.insert(0, text)
            self.process_text(text, target)
        elif kind == 'control':
            self.handle_control(*value)
        elif kind == 'intent':
            self.handle_intent(*value)
        elif kind == 'task':
            if not self.action_cancel.is_set():
                self.pending = value
                title, due = value
                self.preview.set(f'Check: {title} — {due:%A, %d %B %Y at %I:%M %p} (laptop time)')
                self.confirm.configure(state='normal')
                self.say(f'{title}, on {due:%A, %d %B at %I:%M %p}. Say Assistant, save reminder, or click Save reminder.')
            self.finish()
        elif kind == 'list':
            self.refresh()
            pending = [t for t in self.store.all() if t['state'] == 'pending']
            message = f'You have {len(pending)} pending reminders.'
            if pending:
                message += ' ' + '; '.join(t['title'] + ' at ' + datetime.fromtimestamp(t['due']).strftime('%I:%M %p on %d %B') for t in pending[:5])
            self.report(message)
            self.say(message)
            self.finish()
        elif kind in ['result', 'desktop_result']:
            self.preview.set(value)
            self.report(value)
            # Short navigation actions do not talk over the next voice command.
            if kind == 'result':
                self.say(value)
            self.finish()
        elif kind == 'voice_stopped':
            if value is self.voice_stop:
                self.voice_stop.set()
                self.handsfree.configure(text='Start hands-free')
                self.set_busy(self.busy)
        elif kind in ['error', 'speech_error', 'voice_error']:
            prefix = 'Speech output failed: ' if kind == 'speech_error' else ''
            self.report(prefix + value)
            self.status.set(prefix + value)
            if kind == 'voice_error':
                self.stop_handsfree()
            if kind != 'speech_error':
                self.preview.set('Request not completed. See the activity log.')
                self.finish()

    def poll(self):
        foreground = self.desktop.foreground()
        if foreground and not self.desktop.is_ours(foreground):
            self.last_target = foreground
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            try:
                self.handle_event(kind, value)
            except Exception as exc:
                self.report('Command failed: ' + str(exc))
                self.status.set(str(exc))
                self.finish()
        due_tasks = self.store.due()
        for task in due_tasks:
            message = 'Reminder: ' + task['title']
            self.alert.set(message)
            self.report(message)
            self.say(message)
            self.store.mark(task['id'], 'notified')
        if due_tasks:
            self.refresh()
        if not self.stop.is_set():
            self.root.after(200, self.poll)

    def close(self):
        if messagebox.askokcancel('Close assistant?',
                'Spoken reminders stop while the app is closed. Overdue reminders appear when you reopen it.'):
            self.stop.set()
            self.voice_stop.set()
            self.action_cancel.set()
            self.cycle_done.set()
            self.store.db.close()
            self.root.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    Assistant(root)
    root.mainloop()
