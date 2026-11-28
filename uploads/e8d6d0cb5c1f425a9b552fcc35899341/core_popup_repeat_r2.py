"""Focused repeat of six popup cases after a proven HTTP-fixture routing error.

The two original collectors stay byte-for-byte unchanged. This entry point
verifies them, applies exactly one fixture predicate correction to the helper
in memory, and extracts the original popup case with exactly one corresponding
ledger predicate correction. Product files and every expected UI result remain
unchanged. No baseline/media/confirmation/rejected-URL cases are repeated.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import types


PINS = {
    'core_dom_reviewer.py': 'dd9d065df099f8e1c1f99c509c82cc29f635df4bb93ccc6e3d17b586f0d1c46a',
    'core_dom_extras.py': 'c1febabd58ba2e78a18377b6432b45132934962ea20262c6c6f473b0e131b223',
}
FIXTURE_BEFORE = "if u.path == '/admin2/api/anim' and action is None:"
FIXTURE_AFTER = "if u.path == '/admin2/api/anim' and action == 'test_preview':"
SELECTOR_BEFORE = "x['path'] == '/admin2/api/anim' and x['action'] is None"
SELECTOR_AFTER = "x['path'] == '/admin2/api/anim' and x['action'] == 'test_preview'"
PRIOR_JOB = '81510baf0b334cd096dcd6a745663e6a'
PRIOR_REPORT_SHA = '2da8b764424de8c1c59f73ee87f52d8ca506426fb6b4e17610577048c998faf0'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare(inp):
    sources = {}
    for name, expected in PINS.items():
        data = (inp / name).read_bytes()
        if sha(data) != expected:
            raise RuntimeError('prior_collector_pin_mismatch:' + name)
        sources[name] = data.decode('utf-8')
    helper_before = sources['core_dom_reviewer.py']
    if helper_before.count(FIXTURE_BEFORE) != 1:
        raise RuntimeError('fixture_predicate_count_mismatch')
    helper_after = helper_before.replace(FIXTURE_BEFORE, FIXTURE_AFTER, 1)
    tree = ast.parse(sources['core_dom_extras.py'])
    nodes = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'popup']
    if len(nodes) != 1:
        raise RuntimeError('pinned_popup_function_extraction_ambiguous')
    node = nodes[0]
    # ast.get_source_segment removes only the enclosing function indentation
    # from the first line; it preserves multiline JavaScript string bytes.
    popup_before = ast.get_source_segment(sources['core_dom_extras.py'], node) + '\n'
    if popup_before.count(SELECTOR_BEFORE) != 1:
        raise RuntimeError('popup_ledger_predicate_count_mismatch')
    popup_after = popup_before.replace(SELECTOR_BEFORE, SELECTOR_AFTER, 1)
    # Reverse transformations prove no other helper or original-case edits.
    if helper_after.replace(FIXTURE_AFTER, FIXTURE_BEFORE, 1) != helper_before:
        raise RuntimeError('helper_roundtrip_failed')
    if popup_after.replace(SELECTOR_AFTER, SELECTOR_BEFORE, 1) != popup_before:
        raise RuntimeError('popup_roundtrip_failed')
    helper = types.ModuleType('core_dom_fixture_popup_r2')
    helper.__file__ = str(inp / 'core_dom_reviewer.py')
    exec(compile(helper_after, helper.__file__ + '[fixture-action-r2]', 'exec'), helper.__dict__)
    provenance = {
        'schema': 'independent-r21-popup-fixture-correction/v1',
        'prior_job_id': PRIOR_JOB, 'prior_report_sha256': PRIOR_REPORT_SHA,
        'prior_files_unchanged': True, 'product_files_changed': False,
        'expected_render_and_security_assertions_changed': False,
        'corrections': [
            {'target': 'core_dom_reviewer.py:make_handler.Handler.do_GET',
             'before': FIXTURE_BEFORE, 'after': FIXTURE_AFTER, 'replacement_count': 1},
            {'target': 'core_dom_extras.py:run_extra.popup HTTP ledger selector',
             'before': SELECTOR_BEFORE, 'after': SELECTOR_AFTER, 'replacement_count': 1},
        ],
        'helper_original_sha256': PINS['core_dom_reviewer.py'],
        'helper_fixture_revision_sha256': sha(helper_after.encode()),
        'extras_original_sha256': PINS['core_dom_extras.py'],
        'popup_original_lines': [node.lineno, node.end_lineno],
        'popup_original_sha256': sha(popup_before.encode()),
        'popup_corrected_selector_sha256': sha(popup_after.encode()),
        'reverse_transform_exact': True,
        'reason': 'Exact loader requests action=test_preview. Original fixture and report selector mistakenly required action=None; request reached fixture with correct token header and was answered by fixture404.',
        'retained_initial_results': '43 PASS, 2 selector FAIL, 4 render-wait HARNESS_ERROR remain in the original verified report.',
    }
    return helper, popup_after, provenance


def main():
    inp = Path(os.environ.get('REVIEW_CORE_INPUT_DIR', os.environ['CLOUD_AGENT_INPUT_DIR'])).resolve()
    out = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve()
    job = os.environ['CLOUD_AGENT_JOB_ID']
    assert os.environ['CLOUD_AGENT_STREAM_ID'] == 'stream_224b355297'
    assert os.environ['CLOUD_AGENT_REPOSITORY'] == 'Garik1974/chatgpt-cloud-agent'
    assert os.environ['CLOUD_AGENT_BRANCH'] == 'main'
    helper, popup_source, provenance = prepare(inp)
    r = helper.Reviewer(inp, out, job)
    r.report['fixture_revision'] = provenance
    r.report['focused_repeat_only'] = ['CORE24', 'CORE25', 'CORE26', 'CORE27', 'CORE28', 'CORE29']
    try:
        r.setup()
        namespace = {'r': r}
        exec(compile(popup_source, str(inp / 'core_dom_extras.py') + '[popup-selector-r2]', 'exec'), namespace)
        popup = namespace['popup']
        cases = [
            ('CORE24_actual_popup_allowed_home', '/', 'valid'),
            ('CORE25_actual_popup_allowed_search', '/search/', 'valid'),
            ('CORE26_actual_popup_allowed_account', '/account/', 'valid'),
            ('CORE27_actual_popup_allowed_messages', '/account/messages/', 'valid'),
            ('CORE28_actual_popup_synthetic_expiry_403', '/', 'expired'),
            ('CORE29_actual_popup_synthetic_role_revoked_403', '/account/', 'role_revoked'),
        ]
        for cid, path, mode in cases:
            r.new_case(cid, lambda value, p=path, m=mode: popup(value, p, m))
    except Exception as ex:
        r.report['execution_error'] = {'type': type(ex).__name__, 'safe_message': r.clean_message(ex)}
    finally:
        r.cleanup()
        r.report['prior_collectors_unchanged_after_run'] = all(sha((inp / n).read_bytes()) == h for n, h in PINS.items())
        if r.report.get('execution_error') or r.report['harness_error_cases']:
            r.report['status'] = 'HARNESS_ERROR'
        elif r.report['total_cases'] != 6 or r.report['failed_cases']:
            r.report['status'] = 'FAIL'
        else:
            r.report['status'] = 'PASS_FOR_DECLARED_ISOLATED_SCOPE'
        r.write_report()
        print(json.dumps({k: r.report[k] for k in ('job_id', 'status', 'total_cases', 'passed_cases', 'failed_cases', 'harness_error_cases', 'total_assertions', 'passed_assertions')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
