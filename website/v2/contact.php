<?php
// Partner form handler for Hostinger (PHP). Sends the message by email and keeps no copy.
// Change $to if the partner mailbox is different.
declare(strict_types=1);

$to = 'hello@trekkertracker.com';
$from = 'noreply@trekkertracker.com';   // must be an address on this domain for mail to be delivered

header('Content-Type: application/json; charset=utf-8');
header('X-Content-Type-Options: nosniff');

function reply(int $code, array $body): void { http_response_code($code); echo json_encode($body); exit; }
function field(string $k, int $max): string {
    $v = trim((string)($_POST[$k] ?? ''));
    $v = preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/u', '', $v) ?? '';
    return mb_substr($v, 0, $max);
}
function oneLine(string $v): string { return trim(preg_replace('/[\r\n]+/', ' ', $v) ?? ''); }

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') reply(405, ['ok' => false]);

// Spam traps: a hidden field people never fill in, and a form sent too fast to be human.
if (field('website', 200) !== '') reply(200, ['ok' => true]);
$t = (int)($_POST['t'] ?? 0);
if ($t > 0 && (microtime(true) * 1000 - $t) < 3000) reply(200, ['ok' => true]);

$name = oneLine(field('name', 100));
$org = oneLine(field('organisation', 150));
$type = oneLine(field('type', 60));
$email = oneLine(field('email', 200));
$phone = oneLine(field('phone', 30));
$message = field('message', 3000);
$consent = ($_POST['consent'] ?? '') === 'yes';

$allowed = ['Trek operator', 'Forest or tourism department', 'Rescue or guide team', 'Investor or press', 'Something else'];
if ($name === '' || $org === '' || $message === '' || !in_array($type, $allowed, true)) reply(422, ['ok' => false, 'error' => 'Please fill in every field marked as needed.']);
if (!filter_var($email, FILTER_VALIDATE_EMAIL)) reply(422, ['ok' => false, 'error' => 'Please check your email address.']);
if (!$consent) reply(422, ['ok' => false, 'error' => 'Please tick the box so we can reply to you.']);

$subject = 'Partner enquiry: ' . $org;
$body = "Name: $name\nOrganisation: $org\nYou are: $type\nEmail: $email\nPhone: " . ($phone ?: '-') . "\n\n$message\n";
$headers = [
    'From: Trekker Tracker website <' . $from . '>',
    'Reply-To: ' . $email,
    'Content-Type: text/plain; charset=utf-8',
];
$sent = mail($to, '=?UTF-8?B?' . base64_encode($subject) . '?=', $body, implode("\r\n", $headers));
reply($sent ? 200 : 500, $sent ? ['ok' => true] : ['ok' => false]);
