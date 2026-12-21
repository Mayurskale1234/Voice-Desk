"""The capsule at the top of a Mac's screen: Leo's face, which shows what Voice Desk is doing while you use other apps.

A small black capsule with two glowing eyes. While it waits for "Leo" it glides slowly along the top edge and looks
around. When it hears you it stretches open and a meter moves with your voice; it shows what it is doing, asks, and
turns green or red when a command is done or goes wrong. It floats above every app and never takes the keyboard.
Clicks reach it only over the capsule itself: a click calls Leo, a right-click opens its menu.
"""
import random
import time
import AppKit
from Quartz import (CABasicAnimation, CAGradientLayer, CAKeyframeAnimation, CALayer, CAMediaTimingFunction, CAShapeLayer,
                    CATransaction, CGPathAddQuadCurveToPoint, CGPathCreateMutable, CGPathCreateWithRoundedRect, CGPathMoveToPoint)
from theme import meter_height

# Outline colour, how strongly it glows, and the colour of the eyes, for each state.
LOOKS = {
    'off': ('#3a4644', 0.0, '#6f8580'), 'loading': ('#8fa3d6', 0.25, '#b9c8ee'), 'waiting': ('#5dffb0', 0.0, '#c9fff0'),
    'awake': ('#5dffb0', 0.6, '#c9fff0'), 'working': ('#8a6bff', 0.45, '#c9fff0'), 'speaking': ('#8a6bff', 0.55, '#c9fff0'),
    'asking': ('#ffc44d', 0.65, '#ffe3a3'), 'done': ('#3ddc84', 0.65, '#7dffb5'), 'error': ('#ff5d4d', 0.65, '#ffb0a6')}
COMPACT = {'off', 'loading', 'waiting'}  # Just the eyes. The others open up to show words.
WIDEST, GLOW, GAP_BELOW_MENU = 460, 30, 8
PANEL_W, PANEL_H = WIDEST + 2*GLOW, 62 + 2*GLOW
SMALL_W, SMALL_H = 96, 38
BARS = (0.45, 0.8, 1.0, 0.7, 0.95, 0.6, 0.4)
BAR_W, BAR_GAP = 4, 3
SPRING = (0.3, 1.35, 0.5, 1.0)  # A little overshoot, so it stretches open like something soft.


def colour(value, alpha=1.0):
    r, g, b = (int(value[i:i+2], 16) / 255 for i in (1, 3, 5))
    return AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, alpha)


def short(text, length=46):
    text = ' '.join(text.split())
    return text if len(text) <= length else text[:length-1].rstrip() + '…'


def still():
    """True when the person asked macOS for less motion."""
    return bool(AppKit.NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())


def eye_shape(mode, number):
    """(width, height, filled, path) of one eye. Paths are drawn in the eye's own box."""
    if mode == 'done':  # Happy: two little arches.
        path = CGPathCreateMutable()
        CGPathMoveToPoint(path, None, 1.5, 1.5)
        CGPathAddQuadCurveToPoint(path, None, 6, 11, 10.5, 1.5)
        return 12, 8, False, path
    width, height = {'awake': (11, 21), 'error': (11, 4), 'off': (10, 3)}.get(mode, (8, 14))
    if mode == 'asking' and number == 0:
        height = 8  # One eye squints while it waits for your answer.
    radius = min(width, height) / 2
    return width, height, True, CGPathCreateWithRoundedRect(((0, 0), (width, height)), radius, radius, None)


def capsule_size(mode, text_width, bars):
    if mode in COMPACT:
        return SMALL_W, SMALL_H
    inside = 16 + 30 + 14 + text_width + (14 + len(BARS)*BAR_W + (len(BARS)-1)*BAR_GAP if bars else 0) + 18
    return round(min(WIDEST, max(220, inside))), (60 if mode == 'awake' else 52)


class _View(AppKit.NSView):
    """The panel's view. Takes the first click without making Voice Desk the front app."""
    def acceptsFirstMouse_(self, event):
        return True

    def mouseDown_(self, event):
        self.owner.clicked()

    def rightMouseDown_(self, event):
        self.owner.open_menu(event, self)


class _MenuTarget(AppKit.NSObject):
    def choose_(self, item):
        self.owner.chosen(item.tag())


class Pill:
    def __init__(self, on_click=None, menu=None, roam=True):
        """on_click() runs on a click; menu() gives [(title, action) or None for a line] for a right-click."""
        self.on_click, self.menu_items, self.roam = on_click, menu, roam
        style = AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel
        self.panel = panel = AppKit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            ((0, 0), (PANEL_W, PANEL_H)), style, AppKit.NSBackingStoreBuffered, False)
        panel.setOpaque_(False)
        panel.setBackgroundColor_(AppKit.NSColor.clearColor())
        panel.setHasShadow_(False)
        panel.setLevel_(AppKit.NSStatusWindowLevel)
        panel.setIgnoresMouseEvents_(True)
        panel.setHidesOnDeactivate_(False)
        panel.setCanHide_(False)
        panel.setReleasedWhenClosed_(False)
        panel.setBecomesKeyOnlyIfNeeded_(True)
        panel.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces | AppKit.NSWindowCollectionBehaviorStationary
                                     | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary | AppKit.NSWindowCollectionBehaviorIgnoresCycle)
        self.view = view = _View.alloc().initWithFrame_(((0, 0), (PANEL_W, PANEL_H)))
        view.owner = self
        view.setWantsLayer_(True)
        panel.setContentView_(view)
        self.target = _MenuTarget.alloc().init()
        self.target.owner = self
        self.actions = []

        self.box = CALayer.layer()  # Holds the rest, so it can shake or bounce as one.
        self.glow = CALayer.layer()
        self.glow.setBackgroundColor_(colour('#000000').CGColor())
        self.glow.setShadowOffset_((0, 0))
        self.glow.setShadowRadius_(16)
        self.body = CALayer.layer()
        self.body.setBackgroundColor_(colour('#000000', 0.96).CGColor())
        self.body.setMasksToBounds_(True)
        self.body.setBorderColor_(colour('#ffffff', 0.08).CGColor())
        self.body.setBorderWidth_(1)
        self.shine = CAGradientLayer.layer()
        self.shine.setColors_([colour('#ffffff', 0).CGColor(), colour('#ffffff', 0.2).CGColor(), colour('#ffffff', 0).CGColor()])
        self.shine.setStartPoint_((0, 0.5))
        self.shine.setEndPoint_((1, 0.5))
        self.shine.setHidden_(True)
        self.eyes = CALayer.layer()
        self.eye = [CAShapeLayer.layer() for _ in range(2)]
        for eye in self.eye:
            eye.setLineWidth_(3)
            eye.setLineCap_('round')
            self.eyes.addSublayer_(eye)
        self.bars = []
        for _ in BARS:
            bar = CAGradientLayer.layer()
            bar.setColors_([colour('#8a6bff').CGColor(), colour('#5dffb0').CGColor()])
            bar.setCornerRadius_(BAR_W / 2)
            self.bars.append(bar)
        for layer in (self.shine, self.eyes, *self.bars):
            self.body.addSublayer_(layer)
        self.box.addSublayer_(self.glow)
        self.box.addSublayer_(self.body)
        view.layer().addSublayer_(self.box)
        self.title = self.label(14, AppKit.NSFontWeightSemibold, '#ffffff')
        self.detail = self.label(11.5, AppKit.NSFontWeightRegular, '#9fb6b0')

        self.shown, self.mode, self.size, self.loudness = None, '', (SMALL_W, SMALL_H), 0.0
        self.centre = self.screen().origin.x + self.screen().size.width / 2
        self.next_move, self.heading = time.monotonic() + 6, 0
        self.place(self.centre, 0)
        self.show('loading', 'Voice Desk', 'Starting…')
        panel.orderFrontRegardless()

    # ---- building blocks ----

    def label(self, size, weight, shade):
        label = AppKit.NSTextField.labelWithString_('')
        label.setFont_(AppKit.NSFont.systemFontOfSize_weight_(size, weight))
        label.setTextColor_(colour(shade))
        label.setLineBreakMode_(AppKit.NSLineBreakByTruncatingTail)
        label.setHidden_(True)
        self.view.addSubview_(label)
        return label

    @staticmethod
    def screen():
        return AppKit.NSScreen.screens()[0].visibleFrame()  # Below the menu bar.

    def place(self, centre, seconds):
        """Move the capsule's middle to this point along the top edge, keeping all of it on the screen."""
        screen, width = self.screen(), self.size[0]
        self.centre = min(max(centre, screen.origin.x + width/2 + 12), screen.origin.x + screen.size.width - width/2 - 12)
        top = screen.origin.y + screen.size.height - GAP_BELOW_MENU
        frame = ((self.centre - PANEL_W/2, top - PANEL_H + GLOW), (PANEL_W, PANEL_H))
        if seconds <= 0:
            self.panel.setFrame_display_(frame, True)
            return
        AppKit.NSAnimationContext.beginGrouping()
        context = AppKit.NSAnimationContext.currentContext()
        context.setDuration_(seconds)
        context.setTimingFunction_(CAMediaTimingFunction.functionWithName_('easeInEaseOut'))
        self.panel.animator().setFrame_display_(frame, True)
        AppKit.NSAnimationContext.endGrouping()

    def capsule_on_screen(self):
        frame, (width, height) = self.panel.frame(), self.size
        return ((frame.origin.x + (PANEL_W - width)/2, frame.origin.y + PANEL_H - GLOW - height), (width, height))

    # ---- what it shows ----

    def show(self, mode, title, detail=''):
        """Change what it says and how it looks. Does nothing when that is already showing."""
        if self.shown == (mode, title, detail):
            return
        changed = mode != self.mode
        self.shown, self.mode = (mode, title, detail), mode
        compact = mode in COMPACT
        self.title.setStringValue_(short(title))
        self.detail.setStringValue_(short(detail, 60))
        bars = mode in ('awake', 'speaking')
        words = 0 if compact else max(self.title.intrinsicContentSize().width, self.detail.intrinsicContentSize().width if detail else 0)
        self.size = width, height = capsule_size(mode, words, bars)
        self.view.setToolTip_(f'{title}\n{detail}'.strip())
        outline, strength, eyes = LOOKS.get(mode, LOOKS['waiting'])
        moving = not still()

        CATransaction.begin()
        CATransaction.setAnimationDuration_(0.55 if moving else 0)
        CATransaction.setAnimationTimingFunction_(CAMediaTimingFunction.functionWithControlPoints____(*SPRING))
        left, bottom = (PANEL_W - width) / 2, PANEL_H - GLOW - height
        self.box.setFrame_(((left, bottom), (width, height)))
        for layer in (self.glow, self.body):
            layer.setFrame_(((0, 0), (width, height)))
            layer.setCornerRadius_(height / 2)
        self.glow.setShadowColor_(colour(outline).CGColor())
        self.glow.setShadowOpacity_(strength)
        self.body.setBorderColor_(colour(outline).CGColor() if strength else colour('#ffffff', 0.08).CGColor())
        self.body.setBorderWidth_(2 if mode in ('asking', 'done', 'error') else 1)
        self.draw_eyes(mode, eyes, compact, width, height)
        self.shine.setFrame_(((0, 0), (width * 0.6, height)))
        x = width - 18 - len(BARS)*BAR_W - (len(BARS)-1)*BAR_GAP
        for number, bar in enumerate(self.bars):
            bar.setHidden_(not bars)
            bar.setFrame_(((x + number*(BAR_W+BAR_GAP), (height - 6) / 2), (BAR_W, 6)))
        CATransaction.commit()

        for label in (self.title, self.detail):
            label.setHidden_(compact or (label is self.detail and not detail))
        text_left = left + 16 + 30 + 14
        text_width = width - (text_left - left) - 18 - ((14 + len(BARS)*BAR_W + (len(BARS)-1)*BAR_GAP) if bars else 0)
        middle = bottom + height / 2
        if detail:
            self.title.setFrame_(((text_left, middle), (text_width, 19)))
            self.detail.setFrame_(((text_left, middle - 17), (text_width, 16)))
        else:
            self.title.setFrame_(((text_left, middle - 10), (text_width, 19)))
        if changed:
            self.animate(mode, moving)
            if not compact:
                self.place(self.screen().origin.x + self.screen().size.width / 2, 0.45 if moving else 0)

    def draw_eyes(self, mode, shade, compact, width, height):
        shapes = [eye_shape(mode, number) for number in range(2)]
        gap = 9 if mode != 'done' else 7
        across = shapes[0][0] + gap + shapes[1][0]
        tallest = max(shape[1] for shape in shapes)
        x = (width - across) / 2 if compact else 16 + (30 - across) / 2
        self.eyes.setFrame_(((x, (height - tallest) / 2), (across, tallest)))
        left = 0
        for eye, (w, h, filled, path) in zip(self.eye, shapes):
            eye.setFrame_(((left, (tallest - h) / 2), (w, h)))
            eye.setPath_(path)
            eye.setFillColor_(colour(shade).CGColor() if filled else None)
            eye.setStrokeColor_(None if filled else colour(shade).CGColor())
            eye.setShadowColor_(colour(shade).CGColor())
            eye.setShadowOpacity_(0.0 if mode == 'off' else 0.8)
            eye.setShadowRadius_(5)
            eye.setShadowOffset_((0, 0))
            left += w + gap

    def animate(self, mode, moving):
        """Start the moves that belong to this state, and stop the others."""
        for layer, key in ((self.box, 'shake'), (self.box, 'pop'), (self.eyes, 'look'), (self.eyes, 'up'), (self.shine, 'sweep')) + tuple((eye, 'blink') for eye in self.eye):
            layer.removeAnimationForKey_(key)
        self.shine.setHidden_(mode != 'working')
        if not moving:
            return
        forever = 1e9
        if mode in ('waiting', 'awake', 'working', 'speaking'):
            for eye in self.eye:
                blink = CAKeyframeAnimation.animationWithKeyPath_('transform.scale.y')
                blink.setValues_([1, 1, 0.12, 1])
                blink.setKeyTimes_([0, 0.93, 0.96, 1])
                blink.setDuration_(3.8)
                blink.setRepeatCount_(forever)
                eye.addAnimation_forKey_(blink, 'blink')
        if mode == 'waiting':
            look = CAKeyframeAnimation.animationWithKeyPath_('transform.translation.x')
            look.setValues_([0, 0, -4, -4, 4, 4, 0])
            look.setKeyTimes_([0, 0.45, 0.52, 0.65, 0.72, 0.88, 1])
            look.setDuration_(6)
            look.setRepeatCount_(forever)
            self.eyes.addAnimation_forKey_(look, 'look')
        elif mode == 'loading':
            for eye in self.eye:
                breathe = CABasicAnimation.animationWithKeyPath_('opacity')
                breathe.setFromValue_(1.0)
                breathe.setToValue_(0.35)
                breathe.setDuration_(0.8)
                breathe.setAutoreverses_(True)
                breathe.setRepeatCount_(forever)
                eye.addAnimation_forKey_(breathe, 'blink')
        elif mode == 'working':
            up = CABasicAnimation.animationWithKeyPath_('transform.translation.y')
            up.setFromValue_(4)
            up.setToValue_(4)
            up.setDuration_(forever)
            self.eyes.addAnimation_forKey_(up, 'up')  # Looks up, thinking.
            sweep = CABasicAnimation.animationWithKeyPath_('position.x')
            sweep.setFromValue_(-self.size[0] * 0.3)
            sweep.setToValue_(self.size[0] * 1.3)
            sweep.setDuration_(1.3)
            sweep.setRepeatCount_(forever)
            sweep.setTimingFunction_(CAMediaTimingFunction.functionWithName_('easeInEaseOut'))
            self.shine.addAnimation_forKey_(sweep, 'sweep')
        elif mode == 'error':
            shake = CAKeyframeAnimation.animationWithKeyPath_('transform.translation.x')
            shake.setValues_([0, -6, 6, -6, 6, -3, 0])
            shake.setDuration_(0.5)
            self.box.addAnimation_forKey_(shake, 'shake')
        elif mode == 'done':
            pop = CAKeyframeAnimation.animationWithKeyPath_('transform.scale')
            pop.setValues_([1, 1.08, 0.98, 1])
            pop.setDuration_(0.45)
            self.box.addAnimation_forKey_(pop, 'pop')

    def flash(self):
        """Take in the light of the wake-up: a mint glow that swells and settles, and a small bounce."""
        if still():
            return
        glow = CAKeyframeAnimation.animationWithKeyPath_('shadowOpacity')
        glow.setValues_([self.glow.shadowOpacity(), 1.0, self.glow.shadowOpacity()])
        glow.setKeyTimes_([0, 0.25, 1])
        glow.setDuration_(0.9)
        self.glow.setShadowColor_(colour('#5dffb0').CGColor())
        self.glow.addAnimation_forKey_(glow, 'flash')
        wide = CAKeyframeAnimation.animationWithKeyPath_('shadowRadius')
        wide.setValues_([16, 30, 16])
        wide.setKeyTimes_([0, 0.25, 1])
        wide.setDuration_(0.9)
        self.glow.addAnimation_forKey_(wide, 'flash_wide')
        pop = CAKeyframeAnimation.animationWithKeyPath_('transform.scale')
        pop.setValues_([1, 1.12, 0.97, 1])
        pop.setDuration_(0.5)
        self.box.addAnimation_forKey_(pop, 'pop')

    def level(self, loudness):
        """Move the meter with the microphone, so you can see that it hears you."""
        self.loudness = loudness

    def tick(self):
        """Every tenth of a second: the meter, gliding along the top, and whether clicks land on the capsule."""
        mode = self.mode
        if mode in ('awake', 'speaking'):
            reach = meter_height(self.loudness) if mode == 'awake' else random.uniform(0.35, 1.0)
            CATransaction.begin()
            CATransaction.setAnimationDuration_(0.12)
            height = self.size[1]
            for bar, share in zip(self.bars, BARS):
                tall = 6 + 26 * reach * share * random.uniform(0.75, 1.0)
                frame = bar.frame()
                bar.setFrame_(((frame.origin.x, (height - tall) / 2), (BAR_W, tall)))
            CATransaction.commit()
        now = time.monotonic()
        if mode == 'waiting' and self.roam and now >= self.next_move and not still():
            screen = self.screen()
            low, high = screen.origin.x + 140, screen.origin.x + screen.size.width - 140
            goal = random.uniform(low, high)
            if abs(goal - self.centre) < 220:
                goal = low if goal > self.centre else high
            seconds = min(9.0, max(3.0, abs(goal - self.centre) / 110))
            self.heading = 1 if goal > self.centre else -1
            self.place(goal, seconds)
            self.next_move = now + seconds + random.uniform(4, 10)
        elif mode != 'waiting':
            self.next_move = now + 6
        (x, y), (width, height) = self.capsule_on_screen()
        mouse = AppKit.NSEvent.mouseLocation()
        over = x <= mouse.x <= x + width and y <= mouse.y <= y + height
        self.panel.setIgnoresMouseEvents_(not over)

    # ---- clicks ----

    def clicked(self):
        if self.on_click:
            self.on_click()

    def open_menu(self, event, view):
        if not self.menu_items:
            return
        menu = AppKit.NSMenu.alloc().initWithTitle_('Voice Desk')
        menu.setAutoenablesItems_(False)
        self.actions = []
        for entry in self.menu_items():
            if entry is None:
                menu.addItem_(AppKit.NSMenuItem.separatorItem())
                continue
            title, action = entry
            item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, 'choose:', '')
            item.setTarget_(self.target)
            item.setTag_(len(self.actions))
            self.actions.append(action)
            menu.addItem_(item)
        AppKit.NSMenu.popUpContextMenu_withEvent_forView_(menu, event, view)

    def chosen(self, number):
        if 0 <= number < len(self.actions):
            self.actions[number]()

    def close(self):
        self.panel.orderOut_(None)
