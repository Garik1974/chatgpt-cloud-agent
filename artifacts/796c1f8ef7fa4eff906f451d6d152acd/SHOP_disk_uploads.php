<?php
// ВикСейл / VikSale /shop/ — бот «Диск: загрузки магазина» (отдел «Главный»). Автор: агент Claude, 25.10.2026.
declare(strict_types=1);

return [
    'code'   => 'disk_uploads',
    'name'   => 'Диск: загрузки магазина',
    'dept'   => 'core',
    'emblem' => '💾',
    'every'  => 720,
    'what'   => 'Дважды в сутки считает вес папки uploads/shop/ (фото товаров, баннеры, видео, кэш карты сайта) и число файлов; предупреждает при 5 ГБ и выше и если папка недоступна для записи — тогда продавцы не смогут загрузить фото.',
    'fix'    => 'Папка недоступна для записи — права на uploads/shop/ (на хостинге 755/775, владелец — пользователь PHP). Вес большой — проверить, что старые версии фото удаляются, и запросить у хостинга место.',
    'run'    => function (): array {
        $dir = dirname(__DIR__, 3) . '/uploads/shop';
        if (!is_dir($dir)) return ['ok' => true, 'warn' => true, 'note' => 'Папки uploads/shop/ нет — загрузка фото и баннеров не будет работать', 'fix' => 'Создайте папку uploads/shop рядом с папкой shop (права на запись для PHP).'];
        $bytes = 0; $files = 0;
        $it = new \RecursiveIteratorIterator(new \RecursiveDirectoryIterator($dir, \FilesystemIterator::SKIP_DOTS), \RecursiveIteratorIterator::LEAVES_ONLY);
        foreach ($it as $f) { if ($f->isFile()) { $bytes += (int)$f->getSize(); $files++; if ($files > 500000) break; } }
        $mb = round($bytes / 1048576, 1);
        $writable = is_writable($dir);
        $m = ['mb' => $mb, 'files' => $files, 'writable' => (int)$writable];
        $note = 'uploads/shop/: ' . $files . ' файлов, ' . number_format($mb, 1, ',', ' ') . ' МБ';
        if (!$writable) return ['ok' => true, 'warn' => true, 'metrics' => $m, 'note' => $note . '. Папка недоступна для записи', 'fix' => 'Выдайте PHP права на запись в uploads/shop/ (на хостинге chmod 755/775 и владелец — пользователь сайта).'];
        if ($mb >= 5120) return ['ok' => true, 'warn' => true, 'metrics' => $m, 'note' => $note . ' — больше 5 ГБ', 'fix' => 'Запросите у хостинга место или почистите старые файлы фото через кабинет продавца.'];
        return ['ok' => true, 'metrics' => $m, 'note' => $note . ', запись разрешена'];
    },
];
