"""The small pill at the top right of a Mac's screen, which shows what Voice Desk is doing while you use other apps.

It floats above every app, never takes the keyboard, and lets clicks through to whatever is under it.
"""
import AppKit
from Quartz import CGPathCreateWithRoundedRect, CABasicAnimation, CALayer, CAMediaTimingFunction, CATransaction
from theme import meter_height

# The glow around the pill for each state: (colour, how strong, seconds per pulse or 0 for a steady glow).
GLOWS = {
    'off': ('#7d879c', 0.0, 0), 'loading': ('#8fa3d6', 0.5, 1.6), 'waiting': ('#5b8cff', 0.55, 0), 'awake': ('#ffbe3d', 1.0, 0.7),
    'working': ('#a67bff', 0.95, 1.1), 'speaking': ('#4fd1e8', 0.8, 1.1), 'asking': ('#ffbe3d', 1.0, 0.9),
    'done': ('#3ddc84', 1.0, 0), 'error': ('#ff5d4d', 1.0, 0)}
HEIGHT, GLOW, SMALLEST, LARGEST = 46, 26, 190, 380
BARS = (0.55, 1.0, 0.75, 0.4)


def colour(value, alpha=1.0):
    r, g, b = (int(value[i:i+2], 16) / 255 for i in (1, 3, 5))
    return AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, alpha)


def short(text, length=46):
    text = ' '.join(text.split())
    return text if len(text) <= length else text[:length-1].rstrip() + '…'


class Pill:
    def __init__(self):
        style = AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel
        size = ((0, 0), (SMALLEST + 2*GLOW, HEIGHT + 2*GLOW))
        self.panel = panel = AppKit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(size, style, AppKit.NSBackingStoreBuffered, False)
        panel.setOpaque_(False)
        panel.setBackgroundColor_(AppKit.NSColor.clearColor())
        panel.setHasShadow_(False)
        panel.setLevel_(AppKit.NSStatusWindowLevel)
        panel.setIgnoresMouseEvents_(True)
        panel.setHidesOnDeactivate_(False)
        panel.setCanHide_(False)
        panel.setReleasedWhenClosed_(False)
        panel.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces | AppKit.NSWindowCollectionBehaviorStationary
                                     | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary | AppKit.NSWindowCollectionBehaviorIgnoresCycle)
        self.view = view = panel.contentView()
        view.setWantsLayer_(True)
        self.body = CALayer.layer()
        self.body.setCornerRadius_(HEIGHT / 2)
        self.body.setBackgroundColor_(colour('#121a30', 0.96).CGColor())
        self.body.setBorderWidth_(2)
        self.body.setShadowOffset_((0, 0))
        self.body.setShadowRadius_(11)
        view.layer().addSublayer_(self.body)
        self.bars = []
        for _ in BARS:
            bar = CALayer.layer()
            bar.setCornerRadius_(2)
            self.body.addSublayer_(bar)
            self.bars.append(bar)
        self.title = self.label(13, AppKit.NSFontWeightSemibold, '#ffffff')
        self.detail = self.label(11, AppKit.NSFontWeightRegular, '#b9c4dd')
        self.shown, self.mode = None, ''
        self.show('loading', 'Voice Desk', 'Starting…')
        panel.orderFrontRegardless()

    def label(self, size, weight, shade):
        label = AppKit.NSTextField.labelWithString_('')
        label.setFont_(AppKit.NSFont.systemFontOfSize_weight_(size, weight))
        label.setTextColor_(colour(shade))
        label.setLineBreakMode_(AppKit.NSLineBreakByTruncatingTail)
        self.view.addSubview_(label)
        return label

    def show(self, mode, title, detail=''):
        """Change what it says. Does nothing when that is already showing."""
        if self.shown == (mode, title, detail):
            return
        self.shown = (mode, title, detail)
        self.title.setStringValue_(short(title))
        self.detail.setStringValue_(short(detail, 60))
        wide = max(label.intrinsicContentSize().width for label in (self.title, self.detail))
        width = round(min(LARGEST, max(SMALLEST, wide + 78)))
        screen = AppKit.NSScreen.screens()[0].visibleFrame()  # Below the menu bar.
        right, top = screen.origin.x + screen.size.width - 14, screen.origin.y + screen.size.height - 12
        self.panel.setFrame_display_(((right - width - GLOW, top - HEIGHT - GLOW), (width + 2*GLOW, HEIGHT + 2*GLOW)), True)
        for label, y, height in ((self.title, 23 if detail else 14, 18), (self.detail, 7, 16)):
            label.setFrame_(((GLOW + 48, GLOW + y), (width - 64, height)))
        CATransaction.begin()
        CATransaction.setDisableActions_(True)
        self.body.setFrame_(((GLOW, GLOW), (width, HEIGHT)))
        # Without its outline, the glow would be worked out again for every frame.
        self.body.setShadowPath_(CGPathCreateWithRoundedRect(((0, 0), (width, HEIGHT)), HEIGHT/2, HEIGHT/2, None))
        if mode != self.mode:
            self.mode = mode
            self.glow(*GLOWS[mode])
        CATransaction.commit()
        self.level(0)

    def glow(self, shade, strength, pulse):
        tint = colour(shade).CGColor()
        self.body.setBorderColor_(tint)
        self.body.setShadowColor_(tint)
        self.body.setShadowOpacity_(strength)
        for bar in self.bars:
            bar.setBackgroundColor_(tint)
        self.body.removeAnimationForKey_('pulse')
        if pulse and not AppKit.NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion():
            beat = CABasicAnimation.animationWithKeyPath_('shadowOpacity')
            beat.setFromValue_(strength)
            beat.setToValue_(strength * 0.25)
            beat.setDuration_(pulse)
            beat.setAutoreverses_(True)
            beat.setRepeatCount_(1e9)
            beat.setTimingFunction_(CAMediaTimingFunction.functionWithName_('easeInEaseOut'))
            self.body.addAnimation_forKey_(beat, 'pulse')

    def level(self, loudness):
        """Move the four bars with the microphone, so you can see that it hears you."""
        reach = meter_height(loudness)
        CATransaction.begin()
        CATransaction.setAnimationDuration_(0.1)
        for number, (bar, share) in enumerate(zip(self.bars, BARS)):
            height = 5 + 19 * reach * share
            bar.setFrame_(((18 + number*6, (HEIGHT - height) / 2), (4, height)))
        CATransaction.commit()

    def close(self):
        self.panel.orderOut_(None)
