<?php
/** Real MySQL/PDO integration on a freshly initialized, network-disabled test server. */
declare(strict_types=1);

final class IntegrationAssertion extends RuntimeException {}
class VslFail extends RuntimeException {
    public function __construct(public int $http, public string $apiCode, public array $details = []) { parent::__construct($apiCode); }
}
final class Reply extends VslFail {
    public function __construct(public array $payload) { parent::__construct(200, 'REPLY'); }
}
final class I {
    public static PDO $db;
    public static PDO $control;
    public static PDO $second;
    public static PDO $reader;
    public static array $queries = [], $headers = [], $logs = [], $events = [], $results = [], $observations = [];
    public static $hook = null;
    public static string $schema = '';
    public static int $statements = 0;
    public static array $stream = [];
}
final class ObservedPDO extends PDO {
    public function prepare(string $query, array $options = []): PDOStatement|false {
        I::$queries[] = $query;
        I::$statements++;
        if (I::$hook !== null) { $hook = I::$hook; $hook($query); }
        return parent::prepare($query, $options);
    }
}
function must(bool $ok, string $code): void { if (!$ok) throw new IntegrationAssertion($code); }
function same($actual, $expected, string $code): void { must($actual === $expected, $code); }
function db(): PDO { return I::$db; }
function vslErr(int $http, string $code, string $message = '', array $details = []): void { throw new VslFail($http, $code, $details); }
function vslOk(array $payload): void { throw new Reply($payload); }
function vslRate(...$args): void { I::$events[] = 'rate_boundary_recorded'; }
function vslInput(...$args): array { throw new IntegrationAssertion('UNEXPECTED_WRITE_INPUT'); }
function vsdAlarm(...$args): void { I::$events[] = 'alarm_boundary_recorded'; }
function vsdIpMask(): string { return '192.0.2.***'; }
function vsdUaShort(): string { return 'AP124 synthetic integration'; }

function functionsFrom(string $path, array $names): string {
    $tokens = token_get_all(file_get_contents($path)); $found = []; $count = count($tokens);
    for ($i = 0; $i < $count; $i++) {
        if (!is_array($tokens[$i]) || $tokens[$i][0] !== T_FUNCTION) continue;
        $j = $i + 1;
        while ($j < $count && is_array($tokens[$j]) && $tokens[$j][0] === T_WHITESPACE) $j++;
        if (!isset($tokens[$j]) || !is_array($tokens[$j]) || $tokens[$j][0] !== T_STRING) continue;
        $name = $tokens[$j][1];
        if (!in_array($name, $names, true)) continue;
        must(!isset($found[$name]), 'AMBIGUOUS_SOURCE_FUNCTION');
        $code = ''; $depth = 0; $body = false;
        for ($k = $i; $k < $count; $k++) {
            $token = $tokens[$k]; $code .= is_array($token) ? $token[1] : $token;
            if ($token === '{') { $depth++; $body = true; }
            elseif ($token === '}' && $body && --$depth === 0) break;
        }
        must($body && $depth === 0, 'INCOMPLETE_SOURCE_FUNCTION'); $found[$name] = $code;
    }
    must(count($found) === count($names), 'SOURCE_FUNCTION_MISSING');
    return implode("\n", array_map(fn($name) => $found[$name], $names)) . "\n";
}
function invoke(string $variant, string $function, ...$args) { $fn = $variant . '\\' . $function; return $fn(...$args); }
function expectFailure(callable $function, ?string $apiCode = null): Throwable {
    try { $function(); }
    catch (IntegrationAssertion $error) { throw $error; }
    catch (Throwable $error) {
        if ($apiCode !== null) must($error instanceof VslFail && $error->apiCode === $apiCode, 'UNEXPECTED_API_ERROR');
        return $error;
    }
    throw new IntegrationAssertion('EXPECTED_FAILURE_NOT_RAISED');
}
function checkCase(string $name, callable $function): void {
    I::$queries = I::$headers = I::$events = I::$logs = I::$observations = I::$stream = [];
    I::$hook = null; I::$db = I::$reader; I::$statements = 0;
    $start = hrtime(true);
    try { $function(); $result = ['name' => $name, 'status' => 'PASS']; }
    catch (Throwable $error) {
        $result = ['name' => $name, 'status' => 'FAIL', 'error_type' => get_class($error),
            'error_code' => $error instanceof IntegrationAssertion ? $error->getMessage() : 'INTEGRATION_EXCEPTION'];
        if ($error instanceof PDOException) $result['sqlstate'] = preg_match('/^[A-Z0-9]{5}$/', (string)$error->getCode()) ? (string)$error->getCode() : 'UNKNOWN';
    } finally {
        I::$hook = null; I::$db = I::$reader;
        I::$reader->setAttribute(PDO::ATTR_EMULATE_PREPARES,false);
        I::$reader->setAttribute(PDO::ATTR_STRINGIFY_FETCHES,false);
    }
    $result['elapsed_ms'] = round((hrtime(true) - $start) / 1000000, 3);
    $result['observed_application_prepare_calls'] = I::$statements;
    $result['observations'] = I::$observations;
    I::$results[] = $result;
}

function connect(string $socket, string $schema, string $user, string $password, bool $observed = true): PDO {
    $class = $observed ? ObservedPDO::class : PDO::class;
    $pdo = new $class('mysql:unix_socket=' . $socket . ';dbname=' . $schema . ';charset=utf8mb4', $user, $password,
        [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION, PDO::ATTR_EMULATE_PREPARES => false,
         PDO::ATTR_STRINGIFY_FETCHES => false, PDO::ATTR_PERSISTENT => false, PDO::ATTR_TIMEOUT => 5,
         PDO::MYSQL_ATTR_LOCAL_INFILE => false, PDO::MYSQL_ATTR_MULTI_STATEMENTS => false]);
    $pdo->exec("SET SESSION time_zone = '+00:00'");
    $pdo->exec('SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ');
    return $pdo;
}
function clearData(): void {
    I::$control->exec('TRUNCATE TABLE vs_dash_owner_audit');
    I::$control->exec('TRUNCATE TABLE ap124_synthetic_admins');
    I::$control->exec("INSERT INTO ap124_synthetic_admins (id,name) VALUES (7,'Синтетический Сотрудник'),(8,'Второй Тестовый')");
}
function syntheticRow(int $id, array $changes = []): array {
    return array_replace(['id' => $id, 'admin_id' => 7, 'role' => 'owner', 'at' => '2024-02-29 12:00:00',
        'ip_mask' => '192.0.2.***', 'device' => 'AP124 synthetic integration', 'section' => 'owner_audit',
        'action' => 'view', 'target' => 'Синтетическая строка ' . $id, 'before_json' => null, 'after_json' => null,
        'prev_hash' => str_repeat('0',64), 'hash' => str_repeat('0',64)], $changes);
}
function insertRows(iterable $rows, ?PDO $connection = null): void {
    $pdo = $connection ?? I::$control; $columns = array_keys(syntheticRow(1)); $batch = [];
    $flush = function () use ($pdo, $columns, &$batch): void {
        if (!$batch) return;
        $sql = 'INSERT INTO vs_dash_owner_audit (`' . implode('`,`', $columns) . '`) VALUES ' .
            implode(',', array_fill(0, count($batch), '(' . implode(',', array_fill(0,count($columns),'?')) . ')'));
        $values = []; foreach ($batch as $row) foreach ($columns as $key) $values[] = $row[$key];
        $statement = $pdo->prepare($sql); $statement->execute($values); $batch = [];
    };
    foreach ($rows as $row) { $batch[] = $row; if (count($batch) === 200) $flush(); }
    $flush();
}
function generatedRows(int $count, array $changes = []): Generator { for ($id=1; $id <= $count; $id++) yield syntheticRow($id, $changes); }
function route(string $variant, string $role, string $action, array $query = []): array {
    must($action !== 'owner_csv' || $role !== 'owner', 'OWNER_CSV_ROUTE_EXIT_NOT_USED');
    try { invoke($variant, 'runOwnerRoute', ['id'=>7, 'role'=>$role], $action, $query); }
    catch (Reply $reply) { return $reply->payload; }
    throw new IntegrationAssertion('ROUTE_NO_REPLY');
}
function captureCsv(callable $function): array {
    I::$headers = I::$stream = []; ob_start();
    try { $function(); $body = ob_get_contents(); }
    finally { ob_end_clean(); }
    return [$body, I::$headers, I::$stream];
}

$report = ['schema'=>'ap124-real-mysql-integration/v1', 'status'=>'NOT_RUN', 'stage_completed'=>false,
    'deployment'=>'NOT_RUN', 'live_acceptance'=>'NOT_RUN', 'real_mysql_for_synthetic_schema'=>false,
    'source_bootstrap_loaded'=>false, 'site_connections'=>0, 'real_auth_otp'=>false,
    'real_mail_or_notifications'=>false, 'http_response_delivery'=>false, 'results'=>[]];
try {
    must(PHP_VERSION === '8.3.37' && PHP_INT_SIZE === 8 && extension_loaded('pdo_mysql') && extension_loaded('mbstring'), 'PHP_RUNTIME_REQUIRED');
    must(count($argv) === 3 && preg_match('/^[a-f0-9]{32}$/D', $argv[1]) === 1 && in_array($argv[2], ['standard','large'], true), 'RUN_CONTEXT_INVALID');
    $nonce = $argv[1]; $large = $argv[2] === 'large'; $socket = '/run/ap124/mysql.sock';
    must(trim(file_get_contents('/run/ap124/owned-server-token')) === $nonce, 'SERVER_OWNERSHIP_TOKEN_MISMATCH');
    must(file_exists($socket), 'OWNED_SOCKET_MISSING');
    $root = dirname(__DIR__);
    $pins = json_decode(file_get_contents($root . '/SOURCE_PINS.json'), true, 512, JSON_THROW_ON_ERROR);
    foreach ($pins['files'] as $pin) {
        $path = $root . '/' . $pin['path'];
        must(filesize($path) === $pin['size_bytes'] && hash_file('sha256',$path) === $pin['sha256'], 'SOURCE_PIN_MISMATCH');
    }
    $server = new PDO('mysql:unix_socket='.$socket.';charset=utf8mb4','root','',
        [PDO::ATTR_ERRMODE=>PDO::ERRMODE_EXCEPTION,PDO::ATTR_TIMEOUT=>5,PDO::MYSQL_ATTR_LOCAL_INFILE=>false,PDO::MYSQL_ATTR_MULTI_STATEMENTS=>false]);
    $identity = $server->query('SELECT VERSION() AS version, @@skip_networking AS skip_networking, @@socket AS socket, @@datadir AS datadir')->fetch(PDO::FETCH_ASSOC);
    must(preg_match('/^8\.(0|4)\./', $identity['version']) === 1 && stripos($identity['version'],'MariaDB') === false, 'MYSQL_8_REQUIRED_NO_SUBSTITUTION');
    must((int)$identity['skip_networking'] === 1 && $identity['socket'] === $socket && rtrim($identity['datadir'],'/') === '/var/lib/mysql', 'SERVER_ISOLATION_MISMATCH');
    $databases = $server->query('SHOW DATABASES')->fetchAll(PDO::FETCH_COLUMN);
    must(count(array_diff($databases,['information_schema','mysql','performance_schema','sys'])) === 0, 'SERVER_NOT_FRESH');
    I::$schema = 'ap124_it_' . $nonce;
    $server->exec('CREATE DATABASE `'.I::$schema.'` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci');
    I::$control = connect($socket,I::$schema,'root',''); I::$second = connect($socket,I::$schema,'root','',false);
    $sql = file_get_contents($root . '/fixtures/owner_audit_source.sql');
    foreach (explode(';',$sql) as $statement) if (trim($statement)!=='') I::$control->exec($statement);
    I::$control->exec('CREATE TABLE ap124_synthetic_admins (id INT UNSIGNED NOT NULL PRIMARY KEY,name VARCHAR(120) NOT NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci');
    I::$control->exec('CREATE TABLE vs_dash_settings (k VARCHAR(64) PRIMARY KEY,v VARCHAR(255) NOT NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4');
    I::$control->exec("INSERT INTO vs_dash_settings (k,v) VALUES ('setup_mode','1'),('oa_on','1')");
    $password = bin2hex(random_bytes(24));
    $server->exec("CREATE USER 'ap124_reader'@'localhost' IDENTIFIED BY '".$password."'");
    $server->exec("GRANT SELECT ON `".I::$schema."`.* TO 'ap124_reader'@'localhost'");
    I::$reader = connect($socket,I::$schema,'ap124_reader',$password); unset($password); I::$db = I::$reader;
    define('VSDASH_ADMIN_TBL','ap124_synthetic_admins'); define('VSDASH_JOURNAL_RO',['accountant']);
    define('VSDASH_VIEWAS_TTL',1800); define('VSDASH_SET_DEF',['setup_mode'=>'1','oa_on'=>'0']);
    define('VSDASH_ROLE_T',['owner'=>'Owner','accountant'=>'Accountant','admin'=>'Admin','moderator'=>'Moderator','support'=>'Support','editor'=>'Editor','ads'=>'Ads']);
    $baseline = file_get_contents($root.'/sources/VsDashAccess.baseline.php');
    foreach (['VSDASH_SCOPES','VSDASH_OWNER_AREAS','VSDASH_FIN_IDLE'] as $constant) {
        must(preg_match("/define\\('".$constant."',[\\s\\S]*?\\);/",$baseline,$match) === 1,'CONSTANT_BOUNDARY_MISSING'); eval($match[0]);
    }
    $readerNames = ['vsdOAInteger','vsdOAReadOne','vsdOAReadRows','vsdOAWhere','vsdOACeiling','vsdOAActorLabel','vsdOAActors','vsdOAJson','vsdOAQuery','vsdShortName','vsdOAVerify','vsdOACsv','vsdOA'];
    $commonNames = ['vsdDb','vsdDay','vsdMsk','vsdBind','vsdOne','vsdRows','vsdViewAs'];
    $accessNames = ['vsdSet','vsdScopeNeeded','vsdGateOk','vsdGate','vsdOwnerArea'];
    $io = <<<'PHP'
function header(string $line,bool $replace=true,int $response_code=0):void { \I::$headers[]=$line; }
function fpassthru($stream):int|false { $meta=\stream_get_meta_data($stream);$stat=\fstat($stream);\I::$stream=['type'=>$meta['stream_type'],'size_bytes'=>$stat['size'],'configured_spill_threshold'=>2097152];return \fpassthru($stream); }
function error_log(string $message):bool { \I::$logs[]='application_adapter_error';return true; }
function session_status():int { return PHP_SESSION_ACTIVE; }
function session_start():bool { throw new \IntegrationAssertion('REAL_SESSION_FORBIDDEN'); }
PHP;
    foreach (['AP124MysqlRuntime'=>'runtime','AP124MysqlPackage'=>'package'] as $namespace=>$kind) {
        $functions = functionsFrom($root.'/candidate/VsDashAccess.'.$kind.'.php',$readerNames)
            .functionsFrom($root.'/sources/VsDash.php',$commonNames)
            .functionsFrom($root.'/sources/VsDashAccess.baseline.php',$accessNames)
            .functionsFrom($root.'/sources/_lk_common.php',['vslText']);
        $api=file_get_contents($root.'/candidate/admin-dash.'.$kind.'.php');
        $preStart=strpos($api,'/* ОТВЕТЫ ИГОРЯ 18-10 (п. 44)');$preEnd=strpos($api,'switch ($action)', $preStart);
        $ownerStart=strpos($api,"    case 'owner_audit': case 'owner_csv': case 'owner_verify':");$ownerEnd=strpos($api,"    case 'fin_summary':",$ownerStart);
        must($preStart!==false&&$preEnd!==false&&$ownerStart!==false&&$ownerEnd!==false,'OWNER_ROUTE_BOUNDARY_MISSING');
        $route='function runOwnerRoute(array $A,string $action,array $query=[]):void { $_GET=$query+["action"=>$action]; $_SERVER["REQUEST_METHOD"]="GET"; $GET=["owner_audit","owner_csv","owner_verify"];'.substr($api,$preStart,$preEnd-$preStart).'switch($action){'.substr($api,$ownerStart,$ownerEnd-$ownerStart).'}}';
        eval('namespace '.$namespace.'; use \\PDO; use \\RuntimeException; use \\Throwable; use \\DateTimeImmutable; use \\DateTimeZone; use \\VslFail; '.$io."\n".$functions."\n".$route);
    }
    $report['php']=PHP_VERSION; $report['engine']=['name'=>'MySQL','version'=>$identity['version'],'networking_disabled'=>true,'socket_only'=>true,'fresh_server'=>true];
    $report['real_mysql_for_synthetic_schema']=true;
    $report['source_pins_verified']=count($pins['files']);

    checkCase('DB01_native_JSON_InnoDB_schema_and_SELECT_only_reader',function():void {
        $columns=I::$control->query("SELECT COLUMN_NAME,DATA_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='vs_dash_owner_audit'")->fetchAll(PDO::FETCH_KEY_PAIR);
        same($columns['before_json'],'json','REAL_NATIVE_JSON_REQUIRED');same($columns['after_json'],'json','REAL_NATIVE_JSON_REQUIRED');
        same(I::$control->query("SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='vs_dash_owner_audit'")->fetchColumn(),'InnoDB','INNODB_REQUIRED');
        expectFailure(fn()=>I::$reader->exec("INSERT INTO vs_dash_settings (k,v) VALUES ('forbidden','x')"));
        I::$observations=['reader_grants_test'=>'SELECT_only','mysql_json_columns'=>true];
    });
    checkCase('DB02_UTC_INTERVAL_JOIN_with_native_emulated_and_stringified_PDO',function():void {
        clearData(); insertRows([syntheticRow(1,['at'=>'2024-02-28 23:59:59']),syntheticRow(2,['at'=>'2024-02-29 00:00:00']),syntheticRow(3,['at'=>'2024-02-29 23:59:59']),syntheticRow(4,['at'=>'2024-03-01 00:00:00']),syntheticRow(5,['admin_id'=>8])]);
        foreach ([false,true] as $emulated) foreach ([false,true] as $strings) {
            I::$reader->setAttribute(PDO::ATTR_EMULATE_PREPARES,$emulated);I::$reader->setAttribute(PDO::ATTR_STRINGIFY_FETCHES,$strings);
            foreach (['AP124MysqlRuntime','AP124MysqlPackage'] as $variant) {
                $data=invoke($variant,'vsdOAQuery',['admin'=>7,'section'=>'owner_audit','action'=>'view','from'=>'2024-02-29','to'=>'2024-02-29'],1);
                same(array_column($data['items'],'id'),[3,2],'UTC_DAY_REAL_INTERVAL');same($data['total'],2,'BOUND_FILTER_COUNT');
                same($data['items'][0]['at'],'01.03.2024 02:59:59','MSK_DISPLAY');same($data['items'][0]['who'],'Синтетический С.','LEFT_JOIN_NAME');
            }
        }
        I::$reader->setAttribute(PDO::ATTR_EMULATE_PREPARES,false);I::$reader->setAttribute(PDO::ATTR_STRINGIFY_FETCHES,false);
        I::$observations=['driver_modes'=>4,'variants'=>2,'utc_filter_msk_display'=>true];
    });
    checkCase('DB03_real_COUNT_pagination_and_empty_MAX',function():void {
        clearData();$empty=invoke('AP124MysqlRuntime','vsdOAQuery',[],1);same([$empty['total'],$empty['pages'],$empty['items']],[0,0,[]],'EMPTY_COUNT_MAX');
        insertRows(generatedRows(51));$data=invoke('AP124MysqlRuntime','vsdOAQuery',[],999);
        same([$data['total'],$data['pages'],$data['page'],array_column($data['items'],'id')],[51,2,2,[1]],'REAL_PAGINATION');
        $plan=I::$control->query('EXPLAIN SELECT o.*, a.name who FROM vs_dash_owner_audit o LEFT JOIN ap124_synthetic_admins a ON a.id=o.admin_id WHERE o.id<=51 ORDER BY o.id DESC LIMIT 50 OFFSET 0')->fetchAll(PDO::FETCH_ASSOC);
        I::$observations['explain']=array_map(fn($row)=>array_intersect_key($row,array_flip(['table','type','key','rows','Extra'])),$plan);
    });
    checkCase('DB04_DISTINCT_actors_deleted_names_and_501_limit',function():void {
        clearData();$rows=[];for($id=1;$id<=501;$id++)$rows[]=syntheticRow($id,['admin_id'=>$id]);$rows[]=syntheticRow(502,['admin_id'=>7]);insertRows($rows);
        $data=invoke('AP124MysqlRuntime','vsdOAActors');same(count($data['actors']),500,'ACTOR_LIMIT');same($data['actors_partial'],true,'ACTOR_PARTIAL');
        same($data['actors'][0]['label'],'Сотрудник #1 (имя недоступно)','DELETED_ACTOR_FALLBACK');
        same(count(array_unique(array_column($data['actors'],'id'))),500,'DISTINCT_ACTORS');
    });
    checkCase('DB05_real_PDO_errors_are_not_successful_empty',function():void {
        clearData();insertRows([syntheticRow(1)]);
        I::$control->exec('RENAME TABLE ap124_synthetic_admins TO ap124_synthetic_admins_held');
        try { expectFailure(fn()=>invoke('AP124MysqlRuntime','vsdOAQuery',[],1));expectFailure(fn()=>invoke('AP124MysqlRuntime','vsdOAActors')); }
        finally { I::$control->exec('RENAME TABLE ap124_synthetic_admins_held TO ap124_synthetic_admins'); }
        I::$control->exec('RENAME TABLE vs_dash_owner_audit TO vs_dash_owner_audit_held');
        try { expectFailure(fn()=>invoke('AP124MysqlRuntime','vsdOAVerify'));expectFailure(fn()=>invoke('AP124MysqlRuntime','vsdOAQuery',[],1)); }
        finally { I::$control->exec('RENAME TABLE vs_dash_owner_audit_held TO vs_dash_owner_audit'); }
        must(count(I::$logs)>=4,'REAL_ADAPTER_EXCEPTIONS_NOT_OBSERVED');
    });
    checkCase('DB06_chain_5001_real_rows_and_retained_anchor',function():void {
        clearData();$prev=str_repeat('a',64);$rows=[];
        for($id=1;$id<=5001;$id++) {
            $row=syntheticRow($id,['prev_hash'=>$prev]);$wire=array_slice($row,1,10,true);
            $row['hash']=hash('sha256',$prev.'|'.implode('|',array_map(fn($v)=>(string)$v,$wire)));
            $prev=$row['hash'];if($id===5001)$row['hash']=str_repeat('b',64);$rows[]=$row;
        }
        insertRows($rows);unset($rows);
        $short=invoke('AP124MysqlRuntime','vsdOAVerify');same([$short['checked'],$short['bad'],$short['partial'],$short['first_id'],$short['last_id']],[5000,0,true,1,5000],'PREFIX_COVERAGE');
        $full=invoke('AP124MysqlRuntime','vsdOAVerify',5001);same([$full['checked'],$full['bad'],$full['partial']],[5001,1,false],'TAIL_CORRUPTION_VISIBLE');
    });
    checkCase('DB07_committed_append_between_real_queries_respects_ceiling',function():void {
        clearData();insertRows(generatedRows(51));
        I::$hook=function(string $sql):void {if(str_starts_with($sql,'SELECT o.*')){I::$hook=null;insertRows([syntheticRow(52)],I::$second);}};
        $data=invoke('AP124MysqlRuntime','vsdOAQuery',[],1);
        same([$data['total'],$data['items'][0]['id']],[51,51],'APPEND_CHANGED_CEILING');
        same((int)I::$second->query('SELECT COUNT(*) FROM vs_dash_owner_audit')->fetchColumn(),52,'APPEND_NOT_COMMITTED');
        I::$observations['interleaving']='second_real_PDO_connection_committed_before_SELECT';
    });
    checkCase('DB08_committed_retention_between_COUNT_and_SELECT_fails_closed',function():void {
        clearData();insertRows(generatedRows(51));
        I::$hook=function(string $sql):void {if(str_starts_with($sql,'SELECT o.*')){I::$hook=null;I::$second->exec('DELETE FROM vs_dash_owner_audit WHERE id=1');}};
        expectFailure(fn()=>invoke('AP124MysqlRuntime','vsdOAQuery',[],1));
        same((int)I::$second->query('SELECT COUNT(*) FROM vs_dash_owner_audit')->fetchColumn(),50,'RETENTION_NOT_COMMITTED');
        I::$observations['interleaving']='second_real_PDO_connection_delete_before_SELECT_then_recount';
    });
    checkCase('DB09_CSV_real_PDO_and_php_temp_over_2MiB',function():void {
        clearData();$before=json_encode(['synthetic'=>str_repeat('я',1200)],JSON_UNESCAPED_UNICODE|JSON_THROW_ON_ERROR);
        insertRows(generatedRows(1001,['before_json'=>$before,'after_json'=>'false','target'=>'=SYNTHETIC_ONLY']));
        [$csv,$headers,$stream]=captureCsv(fn()=>invoke('AP124MysqlRuntime','vsdOACsv',[]));
        must(str_starts_with($csv,"\xEF\xBB\xBF"),'CSV_BOM');must(strlen($csv)>2097152,'CSV_TEMP_THRESHOLD_NOT_REACHED');
        must(in_array('X-Owner-Audit-Rows: 1001',$headers,true)&&in_array('X-Owner-Audit-Complete: 1',$headers,true),'CSV_RECEIPT');
        must(str_contains($csv,"'=SYNTHETIC_ONLY"),'CSV_FORMULA_GUARD');same($stream['size_bytes'],strlen($csv),'TEMP_REAL_SIZE');
        I::$observations=['rows'=>1001,'csv_bytes'=>strlen($csv),'csv_sha256'=>hash('sha256',$csv),'actual_stream'=>$stream,'disk_spill_independently_observed'=>false];unset($csv);
    });
    checkCase('DB10_JSON_validation_and_append_only_UPDATE_trigger',function():void {
        clearData();insertRows([syntheticRow(1)]);
        expectFailure(fn()=>I::$control->exec("UPDATE vs_dash_owner_audit SET target='forbidden' WHERE id=1"));
        same(I::$control->query('SELECT target FROM vs_dash_owner_audit WHERE id=1')->fetchColumn(),'Синтетическая строка 1','TRIGGER_DID_NOT_PROTECT');
        expectFailure(fn()=>insertRows([syntheticRow(2,['before_json'=>'{invalid'])]));
        same((int)I::$control->query('SELECT COUNT(*) FROM vs_dash_owner_audit')->fetchColumn(),1,'INVALID_JSON_STORED');
    });
    checkCase('DB11_real_writer_JSON_roundtrip_hash_contract',function():void {
        clearData();I::$db=I::$control;$before=['zz'=>1,'a'=>['second'=>2,'first'=>1]];$after=['value'=>false,'zero'=>0];
        invoke('AP124MysqlRuntime','vsdOA',['id'=>7,'role'=>'owner'],'owner_audit','change','Synthetic JSON roundtrip',$before,$after,true);
        $row=I::$control->query('SELECT before_json,after_json FROM vs_dash_owner_audit')->fetch(PDO::FETCH_ASSOC);
        must(is_array($row),'WRITER_DID_NOT_INSERT');I::$db=I::$reader;
        $checked=invoke('AP124MysqlRuntime','vsdOAVerify');
        I::$observations=['writer_inserted_rows'=>1,'before_json_text_changed_by_DB'=>$row['before_json']!==json_encode($before,JSON_UNESCAPED_UNICODE),
            'after_json_text_changed_by_DB'=>$row['after_json']!==json_encode($after,JSON_UNESCAPED_UNICODE),'verifier'=>$checked];
        must($checked['checked']===1&&$checked['bad']===0&&$checked['ok']===true,'WRITER_JSON_HASH_ROUNDTRIP_FAILED');
    });
    checkCase('DB12_owner_routes_on_real_DB_and_denial_before_reader',function():void {
        clearData();insertRows([syntheticRow(1)]);
        foreach(['AP124MysqlRuntime','AP124MysqlPackage'] as $variant) {
            I::$db=I::$control;$data=route($variant,'owner','owner_audit',['act'=>'view']);same($data['total'],1,'OWNER_ROUTE_SQL');
            I::$queries=[];expectFailure(fn()=>route($variant,'accountant','owner_csv'),'FORBIDDEN');same(I::$queries,[],'ACCOUNTANT_REACHED_DATABASE');
            I::$queries=[];expectFailure(fn()=>route($variant,'admin','owner_audit'),'NOT_FOUND');
            must(!array_filter(I::$queries,fn($sql)=>str_starts_with($sql,'SELECT o.*')||str_starts_with($sql,'SELECT DISTINCT o.admin_id')),'DENIED_ROLE_READ_AUDIT_ROWS');
        }
        I::$observations=['owner_routes'=>2,'accountant_csv_early_denial'=>2,'admin_reader_denial'=>2,'real_authentication'=>'NOT_RUN','denial_audit_synthetic_DB_only'=>true];
    });
    checkCase('DB13_BIGINT_beyond_JS_safe_integer_fails_closed',function():void {
        clearData();insertRows([syntheticRow(9007199254740992)]);
        expectFailure(fn()=>invoke('AP124MysqlRuntime','vsdOAQuery',[],1));
        same((string)I::$control->query('SELECT MAX(id) FROM vs_dash_owner_audit')->fetchColumn(),'9007199254740992','BIGINT_DRIVER_PRECISION');
    });
    checkCase('DB14_real_100001_row_export_limit',function()use($large):void {
        clearData();insertRows(generatedRows(100001));I::$headers=[];ob_start();
        try { expectFailure(fn()=>invoke('AP124MysqlRuntime','vsdOACsv',[]),'OWNER_AUDIT_EXPORT_LIMIT');same(ob_get_length(),0,'LIMIT_PARTIAL_CSV_BODY');same(I::$headers,[],'LIMIT_PARTIAL_HEADERS'); }
        finally { ob_end_clean(); }
        I::$observations=['seeded_rows'=>100001,'full_100000_export'=>'NOT_RUN'];
        if($large) {
            I::$control->exec('DELETE FROM vs_dash_owner_audit WHERE id=100001');
            [$csv,$headers,$stream]=captureCsv(fn()=>invoke('AP124MysqlRuntime','vsdOACsv',[]));
            must(in_array('X-Owner-Audit-Rows: 100000',$headers,true),'FULL_LIMIT_ROWS');
            I::$observations['full_100000_export']=['status'=>'PASS','bytes'=>strlen($csv),'stream'=>$stream];unset($csv);
        }
    });
    foreach($pins['files'] as $pin)must(hash_file('sha256',$root.'/'.$pin['path'])===$pin['sha256'],'SOURCE_CHANGED');
    $report['source_pins_unchanged']=true;$report['results']=I::$results;
    $report['passed']=count(array_filter(I::$results,fn($row)=>$row['status']==='PASS'));
    $report['failed']=count(I::$results)-$report['passed'];$report['case_groups']=count(I::$results);
    $report['status']=$report['failed']===0?'PASSED':'FAILED_CONTRACT';
    $report['peak_php_memory_bytes']=memory_get_peak_usage(true);
    $report['coverage_boundaries']=['Real PDO/MySQL queries on synthetic-only tables; no SQL response doubles.',
        'Interleavings use a second real committed PDO connection scheduled before selected statements, not uncontrolled production concurrency.',
        'Session/rate/alarm/HTTP reply boundaries remain synthetic. No actual OTP, browser or hosting request.',
        'CSV uses actual php://temp and output stream; HTTP headers are recorded, disk spill is not independently observed.',
        'MySQL JSON writer/hash mismatch is a failing integration contract if reproduced; no production fix is made here.'];
} catch(Throwable $error) {
    $report['status']='FAILED_SETUP';$report['error_type']=get_class($error);
    $report['error_code']=$error instanceof IntegrationAssertion?$error->getMessage():'INTEGRATION_SETUP_EXCEPTION';
    if($error instanceof PDOException)$report['sqlstate']=preg_match('/^[A-Z0-9]{5}$/',(string)$error->getCode())?(string)$error->getCode():'UNKNOWN';
}
echo json_encode($report,JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES|JSON_PRETTY_PRINT|JSON_THROW_ON_ERROR),"\n";
exit($report['status']==='PASSED'?0:2);
