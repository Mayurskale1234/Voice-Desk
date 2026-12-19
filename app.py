"""Run with: python app.py. Microphone audio remains in memory on this laptop."""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent

WAKE_SAMPLES = int(2.5 * 16000)  # How much of an utterance is checked for the wake phrase.


def speak_process(text):
    config = json.loads((ROOT / 'config.json').read_text(encoding='utf-8'))
    if sys.platform == 'darwin':
        # The built-in macOS voice; pyttsx3's Mac driver is unreliable on recent Python.
        subprocess.run(['say', '-r', str(config.get('speech_rate', 170)), text], check=True)
        return
    import pyttsx3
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
from core import TaskStore, parse_command, quick_reminder, rephrase, resolve_due, run_action, ollama_api
from desktop import Desktop, Command, fast_command, hear, wake_command, grid_cell, CONFIRM_ACTIONS, CONTROL, FILE_ACTIONS, NAMED_ACTIONS, TWO_REQUESTS, WRITING
from voice import Voice
import claude_online
import computer
import screen as screens
import writer
from online import ONLINE_ACTIONS
from theme import font


STOP_WORDS = {'stop', 'stop it', 'stop now', 'stop control', 'stop controlling', 'cancel', 'cancel action', 'stop listening'}



def understood(said, text):
    """A command in the AI's rewording of `text`, unless it must come from the owner's own words,
    or names something they never said (a small model sometimes copies a name from its examples)."""
    if not said or re.search(r'[<>]', said) or said.lower().strip(' .') in {'empty', 'none', 'nothing'}:
        return None
    try:
        command = fast_command(said)
    except ValueError:
        return None
    if not command or command.name in FILE_ACTIONS | {'type', 'type_draft', CONTROL, 'confirm_action', 'cancel_action', 'save_reminder', 'stop_listening'}:
        return None
    heard = {word.rstrip('s') for word in re.findall(r'[a-z0-9]+', text.lower())}
    named = command.value.split('|')[-1] if command.name == 'write' else command.value
    if any(word.rstrip('s') not in heard for word in re.findall(r'[a-z0-9]+', named.lower()) if word not in SMALL_WORDS):
        return None
    return command


SMALL_WORDS = {'a', 'an', 'the', 'my', 'to', 'of', 'on', 'in', 'for', 'about', 'and', 'with', 'me', 'some', 'short'}

class StepQuestion:
    """A step on screen that waits for a yes. The task's own thread waits here for the answer."""
    def __init__(self, question, detail):
        self.question, self.detail = question, detail
        self.answer, self.answered = False, threading.Event()

    def reply(self, yes):
        self.answer = yes
        self.answered.set()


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
        self.awake = False  # Hands-free only: the wake phrase was heard, so the next words are a command.
        self.cycle_done = threading.Event()
        self.cycle_done.set()
        self.speaking = threading.Event()
        self.voice = Voice(self.config, self.audio_lock)
        self.desktop = Desktop(self.config)
        self.last_target = 0
        self.pending_action = None
        self.draft = ''  # Written text that still has to be typed.
        self.agent = None  # The task being carried out on screen, if any.
        self.action_cancel = threading.Event()
        self.grid_window = None
        self.grid_bounds = None
        self.grid_target = 0
        self.pending = None
        self.busy = False
        from dashboard import Dashboard
        self.dashboard = Dashboard(self)
        self.refresh()
        threading.Thread(target=self.speaker_loop, daemon=True).start()
        self.root.after(200, self.poll)
        self.root.protocol('WM_DELETE_WINDOW', self.close)
        self.load_models()
        if computer.available():
            # Read the list of installed apps early, so the first "open …" is quick.
            threading.Thread(target=self.load_apps, daemon=True).start()

    @staticmethod
    def load_apps():
        try:
            computer.APPS.load()
        except Exception:
            pass  # Tried again, with a message, when an app is asked for.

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
        if hasattr(self, 'dashboard'):
            self.dashboard.on_report(text)

    def say(self, text):
        self.speech.put(text)

    def speaker_loop(self):
        # A separate process owns the OS speech engine, avoiding GUI/thread driver conflicts.
        from dashboard import console_python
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
                    result = subprocess.run([console_python(), str(ROOT / 'app.py'), '--speak', text],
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
            elif TWO_REQUESTS.search(text) and self.can_control():
                self.events.put(('offer_control', (text, target)))
            else:
                intent = quick_reminder(text)
                if not intent:
                    self.events.put(('status', 'Understanding your command with local Ollama…'))
                    said = rephrase(text, self.config['ollama_model'])
                    command = understood(said, text)
                    if command:
                        self.events.put(('status', f'Understood as “{said}”.'))
                        self.events.put(('control', (command, target)))
                        return
                    intent = quick_reminder(said) or parse_command(text, self.config['ollama_model'])
                if intent['action'] == 'help' and len(text.split()) > 2 and self.can_control():
                    self.events.put(('offer_control', (text, target)))
                    return
                self.events.put(('intent', (intent, target)))
        except Exception as exc:
            self.events.put(('error', f'{type(exc).__name__}: {exc}'))

    def can_control(self):
        return bool(self.config.get('allow_screen_control', True)) and claude_online.ready()

    def offer_control(self, task, target):
        """No single command fits. Ask before taking over the mouse and keyboard."""
        if not self.action_cancel.is_set():
            self.pending_action = (Command(CONTROL, task), target, time.monotonic() + 45)
            self.preview.set(f'Take control to do this? {task}')
            self.say('Shall I take control of the screen to do that? Say Assistant, confirm action.')
        self.finish()

    def start_control(self, task, target):
        """Carry out a task on screen. The window steps aside, and a banner shows how to stop."""
        if not self.config.get('allow_screen_control', True):
            raise ValueError('Controlling the screen is turned off in Settings.')
        if not claude_online.ready():
            raise ValueError('To control the screen, first add your Claude key in Settings.')
        from agent import Agent
        claude = claude_online.Claude(self.config.get('control_model') or claude_online.MODEL)
        self.agent = agent = Agent(task, self.desktop, claude, lambda step: self.events.put(('agent_step', step)), self.ask_step)
        self.set_busy(True)
        self.status.set('Starting…')
        self.dashboard.show_control(True)
        self.report('On screen: ' + task)
        if target and not self.desktop.is_ours(target):
            computer.bring_forward(target)
        self.cycle_done.set()  # Keep listening meanwhile, for “stop” and “confirm action”.

        def run():
            try:
                result = agent.run()
            except Exception as exc:
                result = f'I had to stop: {exc}'
            cost = f' (about ${claude.spent:.2f})' if claude.spent >= 0.005 else ''
            self.events.put(('agent_done', (agent, result, cost)))
        threading.Thread(target=run, daemon=True).start()

    def ask_step(self, question, detail):
        """Called from the task's thread. Waits for the owner; no answer means no."""
        asked = StepQuestion(question, detail)
        self.events.put(('agent_ask', asked))
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and not self.agent.stop.is_set() and not asked.answered.wait(0.1):
            pass
        return asked.answer

    def stop_control(self, why='Stopped.'):
        if self.agent:
            self.agent.halt(why)

    def start_writing(self, command, target):
        """Write what was asked for with the AI on this laptop, then type it where the cursor was."""
        if command.name == 'type_draft':
            if not self.draft:
                raise ValueError('There’s nothing waiting to be typed. Say “write an essay on …” first.')
            mode, where, unfinished, words = 'type', '', '', self.draft
        else:
            mode, where, unfinished, words = command.value.split('|', 3)
        stop = self.action_cancel
        self.set_busy(True)
        self.status.set('Writing it. A long text can take half a minute…' if mode == 'compose' else 'Typing…')

        def run():
            try:
                screens.start_thread()
                text = words if mode == 'type' else writer.compose(words, self.config.get('ollama_model', ''), ollama_api)
                if stop.is_set():
                    raise ValueError('Cancelled. Nothing was typed.')
                self.draft = text  # Kept until all of it is on the page.
                self.events.put(('status', 'Typing it. Press Esc to stop.'))
                self.draft = left = writer.place(self.desktop, text, target, bool(where), stop).strip()
                if left == text.strip():
                    result = f'It’s ready, but you switched windows. Click where you want it, then say “{self.wake_word()}, type it”.'
                elif left:
                    result = f'I stopped typing. Say “{self.wake_word()}, type the rest” to carry on.'
                else:
                    result = f'Done. I haven’t {unfinished} it.' if unfinished else 'Done. Read it through, because the AI can get facts wrong.' if mode == 'compose' else 'Done.'
                self.events.put(('result', result))
            except Exception as exc:
                self.events.put(('error', str(exc) + (f' The text is ready. Click where you want it, then say “{self.wake_word()}, type it”.' if self.draft else '')))
        threading.Thread(target=run, daemon=True).start()

    def wake_word(self):
        return self.config.get('wake_phrase', 'assistant').capitalize()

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
            self.events.put(('result', 'I can’t do that one. The Commands page shows what you can say. For a reminder, include a clear time, such as 5 pm.'))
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
        self.handsfree.configure(text='Stop listening')
        self.record.configure(state='disabled')
        self.send.configure(state='disabled')
        self.voice_thread = threading.Thread(target=self.handsfree_loop, args=(self.voice_stop,), daemon=True)
        self.voice_thread.start()

    def stop_handsfree(self):
        self.stop_control('Stopped, because you stopped listening.')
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
            wake = self.config.get('wake_phrase', 'assistant')
            while not stop_event.is_set() and not self.stop.is_set():
                if self.busy and not self.agent or self.speaking.is_set() or not self.speech.empty():
                    stop_event.wait(0.1)
                    continue
                target = self.target()
                audio = self.voice.record(stop_event)
                if stop_event.is_set():
                    break
                was_awake = self.awake
                if audio is None:
                    self.awake = False
                    if was_awake:
                        self.events.put(('asleep', None))
                    continue
                # While waiting, only the opening is turned into words, to look for the wake phrase.
                # Other people's speech is dropped there and never transcribed in full.
                opening = audio if was_awake else audio[:WAKE_SAMPLES]
                kind, command_text = hear(self.voice.transcribe(opening), wake, was_awake)
                if kind != 'ignored' and len(audio) > len(opening) and not stop_event.is_set():
                    kind, command_text = hear(self.voice.transcribe(audio), wake, was_awake)
                if stop_event.is_set():
                    break
                self.awake = kind == 'awake'
                if kind == 'awake':
                    self.events.put(('awake', None))
                elif kind == 'ignored' and was_awake:
                    self.events.put(('asleep', None))
                if kind != 'run':
                    continue
                if self.agent:
                    self.events.put(('agent_voice', command_text))
                    continue
                self.cycle_done.clear()
                self.events.put(('heard', (command_text, target, stop_event)))
                while not stop_event.is_set() and not self.cycle_done.wait(0.1):
                    pass
        except Exception as exc:
            self.events.put(('voice_error', str(exc)))
        finally:
            self.awake = False
            self.events.put(('voice_stopped', stop_event))

    def handle_control(self, command, target):
        name = command.name
        if self.action_cancel.is_set() and name not in {'stop_listening', 'cancel_action'}:
            self.finish()
            return
        if name == CONTROL:
            self.start_control(command.value, target)
            return
        if name in WRITING:
            self.start_writing(command, target)
            return
        if name == 'save_reminder':
            if self.pending:
                self.save_task()
            else:
                self.say('There is no pending reminder to save.')
            self.finish()
            return
        waiting = self.pending_action and self.pending_action[0]
        if isinstance(waiting, StepQuestion) and name in {'confirm_action', 'cancel_action'}:
            self.pending_action = None
            self.dashboard.show_control(True)
            waiting.reply(name == 'confirm_action')
            return  # The task goes on, or ends itself.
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
            if getattr(pending[0], 'name', '') == CONTROL:
                self.start_control(pending[0].value, pending[1])
            else:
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
        if name in FILE_ACTIONS or name == 'close_app':
            self.prepare_change(command, target)
        elif name in CONFIRM_ACTIONS:
            self.pending_action = (command, target, time.monotonic() + 45)
            suffix = f' in {self.desktop.title(target)}' if name in ['close_tab', 'close_window'] else ''
            warning = ' Save your work first; this starts immediately after confirmation.' if name in ['shutdown', 'restart'] else ''
            message = f'Request: {name.replace("_", " ")}{" " + command.value if command.value else ""}{suffix}.{warning} Say Assistant, confirm action, or Assistant, cancel action.'
            self.preview.set(message)
            self.report(message)
            self.say(message)
            self.finish()
        else:
            self.execute_control(command, target)

    def prepare_change(self, command, target):
        """Find the exact file or windows first, so the question names what will really happen."""
        self.set_busy(True)
        self.status.set('Looking for ' + command.value.split('|')[1] + '…' if '|' in command.value else 'One moment…')
        cancel = self.action_cancel
        def run():
            try:
                self.events.put(('prepared', (self.desktop.prepare_change(command, cancel, target), target, cancel)))
            except Exception as exc:
                self.events.put(('error', str(exc)))
        threading.Thread(target=run, daemon=True).start()

    def ask_change(self, change, target, cancel):
        if not cancel.is_set():
            self.pending_action = (change, target, time.monotonic() + 45)
            self.preview.set(change.question)
            self.report(change.question + ' ' + change.detail.replace('\n', '. '))
            self.say(change.question + ' Say Assistant, confirm action, or Assistant, cancel action.')
        self.finish()

    def execute_control(self, command, target, confirmed=False):
        self.set_busy(True)
        self.status.set('Looking for ' + command.value + '…' if command.name in NAMED_ACTIONS else 'One moment…')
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
                               font=font(max(10, min(38, int((y1-y0)/2))), 'bold'))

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
        tasks = self.store.all()
        if hasattr(self, 'dashboard'):
            self.dashboard.update_tasks(tasks)
        for task in tasks:
            self.table.insert('', 'end', iid=str(task['id']), values=(task['title'],
                datetime.fromtimestamp(task['due']).strftime('%a %d %b, %I:%M %p'),
                {'pending': 'Scheduled', 'notified': 'Done', 'cancelled': 'Cancelled'}[task['state']]),
                tags=() if task['state'] == 'pending' else ('done',))

    def cancel(self):
        for selected in self.table.selection():
            self.store.mark(int(selected), 'cancelled')
        self.refresh()

    def handle_event(self, kind, value):
        if kind.startswith('ui_'):
            self.dashboard.handle_event(kind, value)
            return
        if kind == 'models':
            self.dashboard.show_ollama(bool(value), 'Ollama is running' if value else 'Ollama has no models yet')
            self.models.configure(values=value)
            if not value:
                self.report('No local models found. Download a local model with Ollama first.')
            elif self.model_name.get() not in value:
                self.report('Select one of your installed models in the dropdown.')
        elif kind == 'model_error':
            self.dashboard.show_ollama(False, 'Ollama isn’t running')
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
        elif kind in ['awake', 'asleep']:
            self.dashboard.show_wake(kind == 'awake')
        elif kind == 'offer_control':
            self.offer_control(*value)
        elif kind == 'agent_step':
            self.status.set(value)
            self.report(value)
            self.dashboard.show_step(value)
        elif kind == 'agent_ask':
            self.pending_action = (value, 0, time.monotonic() + 45)
            self.dashboard.show_control(False)
            self.report(value.question + ' ' + value.detail)
            self.say(value.question + ' Say Assistant, confirm action, or Assistant, cancel action.')
        elif kind == 'agent_voice':
            words = value.lower().strip(' .!?,')
            if words in STOP_WORDS:
                self.stop_control('Stopped, because you asked me to.')
            elif words in {'confirm action', 'confirm'} and self.pending_action:
                self.handle_control(Command('confirm_action'), 0)
        elif kind == 'agent_done':
            agent, result, cost = value
            if agent is self.agent:
                self.agent = None
                self.pending_action = None
                self.dashboard.show_control(False)
                self.preview.set(result)
                self.report(result + cost)
                self.say(result)
                self.finish()
        elif kind == 'prepared':
            self.ask_change(*value)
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
        self.dashboard.sync_state()
        if not self.stop.is_set():
            self.root.after(200, self.poll)

    def close(self):
        if messagebox.askokcancel('Close assistant?',
                'Spoken reminders stop while the app is closed. Overdue reminders appear when you reopen it.'):
            self.stop.set()
            self.stop_control()
            self.voice_stop.set()
            self.action_cancel.set()
            self.cycle_done.set()
            self.dashboard.shutdown()
            self.store.db.close()
            self.root.destroy()


if __name__ == '__main__':
    from theme import sharpen
    sharpen()
    root = tk.Tk()
    Assistant(root)
    root.mainloop()
