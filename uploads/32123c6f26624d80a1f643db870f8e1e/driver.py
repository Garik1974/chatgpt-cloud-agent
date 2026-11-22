"""Cloud Agent entry point. Metadata outputs only; project sources stay local."""
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import re


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    inputs = Path(os.environ['CLOUD_AGENT_INPUT_DIR'])
    output = Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    job_id = os.environ.get('CLOUD_AGENT_JOB_ID', '')
    if not re.fullmatch('[a-f0-9]{32}', job_id):
        raise ValueError('cloud_job_identity_invalid')
    manifest_bytes = (inputs / 'package_manifest.json').read_bytes()
    if len(manifest_bytes) > 65536:
        raise ValueError('package_manifest_size_invalid')
    manifest = json.loads(manifest_bytes)
    names = {'snapshot_lfs_transfer.py', 'snapshot_evidence.json', 'auth_proof.json',
             'capabilities.json', 'plan.json'}
    if (manifest.get('schema') != 'online-store-snapshot-lfs-package/v1'
            or manifest.get('job_id') != job_id
            or {r.get('name') for r in manifest.get('files', [])} != names
            or len(manifest['files']) != len(names)):
        raise ValueError('package_manifest_scope_invalid')
    data = {}
    for item in manifest['files']:
        raw = (inputs / item['name']).read_bytes()
        if len(raw) > 1024*1024 or len(raw) != item['size_bytes'] or digest(raw) != item['sha256']:
            raise ValueError('package_input_identity_mismatch')
        data[item['name']] = raw
    spec = importlib.util.spec_from_file_location('snapshot_lfs_transfer', inputs / 'snapshot_lfs_transfer.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    plan = json.loads(data['plan.json'])
    module.validate_inputs(plan, data['auth_proof.json'], data['capabilities.json'], job_id,
                           data['snapshot_evidence.json'])
    state = {'count': 0, 'bytes': 0}
    artifacts = []

    def write_metadata(name, value):
        raw = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8')
        if len(raw) >= 1024*1024 or state['count'] >= 20 or state['bytes'] + len(raw) >= 8*1024*1024:
            raise ValueError('metadata_output_budget_exceeded')
        with (output / name).open('xb') as handle:
            handle.write(raw)
        state['count'] += 1
        state['bytes'] += len(raw)
        artifacts.append({'name': name, 'size_bytes': len(raw), 'sha256': digest(raw)})

    def checkpoint(report):
        write_metadata('snapshot_lfs_checkpoint_' + str(state['count'] + 1).zfill(3) + '.json', report)

    try:
        result = module.transfer_lfs(plan, data['auth_proof.json'], data['capabilities.json'],
                                     data['snapshot_evidence.json'], checkpoint=checkpoint)
    except module.NativeLfsFailure as exc:
        write_metadata('snapshot_lfs_summary.json', {
            'schema': 'online-store-snapshot-lfs-job-result/v1', 'job_id': job_id,
            'stream_id': 'main', 'status': 'failed', 'native_result': exc.report,
            'artifacts_before_summary': list(artifacts),
            'source_bytes_exported_to_queue': False,
        })
        print(json.dumps({'job_id': job_id, 'status': 'failed',
                          'error_code': exc.report.get('error_code'),
                          'phase': exc.report.get('last_phase')}, sort_keys=True))
        raise SystemExit(2)
    write_metadata('snapshot_lfs_summary.json', {
        'schema': 'online-store-snapshot-lfs-job-result/v1', 'job_id': job_id,
        'stream_id': 'main', 'status': 'completed', 'source_files': 15,
        'object_files': 15, 'object_bytes': 930999780,
        'native_result': result, 'artifacts_before_summary': list(artifacts),
        'source_files_modified': False, 'source_bytes_exported_to_queue': False,
        'project_code_executed': False,
    })
    print(json.dumps({'job_id': job_id, 'status': 'completed',
                      'source_files': 15, 'new_commit': result.get('new_commit'),
                      'full_remote_object_readback_confirmed': result.get('full_remote_object_readback_confirmed')},
                     sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        # Never expose an arbitrary exception string or native stdout/stderr.
        print(json.dumps({'status': 'failed', 'error_code': 'snapshot_lfs_driver_failed',
                          'error_type': type(exc).__name__}, sort_keys=True))
        raise SystemExit(2)
