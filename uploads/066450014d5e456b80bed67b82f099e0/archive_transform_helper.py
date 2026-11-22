"""Reproduce only 11 exact hash-pinned archive exports reviewed by completed job
50b6bb2546d44b67812bc1d3757d7960 (queue main, stream main).

This is a transformation helper, not a scanner or an authorization decision.
It has no filesystem, network, subprocess, project-code or extraction operations.
Caller must verify current path authorization, regular-file/no-reparse identity,
mtime/size before and after read, and compare its reviewed mapping independently.
Only source bytes with an exact embedded source SHA/size are accepted. Output is
returned only after its exact previously reviewed SHA/size has been reproduced.
No SQL or archive payload is logged. No secret values are returned separately.

The historical ZIP sink was non-seekable; retaining this is necessary to produce
the same data descriptors and byte hash. The historical sanitizer recorded zero
changes for all 46 checked members of these six ZIP files. Member raw bytes are
therefore retained, with their existing per-member SHA/size checkpoints checked.
For gzip, the single decoded payload is unchanged and pinned by SHA/size.

Unknown source hashes, altered payloads, unsupported structures, runtime
compression differences, and any output hash mismatch raise ValueError. They
must remain held; callers must not substitute newly computed export pins.
"""

import gzip
import hashlib
import io
import stat
import zipfile
import zlib

_CHUNK = 256 * 1024
_SMALL = 16 * 1024 * 1024

# Replaced by a literal from verified completed-job report metadata only.
_SOURCE_PINS = {'01b6b754e28e77142df4064b7ede21ba8bf0029cf954d17d7361c83908807899': {'export_sha256': '0c2c0868184b6f2c614ba6e7d715f1a77bbcd4376318015f2408ab9ae7a28ce8',
                                                                      'export_size_bytes': 8792,
                                                                      'kind': 'zip',
                                                                      'members': [{'name': '01 '
                                                                                           'Документ '
                                                                                           'для '
                                                                                           'печати '
                                                                                           '(ЗГП-2026-0004).html',
                                                                                   'sha256': '6f93e873620e9c2fe57928a3024fcef62c0ccf900e6d840bc238082224140b11',
                                                                                   'size_bytes': 14991},
                                                                                  {'name': '02 '
                                                                                           'Переписка/01 '
                                                                                           'admin-u239.csv',
                                                                                   'sha256': 'de69da78a437f5d50c90a63a0e8734d43588baf4f47cefe5ac7b7e91281a7171',
                                                                                   'size_bytes': 1553},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Профиль.csv',
                                                                                   'sha256': '0d15da3d1f14c0c99fc4a52b221e350adeea6ce9e3b83223df40823899b24563',
                                                                                   'size_bytes': 248},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Заказы.csv',
                                                                                   'sha256': '52ffafc04101a608333bf36b1fba180355ad07b36a15728e27497c01391dbb0c',
                                                                                   'size_bytes': 580},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Входы '
                                                                                           'и '
                                                                                           'устройства.csv',
                                                                                   'sha256': '2ef019351f3306fb9f411ced72ef8403660a2303e157ed63f0453cc3d3133ce1',
                                                                                   'size_bytes': 247},
                                                                                  {'name': 'ОПИСЬ.txt',
                                                                                   'sha256': 'ba50e968b9814a3e6449409ff8ec12b62475088d3ec085584523114b8b9de2c4',
                                                                                   'size_bytes': 1950}],
                                                                      'source_size_bytes': 8690},
 '0c43b1961ddbc6034ab77011605b274ec1657a1f337ab0dcbce855b9c287240d': {'expanded_bytes': 62479,
                                                                      'export_sha256': '335634948d01ca1df202dfad009dff274bb1eee34c3cdf3bf9238643f618fd66',
                                                                      'export_size_bytes': 5404,
                                                                      'kind': 'gzip',
                                                                      'payload_sha256': 'dac674d1c8dddcf6a6e107c7d5f26151cb17e904e5c4572f184e6c1b282e7eef',
                                                                      'source_size_bytes': 5128},
 '16cad33fb1a63de913b9585c0232a0fa8a7b4d1a0cab2259d692f0300805b2b5': {'expanded_bytes': 36685303,
                                                                      'export_sha256': 'd95250d0c06764dfe02bceace3d4458a710ec29afc6ff19657d7656ea47c6881',
                                                                      'export_size_bytes': 3516290,
                                                                      'kind': 'gzip',
                                                                      'payload_sha256': 'bfbddf1b3265fbe0148c9fcffc30d4e9081b2b12ec6e022910583f7ea2d8d972',
                                                                      'source_size_bytes': 3441773},
 '1acba1957a91002b50b5d35a6fab3766ef67f450cfdf6edc8dac5b9243585c58': {'export_sha256': 'ba358f4c18fd75e0e7fc123a3a1e9482e9d4715d57af3daafdfddf31c0e7094b',
                                                                      'export_size_bytes': 12316,
                                                                      'kind': 'zip',
                                                                      'members': [{'name': '01 '
                                                                                           'Документ '
                                                                                           'для '
                                                                                           'печати '
                                                                                           '(ЗГП-2026-0002).html',
                                                                                   'sha256': 'f09be41a423bbc6bb9a8d128f2c2b03909d1cb178f06b3bee20aedb6a2423b59',
                                                                                   'size_bytes': 21343},
                                                                                  {'name': '02 '
                                                                                           'Переписка/01 '
                                                                                           'admin-u239.csv',
                                                                                   'sha256': 'de69da78a437f5d50c90a63a0e8734d43588baf4f47cefe5ac7b7e91281a7171',
                                                                                   'size_bytes': 1553},
                                                                                  {'name': '02 '
                                                                                           'Переписка/02 '
                                                                                           'ticket-75.csv',
                                                                                   'sha256': '7cf92a200d45a59f7b3e93e214e37e768397c6b72db0bcd914cc01853e2656d2',
                                                                                   'size_bytes': 1397},
                                                                                  {'name': '02 '
                                                                                           'Переписка/03 '
                                                                                           'order-306.csv',
                                                                                   'sha256': 'b4767c8cca2c03d6938cd08c1f9ce08396a463871e0794a905ee8007f25b3cf2',
                                                                                   'size_bytes': 2559},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Профиль.csv',
                                                                                   'sha256': '0d15da3d1f14c0c99fc4a52b221e350adeea6ce9e3b83223df40823899b24563',
                                                                                   'size_bytes': 248},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Заказы.csv',
                                                                                   'sha256': '52ffafc04101a608333bf36b1fba180355ad07b36a15728e27497c01391dbb0c',
                                                                                   'size_bytes': 580},
                                                                                  {'name': 'ОПИСЬ.txt',
                                                                                   'sha256': '477829d9b5b28618ecb605f0a9ce31177d70c870705e0f22a4403e664a587973',
                                                                                   'size_bytes': 2241},
                                                                                  {'name': '04 '
                                                                                           'Вложения/122_e39-test '
                                                                                           'img '
                                                                                           'srcx '
                                                                                           'onerroralert(2).png',
                                                                                   'sha256': 'c414cd0e204de974f73753c7e28d7638e7b3691bb8b1a2bab6b25bb7fed7ce77',
                                                                                   'size_bytes': 70}],
                                                                      'source_size_bytes': 12169},
 '359aedeed8aa6228f7601850f581bb2ac1ef76988df0d82d613060dc25d5b70d': {'export_sha256': '5afc3a0a9b5a28c573e927b7f152c3e7e6858027f8bc8f03e9f1c3f51dcb8a0a',
                                                                      'export_size_bytes': 13285,
                                                                      'kind': 'zip',
                                                                      'members': [{'name': '01 '
                                                                                           'Документ '
                                                                                           'для '
                                                                                           'печати '
                                                                                           '(ЗГП-2026-0001).html',
                                                                                   'sha256': '20fb900814397ae9a079e3e70526178f73023d597f096c9369c030d86321fb19',
                                                                                   'size_bytes': 22170},
                                                                                  {'name': '02 '
                                                                                           'Переписка/01 '
                                                                                           'admin-u239.csv',
                                                                                   'sha256': 'de69da78a437f5d50c90a63a0e8734d43588baf4f47cefe5ac7b7e91281a7171',
                                                                                   'size_bytes': 1553},
                                                                                  {'name': '02 '
                                                                                           'Переписка/02 '
                                                                                           'ticket-75.csv',
                                                                                   'sha256': '0c1cd65df169d65a531f9f9c06c982c39c7e935026030753dd6d542f7a50cbb4',
                                                                                   'size_bytes': 1355},
                                                                                  {'name': '02 '
                                                                                           'Переписка/03 '
                                                                                           'order-306.csv',
                                                                                   'sha256': 'e6753ed9e300f0fcf4d9c1f0e23db3659787c7f763e99baab063b80c3c39ec9a',
                                                                                   'size_bytes': 2453},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Профиль.csv',
                                                                                   'sha256': 'f6ec3f3cc2fbc368be4b5d325d0534d306eb0dcf7ce11c3495b15c55d629ef3a',
                                                                                   'size_bytes': 229},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Заказы.csv',
                                                                                   'sha256': '31e0a387425bafef775d0ad9dd37d28a57370533d34c9aef4629953f5fd60d30',
                                                                                   'size_bytes': 579},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Входы '
                                                                                           'и '
                                                                                           'устройства.csv',
                                                                                   'sha256': '1f93b2c195c5841a59c4e9c3fd77b16f24b591f2164190a326fe3ee98ebb9a97',
                                                                                   'size_bytes': 148},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Согласия.csv',
                                                                                   'sha256': 'f9b4efc1a31ea2b4875927b7b1b1a74ae7ea75d479475485aaf3ec5ea3b2977d',
                                                                                   'size_bytes': 167},
                                                                                  {'name': 'ОПИСЬ.txt',
                                                                                   'sha256': '3f7c42243ec54a7f9f6742d1b383061c6aa2d162f21a1202dab22e02bbc7dd2c',
                                                                                   'size_bytes': 2554},
                                                                                  {'name': '04 '
                                                                                           'Вложения/122_e39-test '
                                                                                           'img '
                                                                                           'srcx '
                                                                                           'onerroralert(2).png',
                                                                                   'sha256': 'c414cd0e204de974f73753c7e28d7638e7b3691bb8b1a2bab6b25bb7fed7ce77',
                                                                                   'size_bytes': 70}],
                                                                      'source_size_bytes': 13104},
 '453ace8af90f1160e0e9a89f09175f1cbd0d4bd5906c0a8d599ce67dfb0d3455': {'expanded_bytes': 29826331,
                                                                      'export_sha256': '3ad6024cbb63e52889e685660dbcb2941a7b41549f88f2d3d7ae34e6efa34d36',
                                                                      'export_size_bytes': 3407255,
                                                                      'kind': 'gzip',
                                                                      'payload_sha256': '5e8c023f1b1a7fbf0b4cedb2b5db60a07fb0f2ce8fbcaa9ce8166d159bebab66',
                                                                      'source_size_bytes': 3327757},
 '5c54b30c0a069b28837e02848856b7c7fd77293f7a9c14d648f167c3c0aef9ae': {'expanded_bytes': 36685303,
                                                                      'export_sha256': '78db2e75b379fa68f7d2dcd13935df828258660a016a66c28239fa405f2bb08e',
                                                                      'export_size_bytes': 3516289,
                                                                      'kind': 'gzip',
                                                                      'payload_sha256': '3c060df92b7613438e6a187c82bc5419592ee311a4133941998325c7dfa26a9c',
                                                                      'source_size_bytes': 3441774},
 '753bc4138640e514633c26b60fe5cf44ea12711a44c68c52d38d62100867db63': {'export_sha256': '972c0c923c03b27ae83725880180bd61ac4d88cfae49ad3c66f8e57a81ed6413',
                                                                      'export_size_bytes': 8655,
                                                                      'kind': 'zip',
                                                                      'members': [{'name': '01 '
                                                                                           'Документ '
                                                                                           'для '
                                                                                           'печати '
                                                                                           '(ЗГП-2026-0005).html',
                                                                                   'sha256': 'ad0d2dff21ffd8284506b54738bd854e91d725d3651d503c42f6483ec89d68e4',
                                                                                   'size_bytes': 15329},
                                                                                  {'name': '02 '
                                                                                           'Переписка/01 '
                                                                                           'order-306.csv',
                                                                                   'sha256': 'b4767c8cca2c03d6938cd08c1f9ce08396a463871e0794a905ee8007f25b3cf2',
                                                                                   'size_bytes': 2559},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Согласия.csv',
                                                                                   'sha256': '987f62bc0a8f451f2d1118483ceaf985d8c35f9397be83cb27fa1468c779beda',
                                                                                   'size_bytes': 507},
                                                                                  {'name': 'ОПИСЬ.txt',
                                                                                   'sha256': 'e47aa3fc15ef71c1dc1ff16e9d0a762d941985a4f2b9e9686f801b71a91c9521',
                                                                                   'size_bytes': 1834},
                                                                                  {'name': '04 '
                                                                                           'Вложения/122_e39-test '
                                                                                           'img '
                                                                                           'srcx '
                                                                                           'onerroralert(2).png',
                                                                                   'sha256': 'c414cd0e204de974f73753c7e28d7638e7b3691bb8b1a2bab6b25bb7fed7ce77',
                                                                                   'size_bytes': 70}],
                                                                      'source_size_bytes': 8570},
 '87cbd7e5b3b31e5b8b2801638f5b80204fbf24bdd4f998461bb9c8d35b68f85e': {'expanded_bytes': 29823757,
                                                                      'export_sha256': '95906b6062f24f53ccd9c98e3f21bf6905237dc7028fbc2b9c4e4d0fb0c4d74d',
                                                                      'export_size_bytes': 3406532,
                                                                      'kind': 'gzip',
                                                                      'payload_sha256': 'dd15f4ed81b5be86753e5c410d5d8cfa00d12a3c7cb982f1b419793cee859908',
                                                                      'source_size_bytes': 3327082},
 '976eab3374883e5bd4f93b95772b47d05a1080573205863a84d3a641ccf139a1': {'export_sha256': '2bd59203b5e954de5a2f7faf561b0291aa42a16aba5c5aa351a0836871cd84d4',
                                                                      'export_size_bytes': 12246,
                                                                      'kind': 'zip',
                                                                      'members': [{'name': '01 '
                                                                                           'Документ '
                                                                                           'для '
                                                                                           'печати '
                                                                                           '(ЗГП-2026-0003).html',
                                                                                   'sha256': '4ce8dede3b12961879f53532453d76a3a4a55bb9216291774c9610d8cc17c20d',
                                                                                   'size_bytes': 31694},
                                                                                  {'name': '02 '
                                                                                           'Переписка/01 '
                                                                                           'admin-u240.csv',
                                                                                   'sha256': 'b531523ac055721fd91a172c34db78ba97c940de26a087e8b7da62b00ff2b9b6',
                                                                                   'size_bytes': 16238},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Профиль.csv',
                                                                                   'sha256': '61dd4f0cdae12bf5afdbd0b7791f58ed60b15e91ba24600abebb665b5976409d',
                                                                                   'size_bytes': 359},
                                                                                  {'name': 'ОПИСЬ.txt',
                                                                                   'sha256': '2f674e605422f35bd43b4d9b6bb9607f95b3f0da13fb9d3e122681bff21b63f0',
                                                                                   'size_bytes': 1709}],
                                                                      'source_size_bytes': 12119},
 'f91ade2a89a72285b9b97c42203cd0e22a907b51501e80a6f0da19d4d34b4f26': {'export_sha256': '53e2c56abcdcae739cd3bffc3d87af0dbb0fa56814888aacfd45a39d572c5634',
                                                                      'export_size_bytes': 34024,
                                                                      'kind': 'zip',
                                                                      'members': [{'name': '01 '
                                                                                           'Документ '
                                                                                           'для '
                                                                                           'печати '
                                                                                           '(ЗГП-2026-0006).html',
                                                                                   'sha256': 'f49588b4f4c463c56c4783f48cd121caa56c2bb18121b85755c3ff6c005a778d',
                                                                                   'size_bytes': 67672},
                                                                                  {'name': '02 '
                                                                                           'Переписка/01 '
                                                                                           'ticket-78.csv',
                                                                                   'sha256': '38766b4df05e6adb239fe7b44224770fdfae80284f4594395b35ae77fe4f2ee2',
                                                                                   'size_bytes': 780},
                                                                                  {'name': '02 '
                                                                                           'Переписка/02 '
                                                                                           'ticket-79.csv',
                                                                                   'sha256': '86b252714864fe63647b693f6f9ceaef26fb77bc0d6843c33cbc069fadedc332',
                                                                                   'size_bytes': 826},
                                                                                  {'name': '02 '
                                                                                           'Переписка/03 '
                                                                                           'ticket-80.csv',
                                                                                   'sha256': '8397207fe0d279c6f9dfff46b3f9d44008cdcb67bf636094323477c98b0f99f2',
                                                                                   'size_bytes': 826},
                                                                                  {'name': '02 '
                                                                                           'Переписка/04 '
                                                                                           'ticket-81.csv',
                                                                                   'sha256': 'b648fb8db58a9074020cb7b84a24b51dbf173ba030138b36c3d3dc5e80717b59',
                                                                                   'size_bytes': 813},
                                                                                  {'name': '02 '
                                                                                           'Переписка/05 '
                                                                                           'ticket-82.csv',
                                                                                   'sha256': '7479d27b5521e164212a7a1c4bb4c989afea84a746d1e79793f81f9013808663',
                                                                                   'size_bytes': 2888},
                                                                                  {'name': '02 '
                                                                                           'Переписка/06 '
                                                                                           'order-611.csv',
                                                                                   'sha256': 'b6bb4a242b5469d772522995d1540d412d8f7691f0e0187c713337d80dc702a7',
                                                                                   'size_bytes': 3776},
                                                                                  {'name': '02 '
                                                                                           'Переписка/07 '
                                                                                           'order-612.csv',
                                                                                   'sha256': 'f673333e3ab8229f32d9bc30ed1f5c0e392be13f02960581c0669d8b3585e1d5',
                                                                                   'size_bytes': 11653},
                                                                                  {'name': '02 '
                                                                                           'Переписка/08 '
                                                                                           'order-613.csv',
                                                                                   'sha256': 'cd6ff45e674bc9a1540dd52b4a6a888e7376caba80322e5d73a94c9d786511bc',
                                                                                   'size_bytes': 4895},
                                                                                  {'name': '02 '
                                                                                           'Переписка/09 '
                                                                                           'order-614.csv',
                                                                                   'sha256': 'cf9b21c91a4c591cd4ac61ceacdfab21526bae5e29259443fd50b76247bda04e',
                                                                                   'size_bytes': 9238},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Профиль.csv',
                                                                                   'sha256': 'f6ba20b606e99c275ddc604f591173ae69a9ea7769510e28c6fd242f947730d7',
                                                                                   'size_bytes': 336},
                                                                                  {'name': '03 '
                                                                                           'Сведения/Заказы.csv',
                                                                                   'sha256': '28cea1ccf55b4595ff976d5feac1115c6e53238a2c19e20b9d469ebb192dc92b',
                                                                                   'size_bytes': 1886},
                                                                                  {'name': 'ОПИСЬ.txt',
                                                                                   'sha256': 'bf50fc5aedacb6605b86874b14cbcb59b311ed209bc10979e53b7b7d65399952',
                                                                                   'size_bytes': 2889}],
                                                                      'source_size_bytes': 33576}}


def _require(condition, label):
    if not condition:
        raise ValueError(label)


class _NonSeekableMemorySink:
    """Equivalent write/tell/flush behavior to historical ALRHashSink."""

    def __init__(self, expected_size):
        self._buffer = bytearray()
        self._expected_size = expected_size

    def write(self, data):
        _require(len(self._buffer) + len(data) <= self._expected_size,
                 'normalized_output_size_exceeded')
        self._buffer.extend(data)
        return len(data)

    def tell(self):
        return len(self._buffer)

    def flush(self):
        pass

    def value(self):
        return bytes(self._buffer)


def _gzip_header_end(data):
    # Equivalent framing to alr_gzip_header; source hash was already verified.
    if len(data) < 10:
        return None
    _require(data[:3] == b'\x1f\x8b\x08' and not data[3] & 0xE0,
             'invalid_gzip_header')
    flags, pos = data[3], 10
    if flags & 4:
        if len(data) < pos + 2:
            return None
        pos += 2 + int.from_bytes(data[pos:pos + 2], 'little')
        if len(data) < pos:
            return None
    for flag in (8, 16):
        if flags & flag:
            end = data.find(b'\0', pos)
            if end < 0:
                return None
            pos = end + 1
    if flags & 2:
        pos += 2
    return pos if len(data) >= pos else None


def _gzip_chunks(handle, expected_payload_size):
    # Same read sizes and zlib single-member framing as alr_gzip_chunks.
    buf = b''
    while _gzip_header_end(buf) is None:
        part = handle.read(8192)
        _require(bool(part), 'truncated_gzip_header')
        buf += part
        _require(len(buf) <= 131072, 'gzip_header_limit')
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    expanded = 0
    while True:
        if not buf:
            buf = handle.read(_CHUNK)
            _require(bool(buf), 'truncated_gzip_payload')
        raw = decoder.decompress(buf, _CHUNK)
        buf = decoder.unconsumed_tail
        if raw:
            expanded += len(raw)
            _require(expanded <= expected_payload_size,
                     'expanded_payload_size_exceeded')
            yield raw
        if decoder.eof:
            _require(not decoder.unused_data and not handle.read(1),
                     'concatenated_gzip_or_trailing_data')
            _require(expanded == expected_payload_size, 'payload_size_mismatch')
            return


def _normalize_gzip(raw, pin, sink):
    payload_sha = hashlib.sha256()
    with gzip.GzipFile(fileobj=sink, mode='wb', filename='', mtime=0,
                       compresslevel=6) as writer:
        for chunk in _gzip_chunks(io.BytesIO(raw), pin['expanded_bytes']):
            payload_sha.update(chunk)
            writer.write(chunk)
    _require(payload_sha.hexdigest() == pin['payload_sha256'],
             'gzip_payload_hash_mismatch')


def _member_name(name):
    _require(isinstance(name, str) and 0 < len(name) <= 2048,
             'invalid_member_name')
    name = name.replace('\\', '/')
    _require(not name.startswith('/') and ':' not in name
             and not any(ord(c) < 32 or ord(c) == 127 for c in name),
             'unsafe_member_name')
    parts = name.rstrip('/').split('/')
    _require(not any(p in {'', '.', '..'} for p in parts), 'unsafe_member_name')
    return '/'.join(parts)


def _normalize_zip(raw, pin, sink):
    with zipfile.ZipFile(io.BytesIO(raw), 'r') as source:
        infos = source.infolist()
        _require(len(infos) == len(pin['members']), 'zip_member_count_mismatch')
        seen = set()
        with zipfile.ZipFile(sink, 'w', compression=zipfile.ZIP_DEFLATED,
                             compresslevel=6) as target:
            for info, member in zip(infos, pin['members']):
                name = _member_name(info.filename)
                _require(name == member['name'], 'zip_member_order_or_name_mismatch')
                _require(name.casefold() not in seen, 'zip_duplicate_member')
                seen.add(name.casefold())
                mode = (info.external_attr >> 16) & 0xFFFF
                _require(stat.S_IFMT(mode) in {0, stat.S_IFREG}
                         and not info.is_dir() and not info.flag_bits & 1,
                         'zip_member_type_or_encryption_mismatch')
                _require(info.file_size == member['size_bytes']
                         and info.file_size <= _SMALL,
                         'zip_member_size_mismatch')
                with source.open(info, 'r') as stream:
                    payload = stream.read(_SMALL + 1)
                _require(len(payload) == member['size_bytes']
                         and hashlib.sha256(payload).hexdigest() == member['sha256'],
                         'zip_member_hash_mismatch')
                clean = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                clean.compress_type = zipfile.ZIP_DEFLATED
                clean.create_system = 3
                clean.external_attr = (stat.S_IFREG | 0o644) << 16
                clean.extra = clean.comment = b''
                target.writestr(clean, payload)


def normalize_reviewed_archive(source_bytes, expected_source_sha256):
    """Return normalized bytes only for an exact embedded source/export pair.

    The caller selects the SHA from its reviewed mapping; an unrecognized hash
    is never accepted. Paths are intentionally handled by the caller, so this
    helper cannot authorize any guessed source root or read a local file.
    """
    _require(type(source_bytes) is bytes, 'source_bytes_required')
    _require(type(expected_source_sha256) is str
             and expected_source_sha256 in _SOURCE_PINS,
             'source_not_in_completed_review')
    pin = _SOURCE_PINS[expected_source_sha256]
    _require(len(source_bytes) == pin['source_size_bytes']
             and hashlib.sha256(source_bytes).hexdigest() == expected_source_sha256,
             'source_hash_or_size_mismatch')
    sink = _NonSeekableMemorySink(pin['export_size_bytes'])
    if pin['kind'] == 'gzip':
        _normalize_gzip(source_bytes, pin, sink)
    elif pin['kind'] == 'zip':
        _normalize_zip(source_bytes, pin, sink)
    else:
        raise ValueError('unsupported_pinned_kind')
    result = sink.value()
    _require(len(result) == pin['export_size_bytes']
             and hashlib.sha256(result).hexdigest() == pin['export_sha256'],
             'reviewed_export_hash_or_size_mismatch')
    return result
