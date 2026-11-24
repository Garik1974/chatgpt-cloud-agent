<?php
/** Geography adapter for the verified production schema (2026-11-24).
 * geo_cities shares legacy cities IDs; canonical settlements provide names.
 * Metro edits the actual public dictionary and its city-specific copy together.
 * References include both dictionary codes and textual location snapshots.
 */
declare(strict_types=1);
if (!function_exists('vskgDef')) {
require_once dirname(__DIR__) . '/VsCitySuggest.php';
require_once dirname(__DIR__) . '/VsVeh.php';

class VskGeoException extends RuntimeException {
    public function __construct(public int $httpStatus, public string $errorCode, string $message) { parent::__construct($message); }
}
function vskgError(int $status, string $code, string $message): never { throw new VskGeoException($status, $code, $message); }
function vskgNeed(array $A): void { if (!vskCan($A, ['admin'])) vskgError(403, 'FORBIDDEN', 'Недостаточно прав для этого раздела'); }
function vskgRows(string $sql, array $params = []): array { $st = vsdDb()->prepare($sql); $st->execute($params); return $st->fetchAll(PDO::FETCH_ASSOC); }
function vskgOne(string $sql, array $params = []) { $st = vsdDb()->prepare($sql); $st->execute($params); $v = $st->fetchColumn(); return $v === false ? null : $v; }
function vskgId($value): int {
    if ((!is_int($value) && !is_string($value)) || !preg_match('/^[1-9][0-9]{0,9}$/D', (string)$value) || (float)$value > 4294967295) vskgError(422, 'BAD_ID', 'Проверьте выбранную запись');
    return (int)$value;
}
function vskgText($value, int $max, bool $required = false): string {
    if (!is_string($value)) vskgError(422, 'BAD_VALUE', 'Проверьте текстовое поле');
    $v = vslText($value, $max + 1);
    if (($required && $v === '') || mb_strlen($v, 'UTF-8') > $max) vskgError(422, 'BAD_VALUE', 'Заполните обязательные поля и проверьте длину текста');
    return $v;
}
function vskgCoords($value): array {
    $v = vskgText($value, 50);
    if ($v === '') return [null, null];
    if (!preg_match('/^(-?\d{1,2}(?:\.\d{1,6})?),\s*(-?\d{1,3}(?:\.\d{1,6})?)$/D', $v, $m)
        || (float)$m[1] < -90 || (float)$m[1] > 90 || (float)$m[2] < -180 || (float)$m[2] > 180) vskgError(422, 'BAD_COORDS', 'Координаты: широта от −90 до 90, долгота от −180 до 180');
    return [$m[1], $m[2]];
}
/** Verified dictionary families; values identify existing datasets, not city IDs. */
define('VSKG_METRO_FAMILIES', ['Москва'=>'metro_msk','Санкт-Петербург'=>'metro_spb','Новосибирск'=>'metro_nsk','Екатеринбург'=>'metro_ekb','Казань'=>'metro_kzn','Нижний Новгород'=>'metro_nnov','Самара'=>'metro_smr']);
function vskgMetroCity(): string { return "JSON_UNQUOTE(JSON_EXTRACT(m.extra, '$.city'))"; }
function vskgDef(string $screen): array {
    $mc=vskgMetroCity();
    if ($screen==='cities') {
        $metro="(SELECT COUNT(*) FROM vs_dict_item mi JOIN vs_dict md ON md.id=mi.dict_id AND md.name='metro' WHERE JSON_UNQUOTE(JSON_EXTRACT(mi.extra,'$.city'))=c.name)";
        return ['t'=>'geo_cities c JOIN cities legacy ON legacy.id=c.id LEFT JOIN geo_countries g ON g.id=c.country_id','id'=>'c.id','table'=>'geo_cities',
            'cols'=>['id'=>'c.id','name'=>'c.name','region'=>"COALESCE(c.region,c.region_name,'')",'country'=>'g.name','country_id'=>'c.country_id',
                'coords'=>"IF(c.lat IS NULL OR c.lng IS NULL,'',CONCAT(c.lat,', ',c.lng))",'status'=>"IF(c.status=1,'active','hidden')",'slug'=>'legacy.slug',
                'ads'=>'(SELECT COUNT(*) FROM ads a WHERE a.city_id=c.id OR a.loc_city_id=c.id)','metro'=>$metro,'users'=>'(SELECT COUNT(*) FROM users u WHERE u.city_id=c.id)'],
            'search'=>['c.name','c.region','c.region_name'], 'f'=>['status'=>["IF(c.status=1,'active','hidden')",['active','hidden']],'country'=>['g.name','text']],
            'flags'=>['metro'=>"$metro>0",'empty'=>'NOT EXISTS (SELECT 1 FROM ads a WHERE a.city_id=c.id OR a.loc_city_id=c.id)'],
            'counts'=>['all'=>'1=1','metro'=>"$metro>0",'empty'=>'NOT EXISTS (SELECT 1 FROM ads a WHERE a.city_id=c.id OR a.loc_city_id=c.id)','hidden'=>'c.status<>1'],
            'sort'=>['name'=>'c.name,c.region,c.id','ads'=>'ads DESC,c.id']];
    }
    if($screen==='metro') return ['t'=>"vs_dict_item m JOIN vs_dict d ON d.id=m.dict_id AND d.name='metro'",'id'=>'m.id','table'=>'vs_dict_item',
        'cols'=>['id'=>'m.id','name'=>'m.n','city'=>$mc,'city_id'=>"(SELECT IF(COUNT(*)=1,MIN(gc.id),NULL) FROM geo_cities gc WHERE gc.name=$mc)",
            'line'=>"COALESCE(m.g,'')",'code'=>'m.code','status'=>"IF(m.hidden=0,'active','hidden')",
            'ads'=>"(SELECT COUNT(*) FROM ads a WHERE (TRIM(a.loc_metro)=m.n AND (TRIM(a.loc_city)=$mc OR a.city_id IN (SELECT gc.id FROM geo_cities gc WHERE gc.name=$mc) OR a.loc_city_id IN (SELECT gc.id FROM geo_cities gc WHERE gc.name=$mc))) OR EXISTS (SELECT 1 FROM vs_listing_dict ld WHERE ld.listing_id=a.id AND ld.code=m.code AND (ld.dict='metro' OR ld.dict LIKE 'metro\\_%')))"],
        'search'=>['m.n','m.code','m.g',$mc], 'f'=>['city'=>[$mc,'text'],'status'=>["IF(m.hidden=0,'active','hidden')",['active','hidden']]],
        'flags'=>['other'=>"$mc NOT IN ('Москва','Санкт-Петербург')"],
        'counts'=>['all'=>'1=1','msk'=>"$mc='Москва'",'spb'=>"$mc='Санкт-Петербург'",'other'=>"$mc NOT IN ('Москва','Санкт-Петербург')"],
        'sort'=>['name'=>"m.n,$mc,m.g,m.id"]];
    vskgError(404,'NOT_FOUND','Раздел не найден');
}
function vskgOptions(): array {
    $names=array_keys(VSKG_METRO_FAMILIES); $q=implode(',',array_fill(0,count($names),'?'));
    $rows=vskgRows("SELECT MIN(id) id,name FROM geo_cities WHERE name IN ($q) GROUP BY name HAVING COUNT(*)=1 ORDER BY name",$names);
    return ['city_id'=>array_merge([['','Выберите город']],array_map(fn($r)=>[(string)$r['id'],(string)$r['name']],$rows))];
}
function vskgReferences(string $screen, array $row, bool $lock = false): int {
    // Deletion uses current locking reads, not a possibly older RR snapshot.
    $count=static function(string $sql,array $params) use($lock): int {
        if($lock){$sql=preg_replace('/^SELECT COUNT\(\*\)/','SELECT 1',$sql);return vskgOne($sql.' LIMIT 1 FOR UPDATE',$params)!==null?1:0;}
        return (int)vskgOne($sql,$params);
    };
    $id = (int)$row['id']; $name = (string)$row['name']; $n = 0;
    if ($screen === 'cities') {
        foreach (['geo_metro','users','vs_auto_listing_link','vs_auto_market','vs_city_synonyms','vs_events','vs_search_auto','vs_search_log','vs_seo63_landings'] as $table)
            $n += $count("SELECT COUNT(*) FROM $table WHERE city_id = ?", [$id]);
        foreach (['ads','listings'] as $table) $n += $count("SELECT COUNT(*) FROM $table WHERE city_id = ? OR loc_city_id = ? OR TRIM(loc_city) = ?", [$id,$id,$name]);
        // Text-only consumers cannot identify homonymous cities reliably. Keep
        // their dictionary records while an exact text reference exists.
        foreach (['vs_anim_boxes'=>['city'],'vs_banners'=>['city'],'vs_dlv_listing'=>['from_city'],'vs_dlv_shipments'=>['from_city','to_city'],'vs_login_log'=>['city'],
            'vs_portfolio_projects'=>['city'],'vs_pvz'=>['city'],'vs_sec_geo'=>['city'],'vs_travel_company'=>['city'],'vs_travel_offer'=>['from_city'],
            'vs_travel_place'=>['city'],'vs_user_addresses'=>['city'],'vs_user_sessions'=>['city'],'vs_vacancies'=>['city']] as $table=>$cols) {
            $conditions = array_map(fn($c)=>"TRIM($c) = ?", $cols);
            $n += $count("SELECT COUNT(*) FROM $table WHERE ".implode(' OR ', $conditions), array_fill(0,count($cols),$name));
        }
        $n+=$count("SELECT COUNT(*) FROM vs_dict_item mi JOIN vs_dict md ON md.id=mi.dict_id AND md.name='metro' WHERE JSON_UNQUOTE(JSON_EXTRACT(mi.extra,'$.city'))=?",[$name]);
    } else {
        $city=(int)($row['city_id']??0); $cityName=(string)$row['city'];
        $family=VSKG_METRO_FAMILIES[$cityName]??'';
        $n+=$count('SELECT COUNT(*) FROM vs_listing_dict WHERE code=? AND dict IN (?,?)',[$row['code'],'metro',$family]);
        foreach(['ads','listings'] as $table)$n+=$count("SELECT COUNT(*) FROM $table WHERE TRIM(loc_metro)=? AND (city_id=? OR loc_city_id=? OR TRIM(loc_city)=? OR ((city_id IS NULL OR city_id=0) AND (loc_city_id IS NULL OR loc_city_id=0) AND (loc_city IS NULL OR TRIM(loc_city)='')))",[$name,$city,$city,$cityName]);
        $n+=$count("SELECT COUNT(*) FROM vs_user_addresses WHERE TRIM(metro)=? AND (TRIM(city)=? OR TRIM(city)='')",[$name,$cityName]);
    }
    return $n;
}
function vskgRow(string $screen, int $id, bool $references = false): ?array {
    $d = vskgDef($screen); $r = vskgRows('SELECT '.vskSelect($d).' FROM '.$d['t'].' WHERE '.$d['id'].' = ? LIMIT 1',[$id])[0] ?? null;
    if ($r !== null) { $r['can_delete'] = false; if ($references) { $r['refs'] = vskgReferences($screen,$r); $r['can_delete'] = $r['refs'] === 0; } }
    return $r;
}
function vskgList(array $A, string $screen, array $f, bool $export = false): array {
    vskgNeed($A); $d=vskgDef($screen); $p=[]; $where=vskWhere($d,$f,$p); $base=' FROM '.$d['t'].' WHERE '.$where;
    $sort=$d['sort'][(string)($f['sort']??'')]??reset($d['sort']); $page=max(1,min(100000,(int)($f['page']??1)));
    $limit=$export?VSK_EXPORT_MAX:VSK_PER; $offset=$export?0:($page-1)*VSK_PER;
    $rows=vskgRows('SELECT '.vskSelect($d).$base.' ORDER BY '.$sort.' LIMIT '.$limit.' OFFSET '.$offset,$p);
    foreach ($rows as &$row) $row['can_delete']=false; unset($row);
    if ($export) { vsdLog($A,'kit_export',$screen); return ['items'=>$rows]; }
    $total=(int)vskgOne('SELECT COUNT(*)'.$base,$p); $counts=[];
    foreach ($d['counts'] as $key=>$condition) $counts[]="COALESCE(SUM(CASE WHEN $condition THEN 1 ELSE 0 END), 0) AS `$key`";
    return ['items'=>$rows,'total'=>$total,'pages'=>(int)ceil($total/VSK_PER),'counts'=>array_map('intval',vskgRows('SELECT '.implode(', ',$counts).' FROM '.$d['t'])[0]),'form_options'=>$screen==='metro'?vskgOptions():[]];
}
function vskgCard(array $A,string $screen,int $id): array {
    vskgNeed($A); $r=vskgRow($screen,$id,true); if (!$r) vskgError(404,'NOT_FOUND','Запись не найдена');
    $history=vskgRows('SELECT h.created_at,h.what,h.before_v,h.after_v,h.role,a.name who FROM vs_dash_kit_hist h LEFT JOIN '.VSDASH_ADMIN_TBL.' a ON a.id=h.admin_id WHERE h.screen=? AND h.obj_id=? ORDER BY h.id DESC LIMIT 100',[$screen,$id]);
    $notes=vskgRows('SELECT n.created_at,n.text,a.name who FROM vs_dash_kit_notes n LEFT JOIN '.VSDASH_ADMIN_TBL.' a ON a.id=n.admin_id WHERE n.screen=? AND n.obj_id=? ORDER BY n.id DESC LIMIT 50',[$screen,$id]);
    if(function_exists('vsdOA'))vsdOA($A,$screen,'view','Карточка №'.$id);
    return ['item'=>$r,'history'=>array_map(fn($x)=>['at'=>vsdMsk($x['created_at'],'Y-m-d H:i'),'who'=>vsdShortName((string)$x['who']).' ('.(VSDASH_ROLE_T[$x['role']]??'сотрудник').')','what'=>$x['what'],'before'=>$x['before_v'],'after'=>$x['after_v']],$history),
        'notes'=>array_map(fn($x)=>['at'=>vsdMsk($x['created_at'],'Y-m-d H:i'),'who'=>vsdShortName((string)$x['who']),'text'=>$x['text']],$notes),'form_options'=>$screen==='metro'?vskgOptions():[]];
}
/** Dictionary files are public derivatives. Commit the DB first, then replace
 * both files atomically; empty datasets are valid. No cron/bot is triggered. */
function vskgRefreshMetro(array $names): ?string {
    $ok=true;$pdo=vsdDb();$dir=vehDir('dict');
    foreach(array_unique($names) as $name) {
        if(!preg_match(VEH_DICT_RE,$name))throw new LogicException('Invalid dictionary name');
        try {
            $data=vehBuildDict($pdo,$name);
            if($data===null || (!is_dir($dir)&&!@mkdir($dir,0755,true)) || !vehWriteAtomic($dir.'/'.$name.'.json',vehJson($data)))throw new RuntimeException('CACHE');
            $pdo->prepare('UPDATE vs_dict SET v=? WHERE name=?')->execute([$data['v'],$name]);
        } catch(Throwable $error) {
            // A stale public file must not keep offering a hidden/deleted station.
            @unlink($dir.'/'.$name.'.json');$ok=false;error_log('VikSale metro: public cache rebuild failed');
        }
    }
    return $ok?null:'Изменения сохранены. Публичный справочник ожидает восстановления кэша; повторно сохранять запись не нужно';
}
function vskgLockCity(int $id): void {
    // Same lock order as the publication binder: canonical row, then city.
    vskgRows('SELECT id FROM geo_settlements WHERE city_id=? ORDER BY id FOR UPDATE',[$id]);
    if(vskgOne('SELECT id FROM geo_cities WHERE id=? FOR UPDATE',[$id])===null)vskgError(404,'NOT_FOUND','Город не найден');
}
function vskgMetroFamily(array $row): array {
    $city=(string)$row['city'];$subset=VSKG_METRO_FAMILIES[$city]??null;
    if(!$subset)vskgError(409,'CITY_UNMAPPED','У города не настроен общий справочник метро');
    $dicts=vskgRows('SELECT id,name,hidden FROM vs_dict WHERE name IN (?,?) ORDER BY id FOR UPDATE',['metro',$subset]);
    if(count($dicts)!==2)vskgError(409,'DICT_UNMAPPED','Справочники метро требуют проверки');
    $rows=vskgRows('SELECT m.*,d.name dictionary FROM vs_dict_item m JOIN vs_dict d ON d.id=m.dict_id WHERE d.name IN (?,?) AND m.code=? ORDER BY m.id FOR UPDATE',['metro',$subset,$row['code']]);
    if(count($rows)!==2)vskgError(409,'METRO_UNMAPPED','Общая и городская запись станции требуют согласования');
    foreach($rows as $r) {
        $extra=json_decode((string)($r['extra']??'{}'),true);
        if(!is_array($extra) || ($extra['city']??null)!==$city || ($extra['line']??null)!==(string)$row['line'] || $r['n']!==$row['name'] || (string)($r['g']??'')!==(string)$row['line'])vskgError(409,'METRO_UNMAPPED','Общая и городская запись станции расходятся');
    }
    return $rows;
}
function vskgSave(array $A,string $screen,int $id,array $data): array {
    vskgNeed($A);vskgDef($screen);
    $allowed=$screen==='cities'?['name','region','coords','selected_id']:['name','city_id','line','code'];
    if(array_diff(array_keys($data),$allowed))vskgError(422,'BAD_FIELD','Форма устарела. Обновите страницу');
    $name=vskgText($data['name']??'', $screen==='cities'?80:120,true);$db=vsdDb();$before=null;$caches=[];
    $db->beginTransaction();
    try {
        if($screen==='cities') {
            [$lat,$lng]=vskgCoords($data['coords']??'');
            if($id) {
                vskgLockCity($id);$before=vskgRow('cities',$id,true);
                if(!$before || $before['name']!==$name || (string)$before['region']!==vskgText($data['region']??'',120))vskgError(409,'CITY_IDENTITY','Название и регион берутся из каталога населённых пунктов');
            } else {
                $selected=vskgText($data['selected_id']??'',20,true);$c=vscityResolve($selected,$name);
                if(!$c || !$c['settlement_id'])vskgError(422,'BAD_CITY','Выберите населённый пункт из подсказки');
                if($c['id'])vskgError(409,'DUPLICATE','Этот населённый пункт уже есть в списке');
                $id=vscityBindSettlement((int)$c['settlement_id'],0);
                if($lat===null && $lng===null){$lat=$c['lat'];$lng=$c['lng'];}
            }
            $db->prepare('UPDATE geo_cities SET lat=?,lng=? WHERE id=?')->execute([$lat,$lng,$id]);
            $db->prepare('UPDATE cities SET lat=?,lng=? WHERE id=?')->execute([$lat,$lng,$id]);
        } else {
            $cityId=vskgId($data['city_id']??'');$line=vskgText($data['line']??'',60,true);$code=vskgText($data['code']??'',60);
            if($code===''&&!$id)$code='metro-'.bin2hex(random_bytes(8));
            if(!preg_match(VEH_ITEM_RE,$code))vskgError(422,'BAD_CODE','Постоянный код: латиница, цифры, дефис или подчёркивание');
            $city=vskgRows("SELECT id,name,status FROM geo_cities WHERE id=? FOR UPDATE",[$cityId])[0]??null;
            if(!$city || !isset(VSKG_METRO_FAMILIES[$city['name']]))vskgError(422,'BAD_CITY','Выберите город из списка');
            $subset=VSKG_METRO_FAMILIES[$city['name']];$caches=['metro',$subset];
            $dicts=vskgRows('SELECT id,name,hidden FROM vs_dict WHERE name IN (?,?) ORDER BY id FOR UPDATE',$caches);
            if(count($dicts)!==2 || array_filter($dicts,fn($d)=>(int)$d['hidden']!==0))vskgError(409,'DICT_UNAVAILABLE','Справочник метро выключен или отсутствует');
            if($id) {
                $before=vskgRow('metro',$id,true);if(!$before)vskgError(404,'NOT_FOUND','Станция не найдена');
                if($before['code']!==$code || (int)$before['city_id']!==$cityId)vskgError(409,'METRO_IDENTITY','Город и постоянный код станции после создания не меняются');
                $family=vskgMetroFamily($before);
                if(($before['name']!==$name || $before['line']!==$line) && $before['refs']>0)vskgError(409,'LINKED_IDENTITY','Станция используется. Для переименования сначала согласуйте связанные объявления');
            } else $family=[];
            $duplicate=vskgOne("SELECT m.id FROM vs_dict_item m JOIN vs_dict d ON d.id=m.dict_id AND d.name='metro' WHERE JSON_UNQUOTE(JSON_EXTRACT(m.extra,'$.city'))=? AND m.n=? AND COALESCE(m.g,'')=? AND m.id<>? LIMIT 1",[$city['name'],$name,$line,$id]);
            if($duplicate!==null)vskgError(409,'DUPLICATE','Станция с таким названием уже есть на этой линии');
            foreach($dicts as $dict) {
                $old=null;foreach($family as $f)if((int)$f['dict_id']===(int)$dict['id'])$old=$f;
                $extra=$old?json_decode((string)($old['extra']??'{}'),true):[];
                $extra=is_array($extra)?$extra:[];if($old && (string)($old['g']??'')!==$line)unset($extra['lc']);$extra['city']=$city['name'];$extra['line']=$line;$extra['sub']=$city['name'].', '.$line;
                $json=json_encode($extra,JSON_UNESCAPED_UNICODE|JSON_THROW_ON_ERROR);
                if($old)$db->prepare("UPDATE vs_dict_item SET n=?,g=?,extra=?,src='admin' WHERE id=?")->execute([$name,$line,$json,$old['id']]);
                else {
                    $db->prepare("INSERT INTO vs_dict_item (dict_id,code,n,g,extra,hidden,src) VALUES (?,?,?,?,?,1,'admin')")->execute([$dict['id'],$code,$name,$line,$json]);
                    if($dict['name']==='metro')$id=(int)$db->lastInsertId();
                }
            }
        }
        $after=vskgRow($screen,$id)??[];
        foreach(($screen==='cities'?['name','region','coords']:['name','city','line','code']) as $key) {
            $b=$before?(string)($before[$key]??''):null;$a=(string)($after[$key]??'');
            if($before===null||$b!==$a)vskHist($A,$screen,$id,$before?'Изменено поле «'.$key.'»':'Создано (скрыто до проверки)',$b,$a);
        }
        $db->commit();
    } catch(Throwable $error){if($db->inTransaction())$db->rollBack();throw $error;}
    if($screen==='cities')vscityFlush();$warning=$caches?vskgRefreshMetro($caches):null;
    vsdLog($A,$before?'kit_save':'kit_add',"$screen #$id");if(function_exists('vsdOA'))vsdOA($A,$screen,'change',"#$id");
    return ['ok'=>true,'id'=>$id,'warning'=>$warning];
}
function vskgAct(array $A,string $screen,string $act,array $in): array {
    vskgNeed($A);vskgDef($screen);if(!in_array($act,['show','hide','del'],true))vskgError(422,'BAD_ACT','Такого действия нет');
    $raw=$in['ids']??[];if(!is_array($raw)||!$raw||count($raw)>50)vskgError(422,'BAD_IDS','Выберите от 1 до 50 записей');
    $ids=array_values(array_unique(array_map('vskgId',$raw)));sort($ids,SORT_NUMERIC);$db=vsdDb();$done=0;$caches=[];$db->beginTransaction();
    try {
        if($screen==='metro'){
            $names=array_merge(['metro'],array_values(VSKG_METRO_FAMILIES));
            vskgRows('SELECT id FROM vs_dict WHERE name IN ('.implode(',',array_fill(0,count($names),'?')).') ORDER BY id FOR UPDATE',$names);
        }
        foreach($ids as $id) {
            if($screen==='cities')vskgLockCity($id);
            $row=vskgRow($screen,$id,false);if(!$row)vskgError(404,'NOT_FOUND','Одна из записей уже удалена');
            $family=$screen==='metro'?vskgMetroFamily($row):[];
            if($act==='del')$row['refs']=vskgReferences($screen,$row,true);
            if($act==='del'&&$row['refs']>0)vskgError(409,'LINKED','Удаление невозможно: у записи есть связи. Используйте скрытие');
            if($screen==='cities') {
                if($act==='del') {
                    $db->prepare('DELETE FROM geo_city_words WHERE city_id=?')->execute([$id]);
                    $db->prepare('UPDATE geo_settlements SET city_id=NULL WHERE city_id=?')->execute([$id]);
                    $db->prepare('DELETE FROM geo_cities WHERE id=?')->execute([$id]);
                    $db->prepare('DELETE FROM cities WHERE id=?')->execute([$id]);$changed=true;
                } else {$st=$db->prepare('UPDATE geo_cities SET status=? WHERE id=?');$st->execute([$act==='show'?1:0,$id]);$changed=$st->rowCount()>0;}
            } else {
                if($act==='show'&&(int)vskgOne('SELECT status FROM geo_cities WHERE id=?',[$row['city_id']])!==1)vskgError(409,'CITY_HIDDEN','Сначала покажите город станции');
                $changed=false;
                foreach($family as $f) {
                    $caches[]=$f['dictionary'];
                    if($act==='del'){$st=$db->prepare('DELETE FROM vs_dict_item WHERE id=?');$st->execute([$f['id']]);}
                    else {$st=$db->prepare("UPDATE vs_dict_item SET hidden=?,src='admin' WHERE id=?");$st->execute([$act==='show'?0:1,$f['id']]);}
                    $changed=$st->rowCount()>0||$changed;
                }
            }
            if($changed){vskHist($A,$screen,$id,['show'=>'Показано в подсказках','hide'=>'Скрыто из новых подсказок','del'=>'Удалено из управляемого справочника'][$act],(string)$row['status'],$act==='del'?null:($act==='show'?'active':'hidden'));$done++;}
        }
        $db->commit();
    } catch(Throwable $error){if($db->inTransaction())$db->rollBack();throw $error;}
    if($screen==='cities')vscityFlush();$warning=$caches?vskgRefreshMetro($caches):null;
    vsdLog($A,'kit_'.$act,$screen,['ids'=>$ids,'done'=>$done]);if(function_exists('vsdOA'))vsdOA($A,$screen,'change',$act.' ×'.$done);
    return ['done'=>$done,'warning'=>$warning];
}
function vskgNote(array $A,string $screen,int $id,string $text): array {
    vskgNeed($A);if(!vskgRow($screen,$id))vskgError(404,'NOT_FOUND','Запись не найдена');$text=vskgText($text,1000,true);
    vsdDb()->prepare('INSERT INTO vs_dash_kit_notes (screen,obj_id,admin_id,text,created_at) VALUES (?,?,?,?,UTC_TIMESTAMP())')->execute([$screen,$id,$A['id'],$text]);
    vsdLog($A,'kit_note',"$screen #$id");return ['note'=>['at'=>vsdMsk(gmdate('Y-m-d H:i:s'),'Y-m-d H:i'),'who'=>vsdShortName($A['name']),'text'=>$text]];
}
function vskgViewSave(array $A,string $screen,string $name,array $f): void {
    vskgNeed($A);$d=vskgDef($screen);$name=vskgText($name,40,true);$keep=[];
    foreach(array_merge(['q','flag'],array_keys($d['f'])) as $k){$v=vslText($f[$k]??'',120);if($v!=='')$keep[$k]=$v;}
    if((int)vskgOne('SELECT COUNT(*) FROM vs_dash_kit_views WHERE admin_id=? AND screen=?',[$A['id'],$screen])>=20)vskgError(409,'LIMIT','Не больше 20 видов на раздел');
    vsdDb()->prepare('INSERT INTO vs_dash_kit_views (admin_id,screen,name,f_json,created_at) VALUES (?,?,?,?,UTC_TIMESTAMP())')->execute([$A['id'],$screen,$name,json_encode($keep,JSON_UNESCAPED_UNICODE)]);
}
}
