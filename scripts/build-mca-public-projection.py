"""从已核验的 MCA 私有证据生成受控白名单导出；当前审计未放行。"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
NORMALIZER = runpy.run_path(
    str(PROJECT / 'scripts/normalize-mca-observed-private.py'),
    run_name='mca_public_projection_normalizer')
HANDOFF = runpy.run_path(
    str(PROJECT / 'scripts/run-mca-observed-stage-handoff.py'),
    run_name='mca_public_projection_handoff')
COVERAGE = runpy.run_path(
    str(PROJECT / 'scripts/audit-mca-list-coverage.py'),
    run_name='mca_public_projection_coverage')

ROOT = NORMALIZER['ROOT']
OUTPUT = PROJECT / 'data/generated/mca-official-projection.v1.json'
SOURCE_PAGE = 'https://yanglao.mca.gov.cn/?#/index/institutionList'
FIELD_ORIGINS = {}
for _endpoint, _mapping in (
    ('queryOrganizationDataList', NORMALIZER['LIST_FIELDS']),
    ('orgBaseDetail', NORMALIZER['BASE_FIELDS']),
    ('yangLaoOrgDetail', NORMALIZER['CARE_FIELDS']),
):
    for _name, _key, _kind in _mapping:
        FIELD_ORIGINS.setdefault(_name, {})[_endpoint] = (_key, _kind)
FIELD_NAMES = frozenset(FIELD_ORIGINS)
FIELD_GATE_NAMES = frozenset((
    'observed_population_present', 'all_observed_ids_have_detail_pairs',
    'endpoint_identity_consistent', 'detail_source_batches_verified',
    'detail_body_identity_present', 'endpoint_shapes_valid',
    'all_endpoint_raw_bytes_verified', 'capture_times_valid',
    'equivalent_fields_conflict_free', 'mapped_value_types_valid',
    'dictionary_semantics_reviewed', 'short_platform_ids_reviewed',
    'bed_values_consistent', 'source_files_unchanged_during_audit',
    'legal_identity_verified', 'current_operating_status_verified',
    'bed_effective_dates_verified', 'contact_publication_and_recency_verified',
    'bulk_republication_review_complete', 'national_snapshot_complete',
))


def reject(code):
    raise ValueError(code)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def canonical_digest(value):
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':'), allow_nan=False).encode('utf-8'))


def valid_sha(value):
    return (isinstance(value, str) and len(value) == 64
            and all(character in '0123456789abcdef' for character in value))


def release_blockers(coverage, field, source_sha):
    """独立审计都须给出正证；缺键和不一致与显式 false 等价。"""
    blockers = []
    summary = coverage.get('summary') if isinstance(coverage, dict) else None
    if (not isinstance(summary, dict)
            or any(coverage.get(key) is not True for key in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))
            or summary.get('zeroOmissionProven') is not True
            or summary.get('sourceChangedDuringAudit') is not False
            or summary.get('reasons') != []
            or not valid_sha(coverage.get('auditFingerprintSha256'))):
        blockers.append('coverage_unproven')
    gates = field.get('gates') if isinstance(field, dict) else None
    if (not isinstance(gates, dict)
            or not FIELD_GATE_NAMES <= set(gates)
            or any(value is not True for value in gates.values())
            or field.get('scope') != 'modern_private_institution_endpoints'
            or any(field.get(key) is not True for key in
                   ('productionReady', 'snapshotVerified', 'publishable'))
            or field.get('blockingCodes') != []
            or not valid_sha(field.get('fieldContractSha256'))):
        blockers.append('field_release_unapproved')
    if not isinstance(field, dict) or field.get('inputFileSetSha256') != source_sha:
        blockers.append('field_source_changed')
    return blockers


def preflight(root=ROOT):
    """真实发布入口只调用项目权威审计，不接受放行开关。"""
    root = Path(root).resolve()
    if not root.is_dir() or root.is_relative_to((PROJECT / 'public').resolve()):
        reject('private_root_invalid')
    status_path = root / 'batch-runs/observed-stage-handoff.status.json'
    try:
        status = json.loads(status_path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError('private_handoff_incomplete') from error
    if (not isinstance(status, dict) or status.get('phase') != 'finished'
            or status.get('stage') != 'private-lossless-details'
            or any(status.get(key) is not False for key in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))):
        reject('private_handoff_incomplete')
    source = HANDOFF['normalization_source'](root)
    normalization = status.get('normalization')
    lossless = status.get('lossless')
    if (not isinstance(normalization, dict) or not isinstance(lossless, dict)
            or any(normalization.get(key) != value or lossless.get(key) != value
                   for key, value in source.items())
            or not valid_sha(normalization.get('outputSha256'))
            or not valid_sha(lossless.get('outputSha256'))):
        reject('private_handoff_source_changed')
    normalized_sha = HANDOFF['normalized_output_digest'](
        root, source, normalization['outputSha256'])
    lossless_sha = HANDOFF['lossless_output_digest'](
        root, source, lossless['outputSha256'])
    coverage = COVERAGE['audit_cache'](root)
    field = NORMALIZER['GATE']['audit'](root)
    blockers = release_blockers(coverage, field,
                                source['sourceInputFileSetSha256'])
    if blockers:
        reject('release_blocked_' + '_'.join(blockers))
    return {**source, 'normalizedSha256': normalized_sha,
            'losslessSha256': lossless_sha,
            'coverageAuditSha256': canonical_digest(coverage),
            'fieldContractSha256': field['fieldContractSha256']}


def _source_row(root, identifier, name, evidence, loaded):
    if not isinstance(evidence, dict) or not isinstance(evidence.get('source'), dict):
        reject('field_evidence_invalid')
    origin = evidence['source']
    endpoint = origin.get('endpoint')
    mapping = FIELD_ORIGINS[name].get(endpoint)
    if mapping is None:
        reject('field_origin_invalid')
    if not all(valid_sha(origin.get(key)) for key in
               ('fileSha256', 'responseSha256')):
        reject('field_source_hash_invalid')
    relative = origin.get('file')
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        reject('field_source_path_invalid')
    path = NORMALIZER['source_path'](root, str(root / relative))
    if path.relative_to(root).as_posix() != relative:
        reject('field_source_path_invalid')
    if path not in loaded:
        raw = path.read_bytes()
        try:
            loaded[path] = (digest(raw), json.loads(raw))
        except (UnicodeError, json.JSONDecodeError) as error:
            raise ValueError('field_source_invalid') from error
    file_sha, document = loaded[path]
    if file_sha != origin['fileSha256']:
        reject('field_source_hash_changed')
    if endpoint == 'queryOrganizationDataList':
        if set(origin) != {
                'endpoint', 'file', 'fileSha256', 'responseSha256',
                'requestedAtUtc', 'fetchedAtUtc', 'areaCode', 'pageNumber',
                'rowNumber', 'listCoverageVerified', 'areaIssues'}:
            reject('field_source_metadata_invalid')
        if origin['listCoverageVerified'] is not True or origin['areaIssues'] != []:
            reject('field_list_coverage_unverified')
        wrapper = document
        try:
            rows = wrapper['response']['data']['records']
            position = origin['rowNumber']
            if type(position) is not int or not 1 <= position <= len(rows):
                reject('field_source_row_invalid')
            row = rows[position - 1]
            if (wrapper['request']['params']['areaCode'] != origin['areaCode']
                    or wrapper['request']['params']['current'] != origin['pageNumber']):
                reject('field_source_request_mismatch')
        except (TypeError, KeyError, IndexError) as error:
            raise ValueError('field_source_row_invalid') from error
    else:
        if set(origin) != {
                'endpoint', 'file', 'fileSha256', 'responseSha256',
                'requestedAtUtc', 'fetchedAtUtc', 'responseIdState'}:
            reject('field_source_metadata_invalid')
        if document.get('institutionId') != identifier:
            reject('field_source_identity_mismatch')
        try:
            wrapper = document['endpoints'][endpoint]
            row = wrapper['response']['data']
            present = 'present' if 'axbe0001' in row else 'absent'
            if origin['responseIdState'] != present:
                reject('field_source_identity_mismatch')
        except (TypeError, KeyError, AttributeError) as error:
            raise ValueError('field_source_row_invalid') from error
    if (not isinstance(row, dict)
            or (row.get('axbe0001') != identifier
                if endpoint != 'yangLaoOrgDetail' else
                row.get('axbe0001', identifier) != identifier)
            or wrapper.get('responseSha256') != origin['responseSha256']
            or wrapper.get('requestedAtUtc') != origin['requestedAtUtc']
            or wrapper.get('fetchedAtUtc') != origin['fetchedAtUtc']):
        reject('field_source_identity_or_time_changed')
    NORMALIZER['checked_source_times'](wrapper)
    expected = dict(NORMALIZER['field_evidence'](
        row, ((name, *mapping),), {}))[name]
    expected.pop('source')
    observed = {key: value for key, value in evidence.items() if key != 'source'}
    if (set(evidence) != set(expected) | {'source'}
            or observed != expected):
        reject('field_evidence_changed')
    provenance = {key: origin[key] for key in (
        'endpoint', 'fileSha256', 'responseSha256',
        'requestedAtUtc', 'fetchedAtUtc')}
    provenance['state'] = evidence['state']
    if endpoint == 'queryOrganizationDataList':
        provenance.update(areaCode=origin['areaCode'],
                          pageNumber=origin['pageNumber'],
                          rowNumber=origin['rowNumber'])
    return provenance


def project_record(root, record):
    """逐证据回读原件；多来源非空冲突不能被静默择值。"""
    root = Path(root).resolve()
    if (not isinstance(record, dict)
            or set(record) != {'mcaId', 'fields', 'listCoverage',
                               'listObservationCount'}
            or not isinstance(record['mcaId'], str)
            or not record['mcaId']
            or not isinstance(record['fields'], dict)
            or set(record['fields']) != FIELD_NAMES
            or record['listCoverage'] != {'verified': True, 'issues': []}
            or type(record['listObservationCount']) is not int
            or record['listObservationCount'] < 1):
        reject('record_release_invalid')
    result = {'mcaId': record['mcaId'], 'fields': {}}
    loaded = {}
    for name in sorted(FIELD_NAMES):
        observations = record['fields'][name]
        if not isinstance(observations, list) or not observations:
            reject('field_evidence_missing')
        values, provenance = [], []
        for evidence in observations:
            provenance.append(_source_row(root, record['mcaId'], name,
                                          evidence, loaded))
            if evidence['state'] in ('populated', 'numeric_zero', 'string_zero'):
                values.append(evidence['value'])
        if values and any(value != values[0] for value in values[1:]):
            reject('field_conflict_' + name)
        if name == 'facilityName' and (
                not values or not isinstance(values[0], str)
                or not values[0].strip() or values[0] == '0'):
            reject('facility_name_missing')
        result['fields'][name] = {
            'value': values[0] if values else None,
            'state': 'observed' if values else 'not_provided',
            'provenance': provenance,
        }
    return result


def build_public_projection(root=ROOT, output=OUTPUT):
    """预检失败时不创建目录、不替换旧文件；成功后仍是独立导出。"""
    root, output = Path(root).resolve(), Path(output).resolve()
    if output.is_relative_to(root):
        reject('export_path_private')
    before = preflight(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    count, previous = 0, ''
    ids = hashlib.sha256()
    try:
        with tempfile.NamedTemporaryFile(
                mode='w', encoding='utf-8', dir=output.parent,
                prefix=output.name + '.', suffix='.tmp',
                delete=False) as stream:
            temporary = Path(stream.name)
            header = {
                'schemaVersion': 1,
                'scope': 'verified_mca_institution_public_projection',
                'sourcePage': SOURCE_PAGE,
                'generatedAtUtc': datetime.now(timezone.utc).isoformat(),
                'sourceInputFileSetSha256': before['sourceInputFileSetSha256'],
                'sourceInventorySha256': before['sourceInventorySha256'],
                'normalizedSha256': before['normalizedSha256'],
                'losslessSha256': before['losslessSha256'],
                'coverageAuditSha256': before['coverageAuditSha256'],
                'fieldContractSha256': before['fieldContractSha256'],
                'recordCount': before['recordCount'],
            }
            stream.write(json.dumps(header, ensure_ascii=False,
                                    separators=(',', ':'))[:-1])
            stream.write(',"records":[')
            source = root / NORMALIZER['OUTPUT_NAME']
            for key, value, kind in NORMALIZER['GATE']['queue_members'](source):
                if key != 'records' or kind != 'item':
                    continue
                if not isinstance(value, dict) or value.get('mcaId', '') <= previous:
                    reject('record_order_invalid')
                projected = project_record(root, value)
                if count:
                    stream.write(',')
                json.dump(projected, stream, ensure_ascii=False,
                          separators=(',', ':'), allow_nan=False)
                previous = value['mcaId']
                HANDOFF['add_identity_digest'](ids, previous)
                count += 1
            stream.write(']}' + chr(10))
        if (count != before['recordCount']
                or ids.hexdigest() != before['sourceIdsSha256']
                or preflight(root) != before):
            reject('release_input_changed_during_build')
        os.replace(temporary, output)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {'recordCount': count, 'output': str(output),
            'coverageAuditSha256': before['coverageAuditSha256']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        result = build_public_projection()
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        code = str(error) if isinstance(error, ValueError) else 'release_preflight_failed'
        print(json.dumps({'code': code, 'publishable': False}))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
