"""Bounded passive MP4/AVC metadata inspection, with no payload serialization.

This is a diagnostic parser, never an export gate or sanitizer. Unsupported
boxes/codecs/metadata remain incomplete. Compressed picture/sound contents are
not decoded, rendered, extracted or altered. Every reported string is a fixed
class label; unknown source FourCCs, names, UUIDs and tag values are not returned.
"""
from collections import Counter
import math
import re


MAX_BOXES = 4096
MAX_SAMPLES = 200000
MAX_NALS = 400000
MAX_METADATA_RECORDS = 4096
CONTAINERS = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"dinf", b"udta"}
KNOWN_BOXES = CONTAINERS | {b"ftyp", b"free", b"skip", b"mdat", b"meta", b"ilst", b"data", b"\xa9too",
    b"mvhd", b"tkhd", b"mdhd", b"hdlr", b"vmhd", b"smhd", b"nmhd", b"dref", b"url ", b"urn ",
    b"stsd", b"stts", b"ctts", b"stsc", b"stsz", b"stz2", b"stco", b"co64", b"stss", b"sdtp", b"elst",
    b"avc1", b"avc3", b"avcC", b"pasp", b"btrt", b"colr", b"clap", b"hvc1", b"hev1", b"hvcC",
    b"mp4a", b"esds", b"fiel", b"uuid", b"XMP_", b"sinf", b"senc", b"pssh", b"moof", b"mvex", b"mfra"}
BRANDS = {b"isom", b"iso2", b"iso3", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V ", b"qt  "}
HANDLERS = {b"vide": "video", b"soun": "audio", b"mdir": "metadata_directory", b"meta": "metadata",
            b"text": "text", b"sbtl": "subtitle", b"subt": "subtitle", b"clcp": "caption", b"tmcd": "timecode"}
ENCODER_RE = re.compile(rb"(?:Lavf[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}|Lavc[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3} libx264|libx264)\Z")
X264_UUID = bytes.fromhex("dc45e9bde6d948b7962cd820d923eeef")
X264_HEAD = re.compile(rb"x264 - core [0-9]{1,3}(?: r[0-9]{1,6}[M]? [0-9a-f]{7,40})? - H\.264/MPEG-4 AVC codec - Copy(?:left|right) 2003-20[0-9]{2} - http://www\.videolan\.org/x264\.html - options: ")
X264_NUMERIC = frozenset("cabac ref deblock subme psy psy_rd mixed_ref me_range chroma_me trellis 8x8dct cqm deadzone fast_pskip chroma_qp_offset threads lookahead_threads sliced_threads slices slices_max slice_max_size slice_max_mbs slice_min_mbs nr decimate interlaced bluray_compat constrained_intra bframes b_pyramid b_adapt b_bias direct weightb open_gop weightp keyint keyint_min scenecut intra_refresh rc_lookahead mbtree crf bitrate ratetol qcomp qpmin qpmax qpstep vbv_maxrate vbv_bufsize crf_max ip_ratio pb_ratio aq filler stitchable nal_hrd_param qp qblur cplxblur zones_count chroma_loc fps timebase crop_rect noise_reduction frame_packing fake_interlaced".split())
X264_ENUMS = {"me": {b"dia", b"hex", b"umh", b"esa", b"tesa"}, "rc": {b"crf", b"cqp", b"abr", b"2pass"},
               "nal_hrd": {b"none", b"vbr", b"cbr"}, "interlaced": {b"0", b"1", b"tff", b"bff"}}
SEI_NAMES = {0: "buffering_period", 1: "picture_timing", 2: "pan_scan", 3: "filler", 4: "registered_user_data",
             5: "unregistered_user_data", 6: "recovery_point", 45: "frame_packing", 47: "display_orientation",
             137: "hdr_mastering_display", 144: "hdr_content_light", 147: "alternative_transfer"}


def require(condition, code):
    if not condition:
        raise ValueError(code)


def uint(raw, start, width):
    require(0 <= start and start + width <= len(raw), "field_out_of_bounds")
    return int.from_bytes(raw[start:start + width], "big")


def box_label(kind):
    if kind == b"\xa9too":
        return "encoder_tag"
    return kind.decode("ascii").strip() if kind in KNOWN_BOXES else "unknown_box"


class Bits:
    def __init__(self, raw):
        self.raw, self.pos = raw, 0

    def take(self, count):
        require(0 <= count <= 64 and self.pos + count <= 8 * len(self.raw), "bit_field_out_of_bounds")
        result = 0
        for _ in range(count):
            result = (result << 1) | ((self.raw[self.pos // 8] >> (7 - self.pos % 8)) & 1)
            self.pos += 1
        return result

    def ue(self, maximum=2**24):
        zeros = 0
        while self.take(1) == 0:
            zeros += 1
            require(zeros <= 31, "golomb_prefix_too_long")
        value = (1 << zeros) - 1 + self.take(zeros)
        require(value <= maximum, "golomb_value_out_of_bounds")
        return value

    def se(self, maximum=2**24):
        value = self.ue(maximum * 2)
        return (value + 1) // 2 if value & 1 else -(value // 2)

    def remaining(self):
        return 8 * len(self.raw) - self.pos

    def trailing(self):
        require(1 <= self.remaining() <= 8 and self.take(1) == 1, "invalid_rbsp_trailing_bits")
        require(self.take(self.remaining()) == 0, "nonzero_rbsp_padding")

    def payload_end(self):
        if self.remaining():
            self.trailing()

    def more(self):
        if self.remaining() > 8:
            return True
        pos = self.pos
        value = self.take(self.remaining())
        self.pos = pos
        return value != (1 << (self.remaining() - 1))


def unescape_rbsp(raw):
    output, zeros, i = bytearray(), 0, 0
    while i < len(raw):
        value = raw[i]
        if zeros >= 2:
            if value == 3:
                require(i + 1 < len(raw) and raw[i + 1] <= 3, "invalid_emulation_prevention")
                zeros = 0
                i += 1
                continue
            require(value > 2, "missing_emulation_prevention")
        output.append(value)
        zeros = zeros + 1 if value == 0 else 0
        i += 1
    return bytes(output)


def scaling_list(bits, length):
    last, next_scale = 8, 8
    for _ in range(length):
        if next_scale:
            next_scale = (last + bits.se(255) + 256) % 256
        last = next_scale or last


def hrd(bits):
    count = bits.ue(31) + 1
    bits.take(8)
    for _ in range(count):
        bits.ue(2**31 - 1)
        bits.ue(2**31 - 1)
        bits.take(1)
    return {"count": count, "initial_length": bits.take(5) + 1,
            "removal_length": bits.take(5) + 1, "output_length": bits.take(5) + 1,
            "time_offset_length": bits.take(5)}


def parse_sps(nal):
    bits = Bits(unescape_rbsp(nal[1:]))
    profile, constraints, level, sps_id = bits.take(8), bits.take(8), bits.take(8), bits.ue(31)
    require(constraints & 3 == 0, "sps_reserved_bits")
    chroma, separate, bit_luma, bit_chroma = 1, 0, 8, 8
    if profile in {100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135}:
        chroma = bits.ue(3)
        if chroma == 3:
            separate = bits.take(1)
        bit_luma, bit_chroma = bits.ue(6) + 8, bits.ue(6) + 8
        bits.take(1)
        if bits.take(1):
            for i in range(8 if chroma != 3 else 12):
                if bits.take(1):
                    scaling_list(bits, 16 if i < 6 else 64)
    else:
        require(profile in {66, 77, 88}, "unsupported_avc_profile")
    bits.ue(12)
    poc = bits.ue(2)
    if poc == 0:
        bits.ue(12)
    elif poc == 1:
        bits.take(1)
        bits.se()
        bits.se()
        for _ in range(bits.ue(255)):
            bits.se()
    bits.ue(16)
    bits.take(1)
    width, height = (bits.ue(65535) + 1) * 16, (bits.ue(65535) + 1) * 16
    frame = bits.take(1)
    height *= 2 - frame
    if not frame:
        bits.take(1)
    bits.take(1)
    crop = [bits.ue(65535) for _ in range(4)] if bits.take(1) else [0] * 4
    chroma_array = 0 if separate else chroma
    sub_x = 2 if chroma_array in {1, 2} else 1
    sub_y = 2 if chroma_array == 1 else 1
    crop_x = 1 if chroma_array == 0 else sub_x
    crop_y = (2 - frame) * (1 if chroma_array == 0 else sub_y)
    width -= crop_x * (crop[0] + crop[1])
    height -= crop_y * (crop[2] + crop[3])
    require(0 < width <= 1048576 and 0 < height <= 1048576, "sps_dimensions_invalid")
    result = {"id": sps_id, "profile": profile, "level": level, "chroma": chroma,
              "luma_bit_depth": bit_luma, "chroma_bit_depth": bit_chroma, "width": width, "height": height,
              "nal_hrd": None, "vcl_hrd": None, "pic_struct": False, "colour_description_present": False,
              "timing_present": False}
    if bits.take(1):
        if bits.take(1):
            aspect = bits.take(8)
            if aspect == 255:
                require(bits.take(16) > 0 and bits.take(16) > 0, "sps_aspect_ratio_invalid")
            else:
                require(aspect <= 16, "sps_aspect_ratio_reserved")
        if bits.take(1):
            bits.take(1)
        if bits.take(1):
            require(bits.take(3) <= 5, "sps_video_format_reserved")
            bits.take(1)
            if bits.take(1):
                bits.take(24)
                result["colour_description_present"] = True
        if bits.take(1):
            bits.ue(5)
            bits.ue(5)
        if bits.take(1):
            require(bits.take(32) > 0 and bits.take(32) > 0, "sps_timing_invalid")
            bits.take(1)
            result["timing_present"] = True
        if bits.take(1):
            result["nal_hrd"] = hrd(bits)
        if bits.take(1):
            result["vcl_hrd"] = hrd(bits)
        if result["nal_hrd"] or result["vcl_hrd"]:
            bits.take(1)
        result["pic_struct"] = bool(bits.take(1))
        if bits.take(1):
            bits.take(1)
            for _ in range(6):
                bits.ue(65535)
    bits.trailing()
    return result


def parse_pps(nal, sps):
    bits = Bits(unescape_rbsp(nal[1:]))
    pps_id, sps_id = bits.ue(255), bits.ue(31)
    require(sps_id in sps, "pps_sps_reference_unresolved")
    bits.take(2)
    groups = bits.ue(7) + 1
    if groups > 1:
        mode = bits.ue(6)
        if mode == 0:
            for _ in range(groups):
                bits.ue(MAX_SAMPLES)
        elif mode == 2:
            for _ in range(groups - 1):
                bits.ue(MAX_SAMPLES)
                bits.ue(MAX_SAMPLES)
        elif mode in {3, 4, 5}:
            bits.take(1)
            bits.ue(MAX_SAMPLES)
        elif mode == 6:
            for _ in range(bits.ue(MAX_SAMPLES) + 1):
                require(bits.take(math.ceil(math.log2(groups))) < groups, "pps_slice_group_invalid")
    bits.ue(31)
    bits.ue(31)
    bits.take(1)
    bits.take(2)
    for _ in range(3):
        bits.se(87)
    bits.take(3)
    if bits.more():
        transform = bits.take(1)
        if bits.take(1):
            for i in range(6 + (2 if sps[sps_id]["chroma"] != 3 else 6) * transform):
                if bits.take(1):
                    scaling_list(bits, 16 if i < 6 else 64)
        bits.se(87)
    bits.trailing()
    return {"id": pps_id, "sps_id": sps_id}


def x264_class(payload):
    if not payload.startswith(X264_UUID) or not payload.endswith(b"\0") or b"\0" in payload[16:-1]:
        return None
    text = payload[16:-1]
    match = X264_HEAD.match(text)
    if match is None:
        return None
    seen = set()
    for part in text[match.end():].split(b" "):
        if part.count(b"=") != 1:
            return None
        key_raw, value = part.split(b"=")
        try:
            key = key_raw.decode("ascii")
        except UnicodeError:
            return None
        if key in seen or len(value) > 64:
            return None
        seen.add(key)
        if key in X264_ENUMS and value in X264_ENUMS[key]:
            continue
        if key == "analyse" and re.fullmatch(rb"0x[0-9a-f]{1,4}:0x[0-9a-f]{1,4}", value):
            continue
        if key in X264_NUMERIC and re.fullmatch(rb"-?[0-9]{1,10}(?:\.[0-9]{1,6})?(?:[:,/]-?[0-9]{1,10}(?:\.[0-9]{1,6})?){0,3}", value):
            continue
        return None
    if len(seen) < 15 or not {"cabac", "ref", "deblock", "analyse", "me", "subme", "threads", "keyint", "rc"} <= seen:
        return None
    return {"encoder_class": "x264_standard_version_and_numeric_options", "option_count": len(seen),
            "entire_user_data_matches_restricted_grammar": True}


class Inspector:
    def __init__(self, raw, metadata_scanner=None):
        require(0 < len(raw) <= 1024 * 1024, "media_size_outside_exact_review_budget")
        self.raw, self.metadata_scanner = raw, metadata_scanner
        self.boxes, self.metadata, self.issues, self.tracks, self.mdats = [], [], [], [], []
        self.counts, self.sei_counts, self.nal_counts = Counter(), Counter(), Counter()
        self.descriptive_technical = True
        self.creative = set()
        self.sei_bytes, self.sample_bytes, self.sample_count = 0, 0, 0
        self.all_extents = []
        self.sps, self.pps = {}, {}
        self.deferred, self.consumed = {}, set()
        self.codec_complete = True
        self.container_complete = True

    def issue(self, code, offset=0, length=0, category="metadata"):
        require(len(self.issues) < MAX_METADATA_RECORDS, "issue_budget_exceeded")
        self.issues.append({"code": code, "offset": offset, "length": length, "category": category})
        if category == "codec":
            self.codec_complete = False
        elif category in {"metadata", "structure"}:
            self.container_complete = False
        if category == "metadata":
            self.descriptive_technical = False

    def add_metadata(self, record, payload=None):
        require(len(self.metadata) < MAX_METADATA_RECORDS, "metadata_record_budget_exceeded")
        if payload is not None and self.metadata_scanner is not None:
            record["secret_scan"] = self.metadata_scanner(payload)
            if record["secret_scan"].get("finding_count"):
                self.issue("metadata_secret_scanner_findings", record.get("offset", record.get("nal_offset", 0)), len(payload), "secret_scan")
        self.metadata.append(record)

    def boxes_at(self, start, end, depth=0, parent=None):
        require(depth <= 24 and 0 <= start <= end <= len(self.raw), "box_bounds_invalid")
        boxes, pos = [], start
        while pos < end:
            require(end - pos >= 8, "trailing_container_bytes")
            size, kind, header = uint(self.raw, pos, 4), self.raw[pos + 4:pos + 8], 8
            if size == 1:
                require(end - pos >= 16, "extended_box_header_truncated")
                size, header = uint(self.raw, pos + 8, 8), 16
            elif size == 0:
                size = end - pos
            require(size >= header and pos + size <= end, "box_extent_invalid")
            require(len(self.boxes) < MAX_BOXES, "box_count_exceeded")
            node = {"type": kind, "offset": pos, "start": pos + header, "end": pos + size, "children": [], "parent": parent}
            self.boxes.append({"type_class": box_label(kind), "offset": pos, "size_bytes": size, "depth": depth})
            self.counts[box_label(kind)] += 1
            if kind in CONTAINERS:
                node["children"] = self.boxes_at(node["start"], node["end"], depth + 1, kind)
            elif kind == b"meta":
                require(self.raw[node["start"]:node["start"] + 4] == b"\0" * 4, "meta_fullbox_unsupported")
                node["children"] = self.boxes_at(node["start"] + 4, node["end"], depth + 1, kind)
            elif kind == b"ilst" or parent == b"ilst":
                node["children"] = self.boxes_at(node["start"], node["end"], depth + 1, kind)
            boxes.append(node)
            pos += size
        return boxes

    def data(self, node):
        return self.raw[node["start"]:node["end"]]

    def full(self, node, versions=(0,), flags=None):
        self.consumed.add(node["offset"])
        data = self.data(node)
        require(len(data) >= 4 and data[0] in versions, "fullbox_version_unsupported")
        value = uint(data, 1, 3)
        if flags is not None:
            require(value in flags, "fullbox_flags_unsupported")
        return data[0], value, data[4:]

    def child(self, node, kind, required=True):
        matches = [x for x in node["children"] if x["type"] == kind]
        require(len(matches) == (1 if required else min(1, len(matches))), "box_cardinality_invalid")
        return matches[0] if matches else None

    def encoder(self, payload, offset, context):
        value = payload.rstrip(b"\0")
        exact_padding = len(payload) - len(value) <= 1
        matched = exact_padding and ENCODER_RE.fullmatch(value) is not None
        record = {"class": context, "offset": offset, "payload_bytes": len(payload),
                  "encoder_class": "ffmpeg_standard_encoder_identifier" if matched else "unknown_redacted_text",
                  "entire_value_matched": bool(matched), "raw_value_output": False}
        self.add_metadata(record, payload)
        if not matched:
            self.issue("unrecognized_encoder_value", offset, len(payload))

    def inspect_leaf(self, node):
        kind, data, offset = node["type"], self.data(node), node["start"]
        allowed_parents = {
            b"ftyp": {None}, b"moov": {None}, b"mdat": {None}, b"trak": {b"moov"}, b"mdia": {b"trak"},
            b"minf": {b"mdia"}, b"stbl": {b"minf"}, b"dinf": {b"minf"}, b"edts": {b"trak"},
            b"udta": {b"moov", b"trak"}, b"meta": {b"udta", b"moov", b"trak"}, b"ilst": {b"meta"},
            b"mvhd": {b"moov"}, b"tkhd": {b"trak"}, b"mdhd": {b"mdia"}, b"hdlr": {b"mdia", b"meta"},
            b"vmhd": {b"minf"}, b"smhd": {b"minf"}, b"nmhd": {b"minf"}, b"dref": {b"dinf"},
            b"stsd": {b"stbl"}, b"stts": {b"stbl"}, b"ctts": {b"stbl"}, b"stsc": {b"stbl"}, b"stsz": {b"stbl"},
            b"stco": {b"stbl"}, b"co64": {b"stbl"}, b"stss": {b"stbl"}, b"sdtp": {b"stbl"}, b"elst": {b"edts"},
        }
        if kind in allowed_parents and node["parent"] not in allowed_parents[kind]:
            self.issue("known_box_in_unsupported_location", offset, len(data), "structure")
        if kind in CONTAINERS | {b"meta", b"ilst"}:
            return
        if node["parent"] == b"ilst":
            if kind != b"\xa9too":
                self.issue("unknown_descriptive_tag", offset, len(data))
            return
        if kind == b"data":
            if node["parent"] == b"\xa9too" and len(data) >= 8 and uint(data, 0, 4) == 1 and uint(data, 4, 4) == 0:
                self.encoder(data[8:], offset + 8, "container_encoder_value")
            else:
                self.add_metadata({"class": "unrecognized_tag_value", "offset": offset, "payload_bytes": len(data)}, data)
                self.issue("unrecognized_metadata_data_box", offset, len(data))
        elif kind == b"ftyp":
            require(len(data) >= 8 and len(data) % 4 == 0, "ftyp_length_invalid")
            brands = [data[:4]] + [data[i:i + 4] for i in range(8, len(data), 4)]
            unknown = sum(b not in BRANDS for b in brands)
            self.add_metadata({"class": "file_type_brands", "known_count": len(brands) - unknown, "unknown_count": unknown})
            if unknown:
                self.issue("unknown_file_type_brand", offset, len(data), "structure")
        elif kind in {b"free", b"skip"}:
            if any(data):
                self.add_metadata({"class": "nonzero_padding_box", "offset": offset, "payload_bytes": len(data)}, data)
                self.issue("nonzero_padding_payload", offset, len(data))
        elif kind == b"mdat":
            self.mdats.append((node["start"], node["end"]))
        elif kind in {b"mvhd", b"tkhd", b"mdhd"}:
            version, flags, payload = self.full(node, (0, 1))
            width = 8 if version else 4
            expected = {b"mvhd": 96 if version == 0 else 108, b"tkhd": 80 if version == 0 else 92,
                        b"mdhd": 20 if version == 0 else 32}[kind]
            require(len(payload) == expected, "media_header_length_invalid")
            has_time = any(payload[:2 * width])
            self.add_metadata({"class": box_label(kind) + "_header", "offset": offset,
                               "creation_or_modification_time_present": has_time, "timestamp_values_output": False})
            if has_time:
                self.issue("nonzero_media_timestamp", offset, 2 * width)
            cursor = 2 * width
            if kind == b"mvhd":
                require(flags == 0 and uint(payload, cursor, 4) > 0, "movie_header_flags_or_timescale_invalid")
                cursor += 4 + width
                require(not any(payload[cursor + 6:cursor + 16]) and not any(payload[cursor + 52:cursor + 76]),
                        "movie_header_reserved_fields_nonzero")
            elif kind == b"tkhd":
                require(flags <= 15 and uint(payload, cursor, 4) > 0 and not any(payload[cursor + 4:cursor + 8]),
                        "track_header_flags_or_id_invalid")
                cursor += 8 + width
                require(not any(payload[cursor:cursor + 8]) and not any(payload[cursor + 14:cursor + 16]),
                        "track_header_reserved_fields_nonzero")
            else:
                require(flags == 0 and uint(payload, cursor, 4) > 0 and payload[-2:] == b"\0\0",
                        "media_header_flags_or_timescale_invalid")
        elif kind == b"hdlr":
            _, flags, payload = self.full(node, flags=(0,))
            require(len(payload) >= 20, "handler_header_truncated")
            handler = HANDLERS.get(payload[4:8], "unknown_handler")
            name = payload[20:]
            recognized = name in {b"", b"\0", b"VideoHandler\0", b"SoundHandler\0", b"SubtitleHandler\0"}
            self.add_metadata({"class": "media_handler", "handler_class": handler, "name_class": "standard_handler_name" if recognized else "unknown_redacted_name",
                               "name_bytes": len(name), "offset": offset}, name)
            if handler == "unknown_handler" or not recognized:
                self.issue("unrecognized_handler_metadata", offset, len(payload))
            if any(payload[:4]) or payload[8:20] not in {b"\0" * 12, b"appl" + b"\0" * 8}:
                self.issue("unrecognized_handler_reserved_fields", offset, 20)
        elif kind in {b"vmhd", b"smhd", b"nmhd"}:
            _, _, payload = self.full(node, flags=(1,) if kind == b"vmhd" else (0,))
            require(len(payload) == {b"vmhd": 8, b"smhd": 4, b"nmhd": 0}[kind], "media_information_header_invalid")
        elif kind in {b"uuid", b"XMP_", b"urn ", b"sinf", b"senc", b"pssh"} or kind not in KNOWN_BOXES:
            self.add_metadata({"class": "opaque_box_payload", "offset": offset, "payload_bytes": len(data)}, data)
            self.issue("unknown_or_protected_box_payload", offset, len(data))
        elif kind in {b"moof", b"mvex", b"mfra", b"stz2", b"clap", b"fiel"}:
            self.issue("unsupported_structure_box", offset, len(data), "structure")
        elif kind in {b"stsd", b"stts", b"ctts", b"stsc", b"stsz", b"stco", b"co64", b"stss", b"sdtp", b"elst", b"dref"}:
            self.deferred[node["offset"]] = node
            return
        else:
            self.issue("box_unexpected_in_container", offset, len(data), "structure")

    def walk(self, nodes):
        for node in nodes:
            self.inspect_leaf(node)
            self.walk(node["children"])

    def table(self, node, width, versions=(0,)):
        version, _, payload = self.full(node, versions, (0,))
        require(len(payload) >= 4, "sample_table_truncated")
        count = uint(payload, 0, 4)
        require(count <= MAX_SAMPLES and len(payload) == 4 + width * count, "sample_table_length_invalid")
        return version, [payload[4 + i * width:4 + (i + 1) * width] for i in range(count)]

    def avcc(self, data, offset):
        require(len(data) >= 7 and data[0] == 1 and data[4] & 252 == 252 and data[5] & 224 == 224, "avcc_header_invalid")
        length_size = (data[4] & 3) + 1
        require(length_size in {1, 2, 4}, "avcc_length_size_reserved")
        pos = 6
        sps_nals, pps_nals = [], []
        for target, count in ((sps_nals, data[5] & 31), (pps_nals, None)):
            if count is None:
                require(pos < len(data), "avcc_pps_count_missing")
                count, pos = data[pos], pos + 1
            for _ in range(count):
                size = uint(data, pos, 2)
                pos += 2
                require(size > 0 and pos + size <= len(data), "avcc_parameter_extent_invalid")
                target.append(data[pos:pos + size])
                pos += size
        require(sps_nals and pps_nals, "avcc_parameter_sets_missing")
        require(sps_nals[0][1:4] == data[1:4], "avcc_profile_header_mismatch")
        for nal in sps_nals:
            require(nal[0] & 31 == 7, "avcc_sps_type_invalid")
            self.nal(nal, offset, "configuration")
        for nal in pps_nals:
            require(nal[0] & 31 == 8, "avcc_pps_type_invalid")
            self.nal(nal, offset, "configuration")
        if pos != len(data):
            require(data[1] in {100, 110, 122, 144} and len(data) - pos >= 4, "unsupported_avcc_extension")
            require(data[pos] & 252 == 252 and data[pos + 1] & 248 == 248 and data[pos + 2] & 248 == 248, "avcc_extension_reserved_bits")
            extra_count = data[pos + 3]
            pos += 4
            if extra_count:
                self.issue("avcc_sps_extension_unsupported", offset + pos, len(data) - pos, "codec")
            for _ in range(extra_count):
                size = uint(data, pos, 2)
                pos += 2
                require(pos + size <= len(data), "avcc_extension_extent_invalid")
                pos += size
            require(pos == len(data), "avcc_trailing_bytes")
        return length_size

    def descriptions(self, node):
        _, _, payload = self.full(node, flags=(0,))
        require(len(payload) >= 4, "sample_description_truncated")
        count = uint(payload, 0, 4)
        entries = self.boxes_at(node["start"] + 8, node["end"], 6, b"stsd")
        require(0 < count == len(entries) <= 32, "sample_description_count_invalid")
        require(count == 1, "multiple_sample_descriptions_unsupported")
        descriptions = []
        for entry in entries:
            data = self.data(entry)
            if entry["type"] not in {b"avc1", b"avc3"}:
                self.issue("unsupported_sample_entry_codec", entry["start"], len(data), "codec")
                descriptions.append({"codec": "unsupported", "length_size": None})
                continue
            require(len(data) >= 78 and data[:6] == b"\0" * 6 and uint(data, 6, 2) == 1, "visual_sample_entry_invalid")
            require(not any(data[8:24]) and not any(data[36:40]) and uint(data, 76, 2) == 65535,
                    "visual_sample_reserved_fields")
            width, height = uint(data, 24, 2), uint(data, 26, 2)
            require(width > 0 and height > 0 and data[42] <= 31, "visual_sample_dimensions_invalid")
            compressor = data[43:43 + data[42]]
            require(not any(data[43 + data[42]:74]), "visual_sample_name_padding_nonzero")
            self.encoder(compressor, entry["start"] + 43, "visual_sample_compressor")
            children = self.boxes_at(entry["start"] + 78, entry["end"], 7, entry["type"])
            avccs = [x for x in children if x["type"] == b"avcC"]
            require(len(avccs) == 1, "avcc_count_invalid")
            length = self.avcc(self.data(avccs[0]), avccs[0]["start"])
            for child in children:
                kind, value = child["type"], self.data(child)
                if kind == b"avcC":
                    continue
                if kind == b"btrt":
                    require(len(value) == 12, "bitrate_box_length_invalid")
                elif kind == b"pasp":
                    require(len(value) == 8 and uint(value, 0, 4) > 0 and uint(value, 4, 4) > 0, "pixel_aspect_ratio_invalid")
                elif kind == b"colr" and ((value[:4] == b"nclx" and len(value) == 11 and value[10] & 127 == 0) or (value[:4] == b"nclc" and len(value) == 10)):
                    self.creative.add("colour_description")
                    self.add_metadata({"class": "standard_colour_description", "offset": child["start"], "preserved": True})
                else:
                    self.issue("unsupported_visual_sample_child", child["start"], len(value), "codec")
                    self.add_metadata({"class": "opaque_visual_sample_metadata", "offset": child["start"], "payload_bytes": len(value)}, value)
            descriptions.append({"codec": "avc", "length_size": length, "width": width, "height": height})
        return descriptions

    def track(self, node, index):
        self.sps, self.pps = {}, {}
        self.child(node, b"tkhd")
        mdia = self.child(node, b"mdia")
        self.child(mdia, b"mdhd")
        hdlr = self.child(mdia, b"hdlr")
        handler = self.data(hdlr)[8:12]
        minf = self.child(mdia, b"minf")
        if handler == b"vide":
            self.child(minf, b"vmhd")
            require(not any(child["type"] in {b"smhd", b"nmhd"} for child in minf["children"]),
                    "incompatible_video_media_information_header")
        dinf = self.child(minf, b"dinf")
        dref = self.child(dinf, b"dref")
        _, _, dref_payload = self.full(dref, flags=(0,))
        refs = self.boxes_at(dref["start"] + 8, dref["end"], 5, b"dref")
        require(len(dref_payload) >= 4 and uint(dref_payload, 0, 4) == len(refs) == 1, "data_reference_count_invalid")
        require(refs[0]["type"] == b"url " and self.data(refs[0]) == b"\0\0\0\1", "external_data_reference_forbidden")
        stbl = self.child(minf, b"stbl")
        descriptions = self.descriptions(self.child(stbl, b"stsd"))
        if handler != b"vide":
            self.issue("non_video_track_codec_metadata_unsupported", node["start"], node["end"] - node["start"], "codec")
            if handler in {b"clcp", b"text", b"sbtl", b"subt"}:
                self.creative.add("caption_or_subtitle_track")
        stsz = self.child(stbl, b"stsz")
        _, _, size_payload = self.full(stsz, flags=(0,))
        require(len(size_payload) >= 8, "sample_size_table_truncated")
        fixed, count = uint(size_payload, 0, 4), uint(size_payload, 4, 4)
        require(0 < count <= MAX_SAMPLES and len(size_payload) == 8 + (0 if fixed else 4 * count), "sample_size_table_invalid")
        sizes = [fixed] * count if fixed else [uint(size_payload, 8 + 4 * i, 4) for i in range(count)]
        require(all(0 < size <= len(self.raw) for size in sizes), "zero_or_oversized_sample")
        stco, co64 = self.child(stbl, b"stco", False), self.child(stbl, b"co64", False)
        require((stco is None) != (co64 is None), "chunk_offset_table_cardinality")
        _, offset_rows = self.table(stco or co64, 4 if stco else 8)
        offsets = [int.from_bytes(row, "big") for row in offset_rows]
        _, sc_rows = self.table(self.child(stbl, b"stsc"), 12)
        runs = [tuple(uint(row, k, 4) for k in (0, 4, 8)) for row in sc_rows]
        require(runs and runs[0][0] == 1 and all(0 < first <= len(offsets) and 0 < amount <= count and 1 <= desc <= len(descriptions) for first, amount, desc in runs)
                and all(a[0] < b[0] for a, b in zip(runs, runs[1:])), "sample_chunk_map_invalid")
        _, timing = self.table(self.child(stbl, b"stts"), 8)
        require(sum(uint(row, 0, 4) for row in timing) == count and all(uint(row, 0, 4) > 0 and uint(row, 4, 4) > 0 for row in timing), "sample_timing_coverage_invalid")
        ctts = self.child(stbl, b"ctts", False)
        if ctts:
            _, timing_offsets = self.table(ctts, 8, (0, 1))
            require(sum(uint(row, 0, 4) for row in timing_offsets) == count and all(uint(row, 0, 4) > 0 for row in timing_offsets),
                    "composition_timing_coverage_invalid")
        stss = self.child(stbl, b"stss", False)
        if stss:
            _, sync = self.table(stss, 4)
            sync_ids = [uint(row, 0, 4) for row in sync]
            require(all(1 <= value <= count for value in sync_ids) and sync_ids == sorted(set(sync_ids)), "sync_sample_indices_invalid")
        sdtp = self.child(stbl, b"sdtp", False)
        if sdtp:
            _, _, deps = self.full(sdtp, flags=(0,))
            require(len(deps) == count, "sample_dependency_coverage_invalid")
        edts = self.child(node, b"edts", False)
        if edts:
            elst = self.child(edts, b"elst")
            version = self.data(elst)[0]
            self.table(elst, 12 if version == 0 else 20, (0, 1))
        sample_index, run_index = 0, 0
        for chunk, offset in enumerate(offsets, 1):
            while run_index + 1 < len(runs) and runs[run_index + 1][0] <= chunk:
                run_index += 1
            _, amount, description = runs[run_index]
            desc = descriptions[description - 1]
            for _ in range(amount):
                require(sample_index < count, "sample_chunk_map_overrun")
                size = sizes[sample_index]
                end = offset + size
                require(any(start <= offset and end <= stop for start, stop in self.mdats), "sample_outside_mdat")
                self.all_extents.append((offset, end))
                self.sample_bytes += size
                self.sample_count += 1
                if desc["codec"] == "avc":
                    pos = offset
                    while pos < end:
                        length_size = desc["length_size"]
                        require(pos + length_size <= end, "nal_length_header_truncated")
                        nal_size = uint(self.raw, pos, length_size)
                        pos += length_size
                        require(0 < nal_size and pos + nal_size <= end, "nal_sample_extent_invalid")
                        self.nal(self.raw[pos:pos + nal_size], pos, "sample")
                        pos += nal_size
                    require(pos == end, "sample_nal_coverage_invalid")
                offset, sample_index = end, sample_index + 1
        require(sample_index == count, "sample_chunk_map_undercoverage")
        self.tracks.append({"track_index": index, "handler_class": HANDLERS.get(handler, "unknown_handler"),
                            "sample_count": count, "chunk_count": len(offsets), "sample_bytes": sum(sizes),
                            "descriptions": descriptions, "sps_count": len(self.sps), "pps_count": len(self.pps)})

    def nal(self, nal, offset, location):
        require(nal and nal[0] & 128 == 0, "avc_nal_header_invalid")
        kind = nal[0] & 31
        if kind in {6, 9, 10, 11, 12}:
            require(nal[0] & 96 == 0, "nonreference_nal_reference_bits_invalid")
        if kind in {5, 7, 8}:
            require(nal[0] & 96 != 0, "reference_nal_reference_bits_missing")
        require(sum(self.nal_counts.values()) < MAX_NALS, "nal_count_exceeded")
        self.nal_counts[str(kind) if kind in {1, 5, 6, 7, 8, 9, 10, 11, 12} else "unknown"] += 1
        if kind in {1, 5}:
            require(len(nal) > 1, "avc_picture_nal_empty")
            return
        try:
            if kind == 7:
                info = parse_sps(nal)
                self.sps[info["id"]] = info
                if info["colour_description_present"]:
                    self.creative.add("colour_description")
            elif kind == 8:
                info = parse_pps(nal, self.sps)
                self.pps[info["id"]] = info
            elif kind == 6:
                self.sei(unescape_rbsp(nal[1:]), offset)
            elif kind == 9:
                bits = Bits(unescape_rbsp(nal[1:]))
                bits.take(3)
                bits.trailing()
            elif kind in {10, 11}:
                Bits(unescape_rbsp(nal[1:])).trailing()
            elif kind == 12:
                rbsp = unescape_rbsp(nal[1:])
                require(rbsp.endswith(b"\x80") and all(b == 255 for b in rbsp[:-1]), "avc_filler_invalid")
            else:
                self.issue("unsupported_avc_nal_type", offset, len(nal), "codec")
        except ValueError as exc:
            code = str(exc) if re.fullmatch(r"[a-z_]{1,100}", str(exc)) else "codec_parse_failed"
            self.issue(code, offset, len(nal), "codec")

    def sei(self, raw, offset):
        pos = 0
        while pos < len(raw):
            if raw[pos:] == b"\x80":
                return
            kind, size = 0, 0
            while True:
                require(pos < len(raw), "sei_type_truncated")
                value = raw[pos]
                pos += 1
                kind += value
                require(kind <= 65535, "sei_type_too_large")
                if value != 255:
                    break
            while True:
                require(pos < len(raw), "sei_size_truncated")
                value = raw[pos]
                pos += 1
                size += value
                require(size <= len(raw), "sei_size_too_large")
                if value != 255:
                    break
            require(pos + size <= len(raw), "sei_payload_truncated")
            payload = raw[pos:pos + size]
            record = {"class": "sei", "sei_class": SEI_NAMES.get(kind, "unknown_sei"), "payload_bytes": size,
                      "nal_offset": offset, "rbsp_payload_offset": pos, "payload_output": False, "preserved": True}
            self.sei_counts[record["sei_class"]] += 1
            self.sei_bytes += size
            try:
                self.sei_payload(kind, payload, record)
            except ValueError as exc:
                code = str(exc) if re.fullmatch(r"[a-z_]{1,100}", str(exc)) else "sei_parse_failed"
                self.issue(code, offset, size, "codec")
                record["fully_classified"] = False
            scan_payload = None
            if kind == 5 and len(payload) >= 16:
                scan_payload = payload[16:]
                record["secret_scan_scope"] = "user_data_after_uuid"
            elif kind == 4:
                scan_payload = payload
                record["secret_scan_scope"] = "registered_user_data_payload"
            self.add_metadata(record, scan_payload)
            pos += size
        raise ValueError("sei_rbsp_trailing_bits_missing")

    def sei_payload(self, kind, payload, record):
        record["fully_classified"] = True
        if kind == 5:
            require(len(payload) >= 16, "unregistered_sei_uuid_truncated")
            match = x264_class(payload)
            if match:
                record.update(match)
            else:
                record["encoder_class"] = "unknown_user_data"
                record["fully_classified"] = False
                self.issue("unknown_unregistered_sei_payload", record["nal_offset"], len(payload), "codec")
                self.descriptive_technical = False
        elif kind == 3:
            require(all(value == 255 for value in payload), "sei_filler_invalid")
        elif kind == 6:
            bits = Bits(payload)
            bits.ue(65535)
            bits.take(4)
            bits.payload_end()
        elif kind == 0:
            bits = Bits(payload)
            sps_id = bits.ue(31)
            require(sps_id in self.sps, "buffering_period_sps_unresolved")
            for key in ("nal_hrd", "vcl_hrd"):
                info = self.sps[sps_id][key]
                if info:
                    for _ in range(info["count"]):
                        bits.take(info["initial_length"])
                        bits.take(info["initial_length"])
            bits.payload_end()
        elif kind == 1:
            require(len(self.sps) == 1, "picture_timing_active_sps_ambiguous")
            sps = next(iter(self.sps.values()))
            bits, hrd_info = Bits(payload), sps["nal_hrd"] or sps["vcl_hrd"]
            if hrd_info:
                bits.take(hrd_info["removal_length"])
                bits.take(hrd_info["output_length"])
            timestamp_count = 0
            if sps["pic_struct"]:
                structure = bits.take(4)
                require(structure <= 8, "picture_structure_reserved")
                for _ in range((1, 1, 1, 2, 2, 3, 3, 2, 3)[structure]):
                    if bits.take(1):
                        timestamp_count += 1
                        bits.take(2)
                        bits.take(1)
                        bits.take(5)
                        full = bits.take(1)
                        bits.take(2)
                        bits.take(8)
                        if full:
                            require(bits.take(6) <= 59 and bits.take(6) <= 59 and bits.take(5) <= 23, "clock_timestamp_invalid")
                        elif bits.take(1):
                            require(bits.take(6) <= 59, "clock_seconds_invalid")
                            if bits.take(1):
                                require(bits.take(6) <= 59, "clock_minutes_invalid")
                                if bits.take(1):
                                    require(bits.take(5) <= 23, "clock_hours_invalid")
                        if hrd_info:
                            bits.take(hrd_info["time_offset_length"])
            bits.payload_end()
            record["clock_timestamp_count"] = timestamp_count
            if timestamp_count:
                self.creative.add("timecode")
        elif kind == 4:
            if payload.startswith(b"\xb5\0\x31GA94\x03"):
                record["registered_class"] = "atsc_caption_envelope"
                self.creative.add("captions")
            elif payload.startswith(b"\xb5\0\x3c"):
                record["registered_class"] = "possible_dynamic_hdr_envelope"
                self.creative.add("possible_dynamic_hdr")
            else:
                record["registered_class"] = "unknown_registered_payload"
            record["fully_classified"] = False
            self.issue("registered_sei_inner_payload_not_decoded", record["nal_offset"], len(payload), "codec")
            self.descriptive_technical = False
        elif kind in {137, 144, 147}:
            require(len(payload) == {137: 24, 144: 4, 147: 1}[kind], "hdr_sei_length_invalid")
            if kind == 137:
                require(all(uint(payload, i, 2) <= 50000 for i in range(0, 16, 2)), "hdr_chromaticity_invalid")
            self.creative.add(SEI_NAMES[kind])
        elif kind == 47:
            bits = Bits(payload)
            if not bits.take(1):
                bits.take(2)
                bits.take(16)
                bits.ue(65535)
                require(bits.take(1) == 0, "display_orientation_extension_unsupported")
            bits.payload_end()
            self.creative.add("display_orientation")
        else:
            record["fully_classified"] = False
            self.issue("unsupported_sei_payload_type", record["nal_offset"], len(payload), "codec")
            if kind in {2, 45}:
                self.creative.add(SEI_NAMES[kind])

    def inspect(self):
        try:
            nodes = self.boxes_at(0, len(self.raw))
            require(sum(n["type"] == b"ftyp" for n in nodes) == 1 and sum(n["type"] == b"moov" for n in nodes) == 1,
                    "top_level_required_box_count")
            self.walk(nodes)
            moov = next(n for n in nodes if n["type"] == b"moov")
            self.child(moov, b"mvhd")
            tracks = [n for n in moov["children"] if n["type"] == b"trak"]
            require(0 < len(tracks) <= 16 and self.mdats, "track_or_media_data_missing")
            for i, track in enumerate(tracks, 1):
                self.track(track, i)
            for offset, node in self.deferred.items():
                if offset not in self.consumed:
                    self.issue("known_box_payload_not_consumed", offset, node["end"] - offset, "structure")
            ordered = sorted(self.all_extents)
            require(all(a[1] <= b[0] for a, b in zip(ordered, ordered[1:])), "sample_extents_overlap")
            gaps = []
            for start, end in self.mdats:
                pos = start
                for left, right in ordered:
                    if start <= left < end:
                        if left > pos:
                            gaps.append((pos, left))
                        pos = right
                if pos < end:
                    gaps.append((pos, end))
            for start, end in gaps:
                if any(self.raw[start:end]):
                    self.issue("unreferenced_nonzero_mdat_bytes", start, end - start, "structure")
            coverage = {"sample_extents_checked": len(ordered), "sample_bytes": self.sample_bytes,
                        "mdat_payload_bytes": sum(end - start for start, end in self.mdats),
                        "unreferenced_padding_bytes": sum(end - start for start, end in gaps),
                        "unreferenced_padding_all_zero": all(not any(self.raw[start:end]) for start, end in gaps),
                        "overlap_free": True, "all_sample_extents_in_mdat": True,
                        "all_mdat_bytes_accounted_for": self.sample_bytes + sum(end - start for start, end in gaps) == sum(end - start for start, end in self.mdats)}
        except (ValueError, IndexError, OverflowError) as exc:
            code = str(exc) if type(exc) is ValueError and re.fullmatch(r"[a-z_]{1,100}", str(exc)) else "passive_parse_failed"
            self.issue(code, category="structure")
            self.codec_complete = False
            coverage = {"sample_extents_checked": len(self.all_extents), "sample_bytes": self.sample_bytes,
                        "all_mdat_bytes_accounted_for": False}
        return {"schema": "online-store-passive-mp4-diagnostic/v1", "container_structure_complete": self.container_complete,
                "supported_codec_metadata_complete": self.codec_complete, "diagnostic_complete": self.container_complete and self.codec_complete,
                "descriptive_metadata_matches_only_known_technical_classes": self.descriptive_technical and self.container_complete and self.codec_complete,
                "target_export_approved": False, "review_required": True, "source_modified": False,
                "raw_payloads_exported": False, "arbitrary_metadata_values_exported": False,
                "additional_metadata_secret_scanner_findings_present": any(m.get("secret_scan", {}).get("finding_count", 0) for m in self.metadata),
                "all_secret_findings_retained_for_separate_review": True,
                "picture_and_audio_essence_decoded": False, "creative_content_preserved": True,
                "creative_metadata_classes_observed": sorted(self.creative), "coverage": coverage,
                "tracks": self.tracks, "box_counts": dict(self.counts), "nal_type_counts": dict(self.nal_counts),
                "sei_class_counts": dict(self.sei_counts), "sei_payload_bytes": self.sei_bytes,
                "boxes": self.boxes, "metadata": self.metadata, "issues": self.issues}


def inspect_mp4(raw, metadata_scanner=None):
    return Inspector(raw, metadata_scanner).inspect()
