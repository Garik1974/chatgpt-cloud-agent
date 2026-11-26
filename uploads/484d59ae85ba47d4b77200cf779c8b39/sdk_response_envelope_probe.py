"""Source-only inspection of files_v2._data; no SDK requests or mutations.

Entry: run_sdk_response_envelope_probe(out, sanitizer_path).
The exact previously reviewed sanitizer is loaded from this job's input.
Only fixed transport-envelope vocabulary is added to its literal allowlist.
The SDK parser is inspected, never called; no instance state is exported.
"""
import contextlib
import hashlib
import inspect
import json
import os
import re
import types
from pathlib import Path


SANITIZER_PIN = (13318, '33aa86139c7f6ddc844e0dd6b96eeaf7433db38ad22d7d81ffe1efdfed9917a5')
CONTEXT = {
    'CLOUD_AGENT_REPOSITORY': 'Garik1974/chatgpt-cloud-agent',
    'CLOUD_AGENT_BRANCH': 'main',
    'CLOUD_AGENT_STREAM_ID': 'stream_224b355297',
    'CLOUD_AGENT_SITE_URL': 'https://cc131013.tw1.ru',
}
ENVELOPE_WORDS = frozenset({
    'json', 'body', 'text', 'data', 'result', 'response', 'content', 'fs', 'ok',
    'outcome', 'status', 'status_code', 'http_status', 'http_code', 'success',
    'error', 'errors', 'error_code', 'message', 'code', 'detail', 'details',
    'failure', 'failed', 'fail', 'headers', 'utf-8',
})


class ProbeError(RuntimeError):
    pass


def require(value, code):
    if not value:
        raise ProbeError(code)


class Discard:
    def write(self, value):
        return len(value)

    def flush(self):
        pass


def run_sdk_response_envelope_probe(out, sanitizer_path):
    require(all(os.environ.get(key, '').rstrip('/') == value
                for key, value in CONTEXT.items()), 'job_context_mismatch')
    job_id = os.environ.get('CLOUD_AGENT_JOB_ID', '')
    require(re.fullmatch(r'[a-f0-9]{32}', job_id) is not None, 'job_id_invalid')
    output_root = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve()
    output = Path(out).resolve()
    require((output == output_root or output_root in output.parents)
            and output.is_dir(), 'output_scope_invalid')
    destination = output / 'file_response_envelope_contract.json'
    require(not destination.exists(), 'report_already_exists')
    input_root = Path(os.environ['CLOUD_AGENT_INPUT_DIR']).resolve()
    helper = Path(sanitizer_path)
    require(not helper.is_symlink(), 'sanitizer_symlink_forbidden')
    helper = helper.resolve()
    require(input_root in helper.parents and helper.is_file(), 'sanitizer_outside_input')
    content = helper.read_bytes()
    require((len(content), hashlib.sha256(content).hexdigest()) == SANITIZER_PIN,
            'sanitizer_integrity_mismatch')
    report = {
        'schema': 'viksale-sdk-response-envelope-contract/v1', 'job_id': job_id,
        'stream_id': CONTEXT['CLOUD_AGENT_STREAM_ID'], 'status': 'started',
        'site_requests': 0, 'site_writes': False, 'database_access': False,
        'browser_used': False, 'sdk_methods_invoked': False,
        'selected_definition_invoked': False, 'instance_state_serialized': False,
        'raw_response_or_logs_read': False,
        'sanitizer': {'size_bytes': SANITIZER_PIN[0], 'sha256': SANITIZER_PIN[1]},
        'extra_static_protocol_literals': sorted(ENVELOPE_WORDS),
    }
    try:
        with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
            sanitizer = types.ModuleType('verified_response_envelope_sanitizer')
            sanitizer.__file__ = str(helper)
            exec(compile(content, '<verified_response_envelope_sanitizer>', 'exec', dont_inherit=True), sanitizer.__dict__)
            sanitizer.SAFE_LITERALS = sanitizer.SAFE_LITERALS | ENVELOPE_WORDS
            import sbx
            service = inspect.getattr_static(sbx, 'files_v2', None)
            require(service is not None, 'files_v2_unavailable')
            definitions = sanitizer._method_definitions(service)
            require('_data' in definitions, 'data_parser_definition_unavailable')
            function = definitions['_data']
            evidence, _ = sanitizer._redacted_source(function, 0)
            evidence['parameters'] = sanitizer._signature(function)
            report['files_v2._data'] = evidence
        report['status'] = 'completed_source_only_probe'
    except Exception as exc:
        report.update(status='failed', error_type=type(exc).__name__)
        if isinstance(exc, ProbeError):
            report['error_code'] = str(exc)
    with destination.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    return report
