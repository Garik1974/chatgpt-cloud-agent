<?php
declare(strict_types=1);
// Isolated test substitute. No real Core, application settings or key source is loaded.
class VsOwnerFail extends RuntimeException {
    public string $reason;
    public function __construct(string $reason, string $msg = '') { $this->reason = $reason; parent::__construct($msg !== '' ? $msg : $reason); }
}
class Ap008ForbiddenCall extends RuntimeException {}
function ap008Forbidden(string $category, string $name): never {
    $GLOBALS['ap008_forbidden_counts'][$category]++;
    throw new Ap008ForbiddenCall('FORBIDDEN:' . $category . ':' . $name);
}
function vs64VaultKey(): string {
    if (($GLOBALS['ap008_config_probe_enabled'] ?? false) === true) {
        $GLOBALS['ap008_config_stub_calls']++;
        throw new VsOwnerFail('CONFIG', 'Synthetic configuration-error probe; no key lookup performed');
    }
    ap008Forbidden('real_key', 'vs64VaultKey');
}
function db(...$args): never { ap008Forbidden('database', 'db'); }
function vs64Db(...$args): never { ap008Forbidden('database', 'vs64Db'); }
function vs64Q(...$args): never { ap008Forbidden('database', 'vs64Q'); }
function vs64Get(...$args): never { ap008Forbidden('settings', 'vs64Get'); }
function vs64Set(...$args): never { ap008Forbidden('settings', 'vs64Set'); }
function vs64Flag(...$args): never { ap008Forbidden('settings', 'vs64Flag'); }
function vs64Num(...$args): never { ap008Forbidden('settings', 'vs64Num'); }
function feature(...$args): never { ap008Forbidden('settings', 'feature'); }
function vs64Key(...$args): never { ap008Forbidden('real_key', 'vs64Key'); }
function vs64Dir(...$args): never { ap008Forbidden('storage', 'vs64Dir'); }
function vsMailSendAttach(...$args): never { ap008Forbidden('mail', 'vsMailSendAttach'); }
function vs64VEnc(...$args): never { ap008Forbidden('other_core', 'vs64VEnc'); }
function vs64VDec(...$args): never { ap008Forbidden('other_core', 'vs64VDec'); }
function vs64Enc(...$args): never { ap008Forbidden('other_core', 'vs64Enc'); }
function vs64Dec(...$args): never { ap008Forbidden('other_core', 'vs64Dec'); }
function vs64Hmac(...$args): never { ap008Forbidden('other_core', 'vs64Hmac'); }
function vs64Audit(...$args): never { ap008Forbidden('other_core', 'vs64Audit'); }
function vs64Alert(...$args): never { ap008Forbidden('other_core', 'vs64Alert'); }
function vs64UserFacts(...$args): never { ap008Forbidden('other_core', 'vs64UserFacts'); }
function vs64AdFacts(...$args): never { ap008Forbidden('other_core', 'vs64AdFacts'); }
function vsdAdmin(...$args): never { ap008Forbidden('other_core', 'vsdAdmin'); }
function vsdFinanceEnter(...$args): never { ap008Forbidden('other_core', 'vsdFinanceEnter'); }
if (!function_exists('getenv')) { function getenv(...$args): never { ap008Forbidden('environment', 'getenv'); } }
if (!function_exists('putenv')) { function putenv(...$args): never { ap008Forbidden('environment', 'putenv'); } }
if (!function_exists('file_get_contents')) { function file_get_contents(...$args): never { ap008Forbidden('storage', 'file_get_contents'); } }
if (!function_exists('file_put_contents')) { function file_put_contents(...$args): never { ap008Forbidden('storage', 'file_put_contents'); } }
if (!function_exists('file')) { function file(...$args): never { ap008Forbidden('storage', 'file'); } }
if (!function_exists('fopen')) { function fopen(...$args): never { ap008Forbidden('storage', 'fopen'); } }
if (!function_exists('fwrite')) { function fwrite(...$args): never { ap008Forbidden('storage', 'fwrite'); } }
if (!function_exists('fread')) { function fread(...$args): never { ap008Forbidden('storage', 'fread'); } }
if (!function_exists('readfile')) { function readfile(...$args): never { ap008Forbidden('storage', 'readfile'); } }
if (!function_exists('unlink')) { function unlink(...$args): never { ap008Forbidden('storage', 'unlink'); } }
if (!function_exists('rename')) { function rename(...$args): never { ap008Forbidden('storage', 'rename'); } }
if (!function_exists('copy')) { function copy(...$args): never { ap008Forbidden('storage', 'copy'); } }
if (!function_exists('mkdir')) { function mkdir(...$args): never { ap008Forbidden('storage', 'mkdir'); } }
if (!function_exists('rmdir')) { function rmdir(...$args): never { ap008Forbidden('storage', 'rmdir'); } }
if (!function_exists('chmod')) { function chmod(...$args): never { ap008Forbidden('storage', 'chmod'); } }
if (!function_exists('chown')) { function chown(...$args): never { ap008Forbidden('storage', 'chown'); } }
if (!function_exists('chgrp')) { function chgrp(...$args): never { ap008Forbidden('storage', 'chgrp'); } }
if (!function_exists('touch')) { function touch(...$args): never { ap008Forbidden('storage', 'touch'); } }
if (!function_exists('tempnam')) { function tempnam(...$args): never { ap008Forbidden('storage', 'tempnam'); } }
if (!function_exists('tmpfile')) { function tmpfile(...$args): never { ap008Forbidden('storage', 'tmpfile'); } }
if (!function_exists('symlink')) { function symlink(...$args): never { ap008Forbidden('storage', 'symlink'); } }
if (!function_exists('link')) { function link(...$args): never { ap008Forbidden('storage', 'link'); } }
if (!function_exists('mail')) { function mail(...$args): never { ap008Forbidden('mail', 'mail'); } }
if (!function_exists('fsockopen')) { function fsockopen(...$args): never { ap008Forbidden('network', 'fsockopen'); } }
if (!function_exists('pfsockopen')) { function pfsockopen(...$args): never { ap008Forbidden('network', 'pfsockopen'); } }
if (!function_exists('stream_socket_client')) { function stream_socket_client(...$args): never { ap008Forbidden('network', 'stream_socket_client'); } }
if (!function_exists('curl_init')) { function curl_init(...$args): never { ap008Forbidden('network', 'curl_init'); } }
if (!function_exists('exec')) { function exec(...$args): never { ap008Forbidden('process', 'exec'); } }
if (!function_exists('shell_exec')) { function shell_exec(...$args): never { ap008Forbidden('process', 'shell_exec'); } }
if (!function_exists('system')) { function system(...$args): never { ap008Forbidden('process', 'system'); } }
if (!function_exists('passthru')) { function passthru(...$args): never { ap008Forbidden('process', 'passthru'); } }
if (!function_exists('popen')) { function popen(...$args): never { ap008Forbidden('process', 'popen'); } }
if (!function_exists('proc_open')) { function proc_open(...$args): never { ap008Forbidden('process', 'proc_open'); } }
if (!function_exists('pcntl_exec')) { function pcntl_exec(...$args): never { ap008Forbidden('process', 'pcntl_exec'); } }
