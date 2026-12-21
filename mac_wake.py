"""The wake-up: light rises in waves up the sides of every screen and flows into Leo's capsule, breathing as it goes.

Along both sides, wavy lines of light in the capsule's colours (mint, cyan, soft violet) rise upwards; along the top,
waves drift in from the corners towards the middle. Twice, a streak of light runs from each bottom corner, up the side,
across the top and down into the capsule, and a soft glow around the whole edge swells as it arrives and settles in
between, like breathing. It is drawn in see-through panels above every window, ignores clicks, reads nothing, and
closes itself after under five seconds. With Reduce Motion on, the edge only fades in and out.
"""
import math
import AppKit
from Quartz import (CABasicAnimation, CACurrentMediaTime, CAGradientLayer, CAKeyframeAnimation, CALayer, CAMediaTimingFunction,
                    CAShapeLayer, CATransaction, CGPathAddLineToPoint, CGPathAddQuadCurveToPoint, CGPathCreateMutable,
                    CGPathCreateWithRoundedRect, CGPathMoveToPoint)
from mac_pill import colour, still

MINT, CYAN, VIOLET = '#5dffb0', '#3fd6ff', '#8a6bff'
SECONDS = 4.6
FLOWS = (0.3, 2.2)  # When each streak of light leaves the bottom corners.
LAG = 0.28  # How far behind its head a streak's tail starts.
TRAVEL = 1.5  # Seconds from a bottom corner into Leo.
ARRIVALS = tuple(start + TRAVEL for start in FLOWS)  # When the capsule takes the light in: see Pill.flash.
CORNER, STRIP = 12, 44  # The display's rounded corners; how far the waves reach in from the edge.
_showing = []  # Panels on screen now. Kept here so they are not freed while they play.


def play(leo=None):
    """Play on every screen. `leo` is the capsule's frame on screen ((x, y), (width, height)), where the light flows in."""
    for screen in AppKit.NSScreen.screens():
        frame = screen.frame()
        size = frame.size
        if leo and frame.origin.x <= leo[0][0] <= frame.origin.x + size.width and frame.origin.y <= leo[0][1] <= frame.origin.y + size.height:
            target = ((leo[0][0] - frame.origin.x, leo[0][1] - frame.origin.y), leo[1])
        else:  # Another screen: the light meets in the middle of its top edge.
            target = ((size.width / 2 - 48, size.height - 84), (96, 38))
        panel = _panel(frame)
        _showing.append(panel)
        CATransaction.begin()
        CATransaction.setCompletionBlock_(lambda panel=panel: _finish(panel))
        _draw(panel.contentView().layer(), size, target, still())
        CATransaction.commit()
        panel.orderFrontRegardless()


def finish_all():
    """Take away any light still on screen. Normally each one closes itself."""
    for panel in list(_showing):
        _finish(panel)


def _finish(panel):
    panel.orderOut_(None)
    if panel in _showing:
        _showing.remove(panel)


def _panel(frame):
    style = AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel
    panel = AppKit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(frame, style, AppKit.NSBackingStoreBuffered, False)
    panel.setOpaque_(False)
    panel.setBackgroundColor_(AppKit.NSColor.clearColor())
    panel.setHasShadow_(False)
    panel.setLevel_(AppKit.NSScreenSaverWindowLevel)
    panel.setIgnoresMouseEvents_(True)
    panel.setHidesOnDeactivate_(False)
    panel.setReleasedWhenClosed_(False)
    panel.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces | AppKit.NSWindowCollectionBehaviorStationary
                                 | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary | AppKit.NSWindowCollectionBehaviorIgnoresCycle)
    panel.setFrame_display_(frame, False)
    panel.contentView().setWantsLayer_(True)
    return panel


# ---- animation helpers ----

def _keep(animation, start, seconds):
    animation.setBeginTime_(start)
    animation.setDuration_(seconds)
    animation.setFillMode_('both')
    animation.setRemovedOnCompletion_(False)
    return animation


def _keyframes(path, values, times, start, seconds=SECONDS):
    move = CAKeyframeAnimation.animationWithKeyPath_(path)
    move.setValues_(values)
    move.setKeyTimes_(times)
    move.setTimingFunctions_([CAMediaTimingFunction.functionWithName_('easeInEaseOut')] * (len(values) - 1))
    return _keep(move, start, seconds)


def _glowing(shape, shade, width, glow):
    shape.setFillColor_(None)
    shape.setStrokeColor_(colour(shade).CGColor())
    shape.setLineWidth_(width)
    shape.setLineCap_('round')
    shape.setLineJoin_('round')
    shape.setShadowColor_(colour(shade).CGColor())
    shape.setShadowOpacity_(1.0)
    shape.setShadowRadius_(glow)
    shape.setShadowOffset_((0, 0))
    return shape


def _gradient(frame, shades, start, end):
    layer = CAGradientLayer.layer()
    layer.setFrame_(frame)
    layer.setColors_([colour(shade, alpha).CGColor() for shade, alpha in shades])
    layer.setStartPoint_(start)
    layer.setEndPoint_(end)
    return layer


def _wave_path(length, across, wavelength, height, upright, mirrored):
    """A sine wave `length` long, swinging `height` in from the screen's edge. Upright waves run up the sides."""
    path = CGPathCreateMutable()
    for step in range(0, int(length) + 7, 6):
        swing = 3 + height * (1 + math.sin(step / wavelength * 2 * math.pi))
        offset = across - swing if mirrored else swing
        x, y = (offset, step) if upright else (step, offset)
        (CGPathMoveToPoint if step == 0 else CGPathAddLineToPoint)(path, None, x, y)
    return path


# ---- what is drawn ----

def _draw(root, size, leo, calm):
    now = CACurrentMediaTime()
    width, height = size.width, size.height
    whole = CALayer.layer()
    whole.setFrame_(((0, 0), size))
    whole.setOpacity_(0)
    root.addSublayer_(whole)
    _edge(whole, size, now, calm)
    if not calm:
        for mirrored in (False, True):
            _rising(whole, size, mirrored, now)
            _drifting(whole, size, mirrored, now)
            _streaks(whole, size, leo, mirrored, now)
        _bloom(whole, leo, now)
    whole.addAnimation_forKey_(_keyframes('opacity', [0, 1, 1, 0], [0, 0.1, 0.86, 1], now), 'fade')


def _edge(parent, size, now, calm):
    """A soft glow all round the edge, which breathes in as the light reaches Leo and out in between."""
    first, second = (arrival / SECONDS for arrival in ARRIVALS)
    for line_width, glow, strength in ((8, 20, 0.5), (2, 0, 0.7)):
        band = _gradient(((0, 0), size), [(VIOLET, 1), (CYAN, 1), (MINT, 1)], (0.5, 0), (0.5, 1))
        line = CAShapeLayer.layer()
        line.setFrame_(((0, 0), size))
        inset = line_width / 2
        line.setPath_(CGPathCreateWithRoundedRect(((inset, inset), (size.width - line_width, size.height - line_width)), CORNER, CORNER, None))
        _glowing(line, '#ffffff', line_width, glow)
        if not glow:
            line.setShadowOpacity_(0)
        band.setMask_(line)
        band.setOpacity_(strength)
        parent.addSublayer_(band)
        if glow and not calm:
            times = [0, first - 0.12, first, first + 0.16, second - 0.06, second, 1]
            band.addAnimation_forKey_(_keyframes('opacity', [0.15, 0.45, 0.95, 0.3, 0.45, 0.95, 0.25], times, now), 'breathe')
            line.addAnimation_forKey_(_keyframes('lineWidth', [5, 9, 20, 8, 10, 22, 6], times, now), 'swell')


def _rising(parent, size, mirrored, now):
    """Wavy lines of light running up one side, brighter towards the top, where Leo is."""
    x = size.width - STRIP if mirrored else 0
    for wavelength, swing, line_width, glow, seconds, shades in (
            (240, 7, 2.4, 10, 1.3, [(MINT, 0), (MINT, 0.6), (CYAN, 1)]),
            (170, 4, 1.4, 7, 0.95, [(VIOLET, 0), (VIOLET, 0.55), (MINT, 0.95)])):
        strip = CALayer.layer()
        strip.setFrame_(((x, 0), (STRIP, size.height)))
        strip.setMasksToBounds_(True)
        light = _gradient(((0, 0), (STRIP, size.height)), shades, (0.5, 0), (0.5, 1))
        wave = CAShapeLayer.layer()
        wave.setFrame_(((0, -wavelength), (STRIP, size.height + 2 * wavelength)))
        wave.setPath_(_wave_path(size.height + 2 * wavelength, STRIP, wavelength, swing, True, mirrored))
        _glowing(wave, '#ffffff', line_width, glow)
        light.setMask_(wave)
        strip.addSublayer_(light)
        parent.addSublayer_(strip)
        rise = CABasicAnimation.animationWithKeyPath_('position.y')
        middle = wave.position().y
        rise.setFromValue_(middle)
        rise.setToValue_(middle + wavelength)  # Up by one wave, over and over: it seems to flow upwards.
        rise.setRepeatCount_(math.ceil(SECONDS / seconds))
        wave.addAnimation_forKey_(_keep(rise, now, seconds), 'rise')


def _drifting(parent, size, mirrored, now):
    """Along the top, waves drift in from one corner towards the middle."""
    half = size.width / 2
    x = half if mirrored else 0
    wavelength = 200
    strip = CALayer.layer()
    strip.setFrame_(((x, size.height - STRIP), (half, STRIP)))
    strip.setMasksToBounds_(True)
    shades = [(CYAN, 1), (VIOLET, 0.5), (VIOLET, 0)] if mirrored else [(MINT, 0), (MINT, 0.5), (CYAN, 1)]
    light = _gradient(((0, 0), (half, STRIP)), shades, (0, 0.5), (1, 0.5))
    wave = CAShapeLayer.layer()
    wave.setFrame_(((-wavelength, 0), (half + 2 * wavelength, STRIP)))
    wave.setPath_(_wave_path(half + 2 * wavelength, STRIP, wavelength, 5, False, True))
    _glowing(wave, '#ffffff', 2, 9)
    light.setMask_(wave)
    strip.addSublayer_(light)
    parent.addSublayer_(strip)
    drift = CABasicAnimation.animationWithKeyPath_('position.x')
    middle = wave.position().x
    drift.setFromValue_(middle)
    drift.setToValue_(middle + (-wavelength if mirrored else wavelength))  # Always towards the middle.
    drift.setRepeatCount_(math.ceil(SECONDS / 1.2))
    wave.addAnimation_forKey_(_keep(drift, now, 1.2), 'drift')


def _streaks(parent, size, leo, mirrored, now):
    """A streak of light from a bottom corner, up the side, across the top and down into Leo."""
    (left, bottom), (width, height) = leo
    middle_y = bottom + height / 2
    edge, top = 4, size.height - 4

    def x(value):  # The right-hand streak is the mirror image of the left one, about Leo's middle.
        return 2 * (left + width / 2) - value if mirrored else value
    side = size.width - edge if mirrored else edge
    path = CGPathCreateMutable()
    CGPathMoveToPoint(path, None, side, -10)
    CGPathAddLineToPoint(path, None, side, top - 40)
    CGPathAddQuadCurveToPoint(path, None, side, top, (size.width - 40) if mirrored else 40, top)
    CGPathAddLineToPoint(path, None, x(left - 70), top)
    CGPathAddQuadCurveToPoint(path, None, x(left - 4), top, x(left + 10), middle_y)
    shade = VIOLET if mirrored else MINT
    for line_width, glow, tint in ((3.5, 14, shade), (1.4, 4, '#ffffff')):
        streak = _glowing(CAShapeLayer.layer(), tint, line_width, glow)
        streak.setPath_(path)
        streak.setStrokeEnd_(0)
        parent.addSublayer_(streak)
        for key, lag in (('strokeEnd', 0.0), ('strokeStart', LAG)):
            streak.addAnimation_forKey_(_runs(key, lag, now), key)


def _runs(key, lag, now):
    """One timeline for both streaks: each runs the path from 0 to 1, then waits, hidden, back at 0."""
    times, values, easing = [0.0], [0.0], []
    glide = CAMediaTimingFunction.functionWithControlPoints____(0.45, 0.0, 0.25, 1.0)  # Speeds up, then eases into Leo.
    still_ = CAMediaTimingFunction.functionWithName_('linear')
    for start in FLOWS:
        leave, arrive = start + lag, start + lag + TRAVEL - lag * 0.5
        times += [leave / SECONDS, arrive / SECONDS, (start + TRAVEL + LAG) / SECONDS]
        values += [0.0, 1.0, 0.0]  # Back to 0 only once head and tail have both reached Leo: nothing shows.
        easing += [still_, glide, still_]
    times.append(1.0)
    values.append(0.0)
    easing.append(still_)
    run = CAKeyframeAnimation.animationWithKeyPath_(key)
    run.setValues_(values)
    run.setKeyTimes_(times)
    run.setTimingFunctions_(easing)
    run.setCalculationMode_('linear')
    return _keep(run, now, SECONDS)


def _bloom(parent, leo, now):
    """A soft burst where the light meets Leo, each time it arrives."""
    (left, bottom), (width, height) = leo
    glow = CALayer.layer()
    glow.setFrame_(((left - 10, bottom - 10), (width + 20, height + 20)))
    glow.setCornerRadius_((height + 20) / 2)
    glow.setBackgroundColor_(colour(CYAN, 0.35).CGColor())
    glow.setShadowColor_(colour(MINT).CGColor())
    glow.setShadowOpacity_(1.0)
    glow.setShadowRadius_(26)
    glow.setShadowOffset_((0, 0))
    glow.setOpacity_(0)
    parent.addSublayer_(glow)
    times, values, scale = [0], [0], [0.8]
    for arrival in ARRIVALS:
        times += [(arrival - 0.12) / SECONDS, arrival / SECONDS, (arrival + 0.5) / SECONDS]
        values += [0, 1, 0]
        scale += [0.8, 1.25, 1.6]
    times.append(1)
    values.append(0)
    scale.append(1.6)
    glow.addAnimation_forKey_(_keyframes('opacity', values, times, now), 'burst')
    glow.addAnimation_forKey_(_keyframes('transform.scale', scale, times, now), 'grow')
