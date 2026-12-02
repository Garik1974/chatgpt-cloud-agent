<?php
declare(strict_types=1);
// Synthetic stubs: only the real save handler and permission helper are evaluated.
final class ExtensionFault extends RuntimeException {
    public function __construct(public int $http, public string $apiCode) { parent::__construct($apiCode); }
}
function must(bool $ok, string $label): void { if (!$ok) throw new RuntimeException('ASSERT:' . $label); $GLOBALS['assertions']++; }
function loadFunctions(string $path, array $names): void {
    $tokens = token_get_all((string)file_get_contents($path)); $found = [];
    for ($i=0,$n=count($tokens); $i<$n; $i++) {
        if (!is_array($tokens[$i]) || $tokens[$i][0] !== T_FUNCTION) continue;
        $j=$i+1; while ($j<$n && is_array($tokens[$j]) && $tokens[$j][0] === T_WHITESPACE) $j++;
        if (!isset($tokens[$j]) || !is_array($tokens[$j]) || $tokens[$j][0] !== T_STRING) continue;
        $name=$tokens[$j][1]; if (!in_array($name,$names,true)) continue;
        $part=''; $depth=0; $opened=false;
        for ($j=$i; $j<$n; $j++) {
            $t=$tokens[$j]; $part.=is_array($t)?$t[1]:$t;
            if ($t==='{') {$depth++; $opened=true;}
            elseif ($t==='}') {$depth--; if ($opened && $depth===0) break;}
        }
        if (!$opened || $depth!==0) throw new RuntimeException('FUNCTION_EXTRACTION_FAILED');
        eval($part); $found[]=$name; $i=$j;
    }
    sort($found); sort($names); if ($found!==$names) throw new RuntimeException('FUNCTION_EXTRACTION_INCOMPLETE');
}
function resetFixture(): void { $GLOBALS['state']=['mango.extension'=>'101']; $GLOBALS['writes']=[]; $GLOBALS['confirm']=0; $GLOBALS['block_confirm']=false; }
function vsdSet(string $k): string { return '0'; }
function vslErr(int $http,string $code,string $message='',array $extra=[]): never { throw new ExtensionFault($http,$code); }
function vsTelSet(string $key,mixed $value,int $admin): void { $GLOBALS['writes'][]=[$key,$value,$admin]; $GLOBALS['state'][$key]=$value; }
function vsTelGet(string $key,mixed $default=null): mixed { return $GLOBALS['state'][$key]??$default; }
function vsdConfirm(...$args): void { $GLOBALS['confirm']++; if ($GLOBALS['block_confirm']) throw new ExtensionFault(403,'CODE_REQUIRED'); }
function vsdpMango(array $a): array { return ['test_numbers'=>[],'forward'=>[],'extension'=>vsTelGet('mango.extension','')]; }
function vsTelAudit(...$args): void {}
function vsdLog(...$args): void {}
function vsdOA(...$args): void {}
function vsdAlarm(...$args): void { throw new RuntimeException('UNEXPECTED_ALARM'); }
function settingSet(...$args): void { throw new RuntimeException('UNEXPECTED_FEATURE_WRITE'); }
final class PhoneUtil { public static function to11(string $s): string { return preg_replace('/\D/','',$s)??''; } }
$GLOBALS['assertions']=0;
loadFunctions($argv[1]??__DIR__.'/VsDashPhone.candidate.php',['vsdpMangoCan','vsdpMangoSave']);
$cases=json_decode((string)file_get_contents(__DIR__.'/extension_cases.json'),true,512,JSON_THROW_ON_ERROR);
$tests=[];
foreach ($cases as $c) {
    resetFixture(); $error=null;
    try { vsdpMangoSave(['id'=>1,'role'=>'owner'],['extension'=>$c['input']]); }
    catch (ExtensionFault $e) { $error=$e; }
    if ($c['server_ok']) {
        must($error===null,$c['name'].':accepted');
        must($GLOBALS['writes']===[['mango.extension',$c['normalized'],1]],$c['name'].':only_extension_written');
        must($GLOBALS['confirm']===1,$c['name'].':confirmation_preserved');
    } else {
        must($error instanceof ExtensionFault && $error->http===422 && $error->apiCode==='BAD_INPUT',$c['name'].':rejected');
        must($GLOBALS['writes']===[] && $GLOBALS['confirm']===0,$c['name'].':no_write_or_confirm');
    }
    $tests[]=['name'=>$c['name'],'state'=>'PASS'];
}
foreach ([
    ['name'=>'non_owner_rejected','role'=>'admin','input'=>['extension'=>'1'],'status'=>403,'code'=>'FORBIDDEN','confirm'=>false],
    ['name'=>'confirmation_failure_no_write','role'=>'owner','input'=>['extension'=>'1'],'status'=>403,'code'=>'CODE_REQUIRED','confirm'=>true],
    ['name'=>'staff_forward_one_digit_still_rejected','role'=>'owner','input'=>['forward'=>[['kind'=>'staff','num'=>'1']]],'status'=>422,'code'=>'BAD_INPUT','confirm'=>false],
    ['name'=>'ivr_one_digit_still_rejected','role'=>'owner','input'=>['code_ivr'=>'1'],'status'=>422,'code'=>'BAD_INPUT','confirm'=>false],
] as $c) {
    resetFixture(); $GLOBALS['block_confirm']=$c['confirm']; $error=null;
    try { vsdpMangoSave(['id'=>1,'role'=>$c['role']],$c['input']); } catch (ExtensionFault $e) {$error=$e;}
    must($error instanceof ExtensionFault && $error->http===$c['status'] && $error->apiCode===$c['code'],$c['name'].':expected_error');
    must($GLOBALS['writes']===[],$c['name'].':no_write');
    $tests[]=['name'=>$c['name'],'state'=>'PASS'];
}
echo json_encode(['schema'=>'mango-extension-php-validation/v1','state'=>'PASS','scenarios'=>count($tests),'assertions'=>$GLOBALS['assertions'],'tests'=>$tests,'database_connections'=>0,'provider_requests'=>0],JSON_UNESCAPED_UNICODE|JSON_THROW_ON_ERROR),"\n";
