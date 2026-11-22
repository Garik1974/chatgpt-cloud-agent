<?php
/* Reviewed tokenizer program. Source arrives only on STDIN as untrusted data.
 * No include, require, eval, project call, filesystem/network write, or source
 * execution is used. All token text, labels and bodies remain in memory.
 */
error_reporting(E_ALL);
ini_set('display_errors', '0');
ini_set('log_errors', '0');
set_error_handler(function () { throw new RuntimeException('native_warning'); });

const MAX_SOURCE_BYTES = 16384;
const MAX_TOKEN_COUNT = 12000;
const MAX_OUTPUT_BYTES = 2097152;

function need($condition, $code) {
    if (!$condition) {
        throw new RuntimeException($code);
    }
}

function token_metadata($source) {
    need(is_string($source) && strlen($source) > 0 && strlen($source) <= MAX_SOURCE_BYTES,
        'source_extent');
    need(function_exists('token_get_all') && defined('TOKEN_PARSE'), 'native_tokenizer_unavailable');
    $tokens = token_get_all($source, TOKEN_PARSE);
    need(count($tokens) <= MAX_TOKEN_COUNT, 'native_token_budget');
    $rows = array();
    $blocks = array();
    $active = null;
    $position = 0;
    $line = 1;
    $joined = '';
    $counts = array();
    $names = array();
    $fixedSymbols = '(){}[];,:.=+-*/%&|!<>?@~^$\\`';
    foreach ($tokens as $index => $token) {
        $arrayToken = is_array($token);
        if ($arrayToken) {
            need(count($token) === 3 && is_int($token[0]) && is_string($token[1]) && is_int($token[2]),
                'native_token_shape');
            $kind = token_name($token[0]);
            need(preg_match('/^T_[A-Z0-9_]+$/D', $kind) === 1, 'native_token_name');
            $data = $token[1];
            $nativeLine = $token[2];
        } else {
            need(is_string($token) && strlen($token) === 1, 'native_single_character_shape');
            $data = $token;
            $kind = 'SINGLE_SYMBOL';
            $nativeLine = null;
        }
        $size = strlen($data);
        need($size > 0 && substr($source, $position, $size) === $data, 'native_token_source_identity');
        $end = $position + $size;
        $endLine = $line + substr_count($data, "\n");
        $row = array('index' => $index, 'kind' => $kind, 'start_byte' => $position, 'end_byte' => $end,
            'lf_line' => $line, 'lf_end_line' => $endLine, 'native_line' => $nativeLine);
        if (!$arrayToken) {
            $row['symbol'] = strpos($fixedSymbols, $data) !== false ? $data : 'other_symbol';
        }
        if ($kind === 'T_STRING' || $kind === 'T_VARIABLE' || $kind === 'T_NAME_QUALIFIED'
                || $kind === 'T_NAME_FULLY_QUALIFIED' || $kind === 'T_NAME_RELATIVE') {
            if (!isset($names[$data])) {
                $names[$data] = count($names) + 1;
            }
            $row['anonymous_name_id'] = $names[$data];
        }
        if ($kind === 'T_CONSTANT_ENCAPSED_STRING') {
            $row['quote_kind'] = $data[0] === "'" ? 'single' : ($data[0] === '"' ? 'double' : 'other');
        }
        $rows[] = $row;
        $counts[$kind] = isset($counts[$kind]) ? $counts[$kind] + 1 : 1;
        if ($kind === 'T_START_HEREDOC') {
            need($active === null && count($blocks) < 8, 'native_nested_or_excess_heredoc');
            $match = array();
            need(preg_match('/^<<<[ \t]*(?:([\'"])([A-Za-z_][A-Za-z0-9_]*)\1|([A-Za-z_][A-Za-z0-9_]*))[ \t]*(?:\r\n|\r|\n)$/D', $data, $match) === 1,
                'native_heredoc_marker_shape');
            $quote = isset($match[1]) ? $match[1] : '';
            $label = isset($match[2]) && $match[2] !== '' ? $match[2] : $match[3];
            $active = array('private_label' => $label, 'start_token_index' => $index,
                'start_marker_byte' => $position, 'body_start_byte' => $end,
                'start_lf_line' => $line, 'body_start_lf_line' => $endLine,
                'label_bytes' => strlen($label),
                'syntax_kind' => $quote === "'" ? 'nowdoc_single_quoted' :
                    ($quote === '"' ? 'heredoc_double_quoted' : 'heredoc_unquoted'),
                'interior_token_kind_counts' => array(), 'interpolation_marker_token_count' => 0);
        } elseif ($kind === 'T_END_HEREDOC') {
            need($active !== null && trim($data, " \t\r\n") === $active['private_label'],
                'native_heredoc_terminator_identity');
            unset($active['private_label']);
            $active['end_token_index'] = $index;
            $active['body_end_byte'] = $position;
            $active['end_marker_byte'] = $end;
            $active['end_lf_line'] = $line;
            $active['body_bytes'] = $position - $active['body_start_byte'];
            $active['complete_native_token_pair'] = true;
            $active['raw_label_or_body_output'] = false;
            $blocks[] = $active;
            $active = null;
        } elseif ($active !== null) {
            $active['interior_token_kind_counts'][$kind] =
                isset($active['interior_token_kind_counts'][$kind]) ?
                $active['interior_token_kind_counts'][$kind] + 1 : 1;
            if ($kind === 'T_VARIABLE' || $kind === 'T_DOLLAR_OPEN_CURLY_BRACES' || $kind === 'T_CURLY_OPEN') {
                $active['interpolation_marker_token_count']++;
            }
        }
        $joined .= $data;
        $position = $end;
        $line = $endLine;
    }
    need($active === null && $joined === $source && $position === strlen($source), 'native_full_source_coverage');
    return array('schema' => 'online-store-native-php-token-metadata/v1', 'status' => 'parsed',
        'php_version_id' => PHP_VERSION_ID, 'token_parse_flag_used' => true,
        'source_size_bytes' => strlen($source), 'token_count' => count($rows),
        'token_kind_counts' => $counts, 'tokens' => $rows, 'heredoc_blocks' => $blocks,
        'source_bytes_reconstructed_exactly' => true, 'full_source_coverage' => true,
        'source_code_executed' => false, 'raw_token_text_output' => false,
        'raw_identifiers_output' => false, 'literal_values_or_value_hashes_output' => false);
}

function synthetic_tests() {
    $passed = 0;
    $result = token_metadata("<?php\n\$x = 1;\n");
    need($result['full_source_coverage'] && count($result['heredoc_blocks']) === 0, 'fixture_plain');
    $passed++;
    $marker = 'SyntheticPrivateMarkerMustNotAppear';
    $result = token_metadata("<?php\n\$x = <<<'SYN'\n" . $marker . "\nSYN;\n");
    need(count($result['heredoc_blocks']) === 1
        && $result['heredoc_blocks'][0]['syntax_kind'] === 'nowdoc_single_quoted'
        && $result['heredoc_blocks'][0]['interpolation_marker_token_count'] === 0,
        'fixture_nowdoc');
    need(strpos(json_encode($result), $marker) === false, 'fixture_value_disclosure');
    $passed += 2;
    $result = token_metadata("<?php\n\$x = <<<\"SYN\"\nvalue \$syntheticName\nSYN;\n");
    need($result['heredoc_blocks'][0]['syntax_kind'] === 'heredoc_double_quoted'
        && $result['heredoc_blocks'][0]['interpolation_marker_token_count'] > 0, 'fixture_heredoc_interpolation');
    $passed++;
    $result = token_metadata("<?php\nexit('SyntheticMustNeverExecute');\n");
    need($result['source_code_executed'] === false, 'fixture_code_is_only_data');
    $passed++;
    foreach (array("<?php\n\$x = <<<'SYN'\nmissing\n", "<?php\nif (\n") as $invalid) {
        $rejected = false;
        try {
            token_metadata($invalid);
        } catch (ParseError $error) {
            $rejected = true;
        }
        need($rejected, 'fixture_invalid_syntax_accepted');
        $passed++;
    }
    return array('schema' => 'online-store-native-php-selftests/v1', 'status' => 'selftests_passed',
        'php_version_id' => PHP_VERSION_ID, 'cases' => $passed, 'synthetic_only' => true,
        'project_code_executed' => false, 'literal_values_output' => false);
}

function emit_metadata($value) {
    $json = json_encode($value, JSON_UNESCAPED_SLASHES);
    need(is_string($json) && strlen($json) <= MAX_OUTPUT_BYTES, 'native_output_budget');
    echo $json, "\n";
}

try {
    need(PHP_SAPI === 'cli', 'native_cli_required');
    $mode = isset($argv[1]) ? $argv[1] : '';
    if ($mode === 'selftest') {
        emit_metadata(synthetic_tests());
    } elseif ($mode === 'source') {
        $source = stream_get_contents(STDIN, MAX_SOURCE_BYTES + 1);
        need(is_string($source) && strlen($source) <= MAX_SOURCE_BYTES && feof(STDIN), 'source_input_extent');
        emit_metadata(token_metadata($source));
    } else {
        throw new RuntimeException('native_mode_invalid');
    }
} catch (Throwable $error) {
    $class = get_class($error);
    $fixedClass = in_array($class, array('ParseError', 'Error', 'RuntimeException', 'Exception'), true) ? $class : 'OtherError';
    echo json_encode(array('schema' => 'online-store-native-php-error/v1', 'status' => 'failed',
        'error_class' => $fixedClass, 'error_line' => (int)$error->getLine(),
        'error_message_output' => false, 'source_code_executed' => false,
        'literal_values_output' => false)), "\n";
    exit(2);
}
