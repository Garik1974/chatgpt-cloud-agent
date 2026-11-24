<?php
/** Saved drafts publish or edit the owner's listing atomically; every changed listing returns to moderation. */
declare(strict_types=1);

function vspSetting(PDO $pdo, string $key): ?string {
    $st=vsfQuery($pdo,'SELECT v FROM vs_settings WHERE k = ? LIMIT 1',[$key]);
    $value=$st->fetchColumn();
    return is_string($value)?$value:null;
}
function vspPositiveSetting(PDO $pdo, string $key): int {
    $value=vspSetting($pdo,$key);
    if (!is_string($value) || preg_match('/^[1-9][0-9]{0,2}$/D',$value)!==1) vsfFail(503,'PUBLICATION_NOT_READY','Публикация требует настройки');
    return (int)$value;
}
function vspLegalVersion(PDO $pdo): string {
    $st=vsfQuery($pdo,"SELECT version FROM vs_legal_versions WHERE slug = 'publication-consent' AND published_at <= UTC_TIMESTAMP() ORDER BY published_at DESC,version DESC LIMIT 1");
    $rows=$st->fetchAll(PDO::FETCH_COLUMN);
    if (count($rows)!==1 || !is_string($rows[0]) || !preg_match('/^[A-Za-z0-9._-]{1,32}$/D',$rows[0])) vsfFail(503,'CONSENT_NOT_READY','Согласие на публикацию требует настройки');
    return $rows[0];
}
function vspIpMask(string $ip): string {
    $packed=@inet_pton($ip);
    if (!is_string($packed)) vsfFail(503,'CONSENT_NOT_READY','Не удалось безопасно записать согласие');
    if (strlen($packed)===4) return substr($packed,0,3)."\0";
    if (strlen($packed)===16) return substr($packed,0,6).str_repeat("\0",10);
    vsfFail(503,'CONSENT_NOT_READY','Не удалось безопасно записать согласие');
}
function vspCurrentConsent(PDO $pdo, int $uid, bool $lock = false): ?array {
    $sql="SELECT id,action,doc_version FROM vs_consents WHERE user_id = ? AND type = 'publication' ORDER BY created_at DESC,id DESC LIMIT 1".($lock?' FOR UPDATE':'');
    $row=vsfQuery($pdo,$sql,[$uid])->fetch(PDO::FETCH_ASSOC);
    return $row?:null;
}
function vspConsent(PDO $pdo, int $uid, bool $accepted): string {
    $version=vspLegalVersion($pdo); $current=vspCurrentConsent($pdo,$uid,true);
    if (($current['action']??null)==='given') return (string)$current['doc_version'];
    if (!$accepted) vsfFail(422,'BAD_INPUT','Подтвердите согласие на публикацию');
    $details=json_encode(['doc'=>'publication-consent','source'=>'listing_form','given_at'=>gmdate('Y-m-d\TH:i:s\Z')],JSON_UNESCAPED_UNICODE|JSON_THROW_ON_ERROR);
    $st=vsfQuery($pdo,'INSERT INTO vs_consents (user_id,type,action,doc_version,details,ip,user_agent) VALUES (?,\'publication\',\'given\',?,?,?,?)',
        [$uid,$version,$details,vspIpMask((string)($_SERVER['REMOTE_ADDR']??'')),mb_substr((string)($_SERVER['HTTP_USER_AGENT']??''),0,255)]);
    if ($st->rowCount()!==1) throw new PDOException('Publication consent not stored');
    return $version;
}
function vspCategoryStandard(array $schema): void {
    $kind=(string)($schema['category']['kind']??'');
    $group=mb_strtolower((string)($schema['category']['group']??''));
    if ($kind==='auto_cars' || str_contains($kind,'vehicle') || str_contains($kind,'resume') || str_contains($group,'транспорт') || str_contains($group,'работа'))
        vsfFail(503,'CATEGORY_TERM_PENDING','Для этой категории срок публикации ещё подключается');
}
function vspPublishReady(PDO $pdo): array {
    $days=vspPositiveSetting($pdo,'tariff.listing_days.default');
    $version=vspLegalVersion($pdo);
    return ['days'=>$days,'consent_version'=>$version];
}
/** Existing placement is retained; an edit never reserves a new term or resets paid rights. */
function vspEditTerm(PDO $pdo,array $listing,int $uid,array $schema): void {
    $expiry=$listing['expires_at']; $now=gmdate('Y-m-d H:i:s');
    if (is_string($expiry) && $expiry>$now) return;
    if ($expiry!==null) vsfFail(409,'TERM_ENDED','Срок публикации закончился. Для нового размещения верните объявление в поиск');
    $ext=vsfQuery($pdo,'SELECT limit_key,placement_source,first_published_at FROM vs_listing_ext WHERE listing_id = ? AND user_id = ? FOR UPDATE',[(int)$listing['id'],$uid])->fetch(PDO::FETCH_ASSOC);
    if (!in_array((string)$listing['status'],['draft','moderation','rejected'],true) || !$ext || $ext['limit_key']!=='standard' || $ext['placement_source']!=='free' || $ext['first_published_at']!==null)
        vsfFail(409,'PUBLICATION_NOT_READY','Срок публикации требует проверки');
    vspCategoryStandard($schema);
}
/** Replace only this form's public filter dictionaries; other modules' indexes survive. */
function vspIndexFields(PDO $pdo,int $listingId,array $schema,array $clean): void {
    $managed=[];
    foreach($schema['fields']??[] as $field) if (($field['pick_save']??'')==='code' && empty($field['private']) && is_string($field['pick']??null)) {
        foreach(defined('VSDF_PARAMS')?VSDF_PARAMS:[] as $parameter) if (($parameter['src']??'')==='idx' && ($parameter['dict']??null)===$field['pick']) $managed[$field['pick']]=true;
    }
    if (!$managed) return;
    $names=array_keys($managed); sort($names,SORT_STRING); $marks=implode(',',array_fill(0,count($names),'?'));
    // Dictionary writers lock parent dictionaries first, then their items in the same order.
    $parents=vsfQuery($pdo,"SELECT id,name FROM vs_dict WHERE name IN ($marks) ORDER BY id FOR UPDATE",$names)->fetchAll(PDO::FETCH_ASSOC);
    if (count($parents)!==count($names)) vsfFail(422,'BAD_INPUT','Справочник поля изменился. Обновите страницу');
    $pairs=[];
    foreach(vsAddDictPairs($schema,(array)($clean['f']??[])) as $pair) if (isset($managed[$pair[0]])) $pairs[$pair[0]][$pair[1]]=true;
    $total=0;
    foreach($parents as $parent) {
        $codes=array_keys($pairs[$parent['name']]??[]); if (!$codes) continue; sort($codes,SORT_STRING); $total+=count($codes);
        if ($total>80) vsfFail(422,'BAD_INPUT','Слишком много значений справочников');
        $in=implode(',',array_fill(0,count($codes),'?'));
        $found=vsfQuery($pdo,"SELECT id,code FROM vs_dict_item WHERE dict_id = ? AND code IN ($in) ORDER BY id FOR UPDATE",array_merge([(int)$parent['id']],$codes))->fetchAll(PDO::FETCH_ASSOC);
        if (count($found)!==count($codes)) vsfFail(422,'BAD_INPUT','Значение справочника изменилось. Обновите страницу');
    }
    vsfQuery($pdo,"DELETE FROM vs_listing_dict WHERE listing_id = ? AND dict IN ($marks)",array_merge([$listingId],$names));
    foreach($pairs as $dict=>$codes) foreach(array_keys($codes) as $code)
        vsfQuery($pdo,'INSERT INTO vs_listing_dict (listing_id,dict,code) VALUES (?,?,?)',[$listingId,$dict,$code]);
}
function vspSubmittedData(array $data,array $clean,array $photos,bool $edited): string {
    unset($data['_vs_form']);
    foreach(['title','description','price','cond','bargain','qty','contact','autorenew'] as $field) if (array_key_exists($field,$clean)) $data[$field]=$clean[$field];
    $data['f']=array_merge((array)($clean['f']??[]),(array)($clean['private']??[]));
    $data['photos']=$photos;
    $data['_vs_form']=['v'=>1,'state'=>'submitted','edited'=>$edited];
    $json=json_encode($data,JSON_UNESCAPED_UNICODE|JSON_THROW_ON_ERROR);
    if (strlen($json)>60000) vsfFail(413,'TOO_BIG','Черновик слишком большой');
    return $json;
}
/** A disabled geocoder must not erase verified address parts when the owner edits other fields. */
function vspKeepLocationParts(?array $location,array $listing): ?array {
    if ($location===null) return null;
    $samePoint=static function($a,$b):bool {return $a===null||$b===null?$a===$b:abs((float)$a-(float)$b)<0.0000005;};
    $oldCity=$listing['loc_city_id']??$listing['city_id'];
    if ((int)($location['city_id']??0)===(int)$oldCity && (string)($location['city']??'')===(string)($listing['loc_city']??'')
        && (string)($location['address']??'')===(string)($listing['loc_address']??'')
        && $samePoint($location['lat']??null,$listing['loc_lat']) && $samePoint($location['lng']??null,$listing['loc_lng'])) {
        foreach(['street','house','district','metro'] as $part) if ($listing['loc_'.$part]!==null) $location[$part]=$listing['loc_'.$part];
    }
    return $location;
}
function vspPublish(int $uid, array $input): array {
    $draftId=vsfId($input['draft_id']??null); $requestedId=vsfOptionalId($input['listing_id']??null);
    return vsfAtomic(static function(PDO $pdo) use($uid,$input,$draftId,$requestedId): array {
        $user=vsfUser($pdo,$uid,true);
        if (empty($user['email_verified_at'])) vsfFail(409,'EMAIL_REQUIRED','Сначала подтвердите электронную почту');
        vspPublishReady($pdo);
        $draft=vsfQuery($pdo,"SELECT id,listing_id,data FROM vs_addad_drafts WHERE id = ? AND user_id = ? AND kind = 'draft' FOR UPDATE",[$draftId,$uid])->fetch(PDO::FETCH_ASSOC);
        if (!$draft) vsfFail(404,'NOT_FOUND','Черновик не найден');
        $data=vsfDraftData((string)$draft['data']); $meta=$data['_vs_form']??null; unset($data['_vs_form']);
        $editing=false; $ctx=null; $listingId=$draft['listing_id']===null?null:(int)$draft['listing_id'];
        if ($listingId!==null) {
            $listing=vsfListing($pdo,$uid,$listingId,true);
            if ($requestedId!==null && $requestedId!==$listingId) vsfFail(409,'DRAFT_CONFLICT','Черновик относится к другому объявлению');
            $editing=is_array($meta) && ($meta['v']??null)===1 && ($meta['state']??null)==='editing';
            if (!$editing) return ['id'=>$listingId,'url'=>'/account/ads/','status'=>(string)$listing['status'],'duplicate'=>true,'edited'=>!empty($meta['edited'])];
            if ($requestedId!==$listingId) vsfFail(409,'DRAFT_CONFLICT','Укажите объявление для правки');
            $ctx=vsfEditContext($pdo,$uid,$listingId,true); $listing=$ctx['listing'];
            if (($meta['base']??null)!==$ctx['revision'] || !hash_equals($ctx['revision'],vsfRevision($input['revision']??null)))
                vsfFail(409,'EDIT_CONFLICT','Объявление изменилось. Обновите страницу и проверьте данные');
            if (!hash_equals(hash('sha256',(string)$draft['data']),vsfRevision($input['draft_revision']??null,'DRAFT_CONFLICT')))
                vsfFail(409,'DRAFT_CONFLICT','Черновик изменился. Сохраните изменения ещё раз');
        } elseif ($requestedId!==null) vsfFail(409,'DRAFT_CONFLICT','Черновик относится к другому объявлению');
        $categoryId=vsfId($data['category_id']??null); $schema=vsfSchema($categoryId);
        if ($editing) {
            if ($categoryId!==(int)$listing['category_id']) vsfFail(409,'CATEGORY_LOCKED','Категорию существующего объявления менять нельзя');
            vspEditTerm($pdo,$listing,$uid,$schema);
        } else vspCategoryStandard($schema);
        $profile=vsfProfile($uid);
        if (empty($profile['phone_ok']) && ($data['contact']??'')!=='chat') vsfFail(409,'PHONE_REQUIRED','Без подтверждённого телефона выберите «Только чат»');
        [$clean,$errors,$top]=vsAddClean($uid,$data,$schema,$profile,$listingId??0);
        if ($errors) throw new VslFail(422,$top?:'BAD_INPUT',['fields'=>$errors],'Проверьте поля объявления');
        $location=vslLocNormalize($uid,$data['location']??null,$categoryId);
        if (empty($location['ok'])) throw new VslFail(422,'BAD_INPUT',['location'=>$location['errors']??[]],'Проверьте место сделки');
        $photos=vsfPhotoList($clean['photos']??[]); $photoRows=vsfPhotoRows($pdo,$uid,$photos,$listingId,true);
        $consentVersion=vspConsent($pdo,$uid,!empty($data['consent']));
        $location['data']=vsLocBindCity($location['data']);
        if ($editing) $location['data']=vspKeepLocationParts($location['data'],$listing);
        $cityId=$location['data']['city_id']??($editing?$listing['city_id']:null); $now=gmdate('Y-m-d H:i:s');
        if ($editing) {
            vsfQuery($pdo,"UPDATE ads SET city_id = ?,title = ?,description = ?,price = ?,status = 'moderation',hidden = 1,updated_at = ? WHERE id = ? AND user_id = ?",
                [$cityId,$clean['title'],$clean['description'],$clean['price'],$now,$listingId,$uid]);
            $keep=array_fill_keys(array_column($photos,'id'),true);
            foreach($ctx['photos'] as $old) if (!isset($keep[(int)$old['id']])) {
                $unlinked=vsfQuery($pdo,'UPDATE vs_addad_photos SET listing_id = NULL WHERE id = ? AND user_id = ? AND listing_id = ?',[(int)$old['id'],$uid,$listingId]);
                if ($unlinked->rowCount()!==1) vsfFail(409,'PHOTO_CONFLICT','Фотография уже изменена');
            }
        } else {
            $st=vsfQuery($pdo,'INSERT INTO ads (user_id,category_id,city_id,title,description,price,status,hidden,views,created_at,updated_at,published_at,expires_at,social_ok,social_ok_at,unpublished_at) VALUES (?,?,?,?,?,?,\'moderation\',1,0,?,?,NULL,NULL,0,NULL,NULL)',
                [$uid,$categoryId,$cityId,$clean['title'],$clean['description'],$clean['price'],$now,$now]);
            if ($st->rowCount()!==1) throw new PDOException('Moderation listing not stored');
            $listingId=(int)$pdo->lastInsertId(); if ($listingId<1) throw new PDOException('Listing ID missing');
            vsfQuery($pdo,"INSERT INTO vs_listing_ext (listing_id,user_id,seller_kind,limit_key,photos_limit,placement_source,updated_at) VALUES (?,?,?,'standard',10,'free',?)",
                [$listingId,$uid,in_array($clean['kind']??'own',['own','resale'],true)?$clean['kind']:'own',$now]);
        }
        foreach ($photos as $position=>$photo) {
            $old=$photoRows[$photo['id']];
            if ($old['listing_id']===null) {
                $up=vsfQuery($pdo,'UPDATE vs_addad_photos SET listing_id = ?,position = ?,rotation = ? WHERE id = ? AND user_id = ? AND listing_id IS NULL',[$listingId,$position,$photo['rot'],$photo['id'],$uid]);
                if ($up->rowCount()!==1) vsfFail(409,'PHOTO_CONFLICT','Фотография уже используется');
            } else {
                vsfQuery($pdo,'UPDATE vs_addad_photos SET position = ?,rotation = ? WHERE id = ? AND user_id = ? AND listing_id = ?',[$position,$photo['rot'],$photo['id'],$uid,$listingId]);
            }
        }
        vslLocStore($uid,$listingId,$location['data']);
        vspIndexFields($pdo,$listingId,$schema,$clean);
        $json=vspSubmittedData($data,$clean,$photos,$editing);
        $linked=vsfQuery($pdo,"UPDATE vs_addad_drafts SET listing_id = ?,data = ?,updated_at = ? WHERE id = ? AND user_id = ? AND kind = 'draft' AND ".($editing?'listing_id = ?':'listing_id IS NULL'),
            array_merge([$listingId,$json,$now,$draftId,$uid],$editing?[$listingId]:[]));
        if ($linked->rowCount()!==1) vsfFail(409,'DRAFT_CONFLICT','Черновик уже отправлен');
        return ['id'=>$listingId,'url'=>'/account/ads/','status'=>'moderation','edited'=>$editing,'term_starts'=>$editing?'unchanged':'after_approval','consent_version'=>$consentVersion];
    });
}
