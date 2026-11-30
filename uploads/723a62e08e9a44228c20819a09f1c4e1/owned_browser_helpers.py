"""Verbatim selected owned-process/cleanup definitions from reviewed AP002 source.
No notification observer or business action is included.
"""
import os
import sys
from datetime import datetime, timezone

class CheckFailure(Exception):
    pass

def _utc_filetime_ticks(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise CheckFailure('OWNED_BROWSER_LAUNCH_TIME_REQUIRED')
    delta = value.astimezone(timezone.utc) - datetime(1601, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 10_000_000 + delta.microseconds * 10

def _validate_owned_browser_identity(pid, image, created, launch_start, observed_at, same_session, handle_pid):
    # Only the locally launched main-browser capability is eligible. No PID
    # discovery or command-line/profile inspection is performed here.
    import ntpath
    if type(pid) is not int or not 0 < pid <= 0xFFFFFFFF or handle_pid != pid:
        raise CheckFailure('OWNED_BROWSER_PID_NOT_CONFIRMED')
    if not isinstance(image, str) or ntpath.basename(image).casefold() != 'chrome.exe':
        raise CheckFailure('OWNED_BROWSER_EXECUTABLE_NOT_CONFIRMED')
    if not launch_start <= created <= observed_at or not same_session:
        raise CheckFailure('OWNED_BROWSER_CREATION_OR_SESSION_MISMATCH')

class _OwnedBrowserProcess:
    """Pin one newly launched Chrome process before navigation, by kernel HANDLE.

    The handle keeps termination tied to this process object, not a later PID
    lookup. Raw PID, path, creation time and capabilities are never reported.
    """
    def __init__(self, driver, launch_started_at_utc, observed_at_utc):
        if sys.platform != 'win32':
            raise CheckFailure('OWNED_BROWSER_WINDOWS_HANDLE_REQUIRED')
        import ctypes
        from ctypes import wintypes
        self._ctypes, self._wintypes = ctypes, wintypes
        self._kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self._handle = None
        self._kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._kernel.OpenProcess.restype = wintypes.HANDLE
        self._kernel.GetProcessId.argtypes = [wintypes.HANDLE]
        self._kernel.GetProcessId.restype = wintypes.DWORD
        self._kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        self._kernel.GetProcessTimes.restype = wintypes.BOOL
        self._kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        self._kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
        self._kernel.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        self._kernel.ProcessIdToSessionId.restype = wintypes.BOOL
        self._kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self._kernel.WaitForSingleObject.restype = wintypes.DWORD
        self._kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self._kernel.TerminateProcess.restype = wintypes.BOOL
        self._kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel.CloseHandle.restype = wintypes.BOOL
        caps = driver.capabilities
        self._pid = caps.get('goog:processID') if isinstance(caps, dict) else None
        if not isinstance(caps, dict) or caps.get('browserName') != 'chrome' or type(self._pid) is not int or not 0 < self._pid <= 0xFFFFFFFF:
            raise CheckFailure('LOCAL_CHROMEDRIVER_MAIN_PID_REQUIRED')
        start = _utc_filetime_ticks(launch_started_at_utc)
        observed = _utc_filetime_ticks(observed_at_utc)
        if start > observed:
            raise CheckFailure('OWNED_BROWSER_LAUNCH_INTERVAL_INVALID')
        # PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE.
        self._handle = self._kernel.OpenProcess(0x00100000 | 0x1000 | 0x0001, False, self._pid)
        if not self._handle:
            raise CheckFailure('OWNED_BROWSER_HANDLE_UNAVAILABLE')
        try:
            self._created = self._creation_time()
            self._image = self._image_path()
            _validate_owned_browser_identity(
                self._pid, self._image, self._created, start, observed,
                self._session(self._pid) == self._session(os.getpid()),
                int(self._kernel.GetProcessId(self._handle)))
            if self.wait_for_exit(0):
                raise CheckFailure('OWNED_BROWSER_ALREADY_EXITED')
        except BaseException:
            self.close()
            raise

    def _creation_time(self):
        times = [self._wintypes.FILETIME() for _ in range(4)]
        if not self._kernel.GetProcessTimes(self._handle, *(self._ctypes.byref(value) for value in times)):
            raise CheckFailure('OWNED_BROWSER_CREATION_QUERY_FAILED')
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime

    def _image_path(self):
        length = self._wintypes.DWORD(32768)
        value = self._ctypes.create_unicode_buffer(length.value)
        if not self._kernel.QueryFullProcessImageNameW(self._handle, 0, value, self._ctypes.byref(length)):
            raise CheckFailure('OWNED_BROWSER_IMAGE_QUERY_FAILED')
        return value.value

    def _session(self, pid):
        value = self._wintypes.DWORD()
        if not self._kernel.ProcessIdToSessionId(pid, self._ctypes.byref(value)):
            raise CheckFailure('OWNED_BROWSER_SESSION_QUERY_FAILED')
        return value.value

    def wait_for_exit(self, timeout_ms):
        result = int(self._kernel.WaitForSingleObject(self._handle, timeout_ms))
        if result == 0:
            return True
        if result == 258:
            return False
        raise CheckFailure('OWNED_BROWSER_EXIT_WAIT_FAILED')

    def terminate_and_wait(self, result):
        if self.wait_for_exit(0):
            return True
        # Recheck the retained object; never reopen by PID or terminate children.
        if (int(self._kernel.GetProcessId(self._handle)) != self._pid
                or self._creation_time() != self._created
                or self._image_path().casefold() != self._image.casefold()):
            raise CheckFailure('OWNED_BROWSER_HANDLE_IDENTITY_CHANGED')
        result['owned_process_termination_attempted'] = True
        result['owned_process_termination_returned'] = bool(self._kernel.TerminateProcess(self._handle, 0xA002))
        # A successful call is asynchronous. A racing natural exit may also
        # make TerminateProcess return false, so the HANDLE is authoritative.
        return self.wait_for_exit(10000)

    def close(self):
        if self._handle:
            self._kernel.CloseHandle(self._handle)
            self._handle = None

def _close_owned_driver(driver, connection, owned_process, report):
    """Close the owned browser before allowing Selenium to detach the guard."""
    result = {'http_quit_attempted': False, 'http_quit_acknowledged': False,
              'owned_process_handle_prepared': owned_process is not None,
              'owned_process_exit_confirmed': False,
              'owned_process_termination_attempted': False,
              'owned_process_termination_returned': False,
              'cdp_connection_close_attempted': False, 'status': 'NOT_STARTED'}
    report['cleanup'] = result
    config = None
    old_timeout = None
    try:
        from selenium.webdriver.remote.command import Command
        config = getattr(getattr(driver, 'command_executor', None), 'client_config', None)
        if config is None or not hasattr(config, 'timeout'):
            raise CheckFailure('BOUNDED_HTTP_QUIT_TIMEOUT_API_UNAVAILABLE')
        old_timeout = config.timeout
        config.timeout = 5
        try:
            # Do NOT call driver.quit() first: Selenium versions may close the
            # start_devtools websocket before issuing DELETE /session.
            result['http_quit_attempted'] = True
            driver.execute(Command.QUIT)
            result['http_quit_acknowledged'] = True
        finally:
            config.timeout = old_timeout
    except Exception as error:
        result['http_quit_error_type'] = type(error).__name__
    if owned_process is not None:
        try:
            exited = owned_process.wait_for_exit(1500 if result['http_quit_acknowledged'] else 0)
            if not exited:
                exited = owned_process.terminate_and_wait(result)
            result['owned_process_exit_confirmed'] = exited
        except Exception as error:
            result['owned_process_cleanup_error_type'] = type(error).__name__
    safe_to_release = result['owned_process_exit_confirmed'] or (
        owned_process is None and result['http_quit_acknowledged'] and not report['navigation_attempted'])
    if not safe_to_release:
        # The ordinary failure path above is self-contained. This branch means
        # the OS itself did not confirm termination, or pre-navigation cleanup
        # could not finish. Never disguise it as a completed observation and
        # never explicitly detach a potentially live controlled target.
        result['status'] = 'OWNED_BROWSER_EXIT_UNCONFIRMED'
        report['observation_status_before_cleanup_failure'] = report['status']
        report['status'] = 'OWNED_BROWSER_CLEANUP_FAILED'
        return
    result['status'] = ('OWNED_BROWSER_EXIT_CONFIRMED' if owned_process is not None
                        else 'PRE_NAVIGATION_HTTP_QUIT_ACKNOWLEDGED')
    try:
        # The browser process has exited (or no site navigation occurred and
        # the protocol acknowledged closure); wrapper cleanup can now detach.
        if config is not None:
            config.timeout = 5
        driver.quit()
        report['webdriver_quit_returned'] = True
    except Exception as error:
        report['quit_error_type'] = type(error).__name__
    finally:
        if config is not None:
            config.timeout = old_timeout
    if connection is not None:
        result['cdp_connection_close_attempted'] = True
        try:
            connection.close()
        except Exception:
            pass
    if owned_process is not None:
        owned_process.close()
