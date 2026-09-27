"""Read metadata, never pixels/titles, through macOS CoreGraphics/CoreFoundation."""
import ctypes as C
import plistlib


class Point(C.Structure):
    _fields_ = [('x', C.c_double), ('y', C.c_double)]


class Size(C.Structure):
    _fields_ = [('width', C.c_double), ('height', C.c_double)]


class Rect(C.Structure):
    _fields_ = [('origin', Point), ('size', Size)]


def sanitize_windows(rows, displays):
    result = []
    for order, row in enumerate(rows):
        bounds = row.get('kCGWindowBounds', {})
        x, y, width, height = [bounds.get(k, 0) for k in ('X', 'Y', 'Width', 'Height')]
        fractions = []
        for display in displays:
            dx, dy, dw, dh = display['bounds']
            area = max(0, min(x + width, dx + dw) - max(x, dx)) * max(
                0, min(y + height, dy + dh) - max(y, dy))
            fractions.append(area / (width * height) if width * height > 0 else 0)
        result.append({'id': row.get('kCGWindowNumber'), 'pid': row.get('kCGWindowOwnerPID'),
                       'app': row.get('kCGWindowOwnerName'), 'z_order': order,
                       'layer': row.get('kCGWindowLayer'), 'alpha': row.get('kCGWindowAlpha'),
                       'onscreen': row.get('kCGWindowIsOnscreen', False),
                       'frame': [x, y, width, height],
                       'max_display_fraction': max(fractions, default=0)})
    return result


def native_snapshot():
    cg = C.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    cf = C.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    cg.CGWindowListCopyWindowInfo.argtypes = [C.c_uint32, C.c_uint32]
    cg.CGWindowListCopyWindowInfo.restype = C.c_void_p
    cf.CFPropertyListCreateData.argtypes = [C.c_void_p, C.c_void_p, C.c_long,
                                          C.c_ulong, C.POINTER(C.c_void_p)]
    cf.CFPropertyListCreateData.restype = C.c_void_p
    cf.CFDataGetLength.argtypes = [C.c_void_p]
    cf.CFDataGetLength.restype = C.c_long
    cf.CFDataGetBytePtr.argtypes = [C.c_void_p]
    cf.CFDataGetBytePtr.restype = C.c_void_p
    cf.CFRelease.argtypes = [C.c_void_p]
    cf.CFRelease.restype = None
    cg.CGGetActiveDisplayList.argtypes = [C.c_uint32, C.POINTER(C.c_uint32), C.POINTER(C.c_uint32)]
    cg.CGGetActiveDisplayList.restype = C.c_int32
    cg.CGDisplayBounds.argtypes = [C.c_uint32]
    cg.CGDisplayBounds.restype = Rect
    cg.CGDisplayCopyDisplayMode.argtypes = [C.c_uint32]
    cg.CGDisplayCopyDisplayMode.restype = C.c_void_p
    cg.CGDisplayModeRelease.argtypes = [C.c_void_p]
    cg.CGDisplayModeRelease.restype = None
    for name in ['CGDisplayModeGetWidth', 'CGDisplayModeGetHeight',
                 'CGDisplayModeGetPixelWidth', 'CGDisplayModeGetPixelHeight']:
        fn = getattr(cg, name)
        fn.argtypes = [C.c_void_p]
        fn.restype = C.c_size_t
    count = C.c_uint32()
    if cg.CGGetActiveDisplayList(0, None, C.byref(count)) != 0:
        raise RuntimeError('Cannot enumerate displays')
    ids = (C.c_uint32 * count.value)()
    if cg.CGGetActiveDisplayList(count.value, ids, C.byref(count)) != 0:
        raise RuntimeError('Cannot read display IDs')
    displays = []
    for display_id in ids[:count.value]:
        bounds = cg.CGDisplayBounds(display_id)
        row = {'id': display_id, 'bounds': [bounds.origin.x, bounds.origin.y,
                                           bounds.size.width, bounds.size.height]}
        mode = cg.CGDisplayCopyDisplayMode(display_id)
        if mode:
            try:
                row['mode_size'] = [cg.CGDisplayModeGetWidth(mode), cg.CGDisplayModeGetHeight(mode)]
                row['render_pixels'] = [cg.CGDisplayModeGetPixelWidth(mode),
                                         cg.CGDisplayModeGetPixelHeight(mode)]
            finally:
                cg.CGDisplayModeRelease(mode)
        displays.append(row)
    # All windows, including offscreen/hidden; order is front to back.
    windows = cg.CGWindowListCopyWindowInfo(0, 0)
    if not windows:
        raise RuntimeError('Cannot enumerate native windows')
    try:
        data = cf.CFPropertyListCreateData(None, windows, 200, 0, None)
        if not data:
            raise RuntimeError('Cannot decode native window metadata')
        try:
            raw = plistlib.loads(C.string_at(cf.CFDataGetBytePtr(data), cf.CFDataGetLength(data)))
        finally:
            cf.CFRelease(data)
        return {'displays': displays, 'windows': sanitize_windows(raw, displays)}
    finally:
        cf.CFRelease(windows)
