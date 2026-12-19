"""Claude, used only to choose steps when Voice Desk controls the screen.

This is the one part that sends what is on screen over the internet. The key is kept in Windows
Credential Manager, never in config.json, and is never shown or logged.
"""
import json
import os
from pathlib import Path

STORE = 'Voice Desk/Claude API key'
MODEL = 'claude-opus-5-5'
PRICES = {'claude-opus-5-5': (4, 20), 'claude-sonnet-5-5': (2, 10)}  # US dollars per million tokens, in and out.


def saved_key():
    try:
        import win32cred
        return win32cred.CredRead(STORE, win32cred.CRED_TYPE_GENERIC)['CredentialBlob'].decode('utf-16-le')
    except Exception:
        return ''


def save_key(key):
    import win32cred
    key = key.strip()
    if not key.startswith('sk-ant-') or len(key) < 30 or any(c.isspace() for c in key):
        raise ValueError('That doesn’t look like a Claude key. It starts with sk-ant-.')
    win32cred.CredWrite({'Type': win32cred.CRED_TYPE_GENERIC, 'TargetName': STORE, 'UserName': 'Voice Desk',
                         'CredentialBlob': key, 'Persist': win32cred.CRED_PERSIST_LOCAL_MACHINE})


def remove_key():
    import pywintypes
    import win32cred
    try:
        win32cred.CredDelete(STORE, win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as exc:
        if exc.winerror != 1168:  # 1168: there was none.
            raise


def ready():
    """Whether a key or a sign-in made with Anthropic's own tool is available."""
    signed_in = Path(os.environ.get('APPDATA', '')) / 'Anthropic' / 'credentials'
    return bool(saved_key() or os.environ.get('ANTHROPIC_API_KEY') or os.environ.get('ANTHROPIC_AUTH_TOKEN')
                or signed_in.is_dir() and any(signed_in.glob('*.json')))


def explain(exc):
    """What went wrong with a request, and what to do about it."""
    import anthropic
    if isinstance(exc, anthropic.AuthenticationError):
        return 'Claude didn’t accept the key. Check it in Settings.'
    if isinstance(exc, anthropic.PermissionDeniedError):
        return 'This Claude key isn’t allowed to do that. Check its permissions in the Claude Console.'
    if isinstance(exc, anthropic.NotFoundError):
        return 'This Claude account can’t use the chosen model.'
    if isinstance(exc, anthropic.RateLimitError):
        return 'Claude is limiting requests from this account. Wait a minute, or check your spending limit.'
    if isinstance(exc, anthropic.APIStatusError):
        if exc.status_code == 402 or getattr(exc, 'type', '') == 'billing_error':
            return 'The Claude account has no credit. Add some in the Claude Console.'
        return f'Claude couldn’t answer (error {exc.status_code}). Try again in a moment.'
    if isinstance(exc, anthropic.APIConnectionError):
        return 'Can’t reach Claude. Check your internet connection.'
    return f'Something went wrong while asking Claude: {type(exc).__name__}.'


class Claude:
    """Asks one question at a time and adds up what it costs."""
    def __init__(self, model=MODEL, **options):
        import anthropic
        key = saved_key()
        self.model, self.spent = model, 0.0
        self.client = anthropic.Anthropic(timeout=45.0, max_retries=2, **({'api_key': key} if key else {}), **options)

    def check(self):
        """A free request that shows whether the key works."""
        import anthropic
        try:
            self.client.models.retrieve(self.model)
        except anthropic.AnthropicError as exc:
            raise ValueError(explain(exc)) from None
        return 'Connected to Claude. You can now ask for tasks on screen.'

    def __call__(self, rules, question, schema):
        import anthropic
        try:
            # If a safety filter wrongly declines a step, Anthropic retries it on another Claude model.
            reply = self.client.beta.messages.create(
                model=self.model, max_tokens=4000, system=rules, messages=[{'role': 'user', 'content': question}],
                output_config={'effort': 'low', 'format': {'type': 'json_schema', 'schema': schema}},
                betas=['server-side-fallback-2026-07-01'], fallbacks='default')
        except anthropic.AnthropicError as exc:
            raise ConnectionError(explain(exc)) from None
        price_in, price_out = PRICES.get(self.model, PRICES[MODEL])
        self.spent += (reply.usage.input_tokens * price_in + reply.usage.output_tokens * price_out) / 1e6
        if reply.stop_reason == 'refusal':
            raise ConnectionError('Claude declined to help with this task.')
        text = ''.join(block.text for block in reply.content if block.type == 'text')
        try:
            return json.loads(text)
        except ValueError:
            raise ValueError('The answer was cut short.') from None
