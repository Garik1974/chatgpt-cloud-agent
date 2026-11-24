<?php
/** Listing form foundation. Load after _lk_common.php; this file has no HTTP dispatcher.
 * No publication, placement reservation, consent writes, billing or external requests.
 */
declare(strict_types=1);

function vsfFail(int $http, string $code, string $message): never { throw new VslFail($http, $code, [], $message); }
function vsfId($value): int {
    if (is_int($value) && $value > 0) return $value;
    if (is_string($value) && preg_match('/^[1-9][0-9]*$/D', $value) === 1 && (strlen($value) < strlen((string)PHP_INT_MAX) || (strlen($value) === strlen((string)PHP_INT_MAX) && strcmp($value, (string)PHP_INT_MAX) <= 0))) return (int)$value;
    vsfFail(422, 'BAD_ID', 'Некорректный номер записи');
}
function vsfOptionalId($value): ?int { return $value === null || $value === '' || $value === 0 ? null : vsfId($value); }
function vsfQuery(PDO $pdo, string $sql, array $args = []): PDOStatement {
    $st = $pdo->prepare($sql);
    if (!$st || !$st->execute($args)) throw new PDOException('Listing form query failed');
    return $st;
}
function vsfAtomic(callable $fn) {
    $pdo = db();
    if ($pdo->inTransaction()) throw new PDOException('Unexpected listing form transaction');
    if (!$pdo->beginTransaction()) throw new PDOException('Listing form transaction unavailable');
    try { $out = $fn($pdo); if (!$pdo->commit()) throw new PDOException('Listing form commit failed'); return $out; }
    catch (Throwable $error) { if ($pdo->inTransaction()) $pdo->rollBack(); throw $error; }
}
function vsfUser(PDO $pdo, int $uid, bool $lock = false): array {
    if ($uid < 1) vsfFail(401, 'AUTH', 'Войдите в аккаунт');
    $row = vsfQuery($pdo, 'SELECT id,account_type,email_verified_at,phone,phone_verified_at,status FROM users WHERE id = ?' . ($lock ? ' FOR UPDATE' : ''), [$uid])->fetch(PDO::FETCH_ASSOC);
    if (!$row || $row['status'] !== 'active') vsfFail(403, 'ACCOUNT_UNAVAILABLE', 'Аккаунт недоступен');
    return $row;
}
function vsfListing(PDO $pdo, int $uid, int $id, bool $lock = false): array {
    $row = vsfQuery($pdo, 'SELECT id,category_id,status,hidden,title,description,price,city_id,created_at,updated_at,published_at,expires_at,unpublished_at,loc_city_id,loc_city,loc_address,loc_street,loc_house,loc_district,loc_metro,loc_lat,loc_lng,loc_pub_lat,loc_pub_lng,loc_visibility,loc_service,loc_zones,loc_address_id FROM ads WHERE id = ? AND user_id = ?' . ($lock ? ' FOR UPDATE' : ''), [$id,$uid])->fetch(PDO::FETCH_ASSOC);
    if (!$row) vsfFail(404, 'NOT_FOUND', 'Объявление не найдено');
    return $row;
}
/** A submitted snapshot is immutable; edit drafts use a server-owned envelope. */
function vsfDraftData(string $raw): array {
    if (strlen($raw)>60000) vsfFail(503,'DRAFT_UNAVAILABLE','Черновик требует проверки');
    try { $data=json_decode($raw,true,32,JSON_THROW_ON_ERROR); } catch(Throwable $e) { vsfFail(503,'DRAFT_UNAVAILABLE','Черновик требует проверки'); }
    if (!is_array($data)) vsfFail(503,'DRAFT_UNAVAILABLE','Черновик требует проверки');
    return $data;
}
function vsfFormStateSql(): string {
    return "CASE WHEN JSON_VALID(data) THEN COALESCE(JSON_UNQUOTE(JSON_EXTRACT(data,'$._vs_form.state')),'') ELSE '' END";
}
function vsfEditable(array $listing): void {
    $status=(string)$listing['status'];
    if (!in_array($status,['draft','moderation','rejected','published','active','closed','archived','expired'],true)
        || (in_array($status,['published','active'],true) && (int)$listing['hidden']!==0))
        vsfFail(409,'BAD_STATUS','Это объявление сейчас нельзя редактировать');
}
function vsfRevision($value, string $code='EDIT_CONFLICT'): string {
    if (!is_string($value) || preg_match('/^[a-f0-9]{64}$/D',$value)!==1)
        vsfFail(409,$code,'Обновите страницу объявления и проверьте данные');
    return $value;
}
/** Read only the owner's ad, submitted fields and ordered photos. No public response uses this data. */
function vsfEditContext(PDO $pdo,int $uid,int $id,bool $lock=false): array {
    $listing=vsfListing($pdo,$uid,$id,$lock); vsfEditable($listing);
    $state=vsfFormStateSql();
    $source=vsfQuery($pdo,"SELECT id,data,updated_at FROM vs_addad_drafts WHERE user_id = ? AND listing_id = ? AND kind = 'draft' AND ($state) <> 'editing' ORDER BY id DESC LIMIT 1".($lock?' FOR UPDATE':''),[$uid,$id])->fetch(PDO::FETCH_ASSOC);
    $photos=vsfQuery($pdo,'SELECT id,user_id,file,listing_id,position,rotation FROM vs_addad_photos WHERE listing_id = ? AND user_id = ? ORDER BY position,id LIMIT 101'.($lock?' FOR UPDATE':''),[$id,$uid])->fetchAll(PDO::FETCH_ASSOC);
    if (count($photos)>100) vsfFail(503,'PHOTO_UNAVAILABLE','Фотографии объявления требуют проверки');
    $revision=hash('sha256',json_encode([$listing,$source?[(int)$source['id'],hash('sha256',(string)$source['data'])]:null,$photos],JSON_UNESCAPED_UNICODE|JSON_THROW_ON_ERROR));
    return ['listing'=>$listing,'source'=>$source?:null,'photos'=>$photos,'revision'=>$revision];
}
function vsfListingLocation(array $listing): ?array {
    if (trim((string)($listing['loc_city']??''))==='') return null;
    $zones=json_decode((string)($listing['loc_zones']??'[]'),true); $districts=[];
    if (is_array($zones)) foreach($zones as $zone) if (is_array($zone) && isset($zone['id'])) $districts[]=(int)$zone['id'];
    return ['mode'=>($listing['loc_service']??'none')==='none'?'goods':'services','city'=>(string)$listing['loc_city'],
        'city_id'=>$listing['loc_city_id']!==null?(int)$listing['loc_city_id']:($listing['city_id']!==null?(int)$listing['city_id']:null),
        'address'=>(string)($listing['loc_address']??''),'lat'=>$listing['loc_lat']===null?null:(float)$listing['loc_lat'],
        'lng'=>$listing['loc_lng']===null?null:(float)$listing['loc_lng'],'visibility'=>(string)$listing['loc_visibility'],
        'service'=>(string)$listing['loc_service'],'districts'=>$districts,'address_id'=>$listing['loc_address_id']===null?null:(int)$listing['loc_address_id'],'save_address'=>false];
}
function vsfEditConfig(int $uid,int $id): array {
    $pdo=db(); vsfUser($pdo,$uid); $ctx=vsfEditContext($pdo,$uid,$id); $listing=$ctx['listing'];
    $data=$ctx['source']?vsfDraftData((string)$ctx['source']['data']):[]; unset($data['_vs_form']);
    $data=vsfDraftValue($data);
    $data['category_id']=(int)$listing['category_id']; $data['title']=(string)$listing['title'];
    $data['description']=(string)($listing['description']??''); $data['price']=$listing['price']===null?'':(string)$listing['price'];
    $data['location']=vsfListingLocation($listing);
    $photoList=array_map(static fn($r)=>['id'=>(int)$r['id'],'rot'=>(int)$r['rotation']],$ctx['photos']);
    $data['photos']=vsfPhotosOut($uid,$photoList,$id);
    $draft=null; $stale=false; $state=vsfFormStateSql();
    $rows=vsfQuery($pdo,"SELECT id,data,updated_at FROM vs_addad_drafts WHERE user_id = ? AND listing_id = ? AND kind = 'draft' AND ($state) = 'editing' ORDER BY updated_at DESC,id DESC LIMIT 21",[$uid,$id])->fetchAll(PDO::FETCH_ASSOC);
    foreach($rows as $row) {
        $pending=vsfDraftData((string)$row['data']); $meta=$pending['_vs_form']??null;
        if (!is_array($meta) || ($meta['v']??null)!==1 || ($meta['base']??null)!==$ctx['revision']) { $stale=true; continue; }
        unset($pending['_vs_form']); $pending=vsfDraftValue($pending);
        [$pending['photos'],$missing]=vsfDraftPhotos($uid,(array)($pending['photos']??[]),$id);
        if ($missing) vsfFail(422,'BAD_PHOTOS','Фотография в черновике недоступна. Проверьте сохранённые фотографии');
        $pending['category_id']=(int)$listing['category_id']; $data=$pending;
        $draft=['id'=>(int)$row['id'],'data'=>$data,'saved_at'=>vslMsk($row['updated_at']),
            'revision'=>hash('sha256',(string)$row['data']),'missing_photo_ids'=>[],'missing_photo_count'=>0];
        break;
    }
    return ['listing'=>['id'=>$id,'status'=>(string)$listing['status'],'category_locked'=>true,'data'=>$data,
        'revision'=>$ctx['revision'],'stale_draft_preserved'=>$stale,'expires_at'=>$listing['expires_at']], 'draft'=>$draft];
}

/** Internal profile: phone must be masked by the HTTP config adapter. */
function vsfProfile(int $uid): array {
    $pdo = db(); $u = vsfUser($pdo, $uid);
    $last = vsfQuery($pdo, "SELECT action FROM vs_consents WHERE user_id = ? AND type = 'publication' ORDER BY created_at DESC,id DESC LIMIT 1", [$uid])->fetchColumn();
    $given = $last === 'given';
    $out = ['business'=>$u['account_type']==='business', 'phone'=>(string)($u['phone'] ?? ''), 'phone_ok'=>!empty($u['phone_verified_at']), 'first_listing'=>!$given, 'publication_consent'=>$given, 'contact_way'=>null, 'phone_mode'=>null, 'calls_ok'=>null];
    if (function_exists('vscContactGet')) {
        $c = vscContactGet($uid);
        if (is_array($c)) {
            $out['contact_way'] = in_array($c['contact_mode'] ?? '', ['both','calls','chat'], true) ? $c['contact_mode'] : null;
            $out['phone_mode'] = is_string($c['phone_mode'] ?? null) ? $c['phone_mode'] : null;
            if ($out['phone_mode'] !== null && function_exists('vscCallsPossible')) $out['calls_ok'] = vscCallsPossible($out['phone_mode']);
        }
    }
    return $out;
}
function vsfTree(): array {
    $rows = vsfQuery(db(), 'SELECT id,parent_id,name,slug,active FROM categories ORDER BY sort,id LIMIT 5001')->fetchAll(PDO::FETCH_ASSOC);
    if (count($rows) > 5000) vsfFail(503, 'CATEGORIES_UNAVAILABLE', 'Справочник категорий требует проверки');
    $nodes = []; $parents = [];
    foreach ($rows as $r) { $id = (int)$r['id']; $r['id'] = $id; $r['parent_id'] = (int)($r['parent_id'] ?? 0); $nodes[$id] = $r; if ($r['parent_id']) $parents[$r['parent_id']] = true; }
    return [$nodes,$parents];
}
function vsfAncestry(array $nodes, int $id): array {
    $path = []; $seen = [];
    while ($id > 0) {
        if (isset($seen[$id]) || count($path) >= 16 || !isset($nodes[$id]) || (int)$nodes[$id]['active'] !== 1) return [];
        $seen[$id] = true; $path[] = $nodes[$id]; $id = (int)$nodes[$id]['parent_id'];
    }
    return $path;
}
function vsfCategories(): array {
    [$nodes,$parents] = vsfTree(); $out = [];
    foreach ($nodes as $id=>$node) {
        if ($node['parent_id'] === 0 || isset($parents[$id]) || !($path = vsfAncestry($nodes,$id))) continue;
        $root = $path[count($path)-1];
        $out[] = ['id'=>$id,'title'=>(string)$node['name'],'group'=>(string)$root['name']];
    }
    return $out;
}
function vsfSchema(int $categoryId): array {
    if ($categoryId < 1) vsfFail(422,'BAD_ID','Выберите категорию');
    [$nodes,$parents] = vsfTree(); $path = vsfAncestry($nodes,$categoryId);
    if (!$path || count($path) < 2 || isset($parents[$categoryId])) vsfFail(404,'NOT_FOUND','Конечная категория не найдена');
    foreach ($path as $node) if ($node['slug'] === 'ishchu-rabotu') vsfFail(503,'SCHEMA_PENDING','Поля резюме ещё подключаются');
    $file = rtrim((string)($_SERVER['DOCUMENT_ROOT'] ?? ''), '/\\') . '/api/v7/addad_schemas.json';
    if (!is_file($file) || filesize($file) > 2000000) vsfFail(503,'SCHEMA_PENDING','Поля категории ещё подключаются');
    try { $schemas = json_decode((string)file_get_contents($file), true, 32, JSON_THROW_ON_ERROR); }
    catch (Throwable $e) { vsfFail(503,'SCHEMA_PENDING','Поля категории ещё подключаются'); }
    $kind = null;
    foreach ($path as $node) if (isset($schemas['kind_map'][(string)$node['slug']])) { $kind = $schemas['kind_map'][(string)$node['slug']]; break; }
    // An unresolved top-level category must not pretend to be a goods form.
    if ($kind === null && count($path) > 1) $kind = $schemas['kind_default'] ?? null;
    $schema = is_string($kind) ? ($schemas['kinds'][$kind] ?? null) : null;
    if (!is_array($schema) || !is_array($schema['fields'] ?? null) || !is_array($schema['blocks'] ?? null)) vsfFail(503,'SCHEMA_PENDING','Поля категории ещё подключаются');
    $root = $path[count($path)-1];
    return ['category'=>['id'=>$categoryId,'title'=>(string)$path[0]['name'],'group'=>(string)$root['name'],'kind'=>$kind], 'blocks'=>$schema['blocks'], 'fields'=>array_values($schema['fields'])];
}
/** Partial drafts are not publication validation. Preserve bounded data without truncation. */
function vsfDraftValue($value, int $depth = 0, ?int &$budget = null) {
    if ($budget === null) $budget = 1500;
    if (--$budget < 0 || $depth > 6) vsfFail(413,'TOO_BIG','Черновик слишком большой');
    if (is_array($value)) {
        if (count($value) > 200) vsfFail(413,'TOO_BIG','Слишком много полей черновика');
        $out = [];
        foreach ($value as $key=>$item) {
            if (is_string($key) && (!mb_check_encoding($key,'UTF-8') || mb_strlen($key)>40 || preg_match('/[\x00-\x1F\x7F]/',$key))) vsfFail(422,'BAD_INPUT','Некорректное поле черновика');
            $out[$key] = vsfDraftValue($item,$depth+1,$budget);
        }
        return $out;
    }
    if (is_string($value)) {
        if (!mb_check_encoding($value,'UTF-8') || mb_strlen($value)>5000) vsfFail(413,'TOO_BIG','Слишком длинный текст черновика');
        return trim(strip_tags(preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}\x{FEFF}]/u','',$value) ?? ''));
    }
    if ($value === null || is_bool($value) || is_int($value) || (is_float($value) && is_finite($value))) return $value;
    vsfFail(422,'BAD_INPUT','Некорректные данные черновика');
}
function vsfPhotoList(array $photos): array {
    if (count($photos)>100 || ($photos && array_keys($photos)!==range(0,count($photos)-1))) vsfFail(422,'BAD_PHOTOS','Некорректный список фотографий');
    $out=[]; $seen=[];
    foreach ($photos as $p) {
        if (!is_array($p)) vsfFail(422,'BAD_PHOTOS','Некорректная фотография');
        if (!empty($p['up'])) vsfFail(409,'PHOTO_UPLOAD_PENDING','Дождитесь загрузки фотографий');
        $id=vsfId($p['id']??null); $rot=$p['rot']??0;
        if (isset($seen[$id]) || !is_int($rot) || !in_array($rot,[0,90,180,270],true)) vsfFail(422,'BAD_PHOTOS','Проверьте порядок и поворот фотографий');
        $seen[$id]=true; $out[]=['id'=>$id,'rot'=>$rot];
    }
    return $out;
}
function vsfPhotoFileAvailable(string $file): bool {
    if (preg_match('/^[A-Za-z0-9_-]{8,59}\.webp$/D',$file)!==1) return false;
    $root=realpath((string)($_SERVER['DOCUMENT_ROOT']??''));
    if ($root===false) return false;
    $dir=realpath($root.'/uploads/ads/new');
    $expected=$root.DIRECTORY_SEPARATOR.'uploads'.DIRECTORY_SEPARATOR.'ads'.DIRECTORY_SEPARATOR.'new';
    if ($dir===false || $dir!==$expected) return false;
    $path=$dir.DIRECTORY_SEPARATOR.$file; clearstatcache(true,$path); $resolved=realpath($path);
    return $resolved!==false && dirname($resolved)===$dir && !is_link($path) && is_file($path);
}
function vsfPhotoRows(PDO $pdo, int $uid, array $photos, ?int $listingId, bool $lock = false): array {
    if (!$photos) return [];
    $ids=array_column($photos,'id'); sort($ids,SORT_NUMERIC); $marks=implode(',',array_fill(0,count($ids),'?'));
    $rows=vsfQuery($pdo,"SELECT id,user_id,file,listing_id FROM vs_addad_photos WHERE id IN ($marks) ORDER BY id".($lock?' FOR UPDATE':''),$ids)->fetchAll(PDO::FETCH_ASSOC);
    if (count($rows)!==count($ids)) vsfFail(422,'BAD_PHOTOS','Одна из фотографий недоступна');
    $out=[];
    foreach ($rows as $r) {
        if ((int)$r['user_id']!==$uid || ($r['listing_id']!==null && ($listingId===null || (int)$r['listing_id']!==$listingId))) vsfFail(422,'BAD_PHOTOS','Одна из фотографий недоступна');
        if (!is_string($r['file']) || !preg_match('/^[A-Za-z0-9_-]{8,59}\.webp$/D',$r['file'])) vsfFail(503,'PHOTO_UNAVAILABLE','Фотография требует проверки');
        if (!vsfPhotoFileAvailable($r['file'])) vsfFail(422,'BAD_PHOTOS','Одна из фотографий недоступна. Загрузите её заново');
        $out[(int)$r['id']]=$r;
    }
    return $out;
}
function vsfPhotosOut(int $uid, array $photos, ?int $listingId = null): array {
    $pdo=db(); vsfUser($pdo,$uid); if ($listingId!==null) vsfListing($pdo,$uid,$listingId);
    $list=vsfPhotoList($photos); $rows=vsfPhotoRows($pdo,$uid,$list,$listingId);
    return array_map(static fn($p)=>['id'=>$p['id'],'url'=>'/uploads/ads/new/'.$rows[$p['id']]['file'],'rot'=>$p['rot']],$list);
}
/** Recovery only: never expose another user's file or lose text with an expired photo. */
function vsfDraftPhotos(int $uid, array $photos, ?int $listingId): array {
    $list=vsfPhotoList($photos); if (!$list) return [[],[]];
    $ids=array_column($list,'id'); $marks=implode(',',array_fill(0,count($ids),'?'));
    $args=array_merge([$uid],$ids);
    $link='listing_id IS NULL'; if ($listingId!==null) { $link='(listing_id IS NULL OR listing_id = ?)'; $args[]=$listingId; }
    $rows=vsfQuery(db(),"SELECT id,file FROM vs_addad_photos WHERE user_id = ? AND id IN ($marks) AND $link",$args)->fetchAll(PDO::FETCH_ASSOC);
    $available=[];
    foreach ($rows as $row) {
        $file=$row['file'];
        if (!is_string($file) || !vsfPhotoFileAvailable($file)) continue;
        $available[(int)$row['id']]=$file;
    }
    $out=[]; $missing=[];
    foreach ($list as $photo) {
        if (!isset($available[$photo['id']])) { $missing[]=$photo['id']; continue; }
        $out[]=['id'=>$photo['id'],'url'=>'/uploads/ads/new/'.$available[$photo['id']],'rot'=>$photo['rot']];
    }
    return [$out,$missing];
}
function vsfDraftLoad(int $uid, ?int $listingId = null, ?int $draftId = null): ?array {
    $pdo=db(); vsfUser($pdo,$uid); if ($listingId!==null) vsfListing($pdo,$uid,$listingId);
    if ($draftId!==null) {
        vsfId($draftId);
        $row=vsfQuery($pdo,"SELECT id,data,updated_at FROM vs_addad_drafts WHERE id = ? AND user_id = ? AND kind = 'draft' AND ".($listingId===null?'listing_id IS NULL':'listing_id = ?').' LIMIT 1',$listingId===null?[$draftId,$uid]:[$draftId,$uid,$listingId])->fetch(PDO::FETCH_ASSOC);
        if (!$row) vsfFail(404,'NOT_FOUND','Черновик не найден');
    } else {
        $row=vsfQuery($pdo,"SELECT id,data,updated_at FROM vs_addad_drafts WHERE user_id = ? AND kind = 'draft' AND ".($listingId===null?'listing_id IS NULL':'listing_id = ?').' ORDER BY updated_at DESC,id DESC LIMIT 1',$listingId===null?[$uid]:[$uid,$listingId])->fetch(PDO::FETCH_ASSOC);
        if (!$row) return null;
    }
    if (strlen((string)$row['data'])>60000) vsfFail(503,'DRAFT_UNAVAILABLE','Черновик требует проверки');
    try { $data=json_decode($row['data'],true,32,JSON_THROW_ON_ERROR); } catch(Throwable $e) { vsfFail(503,'DRAFT_UNAVAILABLE','Черновик требует проверки'); }
    if (!is_array($data)) vsfFail(503,'DRAFT_UNAVAILABLE','Черновик требует проверки');
    $data=vsfDraftValue($data); $missing=[];
    if (isset($data['photos'])) {
        if (!is_array($data['photos'])) vsfFail(503,'DRAFT_UNAVAILABLE','Черновик требует проверки');
        [$data['photos'],$missing]=vsfDraftPhotos($uid,$data['photos'],$listingId);
    }
    return ['id'=>(int)$row['id'],'data'=>$data,'saved_at'=>vslMsk($row['updated_at']),'missing_photo_ids'=>$missing,'missing_photo_count'=>count($missing)];
}
function vsfDraftSave(int $uid, array $input): array {
    $listingId=vsfOptionalId($input['listing_id']??null); $draftId=vsfOptionalId($input['draft_id']??null);
    if (!is_array($input['data']??null)) vsfFail(422,'BAD_INPUT','Передайте данные черновика');
    $raw=$input['data']; unset($raw['_vs_form']); $data=vsfDraftValue($raw);
    if (array_key_exists('location',$input)) {
        if ($input['location']!==null && !is_array($input['location'])) vsfFail(422,'BAD_INPUT','Проверьте место передачи');
        $data['location']=vsfDraftValue($input['location']);
    }
    if (isset($data['photos']) && !is_array($data['photos'])) vsfFail(422,'BAD_PHOTOS','Некорректный список фотографий');
    $photos=vsfPhotoList($data['photos']??[]); if (array_key_exists('photos',$data)) $data['photos']=$photos;
    return vsfAtomic(static function(PDO $pdo) use($uid,$input,$listingId,$draftId,$data,$photos): array {
        vsfUser($pdo,$uid,true);
        if ($listingId!==null) {
            $ctx=vsfEditContext($pdo,$uid,$listingId,true); $listing=$ctx['listing'];
            if (!hash_equals($ctx['revision'],vsfRevision($input['revision']??null))) vsfFail(409,'EDIT_CONFLICT','Объявление изменилось. Обновите страницу и проверьте данные');
            if (array_key_exists('category_id',$data) && vsfId($data['category_id'])!==(int)$listing['category_id']) vsfFail(409,'CATEGORY_LOCKED','Категорию существующего объявления менять нельзя');
            $data['_vs_form']=['v'=>1,'state'=>'editing','base'=>$ctx['revision']];
        }
        if ($draftId!==null) {
            $draft=vsfQuery($pdo,"SELECT id,listing_id,data FROM vs_addad_drafts WHERE id = ? AND user_id = ? AND kind = 'draft' FOR UPDATE",[$draftId,$uid])->fetch(PDO::FETCH_ASSOC);
            if (!$draft) vsfFail(404,'NOT_FOUND','Черновик не найден');
            $stored=$draft['listing_id']===null?null:(int)$draft['listing_id'];
            if ($stored!==$listingId) vsfFail(409,'DRAFT_CONFLICT','Черновик относится к другому объявлению');
            if ($listingId!==null) {
                $old=vsfDraftData((string)$draft['data']); $meta=$old['_vs_form']??null;
                if (!is_array($meta) || ($meta['v']??null)!==1 || ($meta['state']??null)!=='editing') vsfFail(409,'DRAFT_SUBMITTED','Этот черновик уже отправлен на проверку');
                if (($meta['base']??null)!==$ctx['revision'] || !hash_equals(hash('sha256',(string)$draft['data']),vsfRevision($input['draft_revision']??null,'DRAFT_CONFLICT')))
                    vsfFail(409,'DRAFT_CONFLICT','Черновик изменился. Обновите страницу и проверьте данные');
            }
        }
        vsfPhotoRows($pdo,$uid,$photos,$listingId,true); $now=gmdate('Y-m-d H:i:s');
        $json=json_encode($data,JSON_UNESCAPED_UNICODE|JSON_THROW_ON_ERROR);
        if (strlen($json)>60000) vsfFail(413,'TOO_BIG','Черновик слишком большой');
        if ($draftId!==null) {
            vsfQuery($pdo,"UPDATE vs_addad_drafts SET data = ?,updated_at = ? WHERE id = ? AND user_id = ? AND kind = 'draft'",[$json,$now,$draftId,$uid]);
        } else {
            $state=vsfFormStateSql();
            $count=(int)vsfQuery($pdo,"SELECT COUNT(*) FROM vs_addad_drafts WHERE user_id = ? AND kind = 'draft' AND (listing_id IS NULL OR ($state) = 'editing')",[$uid])->fetchColumn();
            if ($count>=20) vsfFail(409,'DRAFT_LIMIT','У вас уже 20 черновиков. Удалите ненужный, чтобы сохранить новый');
            $st=vsfQuery($pdo,"INSERT INTO vs_addad_drafts (user_id,listing_id,kind,data,created_at,updated_at) VALUES (?,?,'draft',?,?,?)",[$uid,$listingId,$json,$now,$now]);
            if ($st->rowCount()!==1) throw new PDOException('Draft not stored');
            $draftId=(int)$pdo->lastInsertId(); if ($draftId<1) throw new PDOException('Draft ID missing');
        }
        return ['id'=>$draftId,'saved_at'=>vslMsk($now),'draft_revision'=>hash('sha256',$json)];
    });
}
function vsfDraftDelete(int $uid, int $draftId): array {
    vsfId($draftId);
    return vsfAtomic(static function(PDO $pdo) use($uid,$draftId): array {
        vsfUser($pdo,$uid,true);
        $draft=vsfQuery($pdo,"SELECT listing_id,data FROM vs_addad_drafts WHERE id = ? AND user_id = ? AND kind = 'draft' FOR UPDATE",[$draftId,$uid])->fetch(PDO::FETCH_ASSOC);
        if (!$draft) vsfFail(404,'NOT_FOUND','Черновик не найден');
        if ($draft['listing_id']!==null) {
            $data=vsfDraftData((string)$draft['data']); $meta=$data['_vs_form']??null;
            if (!is_array($meta) || ($meta['v']??null)!==1 || ($meta['state']??null)!=='editing') vsfFail(409,'DRAFT_SUBMITTED','Отправленное объявление нельзя удалить как черновик');
        }
        $st=vsfQuery($pdo,"DELETE FROM vs_addad_drafts WHERE id = ? AND user_id = ? AND kind = 'draft'",[$draftId,$uid]);
        if ($st->rowCount()!==1) vsfFail(404,'NOT_FOUND','Черновик не найден');
        return ['ok'=>true];
    });
}
/** Remove only the reserved staging directory; never traverse symlinks. */
function vsfPhotoStageCleanup(string $stage, string $parent, array $identity): void {
    clearstatcache(true,$stage);
    if (dirname($stage)!==$parent || preg_match('/^\.stage-[a-f0-9]{32}$/D',basename($stage))!==1 || realpath($parent)!==$parent || is_link($stage)) return;
    $stat=@lstat($stage);
    if (!$stat || $stat['dev']!==$identity['dev'] || $stat['ino']!==$identity['ino'] || !is_dir($stage) || realpath($stage)!==$stage) return;
    $remove=static function(string $path) use (&$remove,$stage): void {
        // Validate every recursive target inside the invocation's canonical stage.
        if (is_link($path)) { @unlink($path); return; }
        $resolved=realpath($path);
        if ($resolved===false || ($resolved!==$stage && !str_starts_with($resolved,$stage.DIRECTORY_SEPARATOR))) return;
        if (!is_dir($path)) { if (is_file($path)) @unlink($path); return; }
        $entries=@scandir($path); if ($entries===false) return;
        foreach ($entries as $entry) if ($entry!=='.' && $entry!=='..') $remove($path.DIRECTORY_SEPARATOR.$entry);
        @rmdir($path);
    };
    $remove($stage);
}
/** Use the site's normal uploader, then atomically register its generated WebP. */
function vsfPhotoUpload(int $uid, array $file): array {
    $pdo=db(); vsfUser($pdo,$uid);
    if (!function_exists('vslImage')) vsfFail(503,'PHOTO_UNAVAILABLE','Загрузка фотографий ещё подключается');
    vslRate('addad_photo',$uid,60,3600);
    if ((int)vsfQuery($pdo,'SELECT COUNT(*) FROM vs_addad_photos WHERE user_id = ? AND listing_id IS NULL',[$uid])->fetchColumn()>=100) vsfFail(429,'PHOTO_LIMIT','Сначала используйте уже загруженные фотографии');
    $root=rtrim((string)($_SERVER['DOCUMENT_ROOT']??''),'/\\');
    if ($root==='' || !is_dir($root)) vsfFail(503,'PHOTO_UNAVAILABLE','Папка фотографий недоступна');
    $dir=$root.'/uploads/ads/new/'; $realRoot=realpath($root); $realDir=realpath($dir);
    $expected=$realRoot===false?'':rtrim($realRoot,'/\\').DIRECTORY_SEPARATOR.'uploads'.DIRECTORY_SEPARATOR.'ads'.DIRECTORY_SEPARATOR.'new';
    if ($realDir===false || $realDir!==$expected || is_link($root.'/uploads') || is_link($root.'/uploads/ads') || is_link(rtrim($dir,'/'))) vsfFail(503,'PHOTO_UNAVAILABLE','Папка фотографий требует настройки');
    $stage=$realDir.DIRECTORY_SEPARATOR.'.stage-'.bin2hex(random_bytes(16)); $final=null; $source=null;
    if (!@mkdir($stage,0755)) vsfFail(503,'PHOTO_UNAVAILABLE','Не удалось подготовить фотографию');
    $identity=lstat($stage);
    if (!is_array($identity)) { @rmdir($stage); vsfFail(503,'PHOTO_UNAVAILABLE','Не удалось подготовить фотографию'); }
    $stageActive=true;
    // Native vslImage can call vslErr/exit; finally alone cannot clean that path.
    register_shutdown_function(static function() use($stage,$realDir,$identity,&$stageActive): void {
        if ($stageActive) vsfPhotoStageCleanup($stage,$realDir,$identity);
    });
    try {
        $name=vslImage($file,$stage.DIRECTORY_SEPARATOR,1600,'listing');
        if (!is_string($name) || !preg_match('/^[A-Za-z0-9_-]{8,59}\.webp$/D',$name)) vsfFail(503,'PHOTO_UNAVAILABLE','Конвейер фотографий вернул неверный результат');
        $source=$stage.DIRECTORY_SEPARATOR.$name; $resolved=realpath($source); $resolvedStage=realpath($stage);
        if ($resolved===false || $resolvedStage===false || dirname($resolved)!==$resolvedStage || is_link($source) || !is_file($source)) vsfFail(503,'PHOTO_UNAVAILABLE','Обработанная фотография не найдена');
        $newName=bin2hex(random_bytes(16)).'.webp'; $candidate=$dir.$newName;
        if (file_exists($candidate)) vsfFail(503,'PHOTO_UNAVAILABLE','Попробуйте загрузить фотографию ещё раз');
        if (!rename($source,$candidate)) vsfFail(503,'PHOTO_UNAVAILABLE','Не удалось сохранить фотографию');
        $final=$candidate;
        $out=vsfAtomic(static function(PDO $pdo) use($uid,$newName): array {
            vsfUser($pdo,$uid,true);
            if ((int)vsfQuery($pdo,'SELECT COUNT(*) FROM vs_addad_photos WHERE user_id = ? AND listing_id IS NULL',[$uid])->fetchColumn()>=100) vsfFail(429,'PHOTO_LIMIT','Сначала используйте уже загруженные фотографии');
            $st=vsfQuery($pdo,'INSERT INTO vs_addad_photos (user_id,file,listing_id,created_at) VALUES (?,?,NULL,?)',[$uid,$newName,gmdate('Y-m-d H:i:s')]);
            if ($st->rowCount()!==1) throw new PDOException('Photo not registered');
            $id=(int)$pdo->lastInsertId(); if ($id<1) throw new PDOException('Photo ID missing');
            return ['id'=>$id,'url'=>'/uploads/ads/new/'.$newName];
        });
        $final=null; return $out;
    } finally {
        // Only files created in this invocation are candidates for cleanup.
        if ($final!==null && is_file($final)) @unlink($final);
        vsfPhotoStageCleanup($stage,$realDir,$identity);
        $stageActive=false;
    }
}
