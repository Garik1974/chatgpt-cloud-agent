<?php
/** Working listing form: private drafts, moderated publication and owned listing edits. */
declare(strict_types=1);
// Existing cron and library callers keep their public helper contract.
if (defined('VSADD_LIB_ONLY')) {
    require_once __DIR__ . '/lk-addad-legacy-lib.php';
    return;
}
require_once __DIR__ . '/_lk_common.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/listings/VsListingForm.php';
require_once $_SERVER['DOCUMENT_ROOT'] . '/lib/listings/VsListingPublish.php';
if (!defined('VSADD_LIB_ONLY')) define('VSADD_LIB_ONLY',true);
require_once __DIR__ . '/lk-addad-legacy-lib.php';
if (!defined('VSLOC_LIB_ONLY')) define('VSLOC_LIB_ONLY',true);
require_once __DIR__ . '/lk-location.php';

$path = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
if (!is_string($path) || !preg_match('#\A/api/v7/lk/addad/(config|schema|draft|draft-delete|photo|publish|hold|video|improve|similar)\z#D', $path, $match)) vslErr(404,'NOT_FOUND');
$act = $match[1]; $method = $_SERVER['REQUEST_METHOD'] ?? '';
$get = in_array($act,['config','schema','similar'],true);
if ($method !== ($get?'GET':'POST')) vslErr(405,'METHOD');
$uid = vslUid();
try {
    vsfUser(db(),$uid);
    if (!$get) {
        $host = strtolower((string)($_SERVER['HTTP_HOST'] ?? ''));
        $origin = strtolower((string)($_SERVER['HTTP_ORIGIN'] ?? ''));
        if (!preg_match('/\A[A-Za-z0-9.-]+(?::[0-9]{1,5})?\z/D',$host) || !hash_equals('https://'.$host,$origin)) vslErr(403,'ORIGIN');
        if (!csrfCheck((string)($_SERVER['HTTP_X_CSRF_TOKEN'] ?? ''))) vslErr(403,'CSRF');
    }
    if ($act === 'config') {
        vslRate('addad_config',$uid,120,600);
        $id = vsfOptionalId($_GET['id'] ?? null);
        $selectedDraft = vsfOptionalId($_GET['draft_id'] ?? null);
        if ($id !== null && $selectedDraft !== null) vslErr(422,'BAD_INPUT','Укажите объявление или отдельный черновик');
        $edit = $id !== null ? vsfEditConfig($uid,$id) : null;
        $listing = $edit['listing'] ?? null;
        $p = vsfProfile($uid); $draft = $edit !== null ? $edit['draft'] : vsfDraftLoad($uid,null,$selectedDraft); $ready=vspPublishReady(db());
        $phone = preg_replace('/\D/','',$p['phone']) ?? '';
        $mask = strlen($phone)===11?'+7 '.$phone[1].'•• •••-'.substr($phone,7,2).'-'.substr($phone,9,2):'';
        $flags = array_fill_keys(['ai_text','video','video_upload','similar','wholesale','delivery','returns','autorenew','kind_of_ad','promo_offer'],false);
        $hints = json_decode((string)@file_get_contents(__DIR__.'/addad_hints.json'),true);
        if (!is_array($hints)) $hints=[];
        unset($hints['_about']);
        foreach ($hints as $key=>$parts) {
            $hints[$key]=array_values(array_filter((array)$parts,static fn($text)=>is_string($text) && !str_contains($text,'{term}') && !str_contains($text,'{term_auto}')));
        }
        vslOk(['flags'=>$flags,'categories'=>vsfCategories(),
            'user'=>['business'=>$p['business'],'phone'=>$mask,'phone_ok'=>$p['phone_ok'],'email_ok'=>!empty(vsfUser(db(),$uid)['email_verified_at']),
                'chat_only_without_phone'=>!$p['phone_ok'],
                'contact_way'=>$p['contact_way'],'phone_mode'=>$p['phone_mode'],'calls_ok'=>$p['calls_ok'],'first_listing'=>$p['first_listing']],
            'limits'=>['max_photos'=>10,'title_max'=>80,'desc_max'=>5000],
            // The current form reads `default`; keep `default_days` for older clients.
            'media'=>null,'terms'=>[
                'default'=>$ready['days'],
                'auto_mileage'=>$ready['days'],
                'default_days'=>$ready['days'],
                'starts'=>$listing !== null ? 'unchanged' : 'after_approval',
            ],
            'delivery'=>null,'ai'=>null,'wh_template'=>null,'hints'=>$hints,'listing'=>$listing,'draft'=>$draft,
            'publishing'=>['available'=>true,'reason'=>null,'message'=>'Объявление будет скрыто до проверки администратором']]);
    }
    if ($act === 'schema') {
        vslRate('addad_schema',$uid,120,600);
        $schema=vsfSchema(vsfId($_GET['category_id'] ?? null)); $schema['placement']=null;
        vslOk($schema);
    }
    if ($act === 'draft') {
        $in=vslInput(); vslRate('addad_draft',$uid,20,60);
        vslOk(vsfDraftSave($uid,$in));
    }
    if ($act === 'draft-delete') {
        $in=vslInput(); vslRate('addad_draft_delete',$uid,20,60);
        vslOk(vsfDraftDelete($uid,vsfId($in['id'] ?? null)));
    }
    if ($act === 'photo') {
        if (stripos((string)($_SERVER['CONTENT_TYPE'] ?? ''),'multipart/form-data;')!==0) vslErr(415,'BAD_FILE');
        vslOk(vsfPhotoUpload($uid,is_array($_FILES['photo'] ?? null)?$_FILES['photo']:[]));
    }
    if ($act === 'publish') {
        $in=vslInput(); vslRate('addad_publish',$uid,10,600);
        $published = vspPublish($uid,$in);
        // City bindings are committed; refresh public suggestions for creates and edits.
        if (empty($published['duplicate']) && function_exists('vscityFlush')) {
            try { vscityFlush(); }
            catch (Throwable $e) { error_log('VikSale city cache flush failed'); }
        }
        // vspPublish has committed; idempotent replays do not create another source event.
        if (empty($published['duplicate']) && empty($published['edited']) && (int)($published['id'] ?? 0) > 0) {
            try {
                if (feature('dash.enabled')) {
                    require_once dirname(__DIR__, 2) . '/lib/dash/VsDash.php';
                    vsdAdSource((int)$published['id'], $uid);
                }
            } catch (Throwable $e) { error_log('dash59 published activity: ' . get_class($e)); }
        }
        vslOk($published);
    }
    if (!$get) vslInput();
    if ($act === 'hold') vslErr(503,'FEATURE_PENDING','Платные места и отложенная публикация ещё подключаются');
    vslErr(503,'FEATURE_PENDING','Эта возможность ещё подключается');
} catch (VslFail $error) {
    vslErr($error->http,$error->codeStr,$error->msg,$error->details);
} catch (PDOException $error) {
    error_log('VikSale listing form: database operation failed');
    vslErr(503,'FORM_DATABASE','Не удалось загрузить или сохранить черновик. Попробуйте ещё раз');
}
