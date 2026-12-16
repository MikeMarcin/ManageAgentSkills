"""Validated local data and filesystem primitives for MASK."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import signal
import subprocess
import sys
import tempfile
import threading
import time

import mask_adapters as adapters

ADAPTERS = adapters.paths()
ID_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
RESERVED = set(adapters.RESERVED_NAMES) | {'con', 'prn', 'aux', 'nul', 'clock$', *(f'{p}{n}' for p in ('com', 'lpt') for n in range(1, 10))}


class MaskError(Exception):
    def __init__(self, code, message, exit_code=3, *, details=None, retryable=False, remedy=None):
        super().__init__(message)
        self.code, self.exit_code = code, exit_code
        self.details, self.retryable = details or {}, retryable
        self.remedy = remedy

    def as_dict(self):
        return dict(code=self.code, message=str(self), retryable=self.retryable, details=self.details,
                    remediation=[dict(kind='inspect', message=self.remedy or REMEDIATION.get(self.code, REMEDIATION[None]))])


REMEDIATION = {
    'repair.incomplete': 'The other scopes were still attempted. Resolve the specific remaining errors above and rerun mask repair --all. Backups are retained at the reported paths.',
    None: 'Inspect the reported inputs and retry only after resolving the condition.',
    'invocation.invalid': "Run 'mask --help' or 'mask COMMAND --help' for the accepted arguments.",
    'invocation.interrupted': "Nothing further was started; run 'mask repair' if a change was in progress.",
    'plan.stale': 'Preview again and pass the newly reported --approve-plan.',
    'workflow.incomplete': "Review the listed native roles and inputs: modified, unknown or colliding files are preserved for a manual decision; generated roles need a checked-in lock or approved setup. Run 'mask repair --project ROOT' (or --user, or --all), review the task in a terminal or preview it and use --approve-plan HASH.",
    'setup.failed': 'The package setup process failed or was stopped; nothing was published and its stage was discarded. Fix or report the package before approving setup again; MASK never reruns it on its own.',
    'setup.outputs_invalid': 'The setup stage produced outputs MASK cannot publish; nothing reached the consumer. Fix the package generator, then approve setup again.',
    'setup.unverified': "Setup execution never reached validation, so its completion is unknown; run 'mask repair' to review rollback of this attempt. MASK does not rerun package code from a journal.",
    'workflow.invalid': 'The package workflow descriptor or a role asset is invalid; fix the package (MASK never runs package code to repair it).',
    'workflow.role_invalid': 'The native role content uses unsupported or mismatched fields; correct the package asset or role file.',
    'project.not_registered': "Register the project first: 'mask register PATH'.",
    'project.unavailable': "Restore the reported project, or preview 'mask unregister PATH --keep-links --dry-run' if it was intentionally removed.",
    'user.unavailable': "Restore the reported personal home, or preview 'mask unregister --user --keep-links --dry-run' if it was intentionally removed.",
    'source.cache_invalid': "Inspect the reported cache. For a recognized tap cache, preview 'mask tap repair-cache NAME --dry-run' to retain it before a fresh fetch; never edit its ownership marker.",
    'manifest.missing': "Restore the declaration for an existing registration. Use 'mask register' for a new checkout.",
    'config.missing': "Add a skill source first: 'mask tap NAME URL'.",
    'state.drift': "Review the reported drift, then reconcile with 'mask repair'.",
    'integration.approval_required': "Approve the project once with 'mask integration approve --project ROOT', then rerun.",
    'confirmation.required': "Answer the question in a terminal, review with --dry-run, then pass the reported --approve-plan hash from automation.",
    'confirmation.declined': 'Nothing was applied; rerun and answer yes when you want this proposal.',
    'state.busy': 'Another MASK operation holds the lock; retry when it finishes.',
    'state.pending': "Run 'mask repair' to review the interrupted operation before continuing.",
    'skill.ambiguous': 'Name the source explicitly as SOURCE/ID; MASK never picks the first match.',
    'skill.unknown': "Check the exact skill name with 'mask search' or 'mask tap show NAME'.",
    'source.unresolved': "Fetch the approved source with 'mask tap fetch NAME', or name SOURCE/ID for a resolved source.",
    'lock.missing': 'Restore the exact lock matching this declaration from version control or a known backup.',
    'lock.ref_rebound': "Fetch the tap first with 'mask tap fetch NAME' and review the direction of the change before rebinding.",
    'lock.resolution_required': "Fetch the approved source with 'mask tap fetch NAME' before an offline or dry-run resolution.",
    'target.collision': 'Move or delete the conflicting entry yourself, then rerun; MASK never overwrites it.',
    'recovery.required': "Run 'mask repair' to review the interrupted operation. 'mask recover' provides advanced inspection.",
    'lock.busy': 'Another MASK operation holds the lock; retry when it finishes.',
}


def fail(code, message, exit_code=3, **details):
    raise MaskError(code, message, exit_code, details=details)


def text_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n'


def digest(value):
    raw = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def parse_json(text, family='config'):
    def pairs(items):
        answer = {}
        for key, value in items:
            if key in answer:
                fail(family + '.invalid', 'Duplicate JSON key.', key=key)
            answer[key] = value
        return answer
    def constant(_):
        fail(family + '.invalid', 'Non-finite JSON numbers are unsupported.')
    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, UnicodeError):
        fail(family + '.invalid', 'Invalid UTF-8 JSON.')


def fields(value, required, optional=(), family='config', *, versions=(1,)):
    if not isinstance(value, dict) or not set(required) <= value.keys() or value.keys() - set(required) - set(optional):
        fail(family + '.invalid', 'Unexpected or missing fields.')
    if 'schema_version' in required and (type(value['schema_version']) is not int or value['schema_version'] not in versions):
        fail(family + '.unsupported_version', 'Unsupported schema version.', supported=list(versions))


def skill_id(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 64 or not ID_RE.fullmatch(value) or value in RESERVED:
        fail('skill.invalid', 'Unsafe or reserved skill ID.', skill=value)
    return value


def string_set(value, family, *, targets=False):
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        fail(family + '.invalid', 'Expected an array of strings.')
    if len(set(value)) != len(value):
        fail(family + '.invalid', 'Duplicate set entries.')
    if targets:
        if not value or set(value) - ADAPTERS.keys():
            fail(family + '.invalid', 'Targets must be a nonempty subset of ' + ', '.join(sorted(ADAPTERS)) + '.')
    else:
        for item in value:
            skill_id(item)
    return sorted(value)


def reparse(info):
    return bool(getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0))


def kind(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return 'missing'
    if stat.S_ISLNK(info.st_mode):
        return 'symlink'
    if reparse(info):
        return 'reparse'
    if stat.S_ISREG(info.st_mode):
        return 'file'
    if stat.S_ISDIR(info.st_mode):
        return 'directory'
    return 'special'


def parents_safe(root, path):
    if not path.is_relative_to(root):
        fail('target.parent_link', 'Destination escapes its managed root.', 4, path=str(path))
    current = root
    for part in path.relative_to(root).parts[:-1]:
        current /= part
        observed = kind(current)
        if observed not in ('missing', 'directory'):
            fail('target.parent_link', 'A destination parent is linked or is not a real directory.', 4, path=str(current))


def publish_directory(source, destination):
    """Atomically publish a prepared directory without replacing any entry.

    Caller validates scope/preconditions. Unsupported native/filesystem support
    refuses; ordinary POSIX rename is never a fallback (it replaces empty dirs).
    """
    import ctypes
    import errno
    import sys
    if kind(source) != 'directory':
        fail('import.stage_invalid', 'Publication requires a real prepared directory.', 4)
    try:
        if os.name == 'nt':
            os.rename(source, destination)  # Windows rename never replaces.
            return
        libc = ctypes.CDLL(None, use_errno=True)
        if sys.platform == 'darwin':
            rename = getattr(libc, 'renamex_np', None)
            if rename is None:
                fail('import.publish_unsupported', 'Native no-replace publication is unavailable.', 4)
            rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
            rename.restype = ctypes.c_int
            result = rename(os.fsencode(source), os.fsencode(destination), 0x00000004)  # RENAME_EXCL
        elif sys.platform.startswith('linux'):
            rename = getattr(libc, 'renameat2', None)
            if rename is None:
                fail('import.publish_unsupported', 'Native no-replace publication is unavailable.', 4)
            rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
            rename.restype = ctypes.c_int
            result = rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1)  # NOREPLACE
        else:
            fail('import.publish_unsupported', 'Native no-replace publication is unavailable on this platform.', 4)
        if result:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
    except OSError as error:
        if error.errno in (errno.EEXIST, errno.ENOTEMPTY) or getattr(error, 'winerror', None) in (80, 183):
            fail('import.collision', 'Destination appeared before publication; existing content was preserved.', 4)
        if error.errno in (errno.EXDEV, errno.ENOSYS, errno.ENOTSUP, errno.EINVAL):
            fail('import.publish_unsupported', 'This filesystem cannot publish the directory atomically without replacement.', 4)
        raise


def read_text(path, family='config', missing=False):
    parents_safe(Path(path.anchor), path)
    observed = kind(path)
    if observed == 'missing' and missing:
        return None
    if observed == 'missing':
        fail(family + '.missing', 'Required file is missing.', path=str(path))
    if observed != 'file':
        fail(family + '.invalid', 'Expected a regular unlinked file.', path=str(path))
    try:
        with path.open(encoding='utf-8', newline='') as handle:
            return handle.read()
    except UnicodeError:
        fail(family + '.invalid', 'Expected UTF-8 text.', path=str(path))


def read_json(path, family='config', default=None):
    text = read_text(path, family, missing=default is not None)
    return default if text is None else parse_json(text, family)


def atomic_text(path, content, before):
    parents_safe(Path(path.anchor), path)
    actual = read_text(path, missing=True)
    if actual != before:
        fail('state.drift', 'File changed since preflight.', 4, path=str(path))
    if actual == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n', dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        parents_safe(Path(path.anchor), path)
        if read_text(path, missing=True) != before:
            fail('state.drift', 'File changed before replacement.', 4, path=str(path))
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return True


@contextmanager
def writer_lock(home, *, name='operation.lock'):
    parents_safe(Path(home.anchor), home / name)
    home.mkdir(parents=True, exist_ok=True)
    path = home / name
    if kind(path) not in ('missing', 'file'):
        fail('config.invalid', 'The writer lock must be a regular file.')
    handle = path.open('a+b')
    locked = False
    try:
        if os.name == 'nt':
            import msvcrt
            if path.stat().st_size == 0:
                handle.write(b'\0'); handle.flush()
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                fail('lock.busy', 'Another MASK writer holds the lock.', 6)
        else:
            import fcntl
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                fail('lock.busy', 'Another MASK writer holds the lock.', 6)
        locked = True
        yield
    finally:
        if locked:
            if os.name == 'nt':
                handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)
        handle.close()


HOOK_EVENTS = ('applypatch-msg', 'pre-applypatch', 'post-applypatch', 'pre-commit', 'pre-merge-commit',
               'prepare-commit-msg', 'commit-msg', 'post-commit', 'pre-rebase', 'post-checkout', 'post-merge',
               'pre-push', 'pre-receive', 'update', 'proc-receive', 'post-receive', 'post-update',
               'reference-transaction', 'push-to-checkout', 'pre-auto-gc', 'post-rewrite', 'sendemail-validate',
               'fsmonitor-watchman', 'p4-changelist', 'p4-prepare-changelist', 'p4-post-changelist',
               'p4-pre-submit', 'post-index-change')


def contained_run(command, environment, *, timeout, max_output, max_error=65536, monitor=None, family='git', name='Git', cwd=None, input=None, input_file=None):
    """Run one owned process tree (POSIX process group or Windows Job) with bounded wall time and output.

    Returns ``(returncode, stdout, stderr)``. Timeout, output overflow, read failure or
    interruption terminates the whole tree before raising; an unconfirmed termination is
    ``recovery.required``. Error codes are ``<family>.timeout`` and so on. ``input`` bytes,
    when given, are written to the child's stdin, which is then closed. An open
    input_file can be used instead for providers requiring file-backed stdin.
    """
    options = dict(start_new_session=True) if os.name != 'nt' else dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    job = None
    if os.name == 'nt':
        from mask_process import WindowsJob, CREATE_SUSPENDED
        try:
            job = WindowsJob()
        except OSError:
            fail(family + '.containment_unavailable', f'Windows Job Object containment is unavailable; {name} was not started.', 4)
        options['creationflags'] |= CREATE_SUSPENDED
    if input is not None and input_file is not None:
        raise ValueError('Choose bytes or a file for stdin.')
    stdin = input_file if input_file is not None else subprocess.DEVNULL if input is None else subprocess.PIPE
    def start():
        return subprocess.Popen(command, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment, cwd=cwd, **options)
    try:
        if job is None:
            process, thread_id = start(), None
        else:
            from mask_process import recorded_spawn
            process, thread_id = recorded_spawn(start)
    except BaseException:
        if job is not None:
            job.close()
        raise
    if job is not None:
        try:
            job.start(process.pid, thread_id)
        except (OSError, KeyboardInterrupt) as error:
            try:
                job.close()
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                fail('recovery.required', f'{name} containment setup failed and process termination could not be confirmed.', 8, indeterminate=True)
            finally:
                for stream in (process.stdin, process.stdout, process.stderr):
                    if stream is not None:
                        stream.close()
            if isinstance(error, KeyboardInterrupt):
                raise
            fail(family + '.containment_unavailable', f'{name} could not join and resume in its Windows Job Object; the suspended process was terminated.', 4)
    # Drain both pipes concurrently into bounded buffers. communicate() allocates
    # the complete output before its caller can inspect a size limit.
    buffers = [bytearray(), bytearray()]
    exceeded = threading.Event()
    read_failed = threading.Event()
    wake = threading.Event()  # Set on every state change, so a fast child is noticed at once instead of on a fixed tick.
    finished = []  # One entry per drained pipe, recorded before the wake-up; a thread's is_alive() lags its last statement.
    def drain(stream, buffer, limit):
        try:
            while True:
                chunk = stream.read1(min(65536, max(1, limit - len(buffer) + 1)))
                if not chunk:
                    break
                if len(buffer) + len(chunk) > limit:
                    exceeded.set()
                    break
                buffer.extend(chunk)
        except Exception:
            read_failed.set()
        finally:
            try:
                stream.close()
            except Exception:
                read_failed.set()
            finished.append(stream)
            wake.set()
    readers = [threading.Thread(target=drain, args=(stream, buffer, limit), daemon=True)
               for stream, buffer, limit in ((process.stdout, buffers[0], max_output),
                                              (process.stderr, buffers[1], max_error))]
    for reader in readers:
        reader.start()
    if input is not None:
        def feed():
            try:
                process.stdin.write(input)
            except OSError:
                pass  # The child stopped reading; its exit status and output say why.
            finally:
                try:
                    process.stdin.close()
                except OSError:
                    pass
        threading.Thread(target=feed, daemon=True).start()
    try:
        deadline = time.monotonic() + timeout
        while True:
            if read_failed.is_set():
                fail(family + '.output_failed', f'{name} output could not be read completely.', 5)
            if exceeded.is_set():
                fail(family + '.output_limit', f'{name} exceeded its bounded output allowance.', 5)
            if monitor is not None:
                monitor()
            drained = len(finished) == len(readers)
            if process.poll() is not None and drained:
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            if drained and monitor is None:
                # Both pipes reached EOF, so the leader is exiting: reap it rather than spin on poll().
                try:
                    process.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    pass
                continue
            # State is re-read on every pass, so a wake-up lost to clear() costs one tick, never a wrong answer.
            wake.wait(min(remaining, 0.01 if monitor is not None or drained else 0.05))
            wake.clear()
        if read_failed.is_set():
            fail(family + '.output_failed', f'{name} output could not be read completely.', 5)
        if exceeded.is_set():
            fail(family + '.output_limit', f'{name} exceeded its bounded output allowance.', 5)
        if job is not None:
            try:
                job.stop()
            except OSError:
                fail('recovery.required', f'Windows {name} job cleanup could not be confirmed.', 8, indeterminate=True)
        stdout, stderr = map(bytes, buffers)
    except (subprocess.TimeoutExpired, KeyboardInterrupt, MaskError) as error:
        confirmed = False
        try:
            if os.name == 'nt':
                job.stop()
                confirmed = True
            else:
                process.poll()  # Reap an exited leader before signaling its group.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except PermissionError:
                    # macOS can report EPERM for a group with a zombie leader.
                    # Reap it, then signal again so live descendants still must
                    # be terminated (or the group proven absent).
                    process.wait(timeout=0.1)
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                except ProcessLookupError:
                    pass  # The entire process group already exited.
                confirmed = True
            process.wait(timeout=10)
            for reader in readers:
                reader.join(timeout=10)
            confirmed = confirmed and not any(reader.is_alive() for reader in readers)
        except (OSError, subprocess.TimeoutExpired):
            confirmed = False
        if not confirmed:
            fail('recovery.required', f'{name} process-tree termination could not be confirmed; inspect before retrying.', 8, indeterminate=True)
        if isinstance(error, (KeyboardInterrupt, MaskError)):
            raise
        fail(family + '.timeout', f'{name} exceeded its timeout; its process tree was terminated and reaped.', 5)
    finally:
        if job is not None:
            job.close()
    return process.returncode, stdout, stderr


FROZEN = {}  # (root, argv, binary) -> answer, for one invocation; mask.main() clears it.


def git_frozen(root, *args, optional=False, binary=False, max_output=16 * 1024 * 1024):
    """``git`` for questions whose answer an object id fixes: a blob's bytes, a full commit's tree, a full oid's existence.

    Never for HEAD, refs, the index, a worktree or configuration. Only successes are kept, since an absent
    object can arrive with a later fetch, and a kept answer still honours the asking caller's output bound.
    """
    key = (str(root), args, binary)
    if key not in FROZEN:
        answer = git(root, *args, optional=optional, binary=binary, max_output=max_output)
        if answer is None:
            return None
        FROZEN[key] = answer
    answer = FROZEN[key]
    if len(answer if binary else answer.encode('utf-8')) > max_output:
        fail('git.output_limit', 'Git exceeded its bounded output allowance.', 5)
    return answer


def frozen_blobs(root, oids, *, contents, max_output=16 * 1024 * 1024):
    """Many blob questions in one process: ``cat-file -s`` through ``--batch-check``, ``cat-file blob`` through ``--batch``.

    A process per question is what Windows makes slow: one 167-file package took 334. Returns ``{oid: answer}``
    in ``git_frozen``'s form and cache (size text, or bytes); a missing or non-blob object answers None and is not
    kept. ``max_output`` bounds the whole batch.
    """
    if any(not isinstance(oid, str) or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', oid) for oid in oids):
        fail('internal.invariant', 'Batched object questions take full object ids only.', 10)
    keys = {oid: (str(root), ('cat-file', 'blob' if contents else '-s', oid), contents) for oid in oids}
    asked = [oid for oid in dict.fromkeys(oids) if keys[oid] not in FROZEN]
    answers = {}
    if asked:
        raw = git(root, 'cat-file', '--batch' if contents else '--batch-check', binary=True, max_output=max_output,
                  input=''.join(oid + '\n' for oid in asked).encode('ascii'))
        position = 0
        for oid in asked:
            end = raw.find(b'\n', position)
            header = raw[position:end].decode('ascii', errors='replace').split(' ') if end >= 0 else []
            position = end + 1
            if header == [oid, 'missing']:
                answers[oid] = None
                continue
            if len(header) != 3 or header[0] != oid or not header[2].isdecimal():
                fail('git.failed', 'Git returned a malformed object batch.', 5, operation='cat-file')
            answer = header[2]
            if contents:
                size = int(header[2])
                answer = raw[position:position + size]
                if len(answer) != size or raw[position + size:position + size + 1] != b'\n':
                    fail('git.failed', 'Git returned a malformed object batch.', 5, operation='cat-file')
                position += size + 1
            answers[oid] = answer if header[1] == 'blob' else None
        if position != len(raw):
            fail('git.failed', 'Git returned a malformed object batch.', 5, operation='cat-file')
        FROZEN.update((keys[oid], answer) for oid, answer in answers.items() if answer is not None)  # Only a wholly parsed batch is kept.
    return {oid: answers[oid] if oid in answers else FROZEN[keys[oid]] for oid in oids}


def peeled_commit(root, revision):
    """The commit ``revision`` peels to, or None. A full object id is a frozen question; anything else is observed afresh."""
    ask = git_frozen if re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', revision) else git
    return ask(root, 'rev-parse', '--verify', revision + '^{commit}', optional=True)


def git_failure(args, stderr):
    """Report the subcommand and a known cause without copying Git's stderr or configuration values."""
    while args and args[0] in ('-c', '--literal-pathspecs'):
        args = args[2:] if args[0] == '-c' else args[1:]
    details = dict(operation=args[0] if args else '')
    lower = stderr.lower()
    # An agent can also refuse to sign a commit. Only diagnose an SSH login here.
    if b'agent refused operation' in lower and b'sign_and_send_pubkey' in lower:
        return MaskError('git.auth_required', 'Your SSH agent refused to sign the login request.', 5, details=details,
                         remedy="Run 'ssh-add -l' to check loaded keys. Unlock your SSH agent or reload the key, then retry.")
    if b'permission denied (publickey)' in lower:
        return MaskError('git.auth_required', 'The Git server did not accept an SSH key.', 5, details=details,
                         remedy="Run 'ssh-add -l' and check that the right key is registered with your Git host.")
    if b'authentication failed' in lower or b'could not read username' in lower:
        return MaskError('git.auth_required', 'Git could not sign in without prompting.', 5, details=details,
                         remedy='Sign in to your Git host through your Git credential manager, then retry.')
    return MaskError('git.failed', 'Git operation failed.', 5, details=details)


def git(root, *args, timeout=30, optional=False, binary=False, mutating=False, inspect_hooks=False,
        max_output=16 * 1024 * 1024, monitor=None, index=None, commit_hooks=False, input=None):
    selectors = {'GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR', 'GIT_OBJECT_DIRECTORY',
                 'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_NAMESPACE', 'GIT_CONFIG_PARAMETERS', 'GIT_CONFIG_COUNT',
                 'GIT_CEILING_DIRECTORIES', 'GIT_DISCOVERY_ACROSS_FILESYSTEM'}
    environment = {key: value for key, value in os.environ.items() if key not in selectors and not key.startswith(('GIT_CONFIG_KEY_', 'GIT_CONFIG_VALUE_'))}
    environment.update(GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0', GIT_MERGE_AUTOEDIT='no', GCM_INTERACTIVE='never',
                       GIT_ASKPASS=os.devnull, SSH_ASKPASS=os.devnull, MASK_INTERNAL_GIT='1',
                       GIT_NO_REPLACE_OBJECTS='1', GIT_NO_LAZY_FETCH='1')
    if index is not None:
        environment['GIT_INDEX_FILE'] = str(index)
    if commit_hooks and (not args or args[0] != 'commit'):
        fail('internal.invariant', 'Normal hooks are restricted to explicitly authorized Git commits.', 10)
    if commit_hooks:
        environment.pop('MASK_INTERNAL_GIT', None)
    if not environment.get('GIT_SSH') and not environment.get('GIT_SSH_COMMAND'):
        environment['GIT_SSH_COMMAND'] = 'ssh -o BatchMode=yes'
    if inspect_hooks and (not args or args[0] not in ('config', 'rev-parse')):
        fail('internal.invariant', 'Hook-path inspection is restricted to observational Git commands.', 10)
    hook_options = [] if inspect_hooks or commit_hooks else ['-c', 'core.hooksPath=' + os.devnull]
    # Older Git ignores these settings; capable Git disables every known event.
    # An environment token alone cannot suppress third-party configured hooks.
    if not inspect_hooks and not commit_hooks:
        for event in HOOK_EVENTS:
            hook_options.extend(('-c', f'hook.{event}.enabled=false'))
    command = ['git', *hook_options, '-c', 'core.fsmonitor=false', '-C', str(root), *args]
    returncode, stdout, stderr = contained_run(command, environment, timeout=timeout, max_output=max_output, monitor=monitor, input=input)
    if returncode and not optional:
        raise git_failure(args, stderr)
    if returncode:
        return None
    return stdout if binary else stdout.decode('utf-8', errors='replace').strip()


def checkout(root):
    if not root.is_dir() or kind(root) != 'directory':
        fail('source.missing', 'Source checkout is unavailable.', root=str(root))
    top = git(root, 'rev-parse', '--show-toplevel', optional=True)
    if top is None or Path(top).resolve() != root:
        fail('source.identity_mismatch', 'Source must be an ordinary Git checkout root.', 4)
    return root


def unsupported(what, **details):
    """Input written before taps existed is not read."""
    fail('manifest.unsupported_version', what + ' predates taps and is no longer supported; recreate it with mask install.', 4, **details)


def config(value):
    """Machine configuration v3: a tap catalog."""
    fields(value, ('schema_version', 'default_targets', 'git_timeout_seconds', 'sources'), ('forge_hosts', 'fleet_tap'), versions=(3,))
    targets = string_set(value['default_targets'], 'config', targets=True)
    timeout = value['git_timeout_seconds']
    if type(timeout) is not int or not 1 <= timeout <= 600:
        fail('config.invalid', 'Git timeout must be an integer from 1 through 600.')
    from mask_sources import validate_config
    validate_config(value)
    return dict(value, default_targets=targets)


def empty_config(targets=None, timeout=30):
    """The v3 machine configuration that ``init`` and a bootstrapping ``tap add`` write: no taps yet."""
    return config(dict(schema_version=3, default_targets=list(ADAPTERS) if targets is None else targets,
                       git_timeout_seconds=timeout, sources={}))


def identity(root):
    info = root.stat()
    return dict(device=info.st_dev, inode=info.st_ino)


ATTR_CMN_RETURNED_ATTRS = 0x80000000
ATTR_VOL_INFO = 0x80000000
ATTR_VOL_UUID = 0x00040000
VOLUME_UUID_RE = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')
ZERO_UUID = '00000000-0000-0000-0000-000000000000'


def volume_uuid_from_attributes(raw):
    import struct
    import uuid

    # Darwin packs a 32-bit length, five returned-attribute bitmaps and uuid_t.
    header = struct.Struct('=6I')
    if len(raw) < header.size + 16:
        return None
    length, common, volume, _, _, _ = header.unpack_from(raw)
    if (length != header.size + 16 or not common & ATTR_CMN_RETURNED_ATTRS
            or not volume & ATTR_VOL_UUID):
        return None
    value = uuid.UUID(bytes=raw[header.size:length])
    return str(value) if value.int else None


def darwin_volume_uuid(fd):
    import ctypes

    class AttrList(ctypes.Structure):
        _fields_ = [('count', ctypes.c_uint16), ('reserved', ctypes.c_uint16),
                    *[(name, ctypes.c_uint32) for name in ('common', 'volume', 'directory', 'file', 'fork')]]

    getter = getattr(ctypes.CDLL(None), 'fgetattrlist', None)
    if getter is None:
        return None
    getter.argtypes = (ctypes.c_int, ctypes.POINTER(AttrList), ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ulong)
    getter.restype = ctypes.c_int
    attrs = AttrList(5, 0, ATTR_CMN_RETURNED_ATTRS, ATTR_VOL_INFO | ATTR_VOL_UUID)
    buffer = ctypes.create_string_buffer(40)
    if getter(fd, ctypes.byref(attrs), buffer, len(buffer), 0) != 0:
        return None
    return volume_uuid_from_attributes(buffer.raw)


def directory_identity(root):
    """Observe a canonical consumer or Git directory, using one fd on macOS."""
    if root.resolve() != root:
        raise OSError('Directory path is no longer canonical.')
    if sys.platform != 'darwin':
        if not root.is_dir():
            raise NotADirectoryError(str(root))
        return identity(root)
    try:
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except PermissionError:
        # A searchable directory may allow stat while withholding the UUID query.
        info = root.lstat()
        if not stat.S_ISDIR(info.st_mode) or root.resolve() != root:
            raise NotADirectoryError(str(root))
        return dict(device=info.st_dev, inode=info.st_ino)
    try:
        info = os.fstat(fd)
        volume = darwin_volume_uuid(fd)
        if root.resolve() != root or not os.path.samestat(info, root.lstat()):
            raise OSError('Directory path changed during identity observation.')
        result = dict(device=info.st_dev, inode=info.st_ino)
        if volume is not None:
            result['volume_uuid'] = volume
        return result
    finally:
        os.close(fd)


def validate_directory_identity(value, family):
    fields(value, ('device', 'inode'), ('volume_uuid', 'device_fallback'), family)
    volume = value.get('volume_uuid')
    if (any(type(value[key]) is not int or not 0 <= value[key] < 2 ** 128 for key in ('device', 'inode'))
            or 'volume_uuid' in value and (not isinstance(volume, str) or not VOLUME_UUID_RE.fullmatch(volume) or volume == ZERO_UUID)
            or 'device_fallback' in value and (value['device_fallback'] is not True or volume is None)):
        fail(family + '.invalid', 'Invalid directory identity.')
    return value


def identity_matches(expected, observed):
    """Compare observations of the same canonical path."""
    if expected['inode'] != observed['inode']:
        return False
    volume = expected.get('volume_uuid')
    if volume is not None:
        if 'volume_uuid' in observed:
            return volume == observed['volume_uuid']
        if not expected.get('device_fallback'):
            return False
    return expected['device'] == observed['device']


def directory_matches(root, expected):
    if expected is None:
        return False
    try:
        return identity_matches(expected, directory_identity(root))
    except (OSError, RuntimeError):
        return False


def metadata(text, expected_id):
    lines = text.splitlines()
    if not lines or lines[0] != '---' or '---' not in lines[1:]:
        fail('skill.invalid', 'SKILL.md needs frontmatter.', skill=expected_id)
    header = lines[1:lines.index('---', 1)]
    values = {}
    for line in header:
        match = re.match(r'^(name|description):\s*(.*)$', line)
        if not match:
            continue
        key, value = match.groups()
        if key in values:
            fail('skill.invalid', 'Duplicate frontmatter field.', field=key)
        if not value or value[0] in '|>!&*[{':
            fail('skill.metadata_unsupported', 'MASK supports single-line plain or quoted name/description scalars.')
        if value.startswith('"'):
            try:
                value = json.loads(value)
            except ValueError:
                fail('skill.metadata_unsupported', 'Unsupported quoted frontmatter scalar.')
        elif value.startswith("'"):
            if not value.endswith("'") or len(value) < 2:
                fail('skill.metadata_unsupported', 'Unclosed quoted scalar.')
            value = value[1:-1].replace("''", "'")
        elif ': ' in value or ' #' in value:
            fail('skill.metadata_unsupported', 'Ambiguous plain frontmatter scalar; quote it.')
        if not isinstance(value, str) or not value.strip():
            fail('skill.invalid', 'Frontmatter values must be nonempty strings.')
        values[key] = value
    if values.get('name') != expected_id or not values.get('description'):
        fail('skill.invalid', 'Frontmatter name must match ID and description must be present.', skill=expected_id)
    return values


def empty_state():
    return dict(schema_version=1, generation=0, projects={}, launchers={})


def validate_discovery_manifests(value, scope):
    if not isinstance(value, dict):
        fail('state.invalid', 'Invalid discovery manifest ownership map.')
    for relative, entry in value.items():
        fields(entry, ('agent', 'kind', 'sha256'), family='state')
        if (not isinstance(relative, str) or entry['agent'] not in adapters.BY_ID
                or entry['kind'] not in ('skills', 'agents')
                or relative != adapters.BY_ID[entry['agent']].manifest_path(scope, entry['kind'])
                or not isinstance(entry['sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', entry['sha256'])):
            fail('state.invalid', 'Unsafe discovery manifest ownership record.')


def state(value):
    fields(value, ('schema_version', 'generation', 'projects', 'launchers'), ('user',), family='state', versions=(1, 2, 3))
    if (value['schema_version'] == 1 and 'user' in value) or (value['schema_version'] in (2, 3) and 'user' not in value):
        fail('state.invalid', 'User records require state version 2.')
    user = value.get('user')
    if user is not None and (not isinstance(user, dict) or not isinstance(user.get('root'), str)):
        fail('state.invalid', 'Invalid user record.')
    if type(value['generation']) is not int or value['generation'] < 0 or not isinstance(value['projects'], dict) or not isinstance(value['launchers'], dict):
        fail('state.invalid', 'Invalid generation or registry maps.')
    for key, record in value['launchers'].items():
        fields(record, ('program_root', 'interpreter', 'content_digest'), family='state')
        if not isinstance(key, str) or not Path(key).is_absolute() or Path(key).name not in ('mask', 'mask.cmd') or any(not isinstance(record[item], str) or not Path(record[item]).is_absolute() for item in ('program_root', 'interpreter')) or not isinstance(record['content_digest'], str) or not re.fullmatch('sha256:[0-9a-f]{64}', record['content_digest']):
            fail('state.invalid', 'Invalid launcher ownership.')
    if user and user['root'] in value['projects']:
        fail('state.invalid', 'User and project roots overlap.')
    for key, record in consumer_records(value).items():
        from mask_pinned import is_pinned, validate_record
        if not is_pinned(record):
            unsupported('A consumer record without pinned ownership', root=key)
        if value['schema_version'] != 3:
            fail('state.invalid', 'Pinned ownership requires state v3.')
        validate_record(record)
        if 'profiles' in record and (record['mode'] != 'pinned' or
                consumer_scope(value, key) != 'user' and any('fleet_controller' not in profile for profile in record['profiles'].values())):
            fail('state.invalid', 'Local profiles require a pinned personal consumer. Fleet profiles require pinned ownership.')
        if not isinstance(key, str) or not Path(key).is_absolute() or key != record['root'] or os.path.normpath(key) != key:
            fail('state.invalid', 'Noncanonical registry root.')
        validate_directory_identity(record['root_identity'], 'state')
        previous_manifest = selection_manifest(record['last_manifest'])
        if not isinstance(record['last_manifest_digest'], str) or record['last_manifest_digest'] != digest(previous_manifest):
            fail('state.invalid', 'Invalid cached manifest digest.')
        revision = record['last_source_revision']
        if revision is not None and (not isinstance(revision, str) or not re.fullmatch(r'[0-9a-f]{40,64}', revision)):
            fail('state.invalid', 'Invalid recorded source revision.')
        if not isinstance(record['links'], dict):
            fail('state.invalid', 'Invalid ownership map.')
        if 'native_roles' in record:
            from mask_workflow import validate_record_roles
            validate_record_roles(record['native_roles'], consumer_scope(value, key))
        if 'discovery_manifests' in record:
            validate_discovery_manifests(record['discovery_manifests'], consumer_scope(value, key))
        for relative, link in record['links'].items():
            fields(link, ('skill', 'target', 'link_text'), ('resolution', 'dev'), family='state')
            skill_id(link['skill'])
            if not isinstance(link['target'], str) or link['target'] not in ADAPTERS or relative != adapters.relative(link['target'], consumer_scope(value, key), link['skill']) or not isinstance(link['link_text'], str) or not link['link_text']:
                fail('state.invalid', 'Unsafe ownership path or link record.')
    return value


def consumer_records(value):
    """A root is unique across scopes; the user record remains explicit on disk."""
    records = dict(value['projects'])
    if value.get('user') is not None:
        records[value['user']['root']] = value['user']
    return records


def consumer_scope(value, root):
    user = value.get('user')
    return 'user' if user and user['root'] == str(root) else 'project'


def set_consumer(value, root, record, scope):
    if isinstance(record, dict) and record.get('mode') in ('pinned', 'dev-link'):
        value.update(schema_version=3, user=value.get('user'))
    if scope == 'user':
        value.update(schema_version=max(value['schema_version'], 2), user=record)
    elif record is None:
        value['projects'].pop(str(root), None)
    else:
        value['projects'][str(root)] = record


def declaration_path(root, scope='project', home=None):
    if scope == 'user':
        if home is None:
            fail('internal.invariant', 'User declarations require the selected MASK home.', 10)
        return Path(home) / 'user.json'
    return Path(root) / '.mask.json'


def selection_manifest(value):
    """A v2 declaration; nothing older is read."""
    if not isinstance(value, dict) or value.get('schema_version') != 2:
        unsupported('A declaration that is not schema version 2')
    import mask_resolve
    return mask_resolve.selection(value)


def registration_safe(root, home, value, scope):
    if str(root) in consumer_records(value) and consumer_scope(value, root) != scope:
        fail('target.overlap', 'The root is already registered in another scope.', 4, root=str(root))
    for adapter in adapters.paths(scope).values():
        destination = root / adapter
        if (home is not None and home.is_relative_to(destination)) or root == home:
            fail('config.invalid', 'Managed state and destination locations overlap.')
        parents_safe(root, destination / 'mask-registration-check')
        for known in consumer_records(value):
            if known == str(root):
                continue
            for other_adapter in adapters.paths(consumer_scope(value, known)).values():
                other = Path(known) / other_adapter
                if destination.is_relative_to(other) or other.is_relative_to(destination):
                    fail('target.overlap', 'Registered consumer destinations overlap.', 4, path=str(destination), other=str(other))


def project_root(selection=None, *, initializing=False, cwd=None, registered=()):
    if selection is not None:
        requested = Path(selection).expanduser()
        if str(requested.absolute()) in registered:
            # Keep the recorded path so its ownership guard can refuse a replaced prefix.
            return requested.absolute()
        root = requested.resolve()
        if not root.is_dir():
            fail('project.not_found', 'Project directory does not exist.', root=str(root))
        return root
    cwd = Path(cwd or Path.cwd()).resolve()
    top = git(cwd, 'rev-parse', '--show-toplevel', optional=True)
    if top is None:
        fail('project.not_found', 'Outside Git, select an explicit --project root.')
    boundary = Path(top).resolve()
    if initializing:
        return boundary
    current = cwd
    while current.is_relative_to(boundary):
        if kind(current / '.mask.json') != 'missing':
            return current
        if current == boundary:
            break
        current = current.parent
    fail('manifest.missing', 'No declaration found within the current Git worktree.')


def registered_root(root, record, scope='project'):
    if not root.is_dir():
        fail(scope + '.unavailable', 'Registered consumer is unavailable.', 4, root=str(root))
    try:
        observed = directory_identity(root)
    except (OSError, RuntimeError):
        observed = None
    if observed is None or not identity_matches(record['root_identity'], observed):
        fail(scope + '.identity_changed', 'Registered directory identity changed.', 4, root=str(root))
    return observed


def save_state(home, before, after):
    if before == after:
        return False
    after['generation'] = before['generation'] + 1
    state(after)
    return atomic_text(home / 'state.json', text_json(after), read_text(home / 'state.json', 'state', missing=True))
