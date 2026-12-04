<?php
declare(strict_types=1);
if (!defined('VIKSALE_CLIENT_ENTRY')) { http_response_code(404); exit; }
require_once __DIR__ . '/NativeRegistrationValidation.php';
require_once dirname(__DIR__,2) . '/private/client-registration-adapter.php';

/** Native package47 private/email path adapted to actual user_accounts; no staff/financial imports. */
final class ClientRegistrationAdapter
{
    private const SLUGS = ['agreement','personal-data-consent','privacy-policy'];
    private const TTL = 900;

    private static function fail(string $code): never { throw new RuntimeException($code); }
    private static function session(): void
    { if (session_status()!==PHP_SESSION_ACTIVE) self::fail('REG_SESSION_REQUIRED'); }

    private static function schema(PDO $pdo): void
    {
        $required = [
            'user_accounts'=>['id'=>'int','email'=>'varchar(120)','password_hash'=>'varchar(255)',
                'display_name'=>'varchar(100)','phone'=>'varchar(50)','phone_verified_at'=>'datetime',
                'phone_unverified'=>'varchar(16)','email_verified_at'=>'datetime','email_norm_hash'=>'char(64)',
                'public_id'=>'int unsigned','created_at'=>'datetime','is_active'=>'tinyint','is_verified'=>'tinyint',
                'seller_type'=>"enum('private','company')"],
            'vs_consents'=>['id'=>'bigint unsigned','user_id'=>'bigint unsigned','type'=>null,'action'=>null,
                'doc_version'=>'varchar(32)','details'=>'json','ip'=>'varbinary(16)','user_agent'=>'varchar(255)','created_at'=>'datetime'],
            'vs_legal_versions'=>['slug'=>'varchar(48)','version'=>'varchar(20)','sha256'=>'char(64)',
                'title'=>'varchar(160)','body'=>'mediumtext','published_at'=>'datetime'],
            'vs_phone_quarantine'=>['phone_hash'=>'char(64)','kind'=>"enum('phone','email')",'user_id'=>'bigint unsigned','until'=>'datetime'],
            'vs_lk_audit'=>['id'=>'bigint unsigned','user_id'=>'bigint unsigned','action'=>'varchar(64)',
                'meta'=>'json','ip'=>'varbinary(16)','created_at'=>'datetime'],
        ];
        $marks=implode(',',array_fill(0,count($required),'?'));
        $query=$pdo->prepare("SELECT TABLE_NAME,ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN ($marks)");
        $query->execute(array_keys($required));$engines=$query->fetchAll(PDO::FETCH_KEY_PAIR);
        foreach ($required as $table=>$_) if (($engines[$table]??'')!=='InnoDB') self::fail('REG_SCHEMA_UNAVAILABLE');
        $query=$pdo->prepare("SELECT TABLE_NAME,COLUMN_NAME,COLUMN_TYPE,IS_NULLABLE,COLUMN_DEFAULT,COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN ($marks)");
        $query->execute(array_keys($required));$columns=[];
        foreach ($query as $row) {
            $row['COLUMN_TYPE']=preg_replace('/\b(tinyint|int|bigint)\(\d+\)/','$1',strtolower((string)$row['COLUMN_TYPE']));
            $columns[$row['TABLE_NAME']][$row['COLUMN_NAME']]=$row;
        }
        foreach ($required as $table=>$fields) foreach ($fields as $field=>$type) {
            if (!isset($columns[$table][$field]) || ($type!==null && $columns[$table][$field]['COLUMN_TYPE']!==$type)) self::fail('REG_SCHEMA_UNAVAILABLE');
        }
        foreach (['terms','pd_processing'] as $kind) if (!str_contains($columns['vs_consents']['type']['COLUMN_TYPE'],"'".$kind."'")) self::fail('REG_CONSENT_TYPE');
        if (!str_contains($columns['vs_consents']['action']['COLUMN_TYPE'],"'given'")) self::fail('REG_CONSENT_ACTION');
        foreach (['phone','phone_verified_at','phone_unverified','email_norm_hash','public_id'] as $field) {
            if ($columns['user_accounts'][$field]['IS_NULLABLE']!=='YES') self::fail('REG_NULLABLE_CONTRACT');
        }
        foreach (['is_active'=>'1','is_verified'=>'0','seller_type'=>'private'] as $field=>$value) {
            if ((string)$columns['user_accounts'][$field]['COLUMN_DEFAULT']!==$value) self::fail('REG_DEFAULT_CONTRACT');
        }
        if (($columns['user_accounts']['email']['COLLATION_NAME']??'')!=='utf8mb4_unicode_ci') self::fail('REG_EMAIL_COLLATION_CONTRACT');
        $query=$pdo->prepare("SELECT TABLE_NAME,INDEX_NAME,NON_UNIQUE,GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX SEPARATOR ',') AS cols FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN (?,?,?) GROUP BY TABLE_NAME,INDEX_NAME,NON_UNIQUE");
        $query->execute(['user_accounts','vs_legal_versions','vs_phone_quarantine']);$indexes=[];
        foreach ($query as $row) $indexes[$row['TABLE_NAME']][]=[(int)$row['NON_UNIQUE'],(string)$row['cols']];
        foreach (['user_accounts'=>[[0,'id'],[0,'email'],[0,'public_id'],[1,'email_norm_hash']],
            'vs_legal_versions'=>[[0,'slug,version']],'vs_phone_quarantine'=>[[1,'phone_hash,until']]] as $table=>$sets) {
            foreach ($sets as $set) if (!in_array($set,$indexes[$table]??[],true)) self::fail('REG_INDEX_CONTRACT');
        }
    }

    /** Published DB editions only. Existing review HTML/draft files are never consulted. */
    private static function documents(PDO $pdo): array
    {
        $query=$pdo->prepare('SELECT slug,version,sha256,title,body,published_at FROM vs_legal_versions WHERE slug=? AND published_at<=UTC_TIMESTAMP() ORDER BY published_at DESC,version DESC LIMIT 1');
        $documents=[];
        foreach (self::SLUGS as $slug) {
            $query->execute([$slug]);$row=$query->fetch();
            if (!$row || !is_string($row['version']) || $row['version']==='' || mb_strlen($row['version'])>20
                || !is_string($row['body']) || $row['body']==='' || !mb_check_encoding($row['body'],'UTF-8')
                || !preg_match('/^[a-f0-9]{64}$/Di',(string)$row['sha256'])
                || !hash_equals(strtolower((string)$row['sha256']),hash('sha256',$row['body']))) self::fail('REG_LEGAL_NOT_PUBLISHED');
            $documents[$slug]=$row;
        }
        return $documents;
    }

    private static function snapshot(array $documents): array
    {
        $snapshot=[];
        foreach (self::SLUGS as $slug) $snapshot[$slug]=['version'=>$documents[$slug]['version'],'sha256'=>strtolower($documents[$slug]['sha256'])];
        return $snapshot;
    }

    private static function ready(): array
    {
        $pdo=clientRegistrationDatabase();self::schema($pdo);
        $documents=self::documents($pdo);clientRegistrationPolicyContract();
        return [$pdo,$documents];
    }

    public static function preflight(): array
    {
        try { self::ready(); return ['ready'=>true,'reason'=>null,'published_documents'=>3,'native_norm_verified'=>true,
            'mode'=>'HOSTED_NATIVE_EMAIL','new_email_domain'=>null,'alias_dedup_connected'=>true,'database_writes'=>0]; }
        catch (Throwable $error) {
            $message=$error instanceof RuntimeException?$error->getMessage():'';
            return ['ready'=>false,'reason'=>preg_match('/^REG_[A-Z0-9_]{1,60}$/D',$message)?$message:'REG_DATABASE_UNAVAILABLE',
                'published_documents'=>null,'native_norm_verified'=>false,'mode'=>'HOSTED_NATIVE_EMAIL',
                'new_email_domain'=>null,'alias_dedup_connected'=>false,'database_writes'=>0];
        }
    }

    private static function requireReady(): array
    {
        try { return self::ready(); }
        catch (Throwable) { vslErr(503,'REGISTRATION_UNAVAILABLE','Регистрация пока недоступна: её условия ещё не подключены'); }
    }

    private static function email(string $raw): string
    {
        // Preserve the proven target: never silently truncate 254 chars into the legacy VARCHAR120.
        if (!mb_check_encoding($raw,'UTF-8') || mb_strlen($raw)>120 || $raw!==mb_strtolower(trim($raw))
            || !filter_var($raw,FILTER_VALIDATE_EMAIL) || preg_match('~[<>()"\s]~',$raw)) vslErr(422,'BAD_EMAIL','Проверьте e-mail: не больше 120 символов');
        return $raw;
    }

    private static function normHash(string $email): ?string
    {
        clientRegistrationPolicyContract(); self::email($email);
        return clientRegistrationNativeHash('norm_hash', $email);
    }

    private static function quarantineHash(string $email): string
    {
        return clientRegistrationNativeHash('quarantine_hash', $email);
    }

    private static function emailFree(PDO $pdo,string $email,?string $normHash,string $quarantineHash,bool $lock=false): void
    {
        $query=$pdo->prepare('SELECT id FROM user_accounts WHERE email=?'.($normHash!==null?' OR email_norm_hash=?':'').' LIMIT 1'.($lock?' FOR UPDATE':''));
        $query->execute($normHash!==null?[$email,$normHash]:[$email]);
        if ($query->fetchColumn()!==false) vslErr(409,'EMAIL_UNAVAILABLE','Этот адрес сейчас нельзя использовать. Укажите другой адрес.');
        $query=$pdo->prepare("SELECT 1 FROM vs_phone_quarantine WHERE phone_hash=? AND kind='email' AND `until`>UTC_TIMESTAMP() LIMIT 1".($lock?' FOR SHARE':''));
        $query->execute([$quarantineHash]);
        if ($query->fetchColumn()!==false) vslErr(409,'EMAIL_UNAVAILABLE','Этот адрес сейчас нельзя использовать. Укажите другой адрес.');
    }

    /** Called for the actual login/registration page, before displaying its document links. */
    public static function pageContext(): ?array
    {
        self::session();
        try { [, $documents]=self::ready(); }
        catch (Throwable) { unset($_SESSION['client_reg_page']);return null; }
        $snapshot=self::snapshot($documents);
        $previous=$_SESSION['client_reg_page']??null;
        if (is_array($previous) && self::currentContext($previous,$snapshot)) return $previous;
        $context=['nonce'=>bin2hex(random_bytes(32)),'at'=>time(),'documents'=>$snapshot];
        $_SESSION['client_reg_page']=$context;
        return $context;
    }

    public static function documentUrl(array $context,string $slug): string
    {
        if (!in_array($slug,self::SLUGS,true) || !isset($context['documents'][$slug]['version'])) self::fail('REG_DOCUMENT_SLUG');
        return '/account/legal/'.$slug.'?v='.rawurlencode($context['documents'][$slug]['version']);
    }

    public static function document(string $slug,string $version): array
    {
        $pdo=clientRegistrationDatabase();
        if (!in_array($slug,self::SLUGS,true) || $version==='') vslErr(404,'NOT_FOUND');
        $query=$pdo->prepare('SELECT slug,version,sha256,title,body,published_at FROM vs_legal_versions WHERE slug=? AND version=? AND published_at<=UTC_TIMESTAMP() LIMIT 1');
        $query->execute([$slug,$version]);$row=$query->fetch();
        if (!$row || !hash_equals(strtolower((string)$row['sha256']),hash('sha256',(string)$row['body']))) vslErr(404,'NOT_FOUND');
        return $row;
    }

    private static function currentContext(array $page,array $snapshot): bool
    {
        if (!is_string($page['nonce']??null) || ($page['documents']??null)!==$snapshot) return false;
        if ((int)($page['at']??0)>=time()-self::TTL) return true;
        $sent=$_SESSION['client_reg_sent']??null;
        if (!is_array($sent) || ($sent['nonce']??null)!==$page['nonce'] || ($sent['documents']??null)!==$snapshot) return false;
        return (int)($sent['privacy_at']??0)>=time()-VSR_CODE_TTL
            || self::currentProof((string)($sent['email']??''),$page);
    }

    private static function currentProof(string $email,array $page): bool
    {
        $new=$_SESSION['vse_new']??null;
        $sent=$_SESSION['client_reg_sent']??null;
        return is_array($new) && is_array($sent) && ($new['ch']??null)==='email'
            && ($new['to']??null)===$email && ($sent['email']??null)===$email
            && (int)($new['at']??0)>=time()-self::TTL && (int)($new['proof_id']??0)>0
            && ($new['nonce']??null)===$page['nonce'] && ($sent['nonce']??null)===$page['nonce']
            && ($new['documents']??null)===$page['documents'] && ($sent['documents']??null)===$page['documents'];
    }

    /** Validate registration consent before native OTP dispatch. Existing-only login omits the context. */
    public static function privacyContext(array $input): ?array
    {
        self::session();
        if (!array_key_exists('registration_context',$input)) return null;
        [, $documents]=self::requireReady();$page=$_SESSION['client_reg_page']??null;
        if (($input['privacy']??null)!==true || !is_array($page) || !is_string($input['registration_context'])
            || !self::currentContext($page,self::snapshot($documents))
            || !hash_equals($page['nonce'],$input['registration_context'])) vslErr(409,'VERSION_CHANGED','Документы обновились. Обновите страницу и отметьте согласие заново.');
        return $page;
    }

    /** Replace the previous proof only after native send succeeded. */
    public static function privacySent(string $email,?array $page): void
    {
        unset($_SESSION['client_reg_sent'],$_SESSION['vse_new']);
        if ($page===null) return;
        $_SESSION['client_reg_sent']=['email'=>$email,'nonce'=>$page['nonce'],'documents'=>$page['documents'],'privacy_at'=>time()];
    }

    public static function canResumeCode(string $email): bool
    {
        $sent=$_SESSION['client_reg_sent']??null;
        if ($sent===null) return true; // Existing-only login had no registration document context.
        if (!is_array($sent) || ($sent['email']??null)!==$email) return false;
        try { [, $documents]=self::ready(); }
        catch (Throwable) { return false; }
        return ($sent['documents']??null)===self::snapshot($documents);
    }

    public static function resume(string $email): ?array
    {
        $page=$_SESSION['client_reg_page']??null;
        $new=$_SESSION['vse_new']??null;
        if (!is_array($page) || !is_array($new) || !is_string($page['nonce']??null) || !isset($page['documents'])
            || !self::currentProof($email,$page)) return null;
        try { [, $documents]=self::ready(); }
        catch (Throwable) { return null; }
        return $page['documents']===self::snapshot($documents) ? self::registrationStep() : null;
    }

    /** Called only after native email code verifier; additionally verifies the real consumed row. */
    public static function afterProof(string $email): array
    {
        self::session();
        if (currentUserId()>0) vslErr(409,'ALREADY_LOGGED','Вы уже вошли в аккаунт');
        [$pdo,$documents]=self::requireReady();$email=self::email($email);
        $sent=$_SESSION['client_reg_sent']??null;$pending=$_SESSION['vse_login']??null;
        if (!is_array($sent) || ($sent['email']??null)!==$email || !is_array($pending)
            || ($pending['ch']??null)!=='email' || ($pending['to']??null)!==$email
            || time()-(int)($sent['privacy_at']??0)>600 || ($sent['documents']??null)!==self::snapshot($documents)) vslErr(409,'ENTER_EXPIRED','Начните вход заново');
        $since=gmdate('Y-m-d H:i:s',(int)$pending['at']-2);
        $query=db()->prepare("SELECT id FROM vs_reg_codes WHERE sess_hash=? AND channel='email' AND target_hash=? AND status='used' AND used_at>=? AND created_at>=? ORDER BY id DESC LIMIT 1");
        $query->execute([vsrSessHash(),vsrHmac('email|'.$email),$since,$since]);
        $proofId=(int)($query->fetchColumn()?:0);
        if ($proofId<1) vslErr(409,'NOT_VERIFIED','Получите и подтвердите новый код');
        self::emailFree($pdo,$email,self::normHash($email),self::quarantineHash($email));
        $_SESSION['vse_new']=['ch'=>'email','to'=>$email,'at'=>time(),'proof_id'=>$proofId,'nonce'=>$sent['nonce'],'documents'=>$sent['documents']];
        return self::registrationStep();
    }

    private static function registrationStep(): array
    {
        return ['known'=>false,'channel'=>'email','need'=>'phone','flags'=>['business_card'=>false,'ref_field'=>false,'password'=>false,'helper'=>false,'email_required'=>false],
            'terms'=>[],'ref'=>null,'registration_scope'=>'HOSTED_NATIVE_EMAIL','alias_dedup_connected'=>true];
    }

    private static function publicId(PDO $pdo,int $uid): int
    {
        $query=$pdo->prepare('UPDATE user_accounts SET public_id=? WHERE id=? AND public_id IS NULL');
        for ($try=0;$try<8;$try++) {
            $publicId=random_int(100000000,999999999);
            try { $query->execute([$publicId,$uid]);if ($query->rowCount()===1) return $publicId;self::fail('REG_PUBLIC_ID_STATE'); }
            catch (PDOException $error) { if ((string)$error->getCode()!=='23000') throw $error; }
        }
        self::fail('REG_PUBLIC_ID_COLLISION');
    }

    private static function consent(PDO $pdo,int $uid,string $type,array $documents,int $at): void
    {
        $slug=$type==='terms'?'agreement':'personal-data-consent';
        $details=['via'=>'enter','doc'=>$slug,'policy_version'=>$documents['privacy-policy']['version'],
            'doc_sha256'=>$documents[$slug]['sha256'],'policy_sha256'=>$documents['privacy-policy']['sha256'],
            'given_at'=>gmdate('Y-m-d\TH:i:s\Z',$at)];
        if ($type==='terms') $details['policy_ack']=true;
        $mask=clientRegIpMask((string)($_SERVER['REMOTE_ADDR']??''));
        if ($mask===null) self::fail('REG_IP_CONTEXT');
        $query=$pdo->prepare('INSERT INTO vs_consents (user_id,type,action,doc_version,details,ip,user_agent) VALUES (?,?,?,?,?,?,?)');
        $query->execute([$uid,$type,'given',$documents[$slug]['version'],json_encode($details,JSON_THROW_ON_ERROR|JSON_UNESCAPED_UNICODE),$mask,
            mb_substr((string)($_SERVER['HTTP_USER_AGENT']??''),0,255)]);
        if ($query->rowCount()!==1) self::fail('REG_CONSENT_INSERT');
    }

    public static function register(array $input): array
    {
        self::session();
        if (currentUserId()>0) vslErr(409,'ALREADY_LOGGED','Вы уже вошли в аккаунт');
        vslRateIp('register',10,3600);vsrRateSess('register',10,3600);
        [$pdo,$documents]=self::requireReady();$new=$_SESSION['vse_new']??null;$sent=$_SESSION['client_reg_sent']??null;
        if (!is_array($new) || ($new['ch']??null)!=='email' || !is_string($new['to']??null)
            || time()-(int)($new['at']??0)>self::TTL || (int)($new['proof_id']??0)<1 || !is_array($sent)
            || ($sent['email']??null)!==$new['to'] || ($sent['nonce']??null)!==($new['nonce']??null)) vslErr(409,'ENTER_EXPIRED','Получите и подтвердите новый код');
        if (($input['agree_privacy']??null)!==true || ($input['agree_terms']??null)!==true) vslErr(422,'CONSENT_REQUIRED','Нужны две отдельные отметки согласия');
        if (!is_string($input['registration_context']??null) || !hash_equals((string)$new['nonce'],$input['registration_context'])
            || ($new['documents']??null)!==self::snapshot($documents)) vslErr(409,'VERSION_CHANGED','Документы обновились. Обновите страницу и примите их заново.');
        $allowed=['kind','name','phone','agree_privacy','agree_terms','registration_context','ref_code','helper'];
        foreach ($input as $key=>$value) if (!in_array($key,$allowed,true) || is_array($value) || is_object($value)) vslErr(400,'BAD_INPUT');
        if (($input['kind']??null)!=='private') vslErr(503,'BUSINESS_UNAVAILABLE','Регистрация бизнеса пока недоступна');
        if (isset($input['ref_code']) && $input['ref_code']!=='') vslErr(503,'REFERRAL_UNAVAILABLE','Промокоды пока не подключены');
        $name=clientRegName($input['name']??null);if ($name===null) vslErr(422,'BAD_NAME','Имя — от 2 до 40 букв, пробел и дефис');
        if (!is_string($input['phone']??null) || strlen($input['phone'])>64) vslErr(422,'BAD_PHONE','Введите мобильный номер');
        $phone=clientRegPhone($input['phone']);if ($phone===null || !preg_match('/^\+79\d{9}$/D',$phone)) vslErr(422,'BAD_PHONE','Номер: +7 и 10 цифр, мобильный');
        $email=self::email($new['to']);$normHash=self::normHash($email);$quarantineHash=self::quarantineHash($email);
        $lock='vsreg:'.substr($quarantineHash,0,50);$query=$pdo->prepare('SELECT GET_LOCK(?,3)');$query->execute([$lock]);
        if ((int)$query->fetchColumn()!==1) vslErr(503,'BUSY','Повторите немного позже');
        $uid=0;$publicId=0;
        try {
            $pdo->exec('SET TRANSACTION ISOLATION LEVEL SERIALIZABLE');
            $pdo->beginTransaction();
            if ($new['documents']!==self::snapshot(self::documents($pdo))) vslErr(409,'VERSION_CHANGED','Документы обновились. Примите их заново.');
            self::emailFree($pdo,$email,$normHash,$quarantineHash,true);
            $passwordHash=password_hash(bin2hex(random_bytes(32)),PASSWORD_DEFAULT);
            $query=$pdo->prepare('INSERT INTO user_accounts (phone,phone_verified_at,phone_unverified,email,email_verified_at,email_norm_hash,display_name,password_hash,created_at) VALUES (NULL,NULL,?,?,UTC_TIMESTAMP(),?,?,?,UTC_TIMESTAMP())');
            $query->execute([$phone,$email,$normHash,$name,$passwordHash]);unset($passwordHash);
            $uid=(int)$pdo->lastInsertId();if ($uid<1 || $query->rowCount()!==1) self::fail('REG_CUSTOMER_INSERT');
            $publicId=self::publicId($pdo,$uid);
            self::consent($pdo,$uid,'pd_processing',$new['documents'],(int)$sent['privacy_at']);
            self::consent($pdo,$uid,'terms',$new['documents'],time());
            $device=is_string($_COOKIE['vs_did']??null)?clientRegDeviceId():null;
            $meta=json_encode(['channel'=>'email','reg_device_id'=>$device],JSON_THROW_ON_ERROR);
            $pdo->prepare('INSERT INTO vs_lk_audit (user_id,action,meta,ip,created_at) VALUES (?,\'register\',?,?,UTC_TIMESTAMP())')
                ->execute([$uid,$meta,inet_pton((string)($_SERVER['REMOTE_ADDR']??''))?:null]);
            $query=$pdo->prepare('SELECT id,email,display_name,is_active,email_verified_at FROM user_accounts WHERE id=? LIMIT 1');
            $query->execute([$uid]);$customer=$query->fetch();
            if (!$customer || (int)$customer['is_active']!==1 || empty($customer['email_verified_at'])) self::fail('REG_CREATED_CUSTOMER_STATE');
            $pdo->commit();
        } catch (Throwable $error) {
            if ($pdo->inTransaction()) $pdo->rollBack();
            if ($error instanceof PDOException && (string)$error->getCode()==='23000') vslErr(409,'EMAIL_UNAVAILABLE','Этот адрес сейчас нельзя использовать. Укажите другой адрес.');
            throw $error;
        } finally { $query=$pdo->prepare('SELECT RELEASE_LOCK(?)');$query->execute([$lock]); }
        // A committed customer is real. Open the ordinary customer session only after commit.
        if (!session_regenerate_id(true)) self::fail('REG_SESSION_ROTATION');
        $_SESSION['user_account_id']=$uid;
        $_SESSION['customer_identity']=['id'=>$uid,'binding'=>clientBinding($customer)];
        unset($_SESSION['vse_new'],$_SESSION['vse_login'],$_SESSION['vse_privacy_at'],$_SESSION['vsr_code_sess'],
            $_SESSION['client_reg_page'],$_SESSION['client_reg_sent'],$_SESSION['phone_verified'],$_SESSION['vsr_email_ok'],
            $_SESSION['csrf']['client_auth'],$_SESSION['csrf']['client_outbox'],$_SESSION['customer_outbox']);
        // The customer commit and native session assignment have both completed.
        \VikSale\Board\Client\DraftIntentScope::clear($_SESSION);
        \VikSale\Board\Client\DraftIntentScope::bind($_SESSION, $uid);
        clientRecordPlacementDevice($uid);
        \VikSale\Board\CustomerSecurity\ClientSecurityLocal::emailLogin($uid);
        return ['ok'=>true,'existing'=>false,'kind'=>'private','next'=>clientConsumePostLoginReturn(),'public_id'=>$publicId,
            'public_id_show'=>clientRegPublicIdShow($publicId),'email_masked'=>vsrMaskEmail($email),
            'email_verified'=>true,'email_required'=>false,'phone_pending'=>true,'via'=>'email',
            'bonus'=>null,'bonus_available'=>false,'ref'=>['applied'=>false,'bonus'=>null],'terms'=>[],
            'registration_scope'=>'HOSTED_NATIVE_EMAIL','alias_dedup_connected'=>true];
    }
}
