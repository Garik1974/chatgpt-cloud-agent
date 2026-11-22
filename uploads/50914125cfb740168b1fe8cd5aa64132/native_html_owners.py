"""Verbatim passive HTML ownership utility extracted from previously reviewed helper. No I/O."""
import re
import html
from html.parser import HTMLParser

def require(ok, code):
    if not ok:
        raise ValueError(code)

HTML_TAGS = frozenset('html head body title meta link script style form input button select option textarea iframe img video audio source div span a p h1 h2 h3 h4 label table tr td th ul ol li section header footer main nav template noscript svg path canvas code pre details summary'.split())

HTML_ATTRIBUTES = frozenset(('src', 'srcset', 'href', 'action', 'formaction', 'type',
    'name', 'id', 'class', 'value', 'placeholder', 'autocomplete', 'title', 'alt',
    'style', 'rel', 'charset', 'content', 'http-equiv', 'method', 'target', 'role'))

FIXED_LITERAL_ROLES = {'password': 'password_type_word', 'text': 'text_type_word',
    'current-password': 'current_password_autocomplete_word', 'new-password': 'new_password_autocomplete_word',
    'username': 'username_autocomplete_word', 'email': 'email_type_word',
    'on': 'enabled_word', 'off': 'disabled_word', 'true': 'boolean_true_word',
    'false': 'boolean_false_word', 'null': 'null_word', 'auto': 'automatic_word',
    'none': 'none_word', 'block': 'display_block_word', 'hidden': 'hidden_type_word',
    'application/json': 'json_mime_type', 'text/javascript': 'javascript_mime_type'}

MAX_HTML_REGIONS = 20000

def fixed_literal_facts(value):
    facts = {'format_placeholder_shape': bool(re.search(r'%(?:[0-9]+\$)?[sdif]|\{\{[^{}]{0,80}\}\}', value)),
             'template_interpolation_marker_present': '${' in value,
             'markup_element_shape': bool(re.search(r'<\s*/?\s*(?:div|span|input|button|a|p|form|label|select|option|svg|path)\b', value, re.I)),
             'literal_values_output': False}
    if value in FIXED_LITERAL_ROLES:
        facts['fixed_literal_role'] = FIXED_LITERAL_ROLES[value]
    return facts

class HtmlOwners(HTMLParser):
    def __init__(self, text, core, v3, roles):
        super().__init__(convert_charrefs=False)
        self.text, self.core, self.v3, self.roles = text, core, v3, roles
        self.starts = [0] + [m.end() for m in re.finditer('\n', text)]
        self.regions, self.active, self.errors = [], None, []

    def absolute_offset(self):
        line, column = self.getpos()
        return self.starts[line - 1] + column

    def add(self, kind, start, end, **metadata):
        require(len(self.regions) < MAX_HTML_REGIONS and 0 <= start <= end <= len(self.text), 'html_region_budget_or_bounds')
        item = {'region_id': len(self.regions) + 1, 'owner_kind': kind,
                'char_start': start, 'char_end': end, **metadata}
        self.regions.append(item)
        return item

    def attrs(self, raw, base, tag, tag_id):
        cursor = re.match(r'<\s*[^\s/>]+', raw)
        if cursor is None:
            self.errors.append('unrecognized_start_tag_prefix')
            return
        i = cursor.end()
        while i < len(raw):
            while i < len(raw) and raw[i].isspace():
                i += 1
            if i >= len(raw) or raw[i] in '/>':
                break
            name_start = i
            while i < len(raw) and not raw[i].isspace() and raw[i] not in '=/>':
                i += 1
            if i == name_start:
                self.errors.append('attribute_lexing_stalled')
                break
            name_end = i
            name = raw[name_start:i].lower()
            while i < len(raw) and raw[i].isspace():
                i += 1
            value_start = value_end = None
            quote = 'none'
            if i < len(raw) and raw[i] == '=':
                i += 1
                while i < len(raw) and raw[i].isspace():
                    i += 1
                if i < len(raw) and raw[i] in ('"', "'"):
                    closing = raw[i]
                    quote = 'double' if closing == '"' else 'single'
                    i += 1
                    value_start = i
                    while i < len(raw) and raw[i] != closing:
                        i += 1
                    value_end = i
                    if i == len(raw):
                        self.errors.append('attribute_quote_unclosed')
                    else:
                        i += 1
                else:
                    value_start = i
                    while i < len(raw) and not raw[i].isspace() and raw[i] != '>':
                        i += 1
                    value_end = i
            category = ('event_handler' if name.startswith('on') else
                        'framework_event_attribute' if name.startswith('@') else
                        'framework_binding_attribute' if name.startswith(':') else
                        'data_attribute' if name.startswith('data-') else
                        'aria_attribute' if name.startswith('aria-') else
                        'public_attribute' if name in HTML_ATTRIBUTES else 'other_attribute')
            record = self.add('attribute', base + name_start, base + i,
                tag_class=tag if tag in HTML_TAGS else 'other_tag', tag_region_id=tag_id,
                attribute_class=category, public_attribute_name=name if name in HTML_ATTRIBUTES else None,
                name_start_char=base + name_start, name_end_char=base + name_end,
                value_start_char=None if value_start is None else base + value_start,
                value_end_char=None if value_end is None else base + value_end,
                value_present=value_start is not None, quote_class=quote,
                raw_attribute_name_output=False, raw_value_output=False)
            if value_start is not None:
                value = raw[value_start:value_end]
                decoded = html.unescape(value)
                record['raw_value_chars'] = len(value)
                record['entity_decoding_changed_chars'] = decoded != value
                record['decoded_value_metadata'] = self.roles['literal_roles'](decoded, self.core, self.v3)
                record['decoded_value_fixed_facts'] = fixed_literal_facts(decoded)

    def handle_starttag(self, tag, attrs):
        start, raw = self.absolute_offset(), self.get_starttag_text()
        require(isinstance(raw, str), 'html_start_tag_source_missing')
        record = self.add('start_tag', start, start + len(raw), tag_class=tag if tag in HTML_TAGS else 'other_tag')
        self.attrs(raw, start, tag, record['region_id'])
        if tag in {'script', 'style'}:
            require(self.active is None, 'html_nested_raw_text_not_supported')
            self.active = self.add(tag + '_body', start + len(raw), len(self.text),
                                   closed=False, raw_text=True, tag_region_id=record['region_id'])

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in {'script', 'style'} and self.active is not None:
            self.active['char_end'] = self.active['char_start']
            self.active['closed'] = True
            self.active = None

    def handle_endtag(self, tag):
        start = self.absolute_offset()
        end = self.text.find('>', start)
        require(end >= start, 'html_end_tag_unclosed')
        self.add('end_tag', start, end + 1, tag_class=tag if tag in HTML_TAGS else 'other_tag')
        if self.active is not None and self.active['owner_kind'] == tag + '_body':
            self.active['char_end'], self.active['closed'] = start, True
            self.active = None

    def handle_data(self, data):
        if self.active is None and data:
            start = self.absolute_offset()
            self.add('text', start, start + len(data), shape=self.core['value_shape'](data, self.v3))

    def handle_comment(self, data):
        start = self.absolute_offset()
        end = self.text.find('-->', start + 4)
        if end < start:
            self.errors.append('html_comment_end_unresolved')
            end = len(self.text)
        else:
            end += 3
        self.add('html_comment', start, end, content_chars=len(data), comment_text_output=False)

    def handle_decl(self, decl):
        start = self.absolute_offset()
        end = self.text.find('>', start)
        if end >= start:
            self.add('declaration', start, end + 1)

    def owner(self, offset):
        matches = [r for r in self.regions if r['char_start'] <= offset < r['char_end']]
        return min(matches, key=lambda r: (r['char_end'] - r['char_start'], r['region_id'])) if matches else None
