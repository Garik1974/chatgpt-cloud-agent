"""Read-only structural review; never exports credential values or source text."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import sync_source_scanner as scanner

ALLOWED_PATHS = {'56_Управление ботами и нейросети/2_Демо/vs-bots-admin.min.js', '00_Перенос ключей из старой админки/1_Файлы_для_сервера/vs_migrate.env.example', '57_Соцсети, Яндекс и счётчик/1_Файлы_для_сайта/Исходники_для_правок/admin/assets/vs-adm-growth.js', '57_Соцсети, Яндекс и счётчик/1_Файлы_для_сайта/admin/assets/vs-adm-growth.min.js', '68_Своя модерация (без зарубежных сервисов)/1_Файлы_для_сайта/assets/plates68/ocr/tesseract-core-lstm.wasm.js', '57_Соцсети, Яндекс и счётчик/2_Демо/vs-adm-growth.min.js', '47_Регистрация — промокод друга и «Бизнес»/1_Файлы_для_сайта/Исходники_для_правок/vs-reg.js', '47_Регистрация — промокод друга и «Бизнес»/2_Демо/Демо_Вход_или_регистрация.html', '58_Телефония и SMS — Манго/1_Файлы_для_сайта/Исходники_для_правок/vs-tel-admin.js', '29_Форма подачи объявления/2_Демо/Демо_Форма_подачи_объявления.html', '00_Демо-маршрутизатор (НЕ ставить на сайт)/Вход.html', '47_Регистрация — промокод друга и «Бизнес»/1_Файлы_для_сайта/js/vs-reg.min.js', '27_Место на карте (форма подачи)/2_Демо/Демо_Место_на_карте_(форма_подачи).html', '64_Значок Собственник и проверка компании/1_Файлы_для_сайта/lib/owner/VsOwnerDocs.php', '60_Платёжные системы и защита денег/2_Демо/demo-mock.js', '47_Регистрация — промокод друга и «Бизнес»/1_Файлы_для_сайта/js/vs-enter.min.js', '27_Место на карте (форма подачи)/1_Файлы_для_сайта/Исходники_для_правок/vs-lk-location.js', '59_Новый дашборд ВикСейл Admin/2_Демо/demo-mock-connect.js', '58_Телефония и SMS — Манго/1_Файлы_для_сайта/admin/assets/vs-tel-admin.min.js', '58_Телефония и SMS — Манго/2_Демо/vs-tel-admin.min.js', '61_Службы доставки — подключения и доход/2_Демо/demo-mock.js', '49_Согласия при регистрации и рассылки/2_Демо/Демо_1_Регистрация_галочки.html', '47_Регистрация — промокод друга и «Бизнес»/1_Файлы_для_сайта/Исходники_для_правок/vs-enter.js', '59_Новый дашборд ВикСейл Admin/1_Файлы_для_сайта/Исходники_для_правок/vs-dash-sec.js', '59_Новый дашборд ВикСейл Admin/1_Файлы_для_сайта/lib/dash/VsDashPhone.php', '27_Место на карте (форма подачи)/1_Файлы_для_сайта/js/vs-lk-location.min.js', '56_Управление ботами и нейросети/1_Файлы_для_сайта/admin/assets/vs-bots-admin.min.js', '56_Управление ботами и нейросети/1_Файлы_для_сайта/Исходники_для_правок/vs-bots-admin.js', '59_Новый дашборд ВикСейл Admin/2_Демо/vs-dash-sec.js', '59_Новый дашборд ВикСейл Admin/1_Файлы_для_сайта/admin2/assets/vs-dash-sec.min.js', '47_Регистрация — промокод друга и «Бизнес»/2_Демо/Демо_Регистрация.html', '74_Подключения и дополнения — единый стандарт/2_Демо/demo-mock-connect.js'}

LEGACY_ASSIGNMENT = re.compile(r'''(?ix)(?:["']?)(api[_-]?key|api[_-]?secret|access[_-]?token|auth[_-]?token|refresh[_-]?token|client[_-]?secret|bot[_-]?token|github[_-]?token|db[_-]?(?:pass|password)|password|passwd|private[_-]?key)["']?\s*[:=]\s*(["'])([^\r\n]{4,4096}?)\2''')
ENV = re.compile(r'(?m)^\s*(?:export\s+)?([A-Z][A-Z0-9_]*(?:KEY|TOKEN|PASSWORD|PASS|SECRET)[A-Z0-9_]*)\s*=\s*["\x27]?([A-Za-z0-9_./+=:@-]{12,4096})["\x27]?\s*(?:#.*)?$')
AWS = re.compile(rb'(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])')
KNOWN_PLACEHOLDERS = {'CHANGE_ME', 'CHANGE_ME_NOW', 'CHANGEME', 'YOUR_PASSWORD', 'YOUR_API_KEY',
                     'YOUR_SECRET', 'YOUR_TOKEN', 'ВАШ_ПАРОЛЬ', 'ВАШ_КЛЮЧ', 'INSERT_PASSWORD_HERE',
                     'REPLACE_WITH_YOUR_PASSWORD', 'REPLACE_WITH_YOUR_TOKEN', 'YOUR_DB_PASSWORD',
                     'CHANGE_ME_SUPER_SECRET', 'CHANGE_ME_LONG_RANDOM_SECRET'}


def value_shape(value):
    return {'value_length':len(value),'unique_character_count':len(set(value)),
            'entropy':round(scanner.entropy(value),5),
            'single_quote_count':value.count("'"),'double_quote_count':value.count('"'),
            'first_character_is_quote':value[:1] in {"'",'"'},
            'all_ascii':value.isascii(), 'all_uppercase_identifier':bool(re.fullmatch(r'[A-Z][A-Z0-9_]*',value)),
            'has_space':any(c.isspace() for c in value),
            'has_javascript_punctuation':any(c in value for c in '{};()[]'),
            'contains_placeholder_word':bool(re.search(r'(?i)(?:^|_)(?:CHANGE|ME|YOUR|REPLACE|EXAMPLE|SAMPLE|DUMMY|INSERT|PLACEHOLDER)(?:_|$)',value)),
            'known_placeholder':value.strip().upper() in KNOWN_PLACEHOLDERS,
            'scanner_placeholder':bool(scanner.is_placeholder(value))}


def first_literal_shape(text,match):
    quote=match.group(2);start=match.start(3);i=start;escaped=False
    while i<len(text) and i-start<=4096:
        c=text[i]
        if escaped:escaped=False
        elif c=='\\':escaped=True
        elif c==quote:
            value=text[start:i]
            return {'literal_is_closed':True,'actual_literal_length':len(value),
                    'actual_literal_is_empty':len(value)==0,
                    'legacy_match_includes_text_after_first_close':i<match.end(3),
                    'actual_literal_shape':value_shape(value)}
        elif c in '\r\n':break
        i+=1
    return {'literal_is_closed':False}


def aws_context(data,match):
    alphabet=b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/='
    begin,end=match.span()
    while begin>0 and data[begin-1] in alphabet:begin-=1
    while end<len(data) and data[end] in alphabet:end+=1
    run=data[begin:end]
    result={'category':'aws_access_key_pattern','match_offset':match.start(),
            'candidate_length':len(match.group()),'candidate_prefix':match.group()[:4].decode('ascii'),
            'base64_run_length':len(run),'match_offset_within_run':match.start()-begin,
            'run_starts_after_quote':begin>0 and data[begin-1] in b'\x22\x27',
            'run_ends_before_quote':end<len(data) and data[end] in b'\x22\x27',
            'base64_length_multiple_of_four':len(run)%4==0,
            'base64_valid':False,'decoded_has_wasm_magic':False}
    try:
        decoded=base64.b64decode(run,validate=True)
        result.update(base64_valid=True,decoded_byte_length=len(decoded),
                      decoded_has_wasm_magic=decoded[:4]==b'\x00asm',
                      decoded_wasm_version_one=decoded[4:8]==b'\x01\x00\x00\x00',
                      decoded_sha256=hashlib.sha256(decoded).hexdigest())
    except (ValueError,base64.binascii.Error):pass
    return result


def run():
    source=Path(scanner.DEFAULT_ROOT).resolve(strict=True)
    config=json.loads((Path(os.environ['CLOUD_AGENT_INPUT_DIR'])/'candidates.json').read_text(encoding='utf-8'))
    paths=config['paths']
    if len(paths)!=32 or len(set(paths))!=32 or set(paths)!=ALLOWED_PATHS:
        raise ValueError('candidate_allowlist_mismatch')
    rows=[]
    for relative in sorted(paths):
        before=scanner.metadata((source/relative).lstat())
        with scanner.safe_open(source,relative,before) as stream:
            handle_before=scanner.metadata(os.fstat(stream.fileno()))
            raw=stream.read(100*1024*1024+1)
            handle_after=scanner.metadata(os.fstat(stream.fileno()))
        after=scanner.metadata((source/relative).lstat())
        if before!=after or handle_before!=handle_after or len(raw)!=before['size_bytes'] or len(raw)>100*1024*1024:
            raise ValueError('source_not_stable')
        text,encoding=scanner.decode_text(raw)
        matches=[]
        for m in LEGACY_ASSIGNMENT.finditer(text):
            if len(m.group(3))>=12 and scanner.entropy(m.group(3))>=3.0 and not scanner.is_placeholder(m.group(3)):
                matches.append({'category':'legacy_literal_assignment','key_name':m.group(1),
                                'match_offset':m.start(),'captured_shape':value_shape(m.group(3)),
                                **first_literal_shape(text,m)})
        for m in ENV.finditer(text):
            matches.append({'category':'environment_assignment','key_name':m.group(1),
                            'match_offset':m.start(),'captured_shape':value_shape(m.group(2))})
        for m in AWS.finditer(raw):matches.append(aws_context(raw,m))
        if len(matches)>2000:raise ValueError('diagnostic_match_limit')
        rows.append({'path':relative,'size_bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
                     'stable':True,'encoding':encoding,'matches':matches})
    report={'schema':'viksale-candidate-structural-review/v1','files_reviewed':len(rows),
            'source_files_modified':False,'credential_values_exported':False,'rows':rows}
    out=Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])/'candidate_structural_review.json'
    payload=(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    if len(payload)>40*1024*1024:raise ValueError('diagnostic_output_limit')
    with out.open('xb') as stream:stream.write(payload)
    print(json.dumps({'status':'completed','files_reviewed':len(rows),'output_sha256':hashlib.sha256(payload).hexdigest()}))


if __name__=='__main__':
    try:run()
    except Exception as exc:
        print(json.dumps({'status':'failed','error_class':type(exc).__name__}),file=sys.stderr)
        raise SystemExit(1)

