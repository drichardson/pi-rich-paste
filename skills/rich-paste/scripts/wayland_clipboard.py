"""Native Wayland clipboard backend using libwayland-client and wlr-data-control.

Only the Python standard library and Linux's existing libwayland-client.so.0
are used.  A forked child owns the Wayland connection so the data source can
answer later paste requests, like xclip/wl-copy do.
"""

import ctypes
import os
from ctypes import c_char_p, c_int, c_uint32, c_void_p

LIB = "libwayland-client.so.0"
SEAT = b"wl_seat"


class _WlMessage(ctypes.Structure):
    _fields_ = [("name", c_char_p), ("signature", c_char_p), ("types", ctypes.POINTER(c_void_p))]


class _WlInterface(ctypes.Structure):
    _fields_ = [
        ("name", c_char_p),
        ("version", c_int),
        ("method_count", c_int),
        ("methods", ctypes.POINTER(_WlMessage)),
        ("event_count", c_int),
        ("events", ctypes.POINTER(_WlMessage)),
    ]


# Interfaces whose structs are not exported by libwayland-client.
_KEEP = []


def _message(name, signature, types=()):
    pointer = None
    if types:
        pointer = (c_void_p * len(types))(*[ctypes.cast(ctypes.pointer(t), c_void_p) if t else c_void_p() for t in types])
        _KEEP.append(pointer)
    return _WlMessage(name.encode(), signature.encode(), pointer)


def _interface(name, version, requests, events):
    request_array = (_WlMessage * len(requests))(*requests) if requests else None
    event_array = (_WlMessage * len(events))(*events) if events else None
    _KEEP.extend(x for x in (request_array, event_array) if x is not None)
    interface = _WlInterface(
        name.encode(), version, len(requests), request_array, len(events), event_array
    )
    _KEEP.append(interface)
    return interface


def _ptr(interface):
    return ctypes.cast(ctypes.pointer(interface), c_void_p)


def _data_control(prefix, version):
    offer = _interface(prefix + "_data_control_offer_v1", 1, [], [_message("offer", "s")])
    source = _interface(
        prefix + "_data_control_source_v1",
        1,
        [_message("offer", "s"), _message("destroy", "")],
        [_message("send", "sh"), _message("cancelled", "")],
    )
    device = _interface(
        prefix + "_data_control_device_v1",
        version,
        [
            _message("set_selection", "?o", (source,)),
            _message("destroy", ""),
            _message("set_primary_selection", "?o", (source,)),
        ],
        [
            _message("data_offer", "n", (offer,)),
            _message("selection", "?o", (offer,)),
            _message("finished", ""),
            _message("primary_selection", "?o", (offer,)),
        ],
    )
    manager = _interface(
        prefix + "_data_control_manager_v1",
        version,
        [
            _message("create_data_source", "n", (source,)),
            _message("get_data_device", "no", (device, None)),
            _message("destroy", ""),
        ],
        [],
    )
    return source, device, manager


_WLR_SOURCE, _WLR_DEVICE, _WLR_MANAGER = _data_control("zwlr", 2)
_EXT_SOURCE, _EXT_DEVICE, _EXT_MANAGER = _data_control("ext", 1)
PROTOCOLS = {
    b"ext_data_control_manager_v1": (_EXT_SOURCE, _EXT_DEVICE, _EXT_MANAGER),
    b"zwlr_data_control_manager_v1": (_WLR_SOURCE, _WLR_DEVICE, _WLR_MANAGER),
}

_REGISTRY_GLOBAL = ctypes.CFUNCTYPE(None, c_void_p, c_void_p, c_uint32, c_char_p, c_uint32)
_REGISTRY_REMOVE = ctypes.CFUNCTYPE(None, c_void_p, c_void_p, c_uint32)
_SOURCE_SEND = ctypes.CFUNCTYPE(None, c_void_p, c_void_p, c_char_p, c_int)
_SOURCE_CANCELLED = ctypes.CFUNCTYPE(None, c_void_p, c_void_p)
_OFFER_OFFER = ctypes.CFUNCTYPE(None, c_void_p, c_void_p, c_char_p)
_DEVICE_OBJECT = ctypes.CFUNCTYPE(None, c_void_p, c_void_p, c_void_p)
_DEVICE_FINISHED = ctypes.CFUNCTYPE(None, c_void_p, c_void_p)


def _load_lib():
    try:
        lib = ctypes.CDLL(LIB)
    except OSError as error:
        raise OSError(f"native Wayland clipboard requires {LIB}") from error

    lib.wl_display_connect.argtypes = [c_char_p]
    lib.wl_display_connect.restype = c_void_p
    lib.wl_display_disconnect.argtypes = [c_void_p]
    lib.wl_display_roundtrip.argtypes = [c_void_p]
    lib.wl_display_roundtrip.restype = c_int
    lib.wl_display_dispatch.argtypes = [c_void_p]
    lib.wl_display_dispatch.restype = c_int
    lib.wl_proxy_marshal_flags.argtypes = [c_void_p, c_uint32, c_void_p, c_uint32, c_uint32]
    lib.wl_proxy_marshal_flags.restype = c_void_p
    lib.wl_proxy_add_listener.argtypes = [c_void_p, c_void_p, c_void_p]
    lib.wl_proxy_add_listener.restype = c_int
    return lib


def _interface_symbol(lib, name):
    return ctypes.cast(ctypes.pointer(_WlInterface.in_dll(lib, name)), c_void_p)


def _add_listener(lib, proxy, callbacks):
    array = (c_void_p * len(callbacks))(*[ctypes.cast(callback, c_void_p) for callback in callbacks])
    if lib.wl_proxy_add_listener(proxy, array, None) < 0:
        raise OSError("could not add a Wayland listener")
    _KEEP.append(array)
    _KEEP.extend(callbacks)


def _bind(lib, registry, name, interface):
    pointer = interface if isinstance(interface, c_void_p) else ctypes.cast(interface, c_void_p)
    version = ctypes.cast(pointer, ctypes.POINTER(_WlInterface)).contents.version
    return lib.wl_proxy_marshal_flags(
        registry,
        0,
        pointer,
        version,
        0,
        c_uint32(name),
        c_char_p(ctypes.cast(pointer, ctypes.POINTER(_WlInterface)).contents.name),
        c_uint32(version),
        c_void_p(None),
    )


def _setup(lib, data, mime):
    display = lib.wl_display_connect(None)
    if not display:
        raise OSError("could not connect to the Wayland display")

    try:
        registry_interface = _interface_symbol(lib, "wl_registry_interface")
        registry = lib.wl_proxy_marshal_flags(display, 1, registry_interface, 1, 0, c_void_p(None))
        if not registry:
            raise OSError("could not create the Wayland registry")

        found = {}

        def global_(_, __, name, interface, version):
            found[interface] = (name, version)

        def remove(_, __, name):
            pass

        _add_listener(lib, registry, [_REGISTRY_GLOBAL(global_), _REGISTRY_REMOVE(remove)])
        if lib.wl_display_roundtrip(display) < 0:
            raise OSError("Wayland protocol error while listing globals")
        if SEAT not in found:
            raise OSError("Wayland seat is unavailable")
        protocols = next((p for name, p in PROTOCOLS.items() if name in found), None)
        if protocols is None:
            raise OSError("compositor does not support data-control-v1")
        source_interface, device_interface, manager_interface = protocols
        manager_name, manager_version = found[next(name for name in PROTOCOLS if name in found)]
        manager_version = min(manager_version, manager_interface.version)
        seat_name, seat_version = found[SEAT]
        seat = _bind(lib, registry, seat_name, _interface_symbol(lib, "wl_seat_interface"))
        manager = _bind(lib, registry, manager_name, _ptr(manager_interface))
        if not seat or not manager:
            raise OSError("could not bind Wayland clipboard globals")

        send = _SOURCE_SEND(lambda _, __, ___, fd: _send_data(fd, data))

        def source(primary_selection):
            proxy = lib.wl_proxy_marshal_flags(
                manager, 0, _ptr(source_interface), 1, 0, c_void_p(None)
            )
            if not proxy:
                raise OSError("could not create a Wayland clipboard source")

            def cancelled(*_):
                if not primary_selection:
                    os._exit(0)

            _add_listener(lib, proxy, [send, _SOURCE_CANCELLED(cancelled)])
            lib.wl_proxy_marshal_flags(proxy, 0, None, 1, 0, c_char_p(mime.encode()))
            return proxy

        selection = source(False)

        device = lib.wl_proxy_marshal_flags(
            manager, 1, _ptr(device_interface), manager_version, 0, c_void_p(None), c_void_p(seat)
        )
        if not device:
            raise OSError("could not create a Wayland clipboard device")

        noop_object = _DEVICE_OBJECT(lambda *_: None)
        noop_finished = _DEVICE_FINISHED(lambda *_: None)

        def data_offer(_, __, offer):
            _add_listener(lib, offer, [_OFFER_OFFER(lambda *_: None)])

        _add_listener(
            lib,
            device,
            [_DEVICE_OBJECT(data_offer), noop_object, noop_finished, noop_object],
        )
        lib.wl_proxy_marshal_flags(device, 0, None, manager_version, 0, c_void_p(selection))

        if lib.wl_display_roundtrip(display) < 0:
            raise OSError("Wayland protocol error during clipboard setup")
        return display
    except BaseException:
        lib.wl_display_disconnect(display)
        raise


def _send_data(fd, data):
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
    except OSError:
        pass
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def _serve(lib, display):
    while lib.wl_display_dispatch(display) >= 0:
        pass


def _notify(fd, message):
    try:
        os.write(fd, message)
    finally:
        os.close(fd)


def _read_status(fd):
    chunks = []
    try:
        while True:
            chunk = os.read(fd, 4096)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)
    finally:
        os.close(fd)


def _spawn(lib, data, mime):
    data_read, data_write = os.pipe()
    ready_read, ready_write = os.pipe()
    pid = os.fork()

    if pid == 0:
        try:
            os.close(ready_read)
            pid2 = os.fork()
            if pid2:
                os._exit(0)
            os.close(data_write)
            try:
                os.setsid()
            except OSError:
                pass
            with os.fdopen(data_read, "rb") as stream:
                payload = stream.read()
            try:
                null = os.open(os.devnull, os.O_WRONLY)
                os.dup2(null, 2)
                os.close(null)
            except OSError:
                pass

            try:
                display = _setup(lib, payload, mime)
            except BaseException as error:
                _notify(ready_write, b"ERR:" + str(error).encode("utf-8", "replace"))
                os._exit(1)
            _notify(ready_write, b"OK")
            try:
                _serve(lib, display)
            finally:
                try:
                    lib.wl_display_disconnect(display)
                except BaseException:
                    pass
                os._exit(0)
        except BaseException as error:
            try:
                _notify(ready_write, b"ERR:" + str(error).encode("utf-8", "replace"))
            except BaseException:
                pass
            os._exit(1)

    os.close(data_read)
    os.close(ready_write)
    try:
        os.waitpid(pid, 0)
    except OSError:
        pass
    try:
        with os.fdopen(data_write, "wb") as stream:
            stream.write(data)
    except BrokenPipeError:
        pass

    status = _read_status(ready_read)
    if not status.startswith(b"OK"):
        message = status[4:].decode("utf-8", "replace") if status.startswith(b"ERR:") else ""
        raise OSError(message or "native Wayland clipboard setup failed")


def write(data, mime):
    if not os.environ.get("WAYLAND_DISPLAY"):
        raise OSError("WAYLAND_DISPLAY is not set")
    lib = _load_lib()
    _spawn(lib, data, mime)
