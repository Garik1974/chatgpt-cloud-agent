"""Pure, conservative inspection/sanitation of already secret-checked export bytes.

No source/file/network access.  classify_media(path, raw) is read-only.
sanitize_media_bytes(path, raw) returns (bytes, changes, findings).
AVIF is never rewritten; an absent-container-metadata result is deliberately
narrower than proving absence of every possible information channel in pixels.
"""

import collections
import contextlib
import hashlib
import io
import logging
import re
import struct
import warnings
import xml.parsers.expat

VERSION = "stage1-media-extended/1"
MAX_XML = 16 * 1024 * 1024
MAX_BOXES = 20000
MAX_FINDINGS = 256
SVG_NS = "http://www.w3.org/2000/svg"
INKSCAPE_NS = "http://www.inkscape.org/namespaces/inkscape"
SODIPODI_NS = "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"
RIGHTS = re.compile(r"copyright|copyleft|licen[cs]e|spdx|attribution|all rights reserved|"
                   r"creative commons|\bcc[- ]by\b|авторск|лицензи|правообладател|©", re.I)


def _path(path):
    return re.sub(r"[\x00-\x1f\x7f]", "?", str(path).replace("\\", "/"))[:4096]


def _finding(path, rule, severity="review", count=1, **safe_fields):
    return dict(path=_path(path), rule=rule, severity=severity, count=count, **safe_fields)


def _bounded(findings):
    if len(findings) <= MAX_FINDINGS:
        return findings
    findings.sort(key=lambda f: {"block": 0, "review": 1, "info": 2}[f["severity"]])
    return findings[:MAX_FINDINGS - 1] + [_finding(findings[0]["path"], "media.findings_limit")]


def _result(path, kind, findings, **counters):
    findings = _bounded(findings)
    return {"path": _path(path), "format": kind,
            "clear_format_review": not any(f["severity"] in {"block", "review"} for f in findings),
            "findings": findings, **counters}


def _change(path, raw, cleaned, counts):
    if cleaned == raw:
        return []
    before, after = hashlib.sha256(raw).hexdigest(), hashlib.sha256(cleaned).hexdigest()
    return [{"path": _path(path), "rule": rule, "count": count,
             "sha256_before": before, "sha256_after": after,
             "bytes_before": len(raw), "bytes_after": len(cleaned)}
            for rule, count in sorted(counts.items()) if count]


def _boxes(raw, start, end):
    result = []
    while start < end:
        if start + 8 > end or len(result) >= MAX_BOXES:
            raise ValueError("box_header_or_count")
        size, kind = struct.unpack_from(">I4s", raw, start)
        header = 8
        if size == 1:
            if start + 16 > end:
                raise ValueError("box_large_header")
            size, header = struct.unpack_from(">Q", raw, start + 8)[0], 16
        elif size == 0:
            size = end - start
        if size < header or start + size > end:
            raise ValueError("box_bounds")
        result.append((kind, start, start + header, start + size))
        start += size
    return result


class _Cursor:
    def __init__(self, data, start=0, end=None):
        self.data, self.pos, self.end = data, start, len(data) if end is None else end

    def take(self, size):
        if size < 0 or self.pos + size > self.end:
            raise ValueError("field_bounds")
        result = self.data[self.pos:self.pos + size]
        self.pos += size
        return result

    def uint(self, size):
        if not 0 <= size <= 8:
            raise ValueError("integer_size")
        return int.from_bytes(self.take(size), "big")

    def cstring(self):
        end = self.data.find(b"\0", self.pos, self.end)
        if end < 0:
            raise ValueError("missing_cstring_end")
        result = self.data[self.pos:end]
        self.pos = end + 1
        return result

    def fullbox(self, versions, flags=None):
        version, actual_flags = self.uint(1), self.uint(3)
        if version not in versions or (flags is not None and actual_flags not in flags):
            raise ValueError("unsupported_fullbox")
        return version, actual_flags

    def done(self):
        if self.pos != self.end:
            raise ValueError("unparsed_fields")


def _leb128(data, pos, end):
    value = 0
    for shift in range(0, 56, 7):
        if pos >= end:
            raise ValueError("obu_leb128_bounds")
        byte = data[pos]
        pos += 1
        value |= (byte & 127) << shift
        if not byte & 128:
            if value > 0xFFFFFFFF:
                raise ValueError("obu_leb128_range")
            return value, pos
    raise ValueError("obu_leb128_length")


def _inspect_obus(data):
    pos, count, metadata = 0, 0, []
    while pos < len(data):
        count += 1
        if count > MAX_BOXES:
            raise ValueError("obu_count")
        header, pos = data[pos], pos + 1
        kind = (header >> 3) & 15
        if header & 0x81 or kind not in {1, 2, 3, 4, 5, 6, 7, 8, 15}:
            raise ValueError("obu_header")
        if header & 4:
            if pos >= len(data) or data[pos] & 7:
                raise ValueError("obu_extension")
            pos += 1
        if not header & 2:
            raise ValueError("obu_without_explicit_size")
        size, pos = _leb128(data, pos, len(data))
        end = pos + size
        if end > len(data):
            raise ValueError("obu_payload")
        if kind == 5:
            metadata_type, _ = _leb128(data, pos, end)
            metadata.append(metadata_type)
        pos = end
    return count, metadata


def classify_avif(path, raw):
    """Read every still-image item/extent/property; never modify AVIF offsets."""
    findings, counters = [], collections.Counter()

    def note(rule, severity="review", **fields):
        findings.append(_finding(path, "avif." + rule, severity, **fields))

    try:
        top = _boxes(raw, 0, len(raw))
        groups = collections.defaultdict(list)
        for box in top:
            groups[box[0]].append(box)
            if box[0] in {b"free", b"skip"}:
                if any(raw[box[2]:box[3]]):
                    note("nonempty_padding_box")
            elif box[0] not in {b"ftyp", b"meta", b"mdat"}:
                note("track_container_requires_review" if box[0] == b"moov" else "unparsed_top_level_box")
        if len(groups[b"ftyp"]) != 1 or len(groups[b"meta"]) != 1:
            raise ValueError("ftyp_meta_count")
        _, _, start, end = groups[b"ftyp"][0]
        if end - start < 8 or (end - start) % 4:
            raise ValueError("ftyp_size")
        brands = [raw[start:start + 4]] + [raw[n:n + 4] for n in range(start + 8, end, 4)]
        if b"avif" not in brands:
            raise ValueError("not_still_avif")
        if b"avis" in brands:
            note("sequence_brand_requires_review")
        _, _, start, end = groups[b"meta"][0]
        c = _Cursor(raw, start, end)
        c.fullbox({0}, {0})
        children = _boxes(raw, c.pos, end)
        meta = collections.defaultdict(list)
        for box in children:
            meta[box[0]].append(box)
            if box[0] not in {b"hdlr", b"pitm", b"iinf", b"iloc", b"iprp", b"iref", b"idat"}:
                note("unparsed_meta_box")
        for kind in (b"hdlr", b"pitm", b"iinf", b"iloc", b"iprp"):
            if len(meta[kind]) != 1:
                raise ValueError("required_meta_box")
        if any(len(meta[kind]) > 1 for kind in (b"iref", b"idat")):
            raise ValueError("duplicate_meta_box")
        _, _, start, end = meta[b"hdlr"][0]
        c = _Cursor(raw, start, end)
        c.fullbox({0}, {0})
        if c.uint(4) or c.take(4) != b"pict" or any(c.take(12)):
            raise ValueError("handler_type")
        if c.pos < c.end and c.take(c.end - c.pos).rstrip(b"\0"):
            note("handler_name_present")

        _, _, start, end = meta[b"iinf"][0]
        c = _Cursor(raw, start, end)
        version, _ = c.fullbox({0, 1}, {0})
        item_count = c.uint(2 if version == 0 else 4)
        entries = _boxes(raw, c.pos, end)
        if len(entries) != item_count or not entries:
            raise ValueError("item_count")
        items = {}
        for kind, _, start, end in entries:
            if kind != b"infe":
                raise ValueError("item_box")
            c = _Cursor(raw, start, end)
            version, _ = c.fullbox({2, 3}, {0, 1})
            item_id = c.uint(2 if version == 2 else 4)
            if c.uint(2):
                note("protected_item", item_id=item_id)
            item_type, item_name = c.take(4), c.cstring()
            if not item_id or item_id in items:
                raise ValueError("duplicate_item")
            if item_name not in {b"", b"Color", b"Alpha", b"Image"}:
                note("item_name_present", item_id=item_id)
            if item_type == b"Exif":
                note("metadata_item", item_id=item_id, metadata_type="Exif")
            elif item_type == b"mime":
                content_type = c.cstring()
                note("metadata_item", item_id=item_id,
                     metadata_type="XMP" if content_type == b"application/rdf+xml" else "MIME")
                if c.pos < c.end:
                    c.cstring()  # optional content encoding; never report its value
            elif item_type == b"uri ":
                c.cstring()
                note("metadata_item", item_id=item_id, metadata_type="URI")
            elif item_type not in {b"av01", b"grid"}:
                note("unsupported_item_type", item_id=item_id)
            c.done()
            items[item_id] = item_type
        counters["items"] = len(items)

        _, _, start, end = meta[b"pitm"][0]
        c = _Cursor(raw, start, end)
        version, _ = c.fullbox({0, 1}, {0})
        primary = c.uint(2 if version == 0 else 4)
        c.done()
        if primary not in items or items[primary] not in {b"av01", b"grid"}:
            raise ValueError("primary_item")

        _, _, start, end = meta[b"iloc"][0]
        c = _Cursor(raw, start, end)
        version, _ = c.fullbox({0, 1, 2}, {0})
        sizes, sizes2 = c.uint(1), c.uint(1)
        offset_size, length_size, base_size = sizes >> 4, sizes & 15, sizes2 >> 4
        index_size = sizes2 & 15 if version else 0
        if max(offset_size, length_size, base_size, index_size) > 8 or (version == 0 and sizes2 & 15):
            raise ValueError("iloc_sizes")
        location_count = c.uint(2 if version < 2 else 4)
        if location_count != len(items):
            raise ValueError("iloc_item_count")
        extents, used = {}, []
        for _ in range(location_count):
            item_id = c.uint(2 if version < 2 else 4)
            if item_id not in items or item_id in extents:
                raise ValueError("iloc_item_id")
            construction = c.uint(2) if version else 0
            if construction not in {0, 1}:
                raise ValueError("iloc_construction")
            if c.uint(2):
                raise ValueError("external_item_reference")
            base, count = c.uint(base_size), c.uint(2)
            if not 1 <= count <= MAX_BOXES:
                raise ValueError("extent_count")
            ranges = []
            for _ in range(count):
                if version and index_size and c.uint(index_size):
                    raise ValueError("extent_index")
                offset, length = c.uint(offset_size), c.uint(length_size)
                if not length:
                    raise ValueError("implicit_extent_length")
                if construction == 1:
                    if len(meta[b"idat"]) != 1:
                        raise ValueError("missing_idat")
                    offset += meta[b"idat"][0][2]
                    containers = meta[b"idat"]
                else:
                    containers = groups[b"mdat"]
                begin, finish = base + offset, base + offset + length
                if not any(a <= begin < finish <= b for _, _, a, b in containers):
                    raise ValueError("extent_outside_media")
                ranges.append((begin, finish))
                used.append((begin, finish))
            extents[item_id] = ranges
        c.done()
        counters["extents"] = len(used)
        for _, _, begin, finish in groups[b"mdat"] + meta[b"idat"]:
            pos = begin
            for a, b in sorted((a, b) for a, b in used if begin <= a < b <= finish):
                if a < pos:
                    raise ValueError("overlapping_extents")
                if a > pos and any(raw[pos:a]):
                    note("unreferenced_media_bytes")
                pos = b
            if pos < finish and any(raw[pos:finish]):
                note("unreferenced_media_bytes")

        _, _, start, end = meta[b"iprp"][0]
        property_boxes = _boxes(raw, start, end)
        containers = [b for b in property_boxes if b[0] == b"ipco"]
        associations = [b for b in property_boxes if b[0] == b"ipma"]
        if len(containers) != 1 or not associations or len(containers) + len(associations) != len(property_boxes):
            raise ValueError("property_containers")
        properties = _boxes(raw, containers[0][2], containers[0][3])
        used_properties = set()
        for _, _, start, end in associations:
            c = _Cursor(raw, start, end)
            version, flags = c.fullbox({0, 1}, {0, 1})
            entries = c.uint(4)
            if entries > MAX_BOXES:
                raise ValueError("association_count")
            for _ in range(entries):
                item_id = c.uint(2 if version == 0 else 4)
                if item_id not in items:
                    raise ValueError("association_item")
                for _ in range(c.uint(1)):
                    value = c.uint(2 if flags & 1 else 1)
                    index = value & (0x7FFF if flags & 1 else 0x7F)
                    if index > len(properties):
                        raise ValueError("property_index")
                    if index:
                        used_properties.add(index)
            c.done()
        if used_properties != set(range(1, len(properties) + 1)):
            note("unassociated_properties")
        config_obus = []
        for kind, _, start, end in properties:
            data = raw[start:end]
            if kind == b"av1C":
                if len(data) < 4 or data[0] != 0x81:
                    raise ValueError("av1_config")
                config_obus.append(data[4:])
            elif kind == b"ispe":
                if len(data) != 12 or any(data[:4]) or not int.from_bytes(data[4:8], "big") or not int.from_bytes(data[8:12], "big"):
                    raise ValueError("ispe")
            elif kind == b"pixi":
                if len(data) < 6 or any(data[:4]) or len(data) != data[4] + 5:
                    raise ValueError("pixi")
            elif kind == b"colr":
                if data[:4] == b"nclx" and len(data) == 11:
                    pass
                elif data[:4] in {b"prof", b"rICC"} and len(data) >= 132:
                    note("icc_rendering_profile_preserved", "info")
                else:
                    note("unparsed_color_property")
            elif kind == b"auxC":
                if data[:4] != b"\0" * 4 or data[4:] not in {
                    b"urn:mpeg:mpegB:cicp:systems:auxiliary:alpha\0",
                    b"urn:mpeg:hevc:2015:auxid:1\0"}:
                    note("unparsed_auxiliary_property")
            elif kind in {b"irot", b"imir", b"clap", b"pasp", b"clli", b"mdcv"}:
                size = {b"irot": 1, b"imir": 1, b"clap": 32, b"pasp": 8, b"clli": 4, b"mdcv": 24}[kind]
                if len(data) != size:
                    raise ValueError("rendering_property_size")
                if kind == b"irot" and data[0] > 3 or kind == b"imir" and data[0] > 1:
                    raise ValueError("rendering_property_value")
            else:
                note("unparsed_property")
        counters["properties"] = len(properties)

        for _, _, start, end in meta[b"iref"]:
            c = _Cursor(raw, start, end)
            version, _ = c.fullbox({0, 1}, {0})
            for kind, _, start, end in _boxes(raw, c.pos, end):
                r = _Cursor(raw, start, end)
                source = r.uint(2 if version == 0 else 4)
                targets = [r.uint(2 if version == 0 else 4) for _ in range(r.uint(2))]
                r.done()
                if source not in items or any(t not in items for t in targets):
                    raise ValueError("reference_item")
                if kind not in {b"dimg", b"auxl", b"prem", b"thmb"}:
                    note("unparsed_item_reference")

        obu_metadata = []
        for item_id, item_type in items.items():
            if item_type == b"av01":
                data = b"".join(raw[a:b] for a, b in extents[item_id])
                count, metadata = _inspect_obus(data)
                counters["obus"] += count
                for metadata_type in metadata:
                    note("metadata_obu", item_id=item_id, metadata_type=metadata_type)
                obu_metadata.extend(metadata)
            elif item_type == b"grid":
                data = b"".join(raw[a:b] for a, b in extents[item_id])
                if len(data) not in {8, 12} or data[0] != 0 or data[1] not in {0, 1} or len(data) != (12 if data[1] else 8):
                    raise ValueError("grid_payload")
        for data in config_obus:
            count, metadata = _inspect_obus(data)
            counters["obus"] += count
            for metadata_type in metadata:
                note("configuration_metadata_obu", metadata_type=metadata_type)
            obu_metadata.extend(metadata)
        if not any(f["severity"] == "review" for f in findings):
            note("container_descriptive_metadata_absent", "info")
            note("metadata_obu_absent", "info")
    except (ValueError, IndexError, struct.error, OverflowError, RecursionError):
        note("structure_not_fully_checked")
    return _result(path, "avif", findings, **counters)


def _split_name(name):
    return tuple(name.rsplit("}", 1)) if "}" in name else ("", name)


def _tag_end(raw, start):
    quote, pos = None, start
    while pos < len(raw):
        byte = raw[pos]
        if quote is not None:
            if byte == quote:
                quote = None
        elif byte in {34, 39}:
            quote = byte
        elif byte == 62:
            return pos + 1
        pos += 1
    raise ValueError("xml_tag_end")


def _svg_tree(raw):
    if len(raw) > MAX_XML or raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ValueError("xml_size_encoding")
    raw.decode("utf-8-sig")
    declaration = re.match(rb"\s*<\?xml\b[^?]*encoding\s*=\s*(['\"])([^'\"]+)\1", raw[:512], re.I)
    if declaration and declaration[2].lower() not in {b"utf-8", b"utf8", b"ascii", b"us-ascii"}:
        raise ValueError("xml_declared_encoding")
    parser = xml.parsers.expat.ParserCreate(namespace_separator="}")
    parser.SetParamEntityParsing(xml.parsers.expat.XML_PARAM_ENTITY_PARSING_NEVER)
    nodes, stack, comments, pending_ns = [], [], [], {}

    def prohibited(*args):
        raise ValueError("xml_external_or_dtd")

    def start_namespace(prefix, uri):
        pending_ns[prefix or ""] = uri or ""

    def start(name, attrs):
        if len(nodes) >= 100000 or len(stack) >= 256:
            raise ValueError("xml_complexity")
        begin = parser.CurrentByteIndex
        end = _tag_end(raw, begin)
        namespaces = dict(stack[-1]["ns"]) if stack else {}
        namespaces.update(pending_ns)
        pending_ns.clear()
        node = {"name": _split_name(name), "attrs": attrs, "start": begin,
                "open_end": end, "end": None, "ns": namespaces,
                "parent": stack[-1] if stack else None, "children": [], "has_text": False}
        if stack:
            stack[-1]["children"].append(node)
        nodes.append(node)
        stack.append(node)

    def end(name):
        node = stack.pop()
        node["end"] = node["open_end"] if raw[node["open_end"] - 2:node["open_end"]] == b"/>" else _tag_end(raw, parser.CurrentByteIndex)

    def comment(value):
        begin = parser.CurrentByteIndex
        finish = raw.find(b"-->", begin)
        if finish < 0:
            raise ValueError("xml_comment_end")
        comments.append((begin, finish + 3, value))

    parser.StartNamespaceDeclHandler = start_namespace
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CommentHandler = comment
    parser.CharacterDataHandler = lambda text: stack[-1].update(has_text=True) if stack and text.strip() else None
    parser.StartDoctypeDeclHandler = prohibited
    parser.EntityDeclHandler = prohibited
    parser.ExternalEntityRefHandler = prohibited
    parser.ProcessingInstructionHandler = lambda target, value: prohibited() if target.lower() != "xml" else None
    parser.Parse(raw, True)
    if not nodes or nodes[0]["name"] not in {(SVG_NS, "svg"), ("", "svg")}:
        raise ValueError("not_svg")
    return nodes, comments


RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
XMP_NS = "http://ns.adobe.com/xap/1.0/"
XMPMM_NS = "http://ns.adobe.com/xap/1.0/mm/"
TECHNICAL_XML = {
    XMP_NS: {"CreatorTool", "CreateDate", "ModifyDate", "MetadataDate"},
    XMPMM_NS: {"DocumentID", "InstanceID", "OriginalDocumentID", "History"},
    "http://ns.adobe.com/tiff/1.0/": {"Make", "Model", "Software", "DateTime"},
    "http://ns.adobe.com/exif/1.0/": {"DateTimeOriginal", "DateTimeDigitized", "BodySerialNumber", "CameraOwnerName"},
}
AUTHOR_XML = {"http://purl.org/dc/elements/1.1/", "http://purl.org/dc/terms/",
              "http://creativecommons.org/ns#", "http://creativecommons.org/ns",
              "http://ns.adobe.com/xap/1.0/rights/"}
EDITOR_ATTRS = {
    INKSCAPE_NS: {"version", "export-filename", "export-xdpi", "export-ydpi"},
    SODIPODI_NS: {"version", "docname"},
}
XML_ATTRIBUTE = re.compile(rb"(?P<space>\s+)(?P<name>[^\s/>=]+)\s*=\s*(?P<quote>['\"])(?P<value>.*?)(?P=quote)", re.S)
SVG_EDITOR_COMMENT = re.compile(
    r"(?:Created with Inkscape(?:\s+[0-9.]+)?\s*\(https?://(?:www\.)?inkscape\.org/?\)"
    r"|Generator:\s*Adobe Illustrator\s+(?:[0-9]+(?:\.[0-9]+)*|CS[0-9]*)\s*,\s*"
    r"SVG Export Plug-In\s*\.\s*SVG Version:\s*[0-9.]+\s+Build\s+[0-9]+\)?)", re.I)


def _attr_ranges(node, raw):
    for match in XML_ATTRIBUTE.finditer(raw[node["start"]:node["open_end"]]):
        qname = match["name"].decode("utf-8")
        if qname == "xmlns" or qname.startswith("xmlns:"):
            continue
        if ":" in qname:
            prefix, local = qname.split(":", 1)
            ns = node["ns"].get(prefix, "")
        else:
            ns, local = "", qname
        yield ns, local, node["start"] + match.start(), node["start"] + match.end(), qname


def _descendants(node):
    result, todo = [], [node]
    while todo:
        current = todo.pop()
        result.append(current)
        todo.extend(reversed(current["children"]))
    return result


def _technical_name(ns, local):
    return local in TECHNICAL_XML.get(ns, ()) or ns == "http://ns.adobe.com/exif/1.0/" and local.startswith("GPS")


def _subtree_referenced(node, raw, nodes):
    outside = raw[:node["start"]] + raw[node["end"]:]
    for descendant in _descendants(node):
        identifier = descendant["attrs"].get("id") or descendant["attrs"].get("http://www.w3.org/XML/1998/namespace}id")
        if identifier:
            encoded = identifier.encode("utf-8")
            if b"#" + encoded in outside:
                return True
            for other in nodes:
                if node["start"] <= other["start"] < node["end"]:
                    continue
                for key in ("aria-labelledby", "aria-describedby"):
                    if identifier in other["attrs"].get(key, "").split():
                        return True
                if any("#" + identifier in value for value in other["attrs"].values()):
                    return True  # Includes XML character references such as &#35;.
    return False


def _metadata_plan(path, node, raw, nodes):
    """Edit only known technical XML fields; preserve authorship/business RDF."""
    subtree = _descendants(node)
    if _subtree_referenced(node, raw, nodes):
        return [], [_finding(path, "svg.referenced_metadata_preserved")]
    technical, protected, unknown, edits = False, False, False, []
    for descendant in subtree:
        ns, local = descendant["name"]
        if descendant["has_text"]:
            owner, recognized_text = descendant, False
            while owner is not None and owner is not node:
                owner_ns, owner_local = owner["name"]
                recognized_text |= owner_ns in AUTHOR_XML or _technical_name(owner_ns, owner_local)
                owner = owner["parent"]
            if not recognized_text:
                unknown = True
        if descendant is node:
            pass
        elif _technical_name(ns, local):
            technical = True
            content = raw[descendant["start"]:descendant["end"]].decode("utf-8")
            if RIGHTS.search(content):
                protected = True
            else:
                edits.append((descendant["start"], descendant["end"], "metadata.svg_technical_element_removed"))
            continue
        elif ns in AUTHOR_XML or ns == "http://ns.adobe.com/tiff/1.0/" and local in {"Artist", "Copyright", "ImageDescription", "Orientation"}:
            protected = True
        elif ns == RDF_NS and local in {"RDF", "Description", "Bag", "Seq", "Alt", "li"}:
            pass
        elif ns == "adobe:ns:meta/" and local == "xmpmeta":
            pass
        else:
            parent = descendant["parent"]
            if not any(a <= descendant["start"] < b for a, b, _ in edits):
                unknown = True
        for attr_ns, attr_local, begin, end, _ in _attr_ranges(descendant, raw):
            if _technical_name(attr_ns, attr_local):
                technical = True
                if RIGHTS.search(raw[begin:end].decode("utf-8")):
                    protected = True
                else:
                    edits.append((begin, end, "metadata.svg_technical_attribute_removed"))
            elif attr_ns in AUTHOR_XML:
                protected = True
            elif attr_ns == RDF_NS and attr_local in {"about", "resource", "parseType"}:
                if descendant["attrs"].get(attr_ns + "}" + attr_local):
                    protected = True  # Business identifiers/links are not discarded.
            elif attr_ns == "http://www.w3.org/XML/1998/namespace" and attr_local == "lang":
                pass
            elif not attr_ns and attr_local == "id":
                pass
            else:
                unknown = True
    # Text outside recognized technical/authorship fields is business/unknown data.
    if RIGHTS.search(raw[node["start"]:node["end"]].decode("utf-8")):
        protected = True
    if not node["children"] and re.sub(rb"<[^>]*>", b"", raw[node["open_end"]:node["end"]]).strip():
        unknown = True
    if unknown:
        return [], [_finding(path, "svg.unknown_metadata_preserved")]
    if not protected:
        return [(node["start"], node["end"], "metadata.svg_unused_metadata_removed")], []
    return edits, [_finding(path, "svg.authorship_metadata_preserved", "info")]


def _svg_plan(path, raw):
    nodes, comments = _svg_tree(raw)
    findings, edits, metadata_count = [], [], 0
    style_data = b"\n".join(raw[n["start"]:n["end"]] for n in nodes if n["name"] in {(SVG_NS, "style"), ("", "style")})
    for node in nodes:
        ns, name = node["name"]
        if (ns in {SVG_NS, ""} and name in {"script", "foreignObject"}
                or any(_split_name(k)[1].lower().startswith("on") for k in node["attrs"])):
            findings.append(_finding(path, "svg.active_content_requires_review"))
        if ns in {SVG_NS, ""} and name != "a":
            for key, value in node["attrs"].items():
                if _split_name(key)[1] == "href" and value and not value.startswith("#"):
                    findings.append(_finding(path, "svg.linked_resource_requires_review"))
        if ns in {SVG_NS, ""} and name in {"style", "svg", "g", "path", "rect", "circle", "text"}:
            style = node["attrs"].get("style", "").encode() + (raw[node["open_end"]:node["end"]] if name == "style" else b"")
            if re.search(rb"@import\b|url\(\s*['\"]?\s*(?!#)[^\s)'\"]", style, re.I):
                findings.append(_finding(path, "svg.css_resource_requires_review"))
        if name == "metadata" and ns in {SVG_NS, ""}:
            metadata_count += 1
            changes, extra = _metadata_plan(path, node, raw, nodes)
            edits.extend(changes)
            findings.extend(extra)
        if ns == SODIPODI_NS and name == "namedview":
            if _subtree_referenced(node, raw, nodes) or RIGHTS.search(raw[node["start"]:node["end"]].decode("utf-8")):
                findings.append(_finding(path, "svg.editor_view_referenced_or_rights_preserved"))
            else:
                edits.append((node["start"], node["end"], "metadata.svg_editor_view_removed"))
        for attr_ns, attr_local, begin, end, qname in _attr_ranges(node, raw):
            if attr_ns in EDITOR_ATTRS:
                if attr_local in EDITOR_ATTRS[attr_ns] and qname.encode() not in style_data and qname.replace(":", "\\:").encode() not in style_data:
                    edits.append((begin, end, "metadata.svg_editor_attribute_removed"))
                elif not any(a <= begin < b for a, b, _ in edits):
                    findings.append(_finding(path, "svg.editor_attribute_preserved", "info"))
            elif attr_ns not in {"", "http://www.w3.org/XML/1998/namespace", "http://www.w3.org/1999/xlink"}:
                parent, inside_metadata = node, False
                while parent:
                    inside_metadata |= parent["name"] in {(SVG_NS, "metadata"), ("", "metadata")}
                    parent = parent["parent"]
                if not inside_metadata:
                    findings.append(_finding(path, "svg.foreign_attribute_requires_review"))
        if ns not in {SVG_NS, "", INKSCAPE_NS, SODIPODI_NS}:
            parent = node["parent"]
            inside_metadata = False
            while parent:
                inside_metadata |= parent["name"] in {(SVG_NS, "metadata"), ("", "metadata")}
                parent = parent["parent"]
            if not inside_metadata:
                findings.append(_finding(path, "svg.foreign_element_requires_review"))
    for begin, end, value in comments:
        if not value.strip() or SVG_EDITOR_COMMENT.fullmatch(value.strip()):
            edits.append((begin, end, "metadata.svg_editor_comment_removed"))
        elif RIGHTS.search(value):
            findings.append(_finding(path, "svg.rights_comment_preserved", "info"))
        else:
            findings.append(_finding(path, "svg.comment_requires_review"))
    if any(f["rule"] == "svg.active_content_requires_review" for f in findings):
        edits = []  # Scripts can observe apparently unused nodes or attributes.
    if edits and (b"\\" in style_data or re.search(rb":(?:nth-|first-|last-|only-|empty\b|has\s*\()|[+~]|\bmetadata\b|\bnamedview\b", style_data, re.I)):
        findings.append(_finding(path, "svg.css_structure_dependency_requires_review"))
        edits = []  # Deleting a never-rendered node can still change CSS selectors.
    if edits and any(n["name"][0] in {SVG_NS, ""} and n["name"][1] in {"animate", "animateMotion", "animateTransform", "set"} for n in nodes):
        findings.append(_finding(path, "svg.animation_dependency_requires_review"))
        edits = []
    if not metadata_count and not edits and not any(f["severity"] == "review" for f in findings):
        findings.append(_finding(path, "svg.no_removable_metadata_in_supported_subset", "info"))
    return edits, findings, nodes, metadata_count


def classify_svg(path, raw):
    try:
        edits, findings, nodes, metadata_count = _svg_plan(path, raw)
        if edits:
            findings.append(_finding(path, "svg.removable_metadata_present", count=len(edits)))
        return _result(path, "svg", findings, elements=len(nodes), metadata_elements=metadata_count)
    except (ValueError, UnicodeError, xml.parsers.expat.ExpatError):
        return _result(path, "svg", [_finding(path, "svg.structure_not_fully_checked")])


def sanitize_svg_bytes(path, raw):
    try:
        edits, findings, _, _ = _svg_plan(path, raw)
        selected, previous = [], -1
        for begin, end, rule in sorted(edits, key=lambda x: (x[0], -x[1])):
            if selected and end <= selected[-1][1]:
                continue
            if begin < previous:
                raise ValueError("overlapping_svg_edits")
            selected.append((begin, end, rule))
            previous = end
        cleaned, counts = raw, collections.Counter()
        for begin, end, rule in reversed(selected):
            cleaned = cleaned[:begin] + cleaned[end:]
            counts[rule] += 1
        if cleaned != raw:
            _svg_tree(cleaned)
        return cleaned, _change(path, raw, cleaned, counts), _bounded(findings)
    except (ValueError, UnicodeError, xml.parsers.expat.ExpatError):
        return raw, [], [_finding(path, "svg.structure_not_fully_checked")]


def _gif_blocks(raw, start):
    payload, pos = [], start
    while pos < len(raw):
        size, pos = raw[pos], pos + 1
        if not size:
            return pos, b"".join(payload)
        if pos + size > len(raw):
            raise ValueError("gif_subblock")
        payload.append(raw[pos:pos + size])
        pos += size
    raise ValueError("gif_subblock_terminator")


def _gif_plan(path, raw):
    if len(raw) < 14 or raw[:6] not in {b"GIF87a", b"GIF89a"}:
        raise ValueError("gif_header")
    if not int.from_bytes(raw[6:8], "little") or not int.from_bytes(raw[8:10], "little"):
        raise ValueError("gif_dimensions")
    pos = 13 + (3 * (2 << (raw[10] & 7)) if raw[10] & 128 else 0)
    edits, findings, frames, terminated = [], [], 0, False
    while pos < len(raw):
        start, kind = pos, raw[pos]
        pos += 1
        if kind == 0x3B:
            if pos != len(raw):
                raise ValueError("gif_trailing_data")
            terminated = True
            break
        if kind == 0x2C:
            if pos + 9 > len(raw):
                raise ValueError("gif_image_descriptor")
            packed = raw[pos + 8]
            pos += 9 + (3 * (2 << (packed & 7)) if packed & 128 else 0)
            if pos >= len(raw) or not 2 <= raw[pos] <= 8:
                raise ValueError("gif_lzw_size")
            pos, _ = _gif_blocks(raw, pos + 1)
            frames += 1
        elif kind == 0x21:
            if pos >= len(raw):
                raise ValueError("gif_extension")
            label, pos = raw[pos], pos + 1
            if label == 0xF9:
                if pos + 6 > len(raw) or raw[pos] != 4 or raw[pos + 5] != 0:
                    raise ValueError("gif_graphic_control")
                pos += 6
            elif label == 0xFF:
                if pos + 12 > len(raw) or raw[pos] != 11:
                    raise ValueError("gif_application_header")
                application, pos = raw[pos + 1:pos + 12], pos + 12
                pos, data = _gif_blocks(raw, pos)
                if application in {b"NETSCAPE2.0", b"ANIMEXTS1.0"} and len(data) == 3 and data[0] == 1:
                    pass  # Loop count is rendering behavior, never stripped.
                elif application == b"ICCRGBG1012":
                    findings.append(_finding(path, "gif.icc_profile_preserved", "info"))
                else:
                    findings.append(_finding(path, "gif.xmp_application_present" if application == b"XMP DataXMP" else "gif.unknown_application_present"))
            elif label == 0xFE:
                pos, data = _gif_blocks(raw, pos)
                text = data.decode("utf-8", errors="replace").strip()
                if re.fullmatch(r"(?:Created (?:with|by)|Software:)\s+(?:GIMP|Adobe Photoshop|ImageMagick|Pillow)(?:\s+[0-9.]+)?\.?", text, re.I):
                    edits.append((start, pos, "metadata.gif_technical_comment_removed"))
                elif RIGHTS.search(text):
                    findings.append(_finding(path, "gif.rights_comment_preserved", "info"))
                else:
                    findings.append(_finding(path, "gif.comment_requires_review"))
            elif label == 1:
                if pos + 13 > len(raw) or raw[pos] != 12:
                    raise ValueError("gif_plain_text_header")
                pos, _ = _gif_blocks(raw, pos + 13)
                findings.append(_finding(path, "gif.rendered_plain_text_preserved", "info"))
            else:
                pos, _ = _gif_blocks(raw, pos)
                findings.append(_finding(path, "gif.unknown_extension_present"))
        else:
            raise ValueError("gif_block_type")
    if not terminated or not frames:
        raise ValueError("gif_incomplete")
    if not findings and not edits:
        findings.append(_finding(path, "gif.descriptive_metadata_absent", "info"))
    return edits, findings, frames


def classify_gif(path, raw):
    try:
        edits, findings, frames = _gif_plan(path, raw)
        if edits:
            findings.append(_finding(path, "gif.removable_metadata_present", count=len(edits)))
        return _result(path, "gif", findings, frames=frames)
    except (ValueError, IndexError, OverflowError):
        return _result(path, "gif", [_finding(path, "gif.structure_not_fully_checked")])


def sanitize_gif_bytes(path, raw):
    try:
        edits, findings, _ = _gif_plan(path, raw)
        cleaned, counts = raw, collections.Counter()
        for begin, end, rule in reversed(edits):
            cleaned = cleaned[:begin] + cleaned[end:]
            counts[rule] += 1
        return cleaned, _change(path, raw, cleaned, counts), _bounded(findings)
    except (ValueError, IndexError, OverflowError):
        return raw, [], [_finding(path, "gif.structure_not_fully_checked")]


def classify_mp4(path, raw):
    """Inspect metadata boxes/timestamps; codec SEI and offsets remain untouched."""
    findings, counters = [], collections.Counter()
    containers = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"dinf", b"mvex", b"moof", b"traf", b"mfra"}
    try:
        todo = [(0, len(raw), 0)]
        while todo:
            begin, finish, depth = todo.pop()
            if depth > 32:
                raise ValueError("mp4_depth")
            for kind, _, start, end in _boxes(raw, begin, finish):
                counters["boxes"] += 1
                if counters["boxes"] > MAX_BOXES:
                    raise ValueError("mp4_box_count")
                if kind in containers:
                    todo.append((start, end, depth + 1))
                elif kind in {b"udta", b"meta", b"uuid", b"ilst", b"XMP_"} or kind[:1] == b"\xa9":
                    findings.append(_finding(path, "mp4.descriptive_metadata_box", box_type=kind.hex()))
                elif kind in {b"mvhd", b"tkhd", b"mdhd"}:
                    c = _Cursor(raw, start, end)
                    version, _ = c.fullbox({0, 1})
                    width = 8 if version else 4
                    if c.uint(width) or c.uint(width):
                        findings.append(_finding(path, "mp4.creation_or_modification_time_present", box_type=kind.decode("ascii")))
                elif kind in {b"sinf", b"senc", b"pssh"}:
                    findings.append(_finding(path, "mp4.protected_media_requires_review"))
                elif kind == b"mdat":
                    counters["media_data_bytes"] += end - start
        findings.append(_finding(path, "mp4.codec_metadata_not_checked"))
    except (ValueError, IndexError, struct.error, OverflowError):
        findings.append(_finding(path, "mp4.structure_not_fully_checked"))
    return _result(path, "mp4", findings, **counters)


@contextlib.contextmanager
def _quiet_pdf_parser():
    # Parser diagnostics can include object content. Never forward them to logs.
    logger = logging.getLogger("pypdf")
    previous = logger.disabled
    previous_global = logging.root.manager.disable
    logger.disabled = True
    logging.disable(max(previous_global, logging.CRITICAL))
    try:
        with warnings.catch_warnings(record=True), contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            yield
    finally:
        logger.disabled = previous
        logging.disable(previous_global)


def _pdf_objects(reader):
    from pypdf.generic import IndirectObject
    identifiers = {(number, generation) for generation, mapping in reader.xref.items()
                   if generation != 65535 for number in mapping if number}
    identifiers.update((number, 0) for number in reader.xref_objStm)
    if len(identifiers) > 100000:
        raise ValueError("pdf_object_limit")
    return [reader.get_object(IndirectObject(number, generation, reader))
            for number, generation in sorted(identifiers)]


def _pdf_inspect(path, reader):
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, StreamObject
    findings, counts, seen, streams = [], collections.Counter(), set(), collections.Counter()
    stream_objects = []
    objects = _pdf_objects(reader)
    todo = list(objects)
    while todo:
        obj = todo.pop()
        if isinstance(obj, IndirectObject):
            obj = obj.get_object()
        if not isinstance(obj, (DictionaryObject, ArrayObject)) or id(obj) in seen:
            continue
        seen.add(id(obj))
        if len(seen) > 200000:
            raise ValueError("pdf_graph_limit")
        if isinstance(obj, ArrayObject):
            todo.extend(obj)
            continue
        if obj.get("/Type") == "/Sig" or obj.get("/FT") == "/Sig" or "/ByteRange" in obj:
            counts["signature_objects"] += 1
        if obj.get("/S") == "/JavaScript" or "/JS" in obj:
            counts["javascript_actions"] += 1
        if obj.get("/S") == "/Launch":
            counts["launch_actions"] += 1
        if "/EmbeddedFiles" in obj or "/EF" in obj or obj.get("/Type") == "/EmbeddedFile":
            counts["embedded_file_structures"] += 1
        if obj.get("/Type") == "/Metadata" or "/Metadata" in obj:
            counts["xmp_structures"] += 1
        if "/AA" in obj:
            counts["additional_actions"] += 1
        if "/Perms" in obj:
            counts["permission_signatures"] += 1
        if "/OpenAction" in obj:
            action = obj["/OpenAction"]
            if isinstance(action, DictionaryObject) and action.get("/S") in {"/URI", "/SubmitForm", "/ImportData", "/GoToR"}:
                counts["automatic_external_actions"] += 1
        if isinstance(obj, StreamObject):
            stream_objects.append(obj)
        todo.extend(obj.values())
    for key, rule in {"signature_objects": "pdf.signed_or_signature_field_preserved",
                      "permission_signatures": "pdf.permission_signature_preserved",
                      "javascript_actions": "pdf.javascript_requires_review",
                      "launch_actions": "pdf.launch_action_requires_review",
                      "embedded_file_structures": "pdf.embedded_files_require_separate_review",
                      "xmp_structures": "pdf.xmp_requires_review",
                      "additional_actions": "pdf.additional_actions_require_review"}.items():
        if counts[key]:
            findings.append(_finding(path, rule, count=counts[key]))
    if counts["automatic_external_actions"]:
        findings.append(_finding(path, "pdf.automatic_external_action_requires_review", count=counts["automatic_external_actions"]))
    if reader.trailer.get("/Prev") is not None:
        findings.append(_finding(path, "pdf.incremental_history_requires_review"))
    if reader.trailer.get("/ID") is not None:
        findings.append(_finding(path, "pdf.document_identifiers_preserved", "info"))
    if not any(f["severity"] == "review" for f in findings):
        # Only ordinary, unheld documents reach this invariant. Embedded files,
        # signed content and XMP are never decoded or hashed for this purpose.
        for obj in stream_objects:
            encoded = obj._data
            streams[(len(encoded), hashlib.sha256(encoded).digest())] += 1
    return findings, counts, streams


def sanitize_pdf_bytes(path, raw, *, drop_author=False):
    """Optional LOCAL pypdf pass. No JS/Launch/attachments/signatures are removed.

    Known producer/tool/date fields are stripped only from unsigned, unencrypted,
    otherwise simple documents without XMP or active/embedded content. Author is
    preserved unless the caller makes an explicit separate drop_author choice.
    Encoded content/font/image streams must remain byte-identical after rewriting.
    """
    if not isinstance(raw, bytes):
        raise TypeError("raw_must_be_bytes")
    if len(raw) > 64 * 1024 * 1024:
        return raw, [], [_finding(path, "pdf.local_parser_size_limit")]
    try:
        from pypdf import PdfReader, PdfWriter
        from pypdf.generic import TextStringObject
    except ImportError:
        return raw, [], [_finding(path, "pdf.optional_pypdf_unavailable")]
    try:
        with _quiet_pdf_parser():
            reader = PdfReader(io.BytesIO(raw), strict=True)
            if reader.is_encrypted:
                return raw, [], [_finding(path, "pdf.encrypted_document_preserved")]
            findings, _, streams = _pdf_inspect(path, reader)
            if any(f["severity"] == "review" for f in findings):
                return raw, [], _bounded(findings)
            metadata = reader.metadata
            if metadata is None:
                return raw, [], findings + [_finding(path, "pdf.document_info_absent", "info")]
            # Preserve typed/custom dictionaries by holding them instead of
            # coercing a Name/array/byte-string value into business text.
            if any(not (type(value) is str or isinstance(value, TextStringObject)) for value in metadata.values()):
                return raw, [], findings + [_finding(path, "pdf.nontext_info_preserved")]
            drop = {"/Producer", "/Creator", "/CreationDate", "/ModDate"}
            if drop_author:
                drop.add("/Author")
            removed = [key for key in drop if key in metadata]
            if not removed:
                return raw, [], findings + [_finding(path, "pdf.authorship_business_info_preserved", "info")]
            writer = PdfWriter(clone_from=reader)
            writer.metadata = {str(key): str(value) for key, value in metadata.items() if key not in drop}
            output = io.BytesIO()
            writer.write(output)
            cleaned = output.getvalue()
            checked = PdfReader(io.BytesIO(cleaned), strict=True)
            after_findings, _, after_streams = _pdf_inspect(path, checked)
            if (len(checked.pages) != len(reader.pages) or after_streams != streams
                    or any(f["severity"] == "review" for f in after_findings)):
                raise ValueError("pdf_content_invariant")
            if any(key in (checked.metadata or {}) for key in removed):
                raise ValueError("pdf_info_not_removed")
            counts = collections.Counter({"metadata.pdf_technical_info_removed": len(removed)})
            if "/Author" in removed:
                counts["metadata.pdf_author_removed_explicitly"] = 1
                counts["metadata.pdf_technical_info_removed"] -= 1
            return cleaned, _change(path, raw, cleaned, counts), _bounded(findings + [_finding(path, "pdf.authorship_business_info_preserved", "info")])
    except Exception:
        # Do not propagate parser exception messages containing object values.
        return raw, [], [_finding(path, "pdf.structure_not_fully_checked")]


def classify_media(path, raw):
    if not isinstance(raw, bytes):
        raise TypeError("raw_must_be_bytes")
    extension = _path(path).lower().rsplit(".", 1)[-1]
    if extension in {"avif", "avifs"} or raw[4:8] == b"ftyp" and (b"avif" in raw[8:128] or b"avis" in raw[8:128]):
        return classify_avif(path, raw)
    if extension == "svg" or re.match(rb"\s*(?:<\?xml\b[^>]*>\s*)?<svg\b", raw[:4096], re.I):
        return classify_svg(path, raw)
    if raw.startswith((b"GIF87a", b"GIF89a")) or extension == "gif":
        return classify_gif(path, raw)
    if raw[4:8] == b"ftyp" or extension in {"mp4", "m4v"}:
        return classify_mp4(path, raw)
    kind = "pdf" if raw.startswith(b"%PDF-") or extension == "pdf" else "unknown"
    return _result(path, kind, [_finding(path, "metadata.format_review", format=kind)])


def sanitize_media_bytes(path, raw):
    report = classify_media(path, raw)
    if report["format"] == "svg":
        return sanitize_svg_bytes(path, raw)
    if report["format"] == "gif":
        return sanitize_gif_bytes(path, raw)
    return raw, [], report["findings"]
