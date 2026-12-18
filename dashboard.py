"""Local Tk desktop dashboard. All widget updates run on the UI thread."""
import json
import os
import re
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import ttk, messagebox
from desktop import Command

ROOT = Path(__file__).resolve().parent
MAC = sys.platform == 'darwin'
UI_FAMILY = 'Helvetica Neue' if MAC else 'Segoe UI'
MONO_FAMILY = 'Menlo' if MAC else 'Consolas'


def font(size, weight='normal', family=None):
    # Tk on macOS draws points at 72 dpi, so the same size looks smaller than on Windows.
    return (family or UI_FAMILY, size + 2 if MAC else size, weight)
BG, PANEL, SIDE = '#0b1220', '#142033', '#0e1828'
TEXT, MUTED, ACCENT, BORDER = '#edf3fc', '#9aadc6', '#77e0c6', '#283b54'


def console_python():
    executable = Path(sys.executable)
    candidate = executable.with_name('python.exe')
    return str(candidate) if executable.name.lower() == 'pythonw.exe' and candidate.exists() else str(executable)


def validated_settings(current, values, microphone):
    result = dict(current)
    wake = values['wake_phrase'].strip().lower()
    if not re.fullmatch(r'[a-z]+(?: [a-z]+){0,2}', wake):
        raise ValueError('Use a wake phrase of one to three English words.')
    try:
        threshold = float(values['voice_threshold'])
        duration = int(values['max_utterance_seconds'])
        rate = int(values['speech_rate'])
    except (ValueError, TypeError):
        raise ValueError('Sensitivity, recording length, and voice speed must be numbers.') from None
    if not 0.001 <= threshold <= 0.2 or not 3 <= duration <= 30 or not 80 <= rate <= 300:
        raise ValueError('Use sensitivity 0.001–0.2, recording length 3–30 seconds, and voice speed 80–300.')
    model = values['whisper_model']
    if model not in ['base.en', 'small.en']:
        raise ValueError('Choose one of the supported English speech models.')
    result.update(wake_phrase=wake, voice_threshold=threshold, max_utterance_seconds=duration,
                  speech_rate=rate, whisper_model=model, microphone_device=microphone,
                  ollama_model=values['ollama_model'].strip(),
                  spotify_client_id=values['spotify_client_id'].strip())
    for key in ['allow_web', 'allow_youtube', 'allow_spotify']:
        result[key] = bool(values[key])
    return result


class Dashboard:
    def __init__(self, app):
        self.app, self.root = app, app.root
        self.page_name = ''
        self.setup_busy = False
        self.job_process = None
        self.spotify_devices = []
        self.root.title('Voice Desk — Local laptop assistant')
        self.root.geometry(f'{min(1120, self.root.winfo_screenwidth()-40)}x{min(820, self.root.winfo_screenheight()-70)}')
        self.root.minsize(940, 650)
        self.root.configure(bg=BG)
        self.style()
        self.ollama_status = tk.StringVar(value='Checking connection…')
        self.spotify_status = tk.StringVar(value='Setup saved · not verified' if app.config.get('spotify_client_id') else 'Not connected')
        self.voice_state = tk.StringVar(value='Ready when you are')
        self.last_heard = tk.StringVar(value='Your spoken or typed command will appear here.')
        self.last_result = tk.StringVar(value='Start with a simple command, such as “Open Notepad”.')
        self.task_count = tk.StringVar(value='0')
        self.next_task = tk.StringVar(value='No reminders scheduled')
        self.wake_label = tk.StringVar(value='Say “' + app.config.get('wake_phrase', 'assistant') + '” before each command.')
        self.service_label = tk.StringVar()
        app.status = tk.StringVar(value='Ready. Choose voice or type a command below.')
        app.preview = tk.StringVar(value='Reminder previews and actions awaiting confirmation appear here.')
        app.alert = tk.StringVar(value='No reminders due.')
        self.build_shell()
        self.build_home()
        self.build_reminders()
        self.build_commands()
        self.build_activity()
        self.build_settings()
        self.show_page('Assistant')
        self.update_services()
        self.root.bind('<Escape>', lambda e: app.stop_handsfree())

    def style(self):
        s = ttk.Style()
        s.theme_use('clam')
        s.configure('.', font=font(10), background=BG, foreground=TEXT)
        s.configure('TFrame', background=BG)
        s.configure('TLabel', background=BG, foreground=TEXT)
        s.configure('TButton', background='#22364d', foreground=TEXT, borderwidth=0, padding=(12, 9))
        s.map('TButton', background=[('active', '#304966'), ('disabled', '#1b293b')], foreground=[('disabled', '#63778e')])
        s.configure('Accent.TButton', background=ACCENT, foreground='#09251d', font=font(10, 'bold'))
        s.map('Accent.TButton', background=[('active', '#a1efda'), ('disabled', '#385d58')], foreground=[('disabled', '#8ba7a0')])
        s.configure('Stop.TButton', background='#462c39', foreground='#ffc5cf')
        s.map('Stop.TButton', background=[('active', '#603b4b')])
        s.configure('TEntry', fieldbackground='#0d1726', foreground=TEXT, insertcolor=TEXT, bordercolor=BORDER, padding=8)
        s.configure('TCombobox', fieldbackground='#0d1726', foreground=TEXT, arrowcolor=ACCENT, padding=7)
        s.map('TCombobox', fieldbackground=[('readonly', '#0d1726')], foreground=[('readonly', TEXT)])
        s.configure('TCheckbutton', background=PANEL, foreground=TEXT, padding=(0, 5))
        s.map('TCheckbutton', background=[('active', PANEL)])
        s.configure('Treeview', background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                    rowheight=34, borderwidth=0)
        s.configure('Treeview.Heading', background='#1d3048', foreground=MUTED, padding=9, font=font(9, 'bold'))
        s.map('Treeview', background=[('selected', '#26584f')], foreground=[('selected', '#ffffff')])
        self.root.option_add('*TCombobox*Listbox.background', PANEL)
        self.root.option_add('*TCombobox*Listbox.foreground', TEXT)

    def label(self, parent, text=None, var=None, size=10, color=TEXT, bold=False, **kwargs):
        options = {'text': text} if var is None else {'textvariable': var}
        return tk.Label(parent, bg=parent.cget('bg'), fg=color,
                        font=font(size, 'bold' if bold else 'normal'), anchor='w',
                        justify='left', **options, **kwargs)

    def card(self, parent, **kwargs):
        return tk.Frame(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, **kwargs)

    def build_shell(self):
        sidebar = tk.Frame(self.root, bg=SIDE, width=180)
        sidebar.pack(side='left', fill='y')
        sidebar.pack_propagate(False)
        self.label(sidebar, 'VOICE DESK', size=15 if MAC else 17, color=ACCENT, bold=True).pack(anchor='w', padx=20, pady=(26, 4))
        self.label(sidebar, 'Your local assistant', size=9, color=MUTED).pack(anchor='w', padx=20)
        self.nav = {}
        for name in ['Assistant', 'Reminders', 'Commands', 'Activity', 'Settings']:
            if MAC:
                # macOS Tk buttons ignore background colours, so use a clickable label there.
                button = tk.Label(sidebar, text=name, anchor='w', bg=SIDE, fg=MUTED, font=font(11),
                                  padx=16, pady=12, cursor='hand2')
                button.bind('<Button-1>', lambda _e, n=name: self.show_page(n))
            else:
                button = tk.Button(sidebar, text=name, anchor='w', bg=SIDE, fg=MUTED, relief='flat',
                    activebackground=PANEL, activeforeground=TEXT, font=font(11), padx=16, pady=12,
                    cursor='hand2', command=lambda n=name: self.show_page(n))
            button.pack(fill='x', padx=10, pady=(24 if name == 'Assistant' else 3, 0))
            self.nav[name] = button
        lower = tk.Frame(sidebar, bg=SIDE)
        lower.pack(side='bottom', fill='x', padx=16, pady=20)
        self.label(lower, 'AI ON YOUR LAPTOP', size=8, color=ACCENT, bold=True).pack(anchor='w', pady=(0, 7))
        self.label(lower, var=self.service_label, size=9, color=MUTED, wraplength=145).pack(anchor='w', pady=(0, 18))
        ttk.Button(lower, text='Stop listening', style='Stop.TButton', command=self.app.stop_handsfree).pack(fill='x')
        self.label(lower, 'Esc also stops listening', size=8, color=MUTED).pack(anchor='w', pady=(6, 0))
        main = tk.Frame(self.root, bg=BG)
        main.pack(side='left', fill='both', expand=True, padx=24, pady=22)
        self.title = tk.StringVar(value='Assistant')
        header = tk.Frame(main, bg=BG)
        header.pack(fill='x', pady=(0, 16))
        self.label(header, var=self.title, size=23, bold=True).pack(side='left')
        self.label(header, datetime.now().strftime('%A, %d %B'), size=10, color=MUTED).pack(side='right')
        self.page_host = tk.Frame(main, bg=BG)
        self.page_host.pack(fill='both', expand=True)
        self.page_host.grid_rowconfigure(0, weight=1)
        self.page_host.grid_columnconfigure(0, weight=1)
        self.pages = {}
        for name in self.nav:
            page = tk.Frame(self.page_host, bg=BG)
            page.grid(row=0, column=0, sticky='nsew')
            self.pages[name] = page
        footer = tk.Frame(main, bg=BG)
        footer.pack(fill='x', pady=(12, 0))
        self.label(footer, var=self.app.status, size=9, color=MUTED, wraplength=720).pack(fill='x')

    def show_page(self, name):
        self.page_name = name
        self.title.set(name)
        self.pages[name].tkraise()
        for page, button in self.nav.items():
            button.configure(bg='#20374b' if page == name else SIDE, fg=ACCENT if page == name else MUTED)

    def build_home(self):
        page, app = self.pages['Assistant'], self.app
        hero = self.card(page)
        hero.pack(fill='x', pady=(0, 12))
        self.mic_canvas = tk.Canvas(hero, width=112, height=128, bg=PANEL, highlightthickness=0)
        self.mic_canvas.pack(side='left', padx=(18, 8), pady=14)
        self.mic_ring = self.mic_canvas.create_oval(10, 16, 102, 108, outline='#35566b', width=2)
        self.mic_canvas.create_oval(43, 34, 69, 74, fill=ACCENT, outline=ACCENT)
        self.mic_canvas.create_arc(34, 44, 78, 88, start=180, extent=180, style='arc', outline=ACCENT, width=3)
        self.mic_canvas.create_line(56, 88, 56, 96, fill=ACCENT, width=3)
        self.mic_canvas.create_line(44, 96, 68, 96, fill=ACCENT, width=3)
        content = tk.Frame(hero, bg=PANEL)
        content.pack(side='left', fill='both', expand=True, padx=(4, 18), pady=18)
        self.label(content, 'VOICE CONTROL', size=9, color=ACCENT, bold=True).pack(anchor='w')
        self.label(content, var=self.voice_state, size=21, bold=True).pack(anchor='w', pady=(3, 3))
        self.label(content, var=self.wake_label, color=MUTED).pack(anchor='w', pady=(0, 12))
        buttons = tk.Frame(content, bg=PANEL)
        buttons.pack(fill='x')
        app.handsfree = ttk.Button(buttons, text='Start hands-free', style='Accent.TButton', command=app.toggle_handsfree)
        app.handsfree.pack(side='left', padx=(0, 8))
        app.record = ttk.Button(buttons, text='Record once', command=app.listen)
        app.record.pack(side='left')
        composer = self.card(page)
        composer.pack(fill='x', pady=(0, 12))
        self.label(composer, 'OR TYPE A COMMAND', size=9, color=MUTED, bold=True).pack(anchor='w', padx=16, pady=(12, 6))
        row = tk.Frame(composer, bg=PANEL)
        row.pack(fill='x', padx=16, pady=(0, 12))
        app.input = ttk.Entry(row, font=font(11))
        app.input.pack(side='left', fill='x', expand=True, padx=(0, 8))
        app.input.bind('<Return>', lambda e: app.submit())
        app.send = ttk.Button(row, text='Send command', command=app.submit)
        app.send.pack(side='left')
        self.label(composer, 'LAST COMMAND', size=8, color=ACCENT, bold=True).pack(anchor='w', padx=16)
        self.label(composer, var=self.last_heard, color=TEXT, wraplength=690).pack(fill='x', padx=16, pady=(3, 12))
        review = self.card(page)
        review.pack(fill='x', pady=(0, 12))
        self.label(review, 'REVIEW & CONFIRM', size=9, color=MUTED, bold=True).pack(anchor='w', padx=16, pady=(12, 6))
        self.label(review, var=app.preview, wraplength=690).pack(fill='x', padx=16, pady=(0, 8))
        row = tk.Frame(review, bg=PANEL)
        row.pack(fill='x', padx=16, pady=(0, 12))
        app.confirm = ttk.Button(row, text='Save reminder', command=app.save_task, state='disabled')
        app.confirm.pack(side='left', padx=(0, 8))
        self.confirm_action = ttk.Button(row, text='Confirm action', state='disabled', command=self.confirm_pending)
        self.confirm_action.pack(side='left', padx=(0, 8))
        ttk.Button(row, text='Cancel pending', command=lambda: self.control('cancel_action')).pack(side='left')
        bottom = tk.Frame(page, bg=BG)
        bottom.pack(fill='both', expand=True)
        bottom.grid_columnconfigure(0, weight=1)
        bottom.grid_columnconfigure(1, weight=2)
        bottom.grid_rowconfigure(0, weight=1)
        a = self.card(bottom)
        a.grid(row=0, column=0, sticky='nsew', padx=(0, 10))
        self.label(a, 'PENDING REMINDERS', size=9, color=MUTED, bold=True).pack(anchor='w', padx=16, pady=(12, 0))
        self.label(a, var=self.task_count, size=27, color=ACCENT, bold=True).pack(anchor='w', padx=16)
        self.label(a, var=self.next_task, size=9, color=MUTED, wraplength=230).pack(fill='x', padx=16, pady=(0, 12))
        b = self.card(bottom)
        b.grid(row=0, column=1, sticky='nsew')
        self.label(b, 'LATEST RESULT', size=9, color=MUTED, bold=True).pack(anchor='w', padx=16, pady=(12, 8))
        self.label(b, var=self.last_result, wraplength=400).pack(fill='x', padx=16, pady=(0, 12))

    def build_reminders(self):
        page, app = self.pages['Reminders'], self.app
        self.label(page, 'Saved on this laptop. Keep the assistant open for spoken reminders.', color=MUTED).pack(anchor='w', pady=(0, 14))
        self.label(page, var=app.alert, color=ACCENT, size=12, wraplength=710).pack(fill='x', pady=(0, 12))
        frame = self.card(page)
        frame.pack(fill='both', expand=True)
        app.table = ttk.Treeview(frame, columns=('task', 'due', 'state'), show='headings', height=8)
        for col, label, width in [('task', 'TASK', 300), ('due', 'DUE · LAPTOP TIME', 205), ('state', 'STATUS', 100)]:
            app.table.heading(col, text=label)
            app.table.column(col, width=width, minwidth=80)
        scroll = ttk.Scrollbar(frame, orient='vertical', command=app.table.yview)
        app.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        app.table.pack(side='left', fill='both', expand=True)
        row = tk.Frame(page, bg=BG)
        row.pack(fill='x', pady=(12, 0))
        ttk.Button(row, text='Cancel selected', command=app.cancel).pack(side='left')
        ttk.Button(row, text='Add a reminder', command=lambda: self.fill_command('Remind me to study in 10 minutes')).pack(side='right')

    def build_commands(self):
        page = self.pages['Commands']
        self.label(page, 'Double-click an example to put it in the command box. It will not run until you send it.', color=MUTED, wraplength=720).pack(fill='x', pady=(0, 14))
        tree = ttk.Treeview(page, columns=('group', 'example'), show='headings')
        tree.heading('group', text='CONTROL')
        tree.heading('example', text='EXAMPLE COMMAND')
        tree.column('group', width=170)
        tree.column('example', width=520)
        examples = [('Applications', 'Open Notepad'), ('Dictation', 'Type This is my project.'),
                    ('Editing', 'Select all'), ('Windows', 'Switch window'), ('Browser', 'Next tab'),
                    ('Mouse', 'Show grid'), ('Mouse', 'Grid five'), ('Mouse', 'Click'),
                    ('Scroll', 'Scroll down'), ('Audio', 'Volume up'),
                    ('Google', 'Search Google for Python tutorials'), ('YouTube', 'Search YouTube for science experiments'),
                    ('YouTube', 'Play relaxing piano music on YouTube'),
                    ('Spotify', 'Play Yellow by Coldplay on Spotify'), ('Spotify', 'Pause Spotify'),
                    ('Reminders', 'Remind me to stretch in 2 minutes'), ('Reminders', 'Save reminder')]
        for row in examples:
            tree.insert('', 'end', values=row)
        tree.pack(fill='both', expand=True)
        tree.bind('<Double-1>', lambda e: self.fill_command(tree.item(tree.selection()[0], 'values')[1]) if tree.selection() else None)
        self.label(page, 'In hands-free mode, begin with your wake phrase. Spotify playback needs account setup.', color=MUTED, wraplength=720).pack(fill='x', pady=(12, 0))

    def build_activity(self):
        page = self.pages['Activity']
        self.label(page, 'Commands, results, and errors from this session. Audio is not saved.', color=MUTED).pack(anchor='w', pady=(0, 14))
        frame = self.card(page)
        frame.pack(fill='both', expand=True)
        self.app.log = tk.Text(frame, wrap='word', state='disabled', font=font(10, family=MONO_FAMILY),
                              bg=PANEL, fg=TEXT, relief='flat', padx=16, pady=16, selectbackground='#31576b')
        scrollbar = ttk.Scrollbar(frame, command=self.app.log.yview)
        self.app.log.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        self.app.log.pack(fill='both', expand=True)
        ttk.Button(page, text='Clear activity view', command=self.clear_activity).pack(anchor='e', pady=(12, 0))

    def build_settings(self):
        page, app = self.pages['Settings'], self.app
        # Scrollable settings keep every control accessible on short laptop screens.
        canvas = tk.Canvas(page, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(page, command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        body = tk.Frame(canvas, bg=BG)
        window = canvas.create_window(0, 0, anchor='nw', window=body)
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(window, width=e.width))
        body.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        self.label(body, 'Stop listening before changing settings. Changes are saved on this laptop.', color=MUTED, wraplength=700).pack(fill='x', pady=(0, 14))
        self.vars = {}
        general = self.card(body)
        general.pack(fill='x', pady=(0, 12))
        general.grid_columnconfigure(1, weight=1)
        self.label(general, 'VOICE & LOCAL AI', size=10, color=ACCENT, bold=True).grid(row=0, column=0, columnspan=3, sticky='w', padx=16, pady=14)
        app.model_name = tk.StringVar(value=app.config.get('ollama_model', ''))
        app.models = ttk.Combobox(general, textvariable=app.model_name, state='readonly', values=[app.model_name.get()])
        self.label(general, 'Ollama model', color=MUTED).grid(row=1, column=0, sticky='w', padx=16, pady=6)
        app.models.grid(row=1, column=1, sticky='ew', padx=8, pady=6)
        ttk.Button(general, text='Refresh', command=app.load_models).grid(row=1, column=2, padx=16)
        self.label(general, var=self.ollama_status, size=9, color=MUTED).grid(row=2, column=1, sticky='w', padx=8, pady=(0, 6))
        self.microphones = {'Default microphone': None}
        selected = 'Default microphone'
        if app.config.get('microphone_device') is not None:
            selected = f"Configured input ({app.config['microphone_device']})"
            self.microphones[selected] = app.config['microphone_device']
        self.mic_name = tk.StringVar(value=selected)
        self.mic_select = ttk.Combobox(general, textvariable=self.mic_name, state='readonly', values=list(self.microphones))
        self.label(general, 'Microphone', color=MUTED).grid(row=3, column=0, sticky='w', padx=16, pady=6)
        self.mic_select.grid(row=3, column=1, sticky='ew', padx=8, pady=6)
        ttk.Button(general, text='Find inputs', command=self.find_microphones).grid(row=3, column=2, padx=16)
        fields = [('wake_phrase', 'Wake phrase', 'assistant'), ('voice_threshold', 'Sensitivity threshold', 0.012),
                  ('max_utterance_seconds', 'Maximum recording (s)', 12), ('speech_rate', 'Speaking speed', 170),
                  ('whisper_model', 'Speech model', 'base.en')]
        for row, (key, label, default) in enumerate(fields, 4):
            self.vars[key] = tk.StringVar(value=str(app.config.get(key, default)))
            self.label(general, label, color=MUTED).grid(row=row, column=0, sticky='w', padx=16, pady=6)
            widget = ttk.Combobox(general, textvariable=self.vars[key], values=['base.en', 'small.en'], state='readonly') if key == 'whisper_model' else ttk.Entry(general, textvariable=self.vars[key])
            widget.grid(row=row, column=1, columnspan=2, sticky='ew', padx=(8, 16), pady=6)
        row = tk.Frame(general, bg=PANEL)
        row.grid(row=9, column=0, columnspan=3, sticky='ew', padx=16, pady=14)
        ttk.Button(row, text='Test speaking voice', command=lambda: app.say('Your offline voice is working.')).pack(side='left', padx=(0, 8))
        ttk.Button(row, text='Download speech model', command=self.download_model).pack(side='left')
        services = self.card(body)
        services.pack(fill='x', pady=(0, 12))
        self.label(services, 'ONLINE SERVICES', size=10, color=ACCENT, bold=True).pack(anchor='w', padx=16, pady=(14, 6))
        self.label(services, 'AI stays local. Enabled services use internet for searches and playback.', color=MUTED, wraplength=670).pack(fill='x', padx=16, pady=(0, 8))
        flags = tk.Frame(services, bg=PANEL)
        flags.pack(fill='x', padx=16, pady=(0, 12))
        for key, name in [('allow_web', 'Google & websites'), ('allow_youtube', 'YouTube'), ('allow_spotify', 'Spotify')]:
            self.vars[key] = tk.BooleanVar(value=app.config.get(key, False))
            ttk.Checkbutton(flags, text=name, variable=self.vars[key]).pack(side='left', padx=(0, 20))
        spotify = self.card(body)
        spotify.pack(fill='x', pady=(0, 12))
        self.label(spotify, 'SPOTIFY CONNECTION', size=10, color=ACCENT, bold=True).pack(anchor='w', padx=16, pady=(14, 5))
        self.label(spotify, var=self.spotify_status, color=MUTED, wraplength=670).pack(fill='x', padx=16, pady=(0, 10))
        self.label(spotify, 'Client ID · from your Spotify developer app', size=9, color=MUTED).pack(anchor='w', padx=16)
        self.vars['spotify_client_id'] = tk.StringVar(value=app.config.get('spotify_client_id', ''))
        ttk.Entry(spotify, textvariable=self.vars['spotify_client_id']).pack(fill='x', padx=16, pady=(5, 8))
        row = tk.Frame(spotify, bg=PANEL)
        row.pack(fill='x', padx=16, pady=(0, 8))
        ttk.Button(row, text='Connect Spotify', command=self.connect_spotify).pack(side='left', padx=(0, 8))
        ttk.Button(row, text='Setup instructions', command=self.open_spotify_guide).pack(side='left')
        self.player_name = tk.StringVar(value=app.config.get('spotify_device_name', ''))
        self.player_select = ttk.Combobox(spotify, textvariable=self.player_name, state='readonly')
        self.player_select.pack(fill='x', padx=16, pady=(0, 8))
        ttk.Button(spotify, text='Use selected player', command=self.save_player).pack(anchor='w', padx=16, pady=(0, 14))
        self.setup_status = tk.StringVar(value='Ready. Setup results will also appear in Activity.')
        self.label(body, var=self.setup_status, color=MUTED, wraplength=700).pack(fill='x', pady=(0, 10))
        row = tk.Frame(body, bg=BG)
        row.pack(fill='x', pady=(0, 12))
        ttk.Button(row, text='Save settings', style='Accent.TButton', command=self.save_settings).pack(side='left', padx=(0, 8))
        ttk.Button(row, text='Check installed requirements', command=self.diagnostics).pack(side='left')

    def idle_for_setup(self):
        app = self.app
        if self.setup_busy or app.busy or (app.voice_thread and app.voice_thread.is_alive()):
            messagebox.showinfo('Finish the current task', 'Stop listening and wait for the current command or setup task to finish first.', parent=self.root)
            return False
        return True

    def save_settings(self):
        if not self.idle_for_setup():
            return False
        try:
            values = {k: v.get() for k, v in self.vars.items()}
            values['ollama_model'] = self.app.model_name.get()
            updated = validated_settings(self.app.config, values, self.microphones[self.mic_name.get()])
            old_model = self.app.config.get('whisper_model')
            (ROOT / 'config.json').write_text(json.dumps(updated, indent=2), encoding='utf-8')
            self.app.config.update(updated)
            if old_model != updated['whisper_model']:
                self.app.voice.model = None
            self.wake_label.set('Say “' + updated['wake_phrase'] + '” before each command.')
            self.update_services()
            self.setup_status.set('Settings saved. You can use the assistant now.')
            self.app.report('Settings saved.')
            return True
        except Exception as exc:
            messagebox.showerror('Settings not saved', str(exc), parent=self.root)
            return False

    def start_job(self, label, function):
        if not self.idle_for_setup():
            return
        self.setup_busy = True
        self.setup_status.set(label)
        self.app.set_busy(True)
        def work():
            try:
                result = function()
                self.app.events.put(('ui_job_done', result or label + ' finished.'))
            except Exception as exc:
                self.app.events.put(('ui_job_error', str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def find_microphones(self):
        def work():
            import sounddevice as sd
            devices = {f"{i}: {d['name']}": i for i, d in enumerate(sd.query_devices()) if d['max_input_channels'] > 0}
            self.app.events.put(('ui_microphones', devices))
            return 'Microphone list refreshed.'
        self.start_job('Finding microphone inputs…', work)

    def run_script(self, filename, online=False):
        env = dict(os.environ)
        if online:
            env['HF_HUB_OFFLINE'] = '0'
        self.job_process = subprocess.Popen([console_python(), str(ROOT / filename)], cwd=str(ROOT),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=env,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
        try:
            output, _ = self.job_process.communicate(timeout=600)
        except subprocess.TimeoutExpired:
            self.job_process.kill()
            self.job_process.communicate()
            raise RuntimeError('Setup timed out. Check your connection and try again.') from None
        code = self.job_process.returncode
        self.job_process = None
        self.app.events.put(('ui_job_log', output[-10000:]))
        if code:
            raise RuntimeError('Setup did not complete. Open Activity for details.')
        return 'Check finished. Open Activity for the results.' if filename == 'check_setup.py' else 'Speech model downloaded. Voice recording is ready to test.'

    def diagnostics(self):
        self.start_job('Checking installed requirements…', lambda: self.run_script('check_setup.py'))

    def download_model(self):
        if self.save_settings():
            self.start_job('Downloading the speech model. This needs internet and may take several minutes…',
                           lambda: self.run_script('download_voice_model.py', online=True))

    def connect_spotify(self):
        if not self.vars['spotify_client_id'].get().strip():
            self.open_spotify_guide()
            return
        if not self.save_settings():
            return
        config = dict(self.app.config)
        def work():
            from spotify_control import auth_manager
            from setup_spotify import authorize
            manager = auth_manager(config)
            cached = manager.cache_handler.get_cached_token()
            try:
                token = manager.validate_token(cached) if cached else None
            except Exception:
                token = None
            if not token:
                authorize(manager, notify=lambda msg: self.app.events.put(('ui_job_status', msg)), cancel_event=self.app.stop)
                token = manager.validate_token(manager.cache_handler.get_cached_token())
            if not token:
                raise ValueError('Spotify connection could not be verified. Try connecting again.')
            import spotipy
            client = spotipy.Spotify(auth=token['access_token'], requests_timeout=15, retries=0, status_retries=0)
            try:
                devices = client.devices().get('devices', [])
            except Exception:
                raise ValueError('Spotify did not return player information. Check account access and internet.') from None
            devices = [d for d in devices if d.get('id') and not d.get('is_restricted')]
            self.app.events.put(('ui_spotify_ready', devices))
            return 'Spotify connected. Select your laptop player below, then click Use selected player.' if devices else 'Connected, but no players found. Open Spotify and start a song, then click Connect Spotify again.'
        self.start_job('Connecting Spotify…', work)

    def save_player(self):
        if not self.idle_for_setup():
            return
        index = self.player_select.current()
        if not 0 <= index < len(self.spotify_devices):
            messagebox.showinfo('Choose a player', 'Connect Spotify first, then choose your laptop from the list.', parent=self.root)
            return
        device = self.spotify_devices[index]
        updated = dict(self.app.config, spotify_device_id=device['id'], spotify_device_name=device.get('name', ''), allow_spotify=True)
        try:
            (ROOT / 'config.json').write_text(json.dumps(updated, indent=2), encoding='utf-8')
        except OSError as exc:
            messagebox.showerror('Player not saved', str(exc), parent=self.root)
            return
        self.app.config.update(updated)
        self.vars['allow_spotify'].set(True)
        self.update_services()
        self.spotify_status.set('Connected · ' + device.get('name', 'Selected player'))
        self.setup_status.set('Player saved. Try a Spotify playback command in Assistant.')

    def open_spotify_guide(self):
        dialog = tk.Toplevel(self.root)
        dialog.title('Connect Spotify')
        dialog.geometry('570x320')
        dialog.configure(bg=PANEL)
        self.label(dialog, 'One-time Spotify setup', size=18, bold=True).pack(anchor='w', padx=22, pady=(22, 12))
        self.label(dialog, '1. Create an app in the Spotify Developer Dashboard.\n2. Register the redirect address below.\n3. Paste its Client ID in Settings, then click Connect Spotify.\n4. Sign in in your browser and choose your laptop player.\n\nSpotify Premium is required. No client secret is needed.', wraplength=520, color=MUTED).pack(fill='x', padx=22)
        field = ttk.Entry(dialog)
        field.insert(0, 'http://127.0.0.1:8888/callback')
        field.configure(state='readonly')
        field.pack(fill='x', padx=22, pady=14)
        ttk.Button(dialog, text='Open Spotify Developer Dashboard', command=lambda: webbrowser.open('https://developer.spotify.com/dashboard')).pack(anchor='w', padx=22)

    def handle_event(self, kind, value):
        if kind == 'ui_microphones':
            current = self.app.config.get('microphone_device')
            self.microphones = {'Default microphone': None, **value}
            self.mic_select.configure(values=list(self.microphones))
            self.mic_name.set(next((name for name, index in self.microphones.items() if index == current), 'Default microphone'))
        elif kind == 'ui_spotify_ready':
            self.spotify_devices = value
            self.player_select.configure(values=[f"{i+1}. {d.get('name', 'Player')} ({d.get('type', 'device')})" for i, d in enumerate(value)])
            if value:
                self.player_select.current(0)
            else:
                self.player_name.set('')
            self.spotify_status.set('Connected · select your player' if value else 'Connected · no available players')
        elif kind == 'ui_job_log':
            self.app.report(value)
        elif kind == 'ui_job_status':
            self.setup_status.set(value)
        elif kind in ['ui_job_done', 'ui_job_error']:
            self.setup_busy = False
            self.app.set_busy(False)
            self.setup_status.set(value)
            self.app.report(value)
            if kind == 'ui_job_error':
                messagebox.showerror('Setup needs attention', value, parent=self.root)

    def update_services(self):
        enabled = [name for key, name in [('allow_web', 'Web'), ('allow_youtube', 'YouTube'), ('allow_spotify', 'Spotify')] if self.app.config.get(key)]
        self.service_label.set('Online: ' + ', '.join(enabled) if enabled else 'Online services off')

    def update_tasks(self, tasks):
        pending = [task for task in tasks if task['state'] == 'pending']
        self.task_count.set(str(len(pending)))
        self.next_task.set((pending[0]['title'][:70] + '\n' + datetime.fromtimestamp(pending[0]['due']).strftime('%d %b · %I:%M %p')) if pending else 'No reminders scheduled')

    def sync_state(self):
        app = self.app
        if self.setup_busy:
            state, color = 'Setup in progress', MUTED
        elif app.speaking.is_set():
            state, color = 'Speaking', ACCENT
        elif app.busy:
            state, color = 'Working on your request', '#f4cf82'
        elif not app.voice_stop.is_set():
            state, color = 'Hands-free is on', ACCENT
        else:
            state, color = 'Ready when you are', MUTED
        self.voice_state.set(state)
        self.mic_canvas.itemconfigure(self.mic_ring, outline=color)
        self.confirm_action.configure(state='normal' if app.pending_action and not app.busy else 'disabled')

    def on_report(self, text):
        if text.startswith('You: '):
            self.last_heard.set(text[5:])
        else:
            self.last_result.set(text[:350])

    def fill_command(self, text):
        self.show_page('Assistant')
        self.app.input.delete(0, 'end')
        self.app.input.insert(0, text)
        self.app.input.focus_set()

    def control(self, name):
        if self.app.busy:
            return
        try:
            self.app.handle_control(Command(name), self.app.target())
        except Exception as exc:
            self.app.report(str(exc))

    def confirm_pending(self):
        self.control('confirm_action')

    def clear_activity(self):
        self.app.log.configure(state='normal')
        self.app.log.delete('1.0', 'end')
        self.app.log.configure(state='disabled')

    def shutdown(self):
        if self.job_process and self.job_process.poll() is None:
            self.job_process.terminate()
