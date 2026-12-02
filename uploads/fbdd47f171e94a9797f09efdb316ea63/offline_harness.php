<?php
declare(strict_types=1);
/* Offline synthetic fixtures only. Execute one scenario per isolated PHP process. */
final class ApiFault extends RuntimeException {
    public int $http; public string $apiCode;
    public function __construct(int $http, string $code) { parent::__construct($code); $this->http=$http; $this->apiCode=$code; }
}
final class MemoryPDO extends PDO {
    public array $rows=[]; public array $snapshot=[]; public bool $tx=false;
    public int $begins=0; public int $commits=0; public int $rollbacks=0; public int $writes=0; public int $reads=0;
    public ?string $failKey=null; public string $rollbackMode='ok'; public bool $beginFalse=false; public bool $commitFalse=false; public bool $readFail=false;
    public function __construct() {}
    public function inTransaction(): bool { return $this->tx; }
    public function beginTransaction(): bool { $this->begins++; if($this->beginFalse)return false; $this->snapshot=$this->rows; $this->tx=true; return true; }
    public function commit(): bool { if($this->commitFalse)return false; $this->commits++; $this->tx=false; $this->snapshot=[]; return true; }
    public function rollBack(): bool {
        $this->rollbacks++;
        if($this->rollbackMode==='false')return false;
        if($this->rollbackMode==='throw')throw new RuntimeException('SYNTHETIC_ROLLBACK_ERROR');
        $this->rows=$this->snapshot; $this->tx=false; $this->snapshot=[]; return true;
    }
    public function prepare(string $query, array $options=[]): PDOStatement|false { return new MemoryStatement($this,$query); }
    public function query(string $query, ?int $fetchMode=null, mixed ...$fetchModeArgs): PDOStatement|false {
        $s=new MemoryStatement($this,$query); $s->execute(); return $s;
    }
}
final class MemoryStatement extends PDOStatement {
    private MemoryPDO $db; private string $sql; private array $result=[];
    public function __construct(MemoryPDO $db,string $sql){$this->db=$db;$this->sql=$sql;}
    public function execute(?array $params=null): bool {
        $p=$params??[];
        if(str_starts_with($this->sql,'SELECT')){
            $this->db->reads++;
            if($this->db->readFail)throw new PDOException('SYNTHETIC_STORAGE_SECRET_MUST_NOT_ESCAPE');
            $rows=array_values($this->db->rows);
            if($p)$rows=array_values(array_filter($rows,fn($r)=>in_array($r['k'],$p,true)));
            if($this->sql==='SELECT k, v, enc, mask FROM vs_tel_conf'){
                $this->result=array_map(fn($r)=>['k'=>$r['k'],'v'=>$r['v'],'enc'=>$r['enc'],'mask'=>$r['mask']],$rows);
            }elseif($this->sql==='SELECT k, enc, v IS NULL AS plaintext_column_null FROM vs_tel_conf WHERE k IN (?, ?, ?, ?)'){
                $this->result=array_map(fn($r)=>['k'=>$r['k'],'enc'=>$r['enc'],'plaintext_column_null'=>$r['v']===null?1:0],$rows);
            }else throw new RuntimeException('UNEXPECTED_SYNTHETIC_SELECT');
            return true;
        }
        $this->db->writes++;
        if($this->db->failKey!==null && ($p[0]??null)===$this->db->failKey){
            $e=new PDOException('SYNTHETIC_STORAGE_SECRET_MUST_NOT_ESCAPE');
            $e->errorInfo=['HY000',1213,'SYNTHETIC_STORAGE_SECRET_MUST_NOT_ESCAPE']; throw $e;
        }
        if(str_starts_with($this->sql,'DELETE')){
            foreach($p as $k)unset($this->db->rows[$k]);return true;
        }
        if(str_contains($this->sql,'enc, mask')){
            [$k,$blob,$mask,$admin]=$p;
            $this->db->rows[$k]=['k'=>$k,'v'=>null,'enc'=>$blob,'mask'=>$mask,'updated_by'=>$admin,'updated_at'=>'2026-12-02 07:00:00'];
        }else{
            [$k,$v,$admin]=$p;
            $r=$this->db->rows[$k]??['k'=>$k,'enc'=>null,'mask'=>null];
            $r['v']=$v;$r['updated_by']=$admin;$r['updated_at']='2026-12-02 07:00:00';$this->db->rows[$k]=$r;
        }
        return true;
    }
    public function fetchAll(int $mode=PDO::FETCH_DEFAULT,mixed ...$args): array{return $this->result;}
}
function loadFunctions(string $path,array $names): void {
    $tokens=token_get_all((string)file_get_contents($path));$found=[];
    for($i=0,$n=count($tokens);$i<$n;$i++){
        if(!is_array($tokens[$i])||$tokens[$i][0]!==T_FUNCTION)continue;
        $j=$i+1;while($j<$n&&is_array($tokens[$j])&&$tokens[$j][0]===T_WHITESPACE)$j++;
        if(!isset($tokens[$j])||!is_array($tokens[$j])||$tokens[$j][0]!==T_STRING)continue;
        $name=$tokens[$j][1];if(!in_array($name,$names,true))continue;
        $part='';$depth=0;$opened=false;
        for($j=$i;$j<$n;$j++){
            $t=$tokens[$j];$part.=is_array($t)?$t[1]:$t;
            if($t==='{'){$depth++;$opened=true;}
            elseif($t==='}'){$depth--;if($opened&&$depth===0)break;}
        }
        if(!$opened||$depth!==0)throw new RuntimeException('FUNCTION_EXTRACTION_FAILED');
        eval($part);$found[]=$name;$i=$j;
    }
    sort($found);sort($names);if($found!==$names)throw new RuntimeException('FUNCTION_EXTRACTION_INCOMPLETE');
}
function must(bool $ok,string $label):void{if(!$ok)throw new RuntimeException('ASSERT:'.$label);$GLOBALS['assertions']++;}
function db():PDO{return $GLOBALS['pdo'];}
function vsdpMangoCan(array $a):array{return ['keys'=>true,'test_keys'=>true];}
function vslRate(...$a):void{}
function vsdConfirm(...$a):void{$GLOBALS['side']['confirm']++;}
function vsTelAudit(...$a):void{$GLOBALS['side']['audit']++;}
function vsdLog(...$a):void{$GLOBALS['side']['log']++;}
function vsdOA(...$a):void{$GLOBALS['side']['oa']++;}
function vsdAlarm(...$a):void{$GLOBALS['side']['alarm']++;}
function vslErr(int $http,string $code,string $message='',array $extra=[]):never{throw new ApiFault($http,$code);}
function oldRows(bool $realCipher):array{
    $o=[];foreach(['mango.api_key','mango.api_salt','mango.test_api_key','mango.test_api_salt']as$i=>$k){
        $p='fixture-old-secret-'.($i+1);$o[$k]=['k'=>$k,'v'=>null,'enc'=>$realCipher?vsTelEnc($k,$p):str_repeat('z',48),'mask'=>'fixture-mask','updated_by'=>1,'updated_at'=>'2026-12-01 00:00:00'];
    }
    $o['test.last']=['k'=>'test.last','v'=>json_encode(['ok'=>true,'at'=>1]),'enc'=>null,'mask'=>null,'updated_by'=>1,'updated_at'=>'2026-12-01 00:00:00'];
    return $o;
}
$scenario=$argv[1]??'';$source=$argv[2]??'';$candidate=$argv[3]??'';$fixture=$argv[4]??'';
$GLOBALS['assertions']=0;$GLOBALS['pdo']=new MemoryPDO();$GLOBALS['side']=['confirm'=>0,'audit'=>0,'log'=>0,'oa'=>0,'alarm'=>0];
define('VSTEL_SECRETS',['mango.api_key','mango.api_salt','mango.test_api_key','mango.test_api_salt']);define('VSTEL_DEFAULTS',[]);
loadFunctions($source,['vsTelDb','vsTelConf','vsTelGet','vsTelSet','vsTelKey','vsTelEnc','vsTelDec','vsTelMask','vsTelSecret','vsTelSaveSecret','vsTelKeysSet','vsTelMode']);
loadFunctions($candidate,['vsdpMangoKeys','vsdpMangoDiagReason','vsdpMangoDiagLog','vsdpMangoDiagnostics']);
$master=base64_encode(str_repeat("\x27",32));putenv('VS_AI_KEYS_KEY='.$master);putenv('VS_AI_KEYS_FILE');unset($_SERVER['VS_AI_KEYS_KEY']);
$web=$fixture.DIRECTORY_SEPARATOR.'web';if(!is_dir($web))mkdir($web,0700,true);$_SERVER['DOCUMENT_ROOT']=$web;
session_save_path($fixture);session_start();$_SESSION['vsd_code']['confirm']=time();
$pdo=$GLOBALS['pdo'];$owner=['id'=>1,'role'=>'owner'];$data=['set'=>'work','api_key'=>'fixture-new-api-key','api_salt'=>'fixture-new-api-salt'];
try{
    if(str_starts_with($scenario,'atomic_')){
        $atomicCase=['atomic_hex_success'=>'atomic_success','atomic_hex_second_fail'=>'atomic_second_fail','atomic_hex_invalid'=>'atomic_no_key'][$scenario]??$scenario;
        if(in_array($scenario,['atomic_hex_success','atomic_hex_second_fail'],true))putenv('VS_AI_KEYS_KEY='.bin2hex(base64_decode($master,true)));
        $real=!in_array($atomicCase,['atomic_no_sodium','atomic_no_key'],true);
        if($atomicCase==='atomic_no_key')putenv('VS_AI_KEYS_KEY='.($scenario==='atomic_hex_invalid'?bin2hex(base64_decode($master,true))."\n":'invalid!'));
        $pdo->rows=oldRows($real);$before=$pdo->rows;$cacheBefore=vsTelConf(true);
        if(in_array($atomicCase,['atomic_second_fail','atomic_rollback_false','atomic_rollback_throw'],true))$pdo->failKey='mango.api_salt';
        if($atomicCase==='atomic_invalidate_fail')$pdo->failKey='test.last';
        if($atomicCase==='atomic_rollback_false')$pdo->rollbackMode='false';
        if($atomicCase==='atomic_rollback_throw')$pdo->rollbackMode='throw';
        if($atomicCase==='atomic_begin_false')$pdo->beginFalse=true;
        if($atomicCase==='atomic_commit_false')$pdo->commitFalse=true;
        if($atomicCase==='atomic_clear')$data=['set'=>'work','clear'=>true];
        $answer=null;$fault=null;try{$answer=vsdpMangoKeys($owner,$data);}catch(ApiFault $e){$fault=$e;}
        if($atomicCase==='atomic_success'){
            must($fault===null&&$answer['ok']===true,'save_ok');must($pdo->commits===1&&$pdo->rollbacks===0,'single_commit');
            must(vsTelDec('mango.api_key',$pdo->rows['mango.api_key']['enc'])===$data['api_key'],'key_roundtrip');
            must(vsTelDec('mango.api_salt',$pdo->rows['mango.api_salt']['enc'])===$data['api_salt'],'salt_roundtrip');
            must($pdo->rows['mango.api_key']['v']===null&&$pdo->rows['mango.api_salt']['v']===null,'no_plaintext_storage');
            must(json_decode($pdo->rows['test.last']['v'],true)['ok']===false,'check_invalidated');
            must($pdo->rows['mango.test_api_key']===$before['mango.test_api_key'],'test_pair_untouched');
        }elseif($atomicCase==='atomic_clear'){
            must($fault===null&&$answer['ok']===true,'clear_ok');must(!isset($pdo->rows['mango.api_key'])&&!isset($pdo->rows['mango.api_salt']),'pair_cleared');
            must($pdo->commits===1&&$pdo->rollbacks===0,'clear_commit');must($pdo->rows['mango.test_api_key']===$before['mango.test_api_key'],'clear_test_pair_untouched');
            must(json_decode($pdo->rows['test.last']['v'],true)['ok']===false,'clear_check_invalidated');
        }elseif(in_array($atomicCase,['atomic_rollback_false','atomic_rollback_throw'],true)){
            must($fault instanceof ApiFault&&$fault->apiCode==='KEYS_STORAGE_UNCERTAIN','rollback_failure_explicit');
            must($pdo->commits===0&&$pdo->rollbacks===1,'rollback_attempted');must($GLOBALS['side']['audit']===0,'no_success_audit');
        }elseif(in_array($atomicCase,['atomic_no_sodium','atomic_no_key'],true)){
            must($fault instanceof ApiFault&&$fault->apiCode==='NO_KEY','preflight_error');
            must($pdo->writes===0&&$pdo->begins===0,'preflight_no_writes');must($pdo->rows===$before,'preflight_unchanged');
        }else{
            must($fault instanceof ApiFault&&$fault->apiCode==='KEYS_STORAGE_FAILED','storage_error');
            must($pdo->commits===0&&$pdo->rows===$before,'all_rows_rolled_back');
            must($GLOBALS['side']['audit']===0&&$GLOBALS['side']['alarm']===0,'no_success_notifications');
            $cacheAfter=vsTelConf();must($cacheAfter===$cacheBefore,'cache_not_partial');
            must($cacheAfter['mango.api_key']['enc']===$before['mango.api_key']['enc'],'cached_key_restored');
            must($cacheAfter['mango.api_salt']['enc']===$before['mango.api_salt']['enc'],'cached_salt_restored');
            must($cacheAfter['test.last']['v']===$before['test.last']['v'],'cached_check_restored');
        }
        if($fault!==null)must(!str_contains($fault->getMessage(),'SECRET'),'no_raw_exception');
    }elseif(str_starts_with($scenario,'diag_')){
        if($scenario==='diag_empty')putenv('VS_AI_KEYS_KEY');
        $hexMaster=bin2hex(base64_decode($master,true));
        if($scenario==='diag_hex_env')putenv('VS_AI_KEYS_KEY='.$hexMaster);
        if($scenario==='diag_hex_server'){putenv('VS_AI_KEYS_KEY');$_SERVER['VS_AI_KEYS_KEY']=$hexMaster;}
        if($scenario==='diag_hex_lf')putenv('VS_AI_KEYS_KEY='.$hexMaster."\n");
        if($scenario==='diag_invalid_env')putenv('VS_AI_KEYS_KEY=invalid!');
        if($scenario==='diag_bad_length')putenv('VS_AI_KEYS_KEY='.base64_encode(str_repeat('x',31)));
        if($scenario==='diag_server'){putenv('VS_AI_KEYS_KEY');$_SERVER['VS_AI_KEYS_KEY']=$master;}
        if($scenario==='diag_env_masks_file'){putenv('VS_AI_KEYS_KEY=invalid!');putenv('VS_AI_KEYS_FILE='.$fixture.DIRECTORY_SEPARATOR.'must-not-read');}
        if(in_array($scenario,['diag_file','diag_file_in_root','diag_hex_file'],true)){
            putenv('VS_AI_KEYS_KEY');$file=($scenario==='diag_file_in_root'?$web:$fixture).DIRECTORY_SEPARATOR.'synthetic-master.txt';
            file_put_contents($file,($scenario==='diag_hex_file'?$hexMaster:$master)."\n");chmod($file,0600);putenv('VS_AI_KEYS_FILE='.$file);
        }
        if($scenario==='diag_exact_records'){
            $pdo->rows=oldRows(true);$pdo->rows['mango.api_salt']['enc']=vsTelEnc('wrong-aad','fixture-corrupted-salt');
            $pdo->rows['mango.mode']=['k'=>'mango.mode','v'=>'"test"','enc'=>null,'mask'=>null];vsTelConf(true);
        }
        if($scenario==='diag_storage_fail')$pdo->readFail=true;
        if(str_starts_with($scenario,'diag_log')){
            $log=($scenario==='diag_log_external'?$fixture:$web).DIRECTORY_SEPARATOR.'synthetic-error.log';
            $lines="[02-Dec-2026 09:10:01 Europe/Moscow] PHP message: dash59 mango keys: PDOException SYNTHETIC_SECRET_PAYLOAD\n".
                "[02-Dec-2026 09:12:02 UTC] PHP message: dash59 mango keys: RuntimeException\n".
                "[01-Dec-2026 09:12:02 UTC] PHP message: dash59 mango keys: Error OLD_SECRET\n";
            if($scenario==='diag_log_tail')$lines=str_repeat("synthetic padding\n",100000).$lines;
            file_put_contents($log,$lines);ini_set('error_log',$log);
        }
        if($scenario==='diag_log_default')ini_set('error_log','');
        if($scenario==='diag_log_syslog')ini_set('error_log','syslog');
        if($scenario==='diag_log_no_root')unset($_SERVER['DOCUMENT_ROOT']);
        if(in_array($scenario,['diag_log_db_excluded','diag_log_env_excluded','diag_log_key_excluded'],true)){
            if($scenario==='diag_log_db_excluded'){
                mkdir($web.DIRECTORY_SEPARATOR.'config',0700,true);$log=$web.DIRECTORY_SEPARATOR.'config'.DIRECTORY_SEPARATOR.'db.php';
            }elseif($scenario==='diag_log_env_excluded')$log=$web.DIRECTORY_SEPARATOR.'vs.env';
            else{$log=$web.DIRECTORY_SEPARATOR.'ordinary-error.log';putenv('VS_AI_KEYS_FILE='.$log);}
            file_put_contents($log,'[02-Dec-2026 09:10:01 UTC] dash59 mango keys: PDOException SYNTHETIC_SECRET_PAYLOAD');ini_set('error_log',$log);
        }
        if(in_array($scenario,['diag_admin','diag_accountant','diag_support'],true)){
            $a=['id'=>1,'role'=>substr($scenario,5)];$fault=null;try{vsdpMangoDiagnostics($a);}catch(ApiFault $e){$fault=$e;}
            must($fault instanceof ApiFault&&$fault->http===404,'owner_only');must($pdo->reads===0&&$pdo->writes===0,'denied_no_storage_access');
        }else{
            $o=vsdpMangoDiagnostics($owner);$j=json_encode($o,JSON_THROW_ON_ERROR);
            must($pdo->writes===0&&$pdo->begins===0,'diagnostic_no_writes');must($o['provider_requests']===0,'diagnostic_no_provider');
            foreach([$master,$hexMaster,'fixture-old-secret','fixture-mask','SYNTHETIC_SECRET_PAYLOAD',$fixture]as$forbidden)must(!str_contains($j,$forbidden),'diagnostic_no_values_or_paths');
            must(count($o['records'])===4,'four_exact_records');
            if(in_array($scenario,['diag_absent','diag_empty'],true))foreach($o['records']as$d)must(!$d['present']&&!$d['decrypt_attempted'],'absent_record');
            if($scenario==='diag_empty')must($o['source']==='EMPTY'&&!$o['resolver']['ok']&&$o['resolver']['error']==='NO_KEY','empty_source_classified');
            if($scenario==='diag_invalid_env')must($o['source']==='ENV'&&!$o['encoding']['base64_valid']&&$o['resolver']['error']==='NO_KEY','invalid_env_classified');
            if($scenario==='diag_bad_length')must($o['encoding']['base64_valid']&&!$o['encoding']['decoded_32'],'bad_length_classified');
            if($scenario==='diag_server')must($o['source']==='SERVER'&&$o['resolver']['ok'],'server_source');
            if($scenario==='diag_env_masks_file')must($o['source']==='ENV'&&!$o['file']['selected']&&$o['file']['configured']&&$o['resolver']['error']==='NO_KEY','env_blocks_file_fallback');
            if($o['source']==='FILE')must($o['encoding']['base64_valid']===null&&$o['encoding']['decoded_32']===null&&$o['encoding']['looks_hex_64']===null&&$o['encoding']['accepted_format']===null,'file_encoding_unknown');
            if(in_array($scenario,['diag_hex_env','diag_hex_server'],true)){
                must($o['source']===($scenario==='diag_hex_env'?'ENV':'SERVER')&&$o['resolver']['ok'],'hex_source_ready');
                must($o['encoding']['base64_valid']&&!$o['encoding']['decoded_32']&&$o['encoding']['looks_hex_64']&&$o['encoding']['accepted_format']==='HEX_64','hex_format_truthful');
            }
            if($scenario==='diag_hex_file')must($o['source']==='FILE'&&$o['resolver']['ok']&&$o['file']['outside_document_root'],'hex_file_ready_without_format_guess');
            if($scenario==='diag_hex_lf')must($o['source']==='ENV'&&!$o['resolver']['ok']&&$o['resolver']['error']==='NO_KEY'&&!$o['encoding']['looks_hex_64']&&$o['encoding']['accepted_format']===null,'hex_lf_strict_rejection');
            if($scenario==='diag_file')must($o['source']==='FILE'&&$o['resolver']['ok']&&$o['file']['outside_document_root'],'existing_file_resolver');
            if($scenario==='diag_file_in_root')must(!$o['resolver']['ok']&&$o['resolver']['error']==='KEY_FILE_PLACE','webroot_file_rejected');
            if($scenario==='diag_exact_records'){
                must($o['records']['mango.api_key']['decrypt_ok'],'work_key_exact');
                must(!$o['records']['mango.api_salt']['decrypt_ok']&&$o['records']['mango.api_salt']['error']==='DECRYPT_FAILED','work_salt_not_test_remapped');
                must($o['records']['mango.test_api_key']['decrypt_ok']&&$o['records']['mango.test_api_salt']['decrypt_ok'],'test_pair_exact');
            }
            if($scenario==='diag_storage_fail'){must(!$o['storage']['read_ok']&&$o['storage']['error']==='STORAGE_ERROR','storage_read_error');foreach($o['records']as$d)must($d['error']==='NOT_OBSERVED'&&$d['present']===null&&$d['enc_present']===null&&$d['decrypt_ok']===null,'error_not_absence');}
            if(in_array($scenario,['diag_log','diag_log_tail'],true)){
                must($o['error_log']['scanned']&&count($o['error_log']['matches'])===2,'two_dated_markers');
                must(array_column($o['error_log']['matches'],'class')===['PDOException','RuntimeException'],'log_classes_only');
                if($scenario==='diag_log_tail')must($o['error_log']['scan_limited'],'bounded_log_scan');
            }
            if($scenario==='diag_log_external')must(!$o['error_log']['scanned']&&$o['error_log']['source']==='OUTSIDE_ALLOWED_ROOT_UNREAD','external_log_not_read');
            if($scenario==='diag_log_no_root')must(!$o['error_log']['scanned']&&$o['error_log']['source']==='ROOT_UNKNOWN_UNREAD','unknown_root_not_guessed');
            if(in_array($scenario,['diag_log_db_excluded','diag_log_env_excluded','diag_log_key_excluded'],true))must(!$o['error_log']['scanned']&&$o['error_log']['source']==='PROTECTED_FILE_UNREAD','protected_file_not_read_as_log');
            if($scenario==='diag_log_default')must(!$o['error_log']['scanned']&&$o['error_log']['source']==='SAPI_DEFAULT','default_not_guessed');
            if($scenario==='diag_log_syslog')must(!$o['error_log']['scanned']&&$o['error_log']['source']==='SYSLOG','syslog_not_probed');
        }
    }else throw new RuntimeException('UNKNOWN_SCENARIO');
    echo json_encode(['scenario'=>$scenario,'status'=>'PASS','assertions'=>$GLOBALS['assertions']],JSON_THROW_ON_ERROR)."\n";
}catch(Throwable $e){
    $reason=$e instanceof RuntimeException&&str_starts_with($e->getMessage(),'ASSERT:')?$e->getMessage():get_class($e);
    echo json_encode(['scenario'=>$scenario,'status'=>'FAIL','assertions'=>$GLOBALS['assertions'],'reason'=>$reason],JSON_THROW_ON_ERROR)."\n";exit(1);
}finally{if(session_status()===PHP_SESSION_ACTIVE){session_destroy();}}

