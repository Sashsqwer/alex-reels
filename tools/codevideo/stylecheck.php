<?php
/* 🧪 «Стиль по ролику» — PHP-часть для GitHub Actions (style-gen.yml → stylegen.py). Логика — app/lib/SmmSongStyle.php (та же, что у бота).
   php stylecheck.php validate <стиль.html>                          — проблемы построчно, код выхода 1, если есть
   php stylecheck.php prompt <analysis.json> <prompt.txt> [wish.txt] [prev.html] — промпт нейросети
   php stylecheck.php fix <стиль.html> <problems.txt> <prompt.txt>  — промпт «исправь ошибки»
   php stylecheck.php extract <answer.txt> <стиль.html> <meta.json>  — ответ → файл и {name, about, video}; код 1 — нет HTML */
declare(strict_types=1);
mb_internal_encoding('UTF-8');
$root = dirname(__DIR__, 2);
require_once $root . '/app/lib/SmmSong.php';
require_once $root . '/app/lib/SmmSongStyle.php';
if (!class_exists('Smm')) { final class Smm { public static function rub(float $v): string { return number_format($v, 2, ',', ' ') . ' ₽'; } } }

$a = $argv;
$cmd = $a[1] ?? '';
$st = __DIR__ . '/styles';
$read = fn(string $f): string => is_file($f) ? (string) file_get_contents($f) : '';
switch ($cmd) {
    case 'validate':
        $p = SmmSongStyle::validate($read($a[2] ?? ''));
        foreach ($p as $x) echo $x, "\n";
        exit($p ? 1 : 0);
    case 'prompt':
        $an = json_decode($read($a[2] ?? ''), true) ?: [];
        $ex = [];
        foreach (SmmSongStyle::EXAMPLES as $f) $ex[$f] = $read("{$st}/{$f}");
        file_put_contents($a[3], SmmSongStyle::prompt($an, $read("{$st}/common.js"), $read("{$st}/clips.js"), $ex, $read($a[4] ?? ''), $read($a[5] ?? '')));
        echo strlen((string) file_get_contents($a[3])), " байт\n";
        exit(0);
    case 'fix':
        file_put_contents($a[4], SmmSongStyle::fixPrompt($read($a[2]), array_values(array_filter(array_map('trim', explode("\n", $read($a[3])))))));
        exit(0);
    case 'extract':
        $r = SmmSongStyle::extract($read($a[2] ?? ''));
        if (!$r) { fwrite(STDERR, "в ответе нет HTML-файла\n"); exit(1); }
        file_put_contents($a[3], $r['html']);
        unset($r['html']);
        file_put_contents($a[4], json_encode($r, JSON_UNESCAPED_UNICODE));
        echo json_encode($r, JSON_UNESCAPED_UNICODE), "\n";
        exit(0);
}
fwrite(STDERR, "команды: validate | prompt | fix | extract\n");
exit(2);
