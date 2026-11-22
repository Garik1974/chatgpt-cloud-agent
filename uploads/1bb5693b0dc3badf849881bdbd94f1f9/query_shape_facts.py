"""Passive query metadata only; no I/O, execution or source-value output.

Fixed names/enums are descriptive vocabulary, never a transfer allowlist.
Unknown/sensitive names and every value remain private. Every path still needs
an independent exact-source semantic transfer decision.
"""
from collections import Counter
import datetime
import re
import urllib.parse

ADDITIONAL_KEYS = frozenset(["account","amount","archived","balance","before","after","area","article","batch","brand","cart","catalog","channel","check","checked","client","client_id","cols","columns","compact","company","company_id","compare","country","created","current","customer","customer_id","d","data","days","debug","deleted","delivery","department","details","discount","doc","document","download","due","edit","empty","enabled","entity","export","f","favorites","featured","fee","fields","file","files","flag","folder","form","full","history","hour","hours","image","images","include","info","invoice","is_new","is_paid","item","items","items_per_page","label","last","length","level","list","location","market","max","min","month_from","month_to","more","next","num","number","o","operation","option","options","order_id","orderid","orders","output","paid","partner","payment","period","photo","platform","preview","previous","product","products","profile","progress","promo","qty","quantity","r","range","reason","recent","record","ref","related","report","return","return_to","role","row","rows","s","sale","sales","save","screen","select","selected","seller","shop","shop_id","sku","source","state","store","store_id","subcat","subcategory","subgroup","subtype","sum","supplier","t","target","term","text","theme","time","title","total","unread","updated","user","user_id","v","variant","vendor","visible","warehouse","week","with","without","zoom","utm_source","utm_medium","utm_campaign","utm_content","utm_term"])
ADDITIONAL_ENUMS = frozenset(["accepted","approved","assigned","available","cancel","canceled","cancelled","completed","confirm","confirmed","created","credit","daily","debit","delivered","delivery","disabled","done","edit","enabled","error","expired","failed","favorite","favorites","hidden","history","hourly","images","incoming","invalid","items","large","last","latest","left","manual","monthly","normal","offline","online","orders","other","outgoing","paid","percent","personal","processing","products","profile","public","ready","received","rejected","report","reports","returned","right","sales","save","selected","shipped","shipping","short","small","standard","success","top","total","unpaid","valid","visible","waiting","weekly","yes","no","yearly","yesterday","today","tomorrow","this_month","last_month","this_week","last_week","this_year","last_year","week","month","year","day","in","out","income","expense","expenses","refund","refunds","deposits","withdrawals","deposit","withdrawal","cash","card","bank","transfer","retail","wholesale","business","consumer","buyer","seller","supplier","partner","customer","manager","admin","administrator","support","moderator","member","guest","product","service","order","purchase","sale","payment","document","invoice","receipt","act","contract","request","message","notification","balance","commission"])
MAX_QUERY_KEY_NAMES = 1024
MAX_TEXT = 4096
EXTRA_SENSITIVE = tuple((name,re.compile(pattern,re.I)) for name,pattern in (
    ('access_material',r'(?:^|[_-])(?:access|refresh|bearer|jwt|oauth|sso)(?:$|[_-])'),
    ('session_material',r'(?:^|[_-])(?:sess|sessionid|phpsessid|jsessionid)(?:$|[_-])'),
    ('security_challenge',r'captcha|challenge|verification|validation'),
    ('certificate_or_private_material',r'certificate|cert_|private|credential'),
))
VALUE_FEATURES = tuple((name,re.compile(pattern,re.I)) for name,pattern in (
    ('email_shape',r'[^@\s]{1,256}@[^@\s]{1,256}\.[^@\s]{1,64}'),
    ('phone_shape',r'\+?[0-9][0-9 ()-]{7,23}'),
    ('uuid_shape',r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'),
    ('long_hex_shape',r'[0-9a-f]{24,4096}'),
    ('long_base64_or_urlsafe_shape',r'[A-Za-z0-9_+/-]{24,4094}={0,2}'),
))
BASE_CLASSES = frozenset({'empty','integer','bool','fixedpublicenum','relativeRoute','other'})


def require(condition,code):
    if not condition:
        raise ValueError(code)


def bucket(length):
    for upper,label in ((0,'empty'),(8,'one_to_eight'),(16,'nine_to_sixteen'),
                        (32,'seventeen_to_thirty_two'),(64,'thirty_three_to_sixty_four'),
                        (128,'sixty_five_to_one_twenty_eight'),(512,'one_twenty_nine_to_five_twelve'),
                        (4096,'five_thirteen_to_four_thousand_ninety_six')):
        if length <= upper:
            return label
    return 'over_prior_bound'


def char_group(char):
    if ord(char) < 32 or ord(char) == 127:
        return 'ascii_control'
    if char.isspace():
        return 'whitespace'
    if 'a' <= char <= 'z':
        return 'ascii_lowercase'
    if 'A' <= char <= 'Z':
        return 'ascii_uppercase'
    if '0' <= char <= '9':
        return 'ascii_digit'
    if 0x400 <= ord(char) <= 0x52f:
        return 'cyrillic'
    if ord(char) < 128:
        return 'ascii_punctuation'
    if 0xd800 <= ord(char) <= 0xdfff:
        return 'surrogate'
    return 'other_non_ascii'


def value_shape(value,basic):
    if basic == 'empty':
        return 'empty'
    if basic == 'integer':
        if re.fullmatch('[+-]?0[0-9]+',value):
            return 'integer_with_leading_zero'
        return 'signed_integer' if value.startswith(('+','-')) else 'unsigned_integer'
    if basic == 'bool':
        return 'boolean_word'
    if basic == 'fixedpublicenum' or value.lower() in ADDITIONAL_ENUMS:
        return 'fixed_public_enum_vocabulary'
    if basic == 'relativeRoute':
        return 'relative_path_without_query'
    if re.fullmatch('[+-]?(?:0|[1-9][0-9]{0,19})[.,][0-9]{1,8}',value):
        return 'decimal_number'
    if re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}',value):
        try:
            datetime.date.fromisoformat(value)
            return 'calendar_date'
        except ValueError:
            return 'date_shape_invalid_calendar'
    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-][0-9]{2}:[0-9]{2})?',value):
        try:
            datetime.datetime.fromisoformat(value.replace('Z','+00:00'))
            return 'calendar_datetime'
        except ValueError:
            return 'datetime_shape_invalid_calendar'
    if re.fullmatch('[0-9]{4}-[0-9]{2}',value):
        return 'year_month_shape'
    if re.fullmatch('[0-9]{2}:[0-9]{2}(?::[0-9]{2})?',value):
        return 'time_of_day_shape'
    if re.fullmatch('[+-]?[0-9]{1,16}(?:,[+-]?[0-9]{1,16}){1,63}',value):
        return 'comma_separated_integer_shape'
    if value.startswith('/') and not value.startswith('//'):
        try:
            parsed = urllib.parse.urlsplit(value)
            if (not parsed.scheme and not parsed.netloc and not parsed.fragment
                    and re.fullmatch('/[A-Za-z0-9_~./-]*',parsed.path)
                    and not any(part in ('.','..') for part in parsed.path.split('/'))
                    and parsed.query and '\\' not in value
                    and not any(ord(char) < 32 or ord(char) == 127 for char in value)):
                return 'relative_path_with_query_unreviewed'
        except ValueError:
            pass
    if re.fullmatch(r'[A-Za-z][A-Za-z0-9+.-]{0,20}://.*',value):
        return 'absolute_url_shape_unreviewed'
    if re.fullmatch('[a-z][a-z0-9_-]{0,63}',value):
        return 'lowercase_identifier_shape_unreviewed'
    if re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,63}',value):
        return 'mixed_case_identifier_shape_unreviewed'
    if re.fullmatch('[A-Za-z0-9 _.,()/-]{1,256}',value):
        return 'short_ascii_text_shape_unreviewed'
    if re.fullmatch('[A-Za-z0-9\u0400-\u052f _.,()/-]{1,256}',value):
        return 'short_cyrillic_text_shape_unreviewed'
    return 'other_unreviewed'


def features(value):
    result = []
    for name,pattern in VALUE_FEATURES:
        if pattern.fullmatch(value):
            result.append(name)
    for present,label in (
        ('%' in value,'percent_sign_present'),('@' in value,'at_sign_present'),
        ('\\' in value,'backslash_present'),('?' in value,'query_delimiter_present'),
        ('#' in value,'fragment_delimiter_present'),
        ('=' in value,'equals_present'),(';' in value,'semicolon_present'),
        (any(ord(c) < 32 or ord(c) == 127 for c in value),'ascii_control_present'),
        (any(0xd800 <= ord(c) <= 0xdfff for c in value),'surrogate_present')):
        if present:
            result.append(label)
    return result


class DetailedQueryFacts:
    def __init__(self,prior_public_keys,prior_sensitivity):
        self.keys = frozenset(prior_public_keys) | ADDITIONAL_KEYS
        self.prior_sensitivity = prior_sensitivity
        self.groups = {}
        self.unknown,self.sensitive = set(),set()
        self.family_counts = Counter()
        self.pairs = 0

    def observe(self,key,value,prior_families,basic):
        require(isinstance(key,str) and isinstance(value,str) and len(key) <= 128
                and len(value) <= MAX_TEXT and basic in BASE_CLASSES,'query_detail_input_outside_bound')
        families = set(prior_families)
        variants = [key]
        for unused in range(2):
            decoded = urllib.parse.unquote(variants[-1],encoding='utf-8',errors='strict')
            if decoded == variants[-1]:
                break
            variants.append(decoded)
        for name,pattern in EXTRA_SENSITIVE:
            if any(pattern.search(item) for item in variants):
                families.add(name)
        if families:
            label = 'sensitive_names_only_counted'
            self.sensitive.add(key)
            self.family_counts.update(families)
        elif key in self.keys:
            label = key
        else:
            label = 'unknown_names_only_counted'
            self.unknown.add(key)
        require(len(self.unknown)+len(self.sensitive) <= MAX_QUERY_KEY_NAMES,
                'query_detail_distinct_name_bound')
        self.pairs += 1
        row = self.groups.setdefault(label,{'pairs':0,'basic_categories':Counter(),
            'shape_categories':Counter(),'length_buckets':Counter(),'character_classes':Counter(),
            'feature_counts':Counter(),'nested_sensitive_family_counts':Counter(),
            'nested_pairs':0,'nested_query_parse_failures':0,'minimum_length':None,'maximum_length':0})
        row['pairs'] += 1
        row['basic_categories'][basic] += 1
        shape = value_shape(value,basic)
        row['shape_categories'][shape] += 1
        row['length_buckets'][bucket(len(value))] += 1
        row['character_classes'].update(map(char_group,value))
        row['feature_counts'].update(features(value))
        row['minimum_length'] = len(value) if row['minimum_length'] is None else min(row['minimum_length'],len(value))
        row['maximum_length'] = max(row['maximum_length'],len(value))
        if shape == 'relative_path_with_query_unreviewed':
            try:
                parsed = urllib.parse.urlsplit(value)
                pairs = urllib.parse.parse_qsl(parsed.query,keep_blank_values=True,max_num_fields=64,
                                              encoding='utf-8',errors='strict')
                row['nested_pairs'] += len(pairs)
                for nested_key,nested_value in pairs:
                    nested_families = set(self.prior_sensitivity(nested_key))
                    for name,pattern in EXTRA_SENSITIVE:
                        if pattern.search(nested_key):
                            nested_families.add(name)
                    row['nested_sensitive_family_counts'].update(nested_families)
                    # Neither nested name nor nested value is kept or output.
            except (ValueError,UnicodeError):
                row['nested_query_parse_failures'] += 1

    def result(self):
        records = []
        for label,row in sorted(self.groups.items()):
            item = {'fixed_label':label}
            for key,value in row.items():
                item[key] = dict(sorted(value.items())) if isinstance(value,Counter) else value
            records.append(item)
        return {'canonical_query_pairs':self.pairs,'groups':records,
            'unknown_key_distinct_count':len(self.unknown),'sensitive_key_distinct_count':len(self.sensitive),
            'sensitive_family_counts':dict(sorted(self.family_counts.items())),
            'unknown_or_sensitive_names_returned':False,'values_or_individual_value_hashes_returned':False,
            'categories_establish_public_content':False,'known_labels_are_transfer_allowance':False,
            'automatic_transfer_allowance':False}


def self_test():
    import json
    checks = 0
    def check(value):
        nonlocal checks
        require(value,'query_shape_self_test_failed'); checks += 1
    cases = (
        ('','empty','empty'),('12','integer','unsigned_integer'),('-2','integer','signed_integer'),
        ('01','integer','integer_with_leading_zero'),('yes','bool','boolean_word'),
        ('paid','other','fixed_public_enum_vocabulary'),('12.34','other','decimal_number'),
        ('2026-11-22','other','calendar_date'),('2026-02-30','other','date_shape_invalid_calendar'),
        ('2026-11-22T12:30:00Z','other','calendar_datetime'),('2026-11','other','year_month_shape'),
        ('12:30','other','time_of_day_shape'),('1,2,3','other','comma_separated_integer_shape'),
        ('/shop/items','relativeRoute','relative_path_without_query'),
        ('/shop/items?page=2','other','relative_path_with_query_unreviewed'),
        ('//host/path','other','short_ascii_text_shape_unreviewed'),
        ('https://example.invalid/','other','absolute_url_shape_unreviewed'),
        ('opaque-marker','other','lowercase_identifier_shape_unreviewed'),
        ('PrivateMarkerDoNotExport','other','mixed_case_identifier_shape_unreviewed'),
        ('Пример текста','other','short_cyrillic_text_shape_unreviewed'),
        ('a\x00b','other','other_unreviewed'),
    )
    for value,basic,expected in cases:
        check(value_shape(value,basic) == expected)
    check('email_shape' in features('x@example.invalid'))
    check('long_hex_shape' in features('a'*32))
    def sensitivity(value):
        return ('token',) if 'token' in urllib.parse.unquote(urllib.parse.unquote(value)) else ()
    facts = DetailedQueryFacts({'q','page'},sensitivity)
    facts.observe('q','PrivateMarkerDoNotExport',(),'other')
    facts.observe('amount','12.34',(),'other')
    facts.observe('UnlistedNameDoNotExport','PrivateMarkerDoNotExport',(),'other')
    facts.observe('access','PrivateMarkerDoNotExport',(),'other')
    facts.observe('token','PrivateMarkerDoNotExport',('token',),'other')
    facts.observe('return','/shop/x?token=PrivateMarkerDoNotExport',(),'other')
    report = facts.result()
    check(report['canonical_query_pairs'] == 6)
    check(report['unknown_key_distinct_count'] == 1 and report['sensitive_key_distinct_count'] == 2)
    check(report['sensitive_family_counts'] == {'access_material':1,'token':1})
    check(sum(row['nested_sensitive_family_counts'].get('token',0) for row in report['groups']) == 1)
    encoded = json.dumps(report,ensure_ascii=False)
    check(all(marker not in encoded for marker in ('UnlistedNameDoNotExport','PrivateMarkerDoNotExport',
                                                   '/shop/x?token=PrivateMarkerDoNotExport')))
    check(report == facts.result())
    stopped = False
    try:
        facts.observe('q','x'*4097,(),'other')
    except ValueError:
        stopped = True
    check(stopped)
    return checks
